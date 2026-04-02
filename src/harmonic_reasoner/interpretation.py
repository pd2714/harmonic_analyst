from __future__ import annotations

import json
from pathlib import Path

from harmonic_reasoner.candidates import generate_candidates
from harmonic_reasoner.config import AnalysisConfig, OpenAIInterpretationConfig
from harmonic_reasoner.export import load_analysis_result
from harmonic_reasoner.llm_models import PieceInterpretation, SpanInterpretation
from harmonic_reasoner.models import AnalysisResult, ChordCandidate
from harmonic_reasoner.openai_client import OpenAIConfigurationError, OpenAIInterpretationClient
from harmonic_reasoner.parser import parse_musicxml
from harmonic_reasoner.scoring import score_candidates
from harmonic_reasoner.slicer import build_slices
from harmonic_reasoner.span_builder import (
    build_piece_interpretation_request,
    build_second_opinion_inputs,
    parse_slice_grid,
)
from harmonic_reasoner.utils import chord_label


def interpret_musicxml(
    input_path: str | Path,
    key_name: str | None = None,
    analysis_result: AnalysisResult | None = None,
    analysis_path: str | Path | None = None,
    analysis_config: AnalysisConfig | None = None,
    interpretation_config: OpenAIInterpretationConfig | None = None,
    client: OpenAIInterpretationClient | None = None,
) -> tuple[AnalysisResult, PieceInterpretation]:
    active_analysis_config = analysis_config or AnalysisConfig()
    active_interpretation_config = interpretation_config or OpenAIInterpretationConfig(openai_enabled=True)
    if not active_interpretation_config.openai_enabled and client is None:
        raise OpenAIConfigurationError("OpenAI interpretation is disabled in config.")
    result = analysis_result or _load_or_run_analysis(
        input_path,
        key_name,
        analysis_path,
        active_analysis_config,
    )

    _, note_events = parse_musicxml(input_path)
    slices = build_slices(note_events, parse_slice_grid(result.metadata.grid))
    candidate_pools = _recompute_candidate_pools(slices, active_analysis_config, active_interpretation_config)
    prompt_payload = build_piece_interpretation_request(
        result,
        slices,
        candidate_pools=candidate_pools,
        config=active_interpretation_config,
    )

    active_client = client or OpenAIInterpretationClient(config=active_interpretation_config)
    if len(prompt_payload.spans) > 4:
        interpretation = _interpret_piece_batched(active_client, prompt_payload)
    else:
        try:
            interpretation = active_client.interpret_piece(prompt_payload)
        except Exception:
            interpretation = _interpret_piece_batched(active_client, prompt_payload)

    if active_interpretation_config.second_opinion_enabled:
        opinion_inputs = build_second_opinion_inputs(
            result,
            slices,
            candidate_pools=candidate_pools,
            config=active_interpretation_config,
        )
        if opinion_inputs:
            interpretation.second_opinions = active_client.request_second_opinions(opinion_inputs).comments

    return result, interpretation


def export_interpretation(
    result: AnalysisResult,
    interpretation: PieceInterpretation,
    output_dir: str | Path,
    base_name: str | None = None,
    json_output_dir: str | Path | None = None,
    markdown_output_dir: str | Path | None = None,
    merged_output_dir: str | Path | None = None,
) -> dict[str, Path]:
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    json_path_dir = Path(json_output_dir) if json_output_dir is not None else output_path
    markdown_path_dir = Path(markdown_output_dir) if markdown_output_dir is not None else output_path
    merged_path_dir = Path(merged_output_dir) if merged_output_dir is not None else output_path
    json_path_dir.mkdir(parents=True, exist_ok=True)
    markdown_path_dir.mkdir(parents=True, exist_ok=True)
    merged_path_dir.mkdir(parents=True, exist_ok=True)
    stem = base_name or Path(result.metadata.input_path).stem

    json_path = json_path_dir / f"{stem}.interpretation.json"
    markdown_path = markdown_path_dir / f"{stem}.interpretation.md"
    merged_path = merged_path_dir / f"{stem}.analysis_with_interpretation.json"

    json_path.write_text(json.dumps(interpretation.model_dump(mode="json"), indent=2), encoding="utf-8")
    markdown_path.write_text(interpretation_to_markdown(result, interpretation), encoding="utf-8")
    merged_path.write_text(
        json.dumps(
            {
                "analysis": result.model_dump(mode="json"),
                "interpretation": interpretation.model_dump(mode="json"),
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    return {"json": json_path, "markdown": markdown_path, "merged": merged_path}


def interpretation_to_markdown(result: AnalysisResult, interpretation: PieceInterpretation) -> str:
    lines = [
        f"# Harmonic Interpretation: {Path(result.metadata.input_path).name}",
        "",
        f"- Global key guess: `{result.global_key}`",
        f"- Decoder mode: `{result.metadata.decoder_mode}`",
        "",
        "## Key Regions",
        "",
    ]

    if interpretation.key_regions_summary:
        lines.extend(f"- {line}" for line in interpretation.key_regions_summary)
    elif result.key_regions:
        for region in result.key_regions:
            lines.append(
                f"- {region.local_key} {region.local_key_mode}: measures {region.start_measure} to {region.end_measure}"
            )
    else:
        lines.append("- No local key regions detected.")

    lines.extend(
        [
            "",
            "## Global Summary",
            "",
            interpretation.global_summary,
            "",
            "## Expressive Arc",
            "",
            interpretation.expressive_arc,
            "",
            "## Modulation Summary",
            "",
            interpretation.modulation_summary,
        ]
    )

    for span in interpretation.span_interpretations:
        lines.extend(
            [
                "",
                f"## {span.span_id}: mm. {span.measure_start}-{span.measure_end} in {span.local_key}",
                "",
                f"**Progression**: {span.progression_summary}",
                "",
                f"**Function**: {span.function_narrative}",
                "",
                f"**Color / Affect**: {span.emotional_narrative}",
                "",
                f"**Confidence**: {span.confidence_summary}",
            ]
        )

        if span.notable_features:
            lines.extend(["", "**Notable Features**"])
            lines.extend(f"- {item}" for item in span.notable_features)

        if span.harmonic_events:
            lines.extend(["", "**Harmonic Events**"])
            for item in span.harmonic_events:
                uncertainty = f" ({item.uncertainty_note})" if item.uncertainty_note else ""
                lines.append(f"- `{item.roman_numeral}` as {item.function_label}: {item.explanation}{uncertainty}")

        if span.ambiguity_flags:
            lines.extend(["", "**Ambiguity Notes**"])
            lines.extend(f"- {item}" for item in span.ambiguity_flags)

    if interpretation.second_opinions:
        lines.extend(["", "## LLM Second Opinions", ""])
        for item in interpretation.second_opinions:
            location = f"m.{item.measure}" if item.measure is not None else item.slice_id
            if item.beat is not None:
                location = f"{location} b.{item.beat}"
            alternative = f" Alternative: {item.alternative_interpretation}." if item.alternative_interpretation else ""
            lines.append(
                f"- {location} `{item.current_roman_numeral or item.current_chord_label or item.slice_id}`: "
                f"{item.explanation}{alternative}"
            )

    return "\n".join(lines) + "\n"


def interpretation_score_summaries(interpretation: PieceInterpretation) -> list[tuple[int, int, str]]:
    summaries: list[tuple[int, int, str]] = []
    for span in interpretation.span_interpretations:
        text = span.score_annotation_text or _default_score_annotation_text(span)
        summaries.append((span.measure_start, span.measure_end, text))
    return summaries


def _load_or_run_analysis(
    input_path: str | Path,
    key_name: str | None,
    analysis_path: str | Path | None,
    analysis_config: AnalysisConfig,
) -> AnalysisResult:
    if analysis_path is not None:
        return load_analysis_result(analysis_path)
    from harmonic_reasoner import analyze_musicxml

    return analyze_musicxml(input_path, key_name, analysis_config)


def _recompute_candidate_pools(
    slices,
    analysis_config: AnalysisConfig,
    interpretation_config: OpenAIInterpretationConfig,
) -> list[list[ChordCandidate]]:
    if not interpretation_config.include_alternative_candidates and not interpretation_config.second_opinion_enabled:
        return [[] for _ in slices]

    candidate_pools: list[list[ChordCandidate]] = []
    for harmonic_slice in slices:
        pool = score_candidates(
            harmonic_slice,
            generate_candidates(harmonic_slice, analysis_config.max_candidates_per_slice),
            analysis_config,
        )
        candidate_pools.append([candidate.model_copy(deep=True) for candidate in pool])
    return candidate_pools


def _default_score_annotation_text(span) -> str:
    progression = span.progression_summary.strip()
    if len(progression.split()) <= 30:
        return progression

    clipped = " ".join(progression.split()[:30]).rstrip(" ,;:")
    return f"{clipped}..."


def _interpret_piece_batched(client, prompt_payload) -> PieceInterpretation:
    spans = [client.interpret_span(span_payload) for span_payload in prompt_payload.spans]
    overview = _heuristic_piece_overview(prompt_payload, spans)
    return PieceInterpretation(
        title=prompt_payload.title,
        global_summary=overview["global_summary"],
        expressive_arc=overview["expressive_arc"],
        key_regions_summary=overview["key_regions_summary"],
        modulation_summary=overview["modulation_summary"],
        span_interpretations=spans,
    )


def _heuristic_piece_overview(prompt_payload, spans: list[SpanInterpretation]):
    key_regions = prompt_payload.key_regions_summary or []
    first_key = spans[0].local_key if spans else prompt_payload.global_key
    last_key = spans[-1].local_key if spans else prompt_payload.global_key
    global_summary = (
        f"The piece unfolds across {len(spans)} interpreted spans, beginning in {first_key} "
        f"and ending in {last_key}, with the symbolic analysis guiding the harmonic narrative."
    )
    expressive_arc = (
        f"The expressive path moves from {spans[0].color_profile.primary_color if spans else 'initial'} coloring "
        f"toward {spans[-1].color_profile.primary_color if spans else 'final'} coloring, "
        "tracking the changing balance of stability and tension across the spans."
    )
    modulation_summary = (
        f"Key-region path: {'; '.join(key_regions)}." if key_regions else "No separate local-key regions were summarized."
    )
    return {
        "global_summary": global_summary,
        "expressive_arc": expressive_arc,
        "key_regions_summary": key_regions,
        "modulation_summary": modulation_summary,
    }
