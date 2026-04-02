from __future__ import annotations

from pathlib import Path

from harmonic_reasoner.config import OpenAIInterpretationConfig, SliceGrid
from harmonic_reasoner.llm_models import (
    InterpretationSpanPayload,
    PieceInterpretationRequest,
    SecondOpinionInput,
    SpanEventPayload,
)
from harmonic_reasoner.models import AnalysisResult, ChordCandidate, HarmonicSlice
from harmonic_reasoner.romanize import analyze_candidate_in_key
from harmonic_reasoner.utils import chord_label, unique_note_names


def build_piece_interpretation_request(
    result: AnalysisResult,
    slices: list[HarmonicSlice],
    candidate_pools: list[list[ChordCandidate]] | None = None,
    config: OpenAIInterpretationConfig | None = None,
) -> PieceInterpretationRequest:
    active_config = config or OpenAIInterpretationConfig()
    spans = build_interpretation_spans(result, slices, candidate_pools, active_config)
    return PieceInterpretationRequest(
        title=result.metadata.title,
        composer=result.metadata.composer,
        file_name=Path(result.metadata.input_path).name,
        global_key=result.global_key,
        decoder_mode=result.metadata.decoder_mode,
        interpretation_mode=active_config.interpretation_mode.value,
        key_regions_summary=_key_region_lines(result),
        spans=spans,
        overall_confidence=round(result.summary_statistics.get("average_confidence", 0.0), 3),
    )


def build_interpretation_spans(
    result: AnalysisResult,
    slices: list[HarmonicSlice],
    candidate_pools: list[list[ChordCandidate]] | None = None,
    config: OpenAIInterpretationConfig | None = None,
) -> list[InterpretationSpanPayload]:
    active_config = config or OpenAIInterpretationConfig()
    grouped: list[list[tuple[HarmonicSlice, object, list[ChordCandidate]]]] = []
    current_group: list[tuple[HarmonicSlice, object, list[ChordCandidate]]] = []

    for index, (harmonic_slice, analysis) in enumerate(zip(slices, result.per_slice_results)):
        pool = candidate_pools[index] if candidate_pools and index < len(candidate_pools) else []
        if not current_group:
            current_group.append((harmonic_slice, analysis, pool))
            continue

        previous_slice, previous_analysis, _ = current_group[-1]
        if _starts_new_span(current_group, harmonic_slice, analysis, previous_slice, previous_analysis, active_config):
            grouped.append(current_group)
            current_group = []
        current_group.append((harmonic_slice, analysis, pool))

    if current_group:
        grouped.append(current_group)

    return [_materialize_span(index, group, active_config) for index, group in enumerate(grouped, start=1)]


def build_second_opinion_inputs(
    result: AnalysisResult,
    slices: list[HarmonicSlice],
    candidate_pools: list[list[ChordCandidate]] | None = None,
    config: OpenAIInterpretationConfig | None = None,
) -> list[SecondOpinionInput]:
    active_config = config or OpenAIInterpretationConfig()
    candidates: list[SecondOpinionInput] = []

    for index, (analysis, harmonic_slice) in enumerate(zip(result.per_slice_results, slices)):
        if analysis.confidence >= active_config.second_opinion_confidence_threshold:
            continue
        if analysis.best_candidate is None or not analysis.local_key or not analysis.local_key_mode:
            continue

        pool = candidate_pools[index] if candidate_pools and index < len(candidate_pools) else []
        candidates.append(
            SecondOpinionInput(
                slice_id=analysis.slice_id,
                measure=harmonic_slice.measure,
                beat=harmonic_slice.beat,
                local_key=f"{analysis.local_key} {analysis.local_key_mode}",
                note_summary=_note_summary(harmonic_slice),
                current_roman_numeral=analysis.roman_numeral,
                current_chord_label=chord_label(analysis.best_candidate),
                confidence=analysis.confidence,
                alternative_candidates=_candidate_alternatives(pool, f"{analysis.local_key} {analysis.local_key_mode}"),
                score_breakdown=analysis.score_breakdown,
            )
        )

    candidates.sort(key=lambda item: item.confidence)
    return candidates[: active_config.max_second_opinion_items]


def parse_slice_grid(grid_name: str | None) -> SliceGrid:
    try:
        return SliceGrid(grid_name or SliceGrid.beat.value)
    except Exception:
        return SliceGrid.beat


def _starts_new_span(
    current_group: list[tuple[HarmonicSlice, object, list[ChordCandidate]]],
    harmonic_slice: HarmonicSlice,
    analysis,
    previous_slice: HarmonicSlice,
    previous_analysis,
    config: OpenAIInterpretationConfig,
) -> bool:
    current_key = (analysis.local_key, analysis.local_key_mode, analysis.key_region_id)
    previous_key = (previous_analysis.local_key, previous_analysis.local_key_mode, previous_analysis.key_region_id)
    if current_key != previous_key:
        return True

    measures = [slice_item.measure for slice_item, _, _ in current_group if slice_item.measure is not None]
    if measures and harmonic_slice.measure is not None:
        if harmonic_slice.measure - measures[0] >= config.span_measures_default:
            return True

    prev_roman = previous_analysis.roman_numeral or ""
    current_roman = analysis.roman_numeral or ""
    if len(current_group) >= 2 and prev_roman.startswith(("V", "viio")) and current_roman.startswith(("I", "i")):
        if harmonic_slice.measure != previous_slice.measure:
            return True

    return False


def _materialize_span(
    span_index: int,
    group: list[tuple[HarmonicSlice, object, list[ChordCandidate]]],
    config: OpenAIInterpretationConfig,
) -> InterpretationSpanPayload:
    first_slice, first_analysis, _ = group[0]
    last_slice, _, _ = group[-1]
    local_key = first_analysis.local_key or "Unknown"
    local_key_mode = first_analysis.local_key_mode or "unknown"
    events: list[SpanEventPayload] = []
    repeated_patterns = _repeated_patterns(group)
    cadence_markers = _cadence_markers(group)
    ambiguity_flags = _ambiguity_flags(group)
    confidence_values = [analysis.confidence for _, analysis, _ in group]

    last_signature: tuple[str | None, str] | None = None
    for harmonic_slice, analysis, pool in group:
        signature = (analysis.roman_numeral, chord_label(analysis.best_candidate))
        if signature == last_signature:
            continue
        last_signature = signature
        events.append(
            SpanEventPayload(
                slice_id=analysis.slice_id,
                measure=harmonic_slice.measure,
                beat=harmonic_slice.beat,
                roman_numeral=analysis.roman_numeral,
                chord_label=chord_label(analysis.best_candidate),
                confidence=analysis.confidence,
                alternatives=_candidate_alternatives(pool, f"{local_key} {local_key_mode}") if config.include_alternative_candidates else [],
                key_change=analysis.key_change,
            )
        )

    return InterpretationSpanPayload(
        span_id=f"span_{span_index:03d}",
        measure_start=first_slice.measure or 0,
        measure_end=last_slice.measure or first_slice.measure or 0,
        local_key=local_key,
        local_key_mode=local_key_mode,
        progression=events,
        simplified_progression=_simplified_progression(events),
        repeated_patterns=repeated_patterns,
        cadence_markers=cadence_markers,
        ambiguity_flags=ambiguity_flags,
        confidence_average=round(sum(confidence_values) / len(confidence_values), 3) if confidence_values else 0.0,
        confidence_min=round(min(confidence_values), 3) if confidence_values else 0.0,
        key_change_in=_key_change_in(group),
        key_change_out=_key_change_out(group),
    )


def _simplified_progression(events: list[SpanEventPayload]) -> list[str]:
    lines: list[str] = []
    for event in events:
        location = f"m.{event.measure}" if event.measure is not None else "m.?"
        if event.beat is not None:
            location = f"{location} b.{_display_beat(event.beat)}"
        label = event.roman_numeral or event.chord_label
        lines.append(f"{location}: {label}")
    return lines


def _candidate_alternatives(pool: list[ChordCandidate], key_name: str) -> list[str]:
    alternatives: list[str] = []
    for candidate in pool[1:4]:
        roman = analyze_candidate_in_key(candidate, key_name).figure
        alternatives.append(f"{roman or '?'} [{chord_label(candidate)}]")
    return alternatives


def _repeated_patterns(group: list[tuple[HarmonicSlice, object, list[ChordCandidate]]]) -> list[str]:
    romans = [analysis.roman_numeral for _, analysis, _ in group if analysis.roman_numeral]
    if len(romans) < 4:
        return []
    if romans.count(romans[0]) == len(romans):
        return [f"Extended prolongation of {romans[0]}."]
    if romans[:2] == romans[2:4]:
        return [f"Repeated opening cell: {' -> '.join(romans[:2])}."]
    return []


def _cadence_markers(group: list[tuple[HarmonicSlice, object, list[ChordCandidate]]]) -> list[str]:
    markers: list[str] = []
    romans = [analysis.roman_numeral or "" for _, analysis, _ in group]
    for first, second in zip(romans, romans[1:]):
        if first.startswith(("V", "viio")) and second.startswith(("I", "i")):
            markers.append("Dominant-to-tonic arrival within span.")
    return markers


def _ambiguity_flags(group: list[tuple[HarmonicSlice, object, list[ChordCandidate]]]) -> list[str]:
    flags: list[str] = []
    for harmonic_slice, analysis, _ in group:
        if analysis.confidence >= 0.6:
            continue
        location = f"m.{harmonic_slice.measure}" if harmonic_slice.measure is not None else analysis.slice_id
        if harmonic_slice.beat is not None:
            location = f"{location} b.{_display_beat(harmonic_slice.beat)}"
        if analysis.runner_up_roman_numeral:
            flags.append(f"Low-confidence harmonic reading at {location}; runner-up {analysis.runner_up_roman_numeral}.")
        else:
            flags.append(f"Low-confidence harmonic reading at {location}.")
    return flags[:4]


def _key_change_in(group: list[tuple[HarmonicSlice, object, list[ChordCandidate]]]) -> str | None:
    _, first_analysis, _ = group[0]
    if not first_analysis.key_change:
        return None
    return f"Entered {first_analysis.local_key} {first_analysis.local_key_mode}."


def _key_change_out(group: list[tuple[HarmonicSlice, object, list[ChordCandidate]]]) -> str | None:
    if len(group) < 2:
        return None
    _, last_analysis, _ = group[-1]
    if not last_analysis.key_change:
        return None
    return f"Key-change marker near {last_analysis.slice_id}."


def _note_summary(harmonic_slice: HarmonicSlice) -> str:
    attacked = unique_note_names([note.pitch_name for note in harmonic_slice.attacked_notes])
    sustained = unique_note_names([note.pitch_name for note in harmonic_slice.sustained_notes])
    parts = []
    if attacked:
        parts.append(f"attacked: {', '.join(attacked)}")
    if sustained:
        parts.append(f"sustained: {', '.join(sustained)}")
    if not parts:
        sounding = unique_note_names([note.pitch_name for note in harmonic_slice.sounding_notes])
        if sounding:
            parts.append(f"sounding: {', '.join(sounding)}")
    return "; ".join(parts) if parts else "no sounding notes"


def _display_beat(beat: float) -> str:
    return str(int(beat)) if float(beat).is_integer() else f"{beat:.2f}".rstrip("0").rstrip(".")


def _key_region_lines(result: AnalysisResult) -> list[str]:
    if not result.key_regions:
        return []
    lines = []
    for region in result.key_regions:
        lines.append(
            f"{region.local_key} {region.local_key_mode}: measures {region.start_measure} to {region.end_measure}"
        )
    return lines

