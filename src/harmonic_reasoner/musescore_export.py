from pathlib import Path

from music21 import converter, harmony

from harmonic_reasoner.annotation_mapping import (
    build_annotation_events,
    build_interpretation_annotation_events,
    build_key_region_annotation_events,
    map_slices_to_score,
)
from harmonic_reasoner.config import AnalysisConfig, MuseScoreAnnotationConfig, SliceGrid
from harmonic_reasoner.export import load_analysis_result
from harmonic_reasoner.interpretation import interpretation_score_summaries
from harmonic_reasoner.llm_models import PieceInterpretation
from harmonic_reasoner.models import AnalysisResult, ChordCandidate
from harmonic_reasoner.musicxml_patch import load_source_musicxml, patch_musicxml_annotations
from harmonic_reasoner.parser import parse_musicxml
from harmonic_reasoner.slicer import build_slices
from harmonic_reasoner.story_alignment import build_story_annotation_events
from harmonic_reasoner.story_models import GlobalStory


def export_musescore_annotations(
    input_path: str | Path,
    output_dir: str | Path,
    annotation_config: MuseScoreAnnotationConfig | None = None,
    analysis_result: AnalysisResult | None = None,
    interpretation_result: PieceInterpretation | None = None,
    story_result: GlobalStory | None = None,
    analysis_path: str | Path | None = None,
    key_name: str | None = None,
    analysis_config: AnalysisConfig | None = None,
) -> Path:
    source_path = Path(input_path)
    active_annotation_config = annotation_config or MuseScoreAnnotationConfig()
    result = analysis_result or _load_or_run_analysis(
        source_path,
        analysis_path=analysis_path,
        key_name=key_name,
        analysis_config=analysis_config,
    )

    score = converter.parse(str(source_path))
    _, note_events = parse_musicxml(source_path)
    slice_grid = _parse_slice_grid(result)
    harmonic_slices = build_slices(note_events, slice_grid)
    if len(harmonic_slices) != len(result.per_slice_results):
        raise ValueError("Analysis result does not align with the recomputed slice grid for this score.")

    chord_anchors = map_slices_to_score(score, harmonic_slices, active_annotation_config.chord_staff_index)
    roman_anchors = map_slices_to_score(score, harmonic_slices, active_annotation_config.roman_staff_index)
    interpretation_anchors = map_slices_to_score(score, harmonic_slices, active_annotation_config.interpretation_staff_index)
    system_layouts = _extract_system_layouts(source_path)
    annotation_events = build_annotation_events(
        harmonic_slices,
        result.per_slice_results,
        chord_anchors,
        roman_anchors,
        chord_formatter=format_chord_symbol,
        roman_formatter=lambda analysis: format_roman_annotation(analysis, active_annotation_config),
        confidence_formatter=lambda value: format_confidence_text(value, active_annotation_config),
        label_when=active_annotation_config.label_when.value,
        collapse_repeated_labels=active_annotation_config.collapse_repeated_labels,
    )
    text_annotation_events = (
        build_key_region_annotation_events(
            result.per_slice_results,
            roman_anchors,
            key_font_size=active_annotation_config.key_annotation_font_size,
            key_change_font_size=active_annotation_config.key_change_font_size,
            key_relative_y=active_annotation_config.key_annotation_relative_y,
            key_change_relative_y=active_annotation_config.key_change_relative_y,
            key_default_y=active_annotation_config.key_annotation_default_y,
            key_change_default_y=active_annotation_config.key_change_default_y,
            key_change_default_x=active_annotation_config.key_change_default_x,
            key_change_horizontal_align=active_annotation_config.key_change_horizontal_align,
            key_change_justify=active_annotation_config.key_change_justify,
            key_color=active_annotation_config.key_annotation_color,
            key_change_color=active_annotation_config.key_change_color,
            key_font_style=active_annotation_config.key_annotation_font_style,
        )
        if active_annotation_config.show_key_region_annotations
        else []
    )
    if active_annotation_config.show_interpretation_summaries and interpretation_result is not None:
        text_annotation_events.extend(
            build_interpretation_annotation_events(
                interpretation_score_summaries(interpretation_result),
                interpretation_anchors,
                placement=active_annotation_config.interpretation_placement,
                font_size=active_annotation_config.interpretation_font_size,
                system_layouts=system_layouts,
                max_words=active_annotation_config.interpretation_max_words,
                wrap_words=active_annotation_config.interpretation_wrap_words,
            )
        )
    if active_annotation_config.show_story_summaries and story_result is not None:
        text_annotation_events.extend(
            build_story_annotation_events(
                story_result,
                score,
                harmonic_slices,
                system_layouts=system_layouts,
                placement=active_annotation_config.story_placement,
                font_size=active_annotation_config.story_font_size,
                staff_index_override=active_annotation_config.story_staff_index,
                repeat_on_new_system_override=active_annotation_config.story_repeat_on_new_system,
            )
        )

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    destination = output_path / _annotated_file_name(source_path.stem, active_annotation_config)
    return patch_musicxml_annotations(
        input_path=source_path,
        output_path=destination,
        annotation_events=annotation_events,
        text_annotation_events=text_annotation_events,
        analysis_result=result,
        config=active_annotation_config,
    )


def format_chord_symbol(candidate: ChordCandidate | None) -> str | None:
    if candidate is None:
        return None

    root = candidate.root
    suffix = _chord_symbol_suffix(candidate)
    symbol = f"{root}{suffix}"
    bass = _inversion_bass(candidate)
    if bass is not None and bass != root:
        symbol = f"{symbol}/{bass}"
    return symbol


def format_confidence_text(confidence: float, config: MuseScoreAnnotationConfig) -> str | None:
    if not config.show_confidence:
        return None
    rounded = f"{confidence:.{config.confidence_precision}f}"
    return rounded if config.confidence_as_small_text else f"conf={rounded}"


def format_roman_annotation(analysis, config: MuseScoreAnnotationConfig) -> str | None:
    if not analysis.roman_numeral:
        return None

    if not config.show_second_choice_when_close:
        return analysis.roman_numeral

    runner_up = _format_runner_up_label(analysis)
    if runner_up is None:
        return analysis.roman_numeral
    if analysis.runner_up_gap is None or analysis.runner_up_gap > config.second_choice_gap_threshold:
        return analysis.roman_numeral
    return f"{analysis.roman_numeral} ({runner_up})"


def _load_or_run_analysis(
    input_path: Path,
    analysis_path: str | Path | None,
    key_name: str | None,
    analysis_config: AnalysisConfig | None,
) -> AnalysisResult:
    if analysis_path is not None:
        return load_analysis_result(analysis_path)
    if key_name is None:
        raise ValueError("A global key is required when analysis JSON is not provided.")
    from harmonic_reasoner import analyze_musicxml

    return analyze_musicxml(input_path, key_name, analysis_config or AnalysisConfig())


def _format_runner_up_label(analysis) -> str | None:
    if not analysis.runner_up_roman_numeral:
        return None

    same_key = (
        analysis.local_key == analysis.runner_up_local_key
        and analysis.local_key_mode == analysis.runner_up_local_key_mode
    )
    if not same_key or analysis.runner_up_roman_numeral == analysis.roman_numeral:
        return None
    return analysis.runner_up_roman_numeral


def _parse_slice_grid(result: AnalysisResult) -> SliceGrid:
    try:
        return SliceGrid(result.metadata.grid)
    except Exception:
        return SliceGrid.beat


def _annotated_file_name(stem: str, config: MuseScoreAnnotationConfig) -> str:
    if config.label_when.value == "changes_only":
        return f"{stem}.changes_only.annotated.musicxml"
    if config.label_when.value == "strong_beats":
        return f"{stem}.strong_beats.annotated.musicxml"
    return f"{stem}.annotated.musicxml"


def _extract_system_measure_ranges(source_path: Path) -> list[tuple[int, int]]:
    return [(start, end) for start, end, _ in _extract_system_layouts(source_path)]


def _extract_system_layouts(source_path: Path) -> list[tuple[int, int, float]]:
    source = load_source_musicxml(source_path)
    first_part = source.root.find("part")
    if first_part is None:
        return []

    measures = first_part.findall("measure")
    if not measures:
        return []

    starts = [0]
    for index, measure in enumerate(measures):
        if index == 0:
            continue
        print_node = measure.find("print")
        if print_node is not None and (
            print_node.attrib.get("new-system") == "yes"
            or print_node.attrib.get("new-page") == "yes"
        ):
            starts.append(index)

    layouts: list[tuple[int, int, float]] = []
    for range_index, start in enumerate(starts):
        end = starts[range_index + 1] - 1 if range_index + 1 < len(starts) else len(measures) - 1
        system_width = 0.0
        for measure in measures[start : end + 1]:
            width = measure.attrib.get("width")
            if width is not None:
                try:
                    system_width += float(width)
                except ValueError:
                    pass
        if system_width <= 0:
            system_width = float(max(1, end - start + 1) * 320)
        layouts.append((start, end, system_width))
    return layouts


def _chord_symbol_suffix(candidate: ChordCandidate) -> str:
    if candidate.quality == "major" and candidate.seventh_quality is None:
        return ""
    if candidate.quality == "minor" and candidate.seventh_quality is None:
        return "m"
    if candidate.quality == "diminished" and candidate.seventh_quality is None:
        return "dim"
    if candidate.quality == "augmented" and candidate.seventh_quality is None:
        return "aug"
    if candidate.quality == "major" and candidate.seventh_quality == "minor7":
        return "7"
    if candidate.quality == "major" and candidate.seventh_quality == "major7":
        return "maj7"
    if candidate.quality == "minor" and candidate.seventh_quality == "minor7":
        return "m7"
    if candidate.quality == "diminished" and candidate.seventh_quality == "minor7":
        return "m7b5"
    if candidate.quality == "diminished" and candidate.seventh_quality == "diminished7":
        return "dim7"
    return ""


def _inversion_bass(candidate: ChordCandidate) -> str | None:
    interval_map = {
        "major": [0, 4, 7],
        "minor": [0, 3, 7],
        "diminished": [0, 3, 6],
        "augmented": [0, 4, 8],
    }
    intervals = interval_map.get(candidate.quality, [0, 4, 7]).copy()
    if candidate.seventh_quality == "minor7":
        intervals.append(10)
    elif candidate.seventh_quality == "major7":
        intervals.append(11)
    elif candidate.seventh_quality == "diminished7":
        intervals.append(9)

    inversion_map = {"root": 0, "first": 1, "second": 2, "third": 3}
    chord_tone_index = inversion_map.get(candidate.inversion)
    if chord_tone_index is None or chord_tone_index >= len(intervals):
        return None

    return harmony.ChordSymbol(candidate.root).root().transpose(intervals[chord_tone_index]).name
