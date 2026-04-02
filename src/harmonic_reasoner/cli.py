from pathlib import Path

import typer
from music21 import corpus
from rich.console import Console
from rich.table import Table

from harmonic_reasoner import analyze_musicxml, build_story_musicxml, export_interpretation, export_story, interpret_musicxml
from harmonic_reasoner.config import (
    AnalysisConfig,
    AnnotationDensity,
    DecoderMode,
    InterpretationMode,
    KeyCandidateMode,
    MuseScoreAnnotationConfig,
    OpenAIInterpretationConfig,
    SliceGrid,
    StoryConfig,
    StoryDisplayMode,
    StoryMode,
)
from harmonic_reasoner.export import export_analysis
from harmonic_reasoner.openai_client import OpenAIConfigurationError, OpenAIInterpretationError
from harmonic_reasoner.musescore_export import export_musescore_annotations
from harmonic_reasoner.story_models import GlobalStory
from harmonic_reasoner.utils import chord_label, configure_logging

app = typer.Typer(no_args_is_help=True)
console = Console()


@app.command()
def analyze(
    input_path: Path = typer.Argument(..., exists=True, readable=True),
    key: str | None = typer.Option(None, "--key", help="Global analysis key. If omitted, music21 will infer one."),
    grid: SliceGrid = typer.Option(SliceGrid.beat, "--grid"),
    out: Path = typer.Option(Path("outputs"), "--out"),
    explain: bool = typer.Option(False, "--explain/--no-explain"),
    markdown: bool = typer.Option(True, "--markdown/--no-markdown"),
    local_keys: bool = typer.Option(False, "--local-keys"),
    key_candidates: KeyCandidateMode = typer.Option(KeyCandidateMode.related_only, "--key-candidates"),
    all_24_keys: bool = typer.Option(False, "--all-24-keys"),
    debug_joint_decoder: bool = typer.Option(False, "--debug-joint-decoder"),
) -> None:
    configure_logging()
    config = AnalysisConfig(
        grid=grid,
        include_explanations=explain,
        emit_markdown=markdown,
        decoder_mode=DecoderMode.joint_local if local_keys else DecoderMode.fixed_global,
    )
    if local_keys:
        config.joint_decoder.key_candidate_mode = KeyCandidateMode.all_24 if all_24_keys else key_candidates
        config.joint_decoder.debug_joint_decoder = debug_joint_decoder
    result = analyze_musicxml(input_path, key, config)
    written = export_analysis(result, out, emit_markdown=markdown)
    _print_summary(result)
    _print_key_region_summary(result)
    console.print(f"\nWrote outputs to {out}")
    for label, output_path in written.items():
        console.print(f"  {label}: {output_path}")


@app.command("analyze-corpus")
def analyze_corpus(
    bach_demo: bool = typer.Option(False, "--bach-demo"),
    limit: int = typer.Option(5, "--limit", min=1),
    key: str | None = typer.Option(None, "--key"),
    grid: SliceGrid = typer.Option(SliceGrid.beat, "--grid"),
    local_keys: bool = typer.Option(False, "--local-keys"),
) -> None:
    configure_logging()
    if not bach_demo:
        raise typer.BadParameter("Only --bach-demo is supported in v1.")

    try:
        corpus_paths = corpus.getComposer("bach")
    except Exception as exc:
        raise typer.BadParameter(f"Unable to access the music21 corpus: {exc}") from exc

    for corpus_path in corpus_paths[:limit]:
        result = analyze_musicxml(
            corpus_path,
            key,
            AnalysisConfig(
                grid=grid,
                decoder_mode=DecoderMode.joint_local if local_keys else DecoderMode.fixed_global,
            ),
        )
        console.print(f"\n[bold]{Path(str(corpus_path)).name}[/bold]")
        _print_summary(result, max_rows=6)
        _print_key_region_summary(result, max_rows=3)


@app.command()
def explain(
    input_path: Path = typer.Argument(..., exists=True, readable=True),
    key: str | None = typer.Option(None, "--key"),
    grid: SliceGrid = typer.Option(SliceGrid.beat, "--grid"),
    local_keys: bool = typer.Option(False, "--local-keys"),
) -> None:
    configure_logging()
    result = analyze_musicxml(
        input_path,
        key,
        AnalysisConfig(
            grid=grid,
            include_explanations=True,
            emit_markdown=False,
            decoder_mode=DecoderMode.joint_local if local_keys else DecoderMode.fixed_global,
        ),
    )
    _print_summary(result, max_rows=20, include_explanation=True)
    _print_key_region_summary(result)


@app.command("export-musescore")
def export_musescore(
    input_path: Path = typer.Argument(..., exists=True, readable=True),
    key: str | None = typer.Option(None, "--key", help="Global key used when analysis JSON is not provided."),
    analysis: Path | None = typer.Option(None, "--analysis", exists=True, readable=True),
    out: Path = typer.Option(Path("outputs"), "--out"),
    grid: SliceGrid = typer.Option(SliceGrid.beat, "--grid"),
    label_when: AnnotationDensity = typer.Option(AnnotationDensity.every_slice, "--label-when"),
    changes_only: bool = typer.Option(False, "--changes-only"),
    show_confidence: bool = typer.Option(False, "--show-confidence/--no-confidence"),
    show_chord_symbols: bool = typer.Option(True, "--show-chord-symbols/--no-chord-symbols"),
    show_roman_numerals: bool = typer.Option(True, "--show-roman-numerals/--no-roman-numerals"),
    collapse_repeated_labels: bool = typer.Option(True, "--collapse-repeated-labels/--keep-repeated-labels"),
    chord_staff_index: int = typer.Option(0, "--chord-staff-index"),
    roman_staff_index: int = typer.Option(0, "--roman-staff-index"),
    confidence_precision: int = typer.Option(2, "--confidence-precision", min=0, max=6),
    local_keys: bool = typer.Option(False, "--local-keys"),
    key_candidates: KeyCandidateMode = typer.Option(KeyCandidateMode.related_only, "--key-candidates"),
    all_24_keys: bool = typer.Option(False, "--all-24-keys"),
) -> None:
    configure_logging()
    effective_density = AnnotationDensity.changes_only if changes_only else label_when
    annotation_config = MuseScoreAnnotationConfig(
        show_chord_symbols=show_chord_symbols,
        show_roman_numerals=show_roman_numerals,
        show_confidence=show_confidence,
        collapse_repeated_labels=collapse_repeated_labels,
        confidence_precision=confidence_precision,
        chord_staff_index=chord_staff_index,
        roman_staff_index=roman_staff_index,
        label_when=effective_density,
    )
    destination = export_musescore_annotations(
        input_path=input_path,
        output_dir=out,
        annotation_config=annotation_config,
        analysis_path=analysis,
        key_name=key,
        analysis_config=AnalysisConfig(
            grid=grid,
            decoder_mode=DecoderMode.joint_local if local_keys else DecoderMode.fixed_global,
            joint_decoder={"key_candidate_mode": KeyCandidateMode.all_24 if all_24_keys else key_candidates},
        ),
    )
    console.print(f"Annotated MusicXML written to {destination}")
    console.print(f"Open this file in MuseScore Studio: {destination}")


@app.command()
def interpret(
    input_path: Path = typer.Argument(..., exists=True, readable=True),
    key: str | None = typer.Option(None, "--key", help="Global key used if analysis must be run first."),
    analysis: Path | None = typer.Option(None, "--analysis", exists=True, readable=True),
    out: Path = typer.Option(Path("outputs"), "--out"),
    output_json: Path | None = typer.Option(None, "--output-json"),
    markdown_report: Path | None = typer.Option(None, "--markdown-report"),
    annotate_score: bool = typer.Option(False, "--annotate-score/--no-annotate-score"),
    annotated_score_out: Path | None = typer.Option(None, "--annotated-score-out"),
    span_measures: int = typer.Option(4, "--span-measures", min=1, max=8),
    score_font_size: int = typer.Option(10, "--score-font-size", min=6, max=16),
    score_placement: str = typer.Option("below", "--score-placement"),
    grid: SliceGrid = typer.Option(SliceGrid.beat, "--grid"),
    mode: InterpretationMode = typer.Option(InterpretationMode.detailed, "--mode"),
    local_keys: bool = typer.Option(False, "--local-keys"),
    key_candidates: KeyCandidateMode = typer.Option(KeyCandidateMode.related_only, "--key-candidates"),
    all_24_keys: bool = typer.Option(False, "--all-24-keys"),
    model: str | None = typer.Option(None, "--model"),
    second_opinion: bool = typer.Option(False, "--second-opinion"),
    debug_openai: bool = typer.Option(False, "--debug-openai"),
) -> None:
    configure_logging()
    analysis_config = AnalysisConfig(
        grid=grid,
        decoder_mode=DecoderMode.joint_local if local_keys else DecoderMode.fixed_global,
    )
    if local_keys:
        analysis_config.joint_decoder.key_candidate_mode = KeyCandidateMode.all_24 if all_24_keys else key_candidates

    interpretation_config = OpenAIInterpretationConfig(
        openai_enabled=True,
        openai_model=model or OpenAIInterpretationConfig().openai_model,
        interpretation_mode=mode,
        second_opinion_enabled=second_opinion,
        debug_openai=debug_openai,
        span_measures_default=span_measures,
    )

    try:
        result, interpretation_result = interpret_musicxml(
            input_path=input_path,
            key_name=key,
            analysis_path=analysis,
            analysis_config=analysis_config,
            interpretation_config=interpretation_config,
        )
    except OpenAIConfigurationError as exc:
        console.print(str(exc), style="red")
        raise typer.Exit(code=1) from exc
    except OpenAIInterpretationError as exc:
        console.print(str(exc), style="red")
        raise typer.Exit(code=1) from exc

    written = export_interpretation(
        result,
        interpretation_result,
        out,
        json_output_dir=output_json,
        markdown_output_dir=markdown_report,
    )
    _print_key_region_summary(result)
    console.print("\nInterpretation Summary")
    console.print(interpretation_result.global_summary)
    console.print(f"\nWrote outputs to {out}")
    for label, output_path in written.items():
        console.print(f"  {label}: {output_path}")

    if annotate_score:
        score_destination = export_musescore_annotations(
            input_path=input_path,
            output_dir=annotated_score_out or out,
            annotation_config=MuseScoreAnnotationConfig(
                show_confidence=False,
                show_interpretation_summaries=True,
                interpretation_staff_index=-1,
                interpretation_font_size=score_font_size,
                interpretation_placement=score_placement,
            ),
            analysis_result=result,
            interpretation_result=interpretation_result,
        )
        console.print(f"  annotated_score: {score_destination}")


@app.command("build-story")
def build_story(
    input_path: Path = typer.Argument(..., exists=True, readable=True),
    key: str | None = typer.Option(None, "--key", help="Global key used if analysis must be run first."),
    analysis: Path | None = typer.Option(None, "--analysis", exists=True, readable=True),
    out: Path = typer.Option(Path("outputs"), "--out"),
    annotate_score: bool = typer.Option(False, "--annotate-score/--no-annotate-score"),
    mode: StoryMode = typer.Option(StoryMode.rule, "--mode"),
    display_mode: StoryDisplayMode = typer.Option(StoryDisplayMode.segment_start, "--display-mode"),
    repeat_on_new_system: bool = typer.Option(False, "--repeat-on-new-system"),
    local_keys: bool = typer.Option(False, "--local-keys"),
    key_candidates: KeyCandidateMode = typer.Option(KeyCandidateMode.related_only, "--key-candidates"),
    all_24_keys: bool = typer.Option(False, "--all-24-keys"),
    grid: SliceGrid = typer.Option(SliceGrid.beat, "--grid"),
    fallback_segment_measures: int = typer.Option(4, "--fallback-segment-measures", min=1, max=16),
    min_segment_measures: int = typer.Option(2, "--min-segment-measures", min=1, max=16),
    max_segment_measures: int = typer.Option(8, "--max-segment-measures", min=1, max=32),
    model: str | None = typer.Option(None, "--model"),
    debug_openai: bool = typer.Option(False, "--debug-openai"),
) -> None:
    configure_logging()
    analysis_config = AnalysisConfig(
        grid=grid,
        decoder_mode=DecoderMode.joint_local if local_keys else DecoderMode.fixed_global,
    )
    if local_keys:
        analysis_config.joint_decoder.key_candidate_mode = KeyCandidateMode.all_24 if all_24_keys else key_candidates

    story_config = StoryConfig(
        story_mode=mode,
        display_mode=display_mode,
        fallback_segment_measures=fallback_segment_measures,
        min_segment_measures=min_segment_measures,
        max_segment_measures=max_segment_measures,
        repeat_on_new_system=repeat_on_new_system or display_mode == StoryDisplayMode.every_system,
    )
    interpretation_config = None
    if mode == StoryMode.openai:
        interpretation_config = OpenAIInterpretationConfig(
            openai_enabled=True,
            openai_model=model or OpenAIInterpretationConfig().openai_model,
            interpretation_mode=InterpretationMode.concise,
            debug_openai=debug_openai,
        )

    try:
        result, segments, story = build_story_musicxml(
            input_path=input_path,
            key_name=key,
            analysis_path=analysis,
            analysis_config=analysis_config,
            story_config=story_config,
            interpretation_config=interpretation_config,
        )
    except OpenAIConfigurationError as exc:
        console.print(str(exc), style="red")
        raise typer.Exit(code=1) from exc
    except OpenAIInterpretationError as exc:
        console.print(str(exc), style="red")
        raise typer.Exit(code=1) from exc

    written = export_story(story, segments, out, Path(result.metadata.input_path).stem)
    console.print("\nGlobal Story")
    console.print(story.global_summary)
    _print_story_segments(story)
    console.print(f"\nWrote outputs to {out}")
    for label, output_path in written.items():
        console.print(f"  {label}: {output_path}")

    if annotate_score and display_mode != StoryDisplayMode.json_only:
        score_destination = export_musescore_annotations(
            input_path=input_path,
            output_dir=out,
            annotation_config=MuseScoreAnnotationConfig(
                show_chord_symbols=False,
                show_roman_numerals=True,
                show_story_summaries=True,
                story_staff_index=story_config.target_staff_index,
                story_font_size=10,
                story_placement="below",
                story_repeat_on_new_system=True if not repeat_on_new_system else story_config.repeat_on_new_system,
            ),
            analysis_result=result,
            story_result=story,
        )
        console.print(f"  annotated_score: {score_destination}")


def _print_summary(result, max_rows: int = 12, include_explanation: bool = False) -> None:
    table = Table(title=f"Harmonic Summary: {Path(result.metadata.input_path).name}")
    table.add_column("Slice")
    table.add_column("Key")
    table.add_column("Roman")
    table.add_column("Label")
    table.add_column("Confidence", justify="right")
    if include_explanation:
        table.add_column("Explanation")

    for analysis in result.per_slice_results[:max_rows]:
        row = [
            analysis.slice_id,
            f"{analysis.local_key or ''} {analysis.local_key_mode or ''}".strip(),
            analysis.roman_numeral or "",
            chord_label(analysis.best_candidate),
            f"{analysis.confidence:.3f}",
        ]
        if include_explanation:
            row.append(analysis.explanation or "")
        table.add_row(*row)

    console.print(table)


def _print_key_region_summary(result, max_rows: int = 5) -> None:
    if not result.key_regions:
        return

    console.print(
        f"Global key guess: {result.global_key} | "
        f"Key changes: {result.summary_statistics.get('key_change_count', 0)}"
    )
    table = Table(title="Local Key Regions")
    table.add_column("Region")
    table.add_column("Key")
    table.add_column("Slices")
    table.add_column("Measures")
    table.add_column("Strength", justify="right")

    for region in result.key_regions[:max_rows]:
        table.add_row(
            str(region.region_id),
            f"{region.local_key} {region.local_key_mode}",
            f"{region.start_slice_id} -> {region.end_slice_id}",
            f"{region.start_measure} -> {region.end_measure}",
            f"{(region.modulation_strength or 0.0):.3f}",
        )
    console.print(table)


def _print_story_segments(story: GlobalStory) -> None:
    table = Table(title="Story Segments")
    table.add_column("Segment")
    table.add_column("Measures")
    table.add_column("Role")
    table.add_column("Summary")

    for segment in story.story_segments:
        table.add_row(
            segment.title,
            f"{segment.measure_start}-{segment.measure_end}",
            segment.harmonic_role,
            segment.short_summary,
        )
    console.print(table)


if __name__ == "__main__":
    app()
