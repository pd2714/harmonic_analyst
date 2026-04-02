from music21 import converter

from harmonic_reasoner.annotation_mapping import (
    _wrap_annotation_to_system_width,
    build_annotation_events,
    build_interpretation_annotation_events,
    build_key_region_annotation_events,
    map_slices_to_score,
)
from harmonic_reasoner.candidates import generate_candidates
from harmonic_reasoner.config import AnalysisConfig, SliceGrid
from harmonic_reasoner.models import SliceAnalysis
from harmonic_reasoner.parser import parse_musicxml
from harmonic_reasoner.scoring import score_candidates
from harmonic_reasoner.slicer import build_slices
from harmonic_reasoner.musescore_export import format_chord_symbol


def test_map_slices_to_score_anchors_first_measure(simple_progression_path):
    score = converter.parse(str(simple_progression_path))
    _, note_events = parse_musicxml(simple_progression_path)
    slices = build_slices(note_events, SliceGrid.beat)

    anchors = map_slices_to_score(score, slices)

    assert anchors[0].measure_number == 1
    assert anchors[0].anchor_offset == 0.0
    assert anchors[1].anchor_offset == 1.0
    assert anchors[2].anchor_offset == 2.0


def test_map_slices_to_score_handles_pickup_measure_boundary():
    score = converter.parse("data/downloaded_scores/bwv1.6.mxl")
    _, note_events = parse_musicxml("data/downloaded_scores/bwv1.6.mxl")
    slices = build_slices(note_events, SliceGrid.beat)

    anchors = map_slices_to_score(score, slices)

    assert anchors[0].measure_number == 0
    assert anchors[1].measure_number == 1
    assert anchors[2].measure_number == 1
    assert anchors[3].measure_number == 1
    assert anchors[1].anchor_offset == 0.0
    assert anchors[2].anchor_offset == 1.0
    assert anchors[3].anchor_offset == 2.0


def test_build_annotation_events_collapses_repeated_labels(simple_progression_path):
    score = converter.parse(str(simple_progression_path))
    _, note_events = parse_musicxml(simple_progression_path)
    slices = build_slices(note_events, SliceGrid.beat)
    anchors = map_slices_to_score(score, slices)
    config = AnalysisConfig()

    analyses: list[SliceAnalysis] = []
    for index, harmonic_slice in enumerate(slices):
        ranked = score_candidates(harmonic_slice, generate_candidates(harmonic_slice), config)
        chosen = ranked[0]
        if index == 1:
            chosen = analyses[0].best_candidate
        analyses.append(
            SliceAnalysis(
                slice_id=harmonic_slice.slice_id,
                best_candidate=chosen,
                roman_numeral="I" if index < 2 else "IV",
                confidence=0.9,
            )
        )

    events = build_annotation_events(
        slices,
        analyses,
        anchors,
        anchors,
        chord_formatter=format_chord_symbol,
        roman_formatter=lambda analysis: analysis.roman_numeral,
        confidence_formatter=lambda _: None,
        label_when="every_slice",
        collapse_repeated_labels=True,
    )

    assert [event.slice_id for event in events] == ["slice_000", "slice_002", "slice_003"]


def test_build_key_region_annotation_events_marks_region_boundaries(simple_progression_path):
    score = converter.parse(str(simple_progression_path))
    _, note_events = parse_musicxml(simple_progression_path)
    slices = build_slices(note_events, SliceGrid.beat)
    anchors = map_slices_to_score(score, slices)

    analyses = [
        SliceAnalysis(
            slice_id=slices[0].slice_id,
            roman_numeral="I",
            confidence=0.9,
            local_key="C",
            local_key_mode="major",
            key_region_id=1,
        ),
        SliceAnalysis(
            slice_id=slices[1].slice_id,
            roman_numeral="IV",
            confidence=0.9,
            local_key="C",
            local_key_mode="major",
            key_region_id=1,
        ),
        SliceAnalysis(
            slice_id=slices[2].slice_id,
            roman_numeral="I",
            confidence=0.9,
            local_key="G",
            local_key_mode="major",
            key_region_id=2,
        ),
        SliceAnalysis(
            slice_id=slices[3].slice_id,
            roman_numeral="V",
            confidence=0.9,
            local_key="G",
            local_key_mode="major",
            key_region_id=2,
        ),
    ]

    events = build_key_region_annotation_events(analyses, anchors)
    texts = [event.text for event in events]

    assert texts == ["C major", "C major -> G major"]
    assert events[0].relative_y is None
    assert events[1].anchor.measure_number == anchors[2].measure_number
    assert events[1].anchor.anchor_offset == anchors[2].anchor_offset
    assert events[1].horizontal_align is None


def test_build_annotation_events_dedupes_competing_roman_labels_on_same_anchor(simple_progression_path):
    score = converter.parse(str(simple_progression_path))
    _, note_events = parse_musicxml(simple_progression_path)
    slices = build_slices(note_events, SliceGrid.beat)
    anchors = map_slices_to_score(score, slices)

    duplicated_anchors = list(anchors)
    duplicated_anchors[3] = duplicated_anchors[2]

    analyses = [
        SliceAnalysis(slice_id=slices[0].slice_id, roman_numeral="I", confidence=0.7),
        SliceAnalysis(slice_id=slices[1].slice_id, roman_numeral="IV", confidence=0.7),
        SliceAnalysis(slice_id=slices[2].slice_id, roman_numeral="V", confidence=0.6),
        SliceAnalysis(slice_id=slices[3].slice_id, roman_numeral="vi", confidence=0.9),
    ]

    events = build_annotation_events(
        slices,
        analyses,
        anchors,
        duplicated_anchors,
        chord_formatter=lambda _: None,
        roman_formatter=lambda analysis: analysis.roman_numeral,
        confidence_formatter=lambda _: None,
        label_when="every_slice",
        collapse_repeated_labels=False,
    )

    assert len(events) == 3
    assert [event.roman_numeral for event in events] == ["I", "IV", "vi"]


def test_build_interpretation_annotation_events_groups_by_system_and_clips_text(simple_progression_path):
    score = converter.parse(str(simple_progression_path))
    _, note_events = parse_musicxml(simple_progression_path)
    slices = build_slices(note_events, SliceGrid.beat)
    anchors = map_slices_to_score(score, slices, part_index=-1)

    events = build_interpretation_annotation_events(
        [
            (1, 1, "The phrase opens warmly in tonic, leans through predominant color, gathers dominant tension, and settles with a clear cadential return."),
            (2, 2, "A second span echoes that motion but feels slightly firmer and more settled by the end."),
        ],
        anchors,
        placement="below",
        font_size=10,
        system_layouts=[(0, 0, 320.0)],
        max_words=30,
        wrap_words=15,
    )

    assert len(events) == 1
    assert events[0].anchor.part_index == 0
    assert events[0].placement == "below"
    assert events[0].font_size == 10
    assert events[0].horizontal_align == "left"
    assert events[0].justify == "left"
    assert events[0].default_x == 0.0
    assert events[0].relative_y == -85
    assert len(events[0].text.replace("\n", " ").split()) <= 30


def test_wrap_annotation_to_system_width_does_not_break_early_on_wide_system():
    text = (
        "A tonic-focused opening gathers gentle dominant energy and resolves with a clear return in F major."
    )

    wrapped = _wrap_annotation_to_system_width(text, 1328.0, font_size=10)

    assert "\n" not in wrapped


def test_wrap_annotation_to_system_width_breaks_sooner_on_narrower_system():
    text = (
        "A tonic-focused opening gathers gentle dominant energy and resolves with a clear return in F major."
    )

    wrapped = _wrap_annotation_to_system_width(text, 960.0, font_size=10)

    assert "\n" in wrapped


def test_wrap_annotation_to_system_width_keeps_all_wrapped_lines():
    text = (
        "A longer summary should continue onto further wrapped lines when the system is narrow, "
        "instead of being truncated after the second visual line in the MusicXML export."
    )

    wrapped = _wrap_annotation_to_system_width(text, 640.0, font_size=10)

    assert "truncated after the second visual line" in wrapped.replace("\n", " ")


def test_build_key_region_annotation_events_can_right_align_key_change(simple_progression_path):
    score = converter.parse(str(simple_progression_path))
    _, note_events = parse_musicxml(simple_progression_path)
    slices = build_slices(note_events, SliceGrid.beat)
    anchors = map_slices_to_score(score, slices)

    analyses = [
        SliceAnalysis(slice_id=slices[0].slice_id, roman_numeral="I", confidence=0.9, local_key="C", local_key_mode="major", key_region_id=1),
        SliceAnalysis(slice_id=slices[1].slice_id, roman_numeral="IV", confidence=0.9, local_key="C", local_key_mode="major", key_region_id=1),
        SliceAnalysis(slice_id=slices[2].slice_id, roman_numeral="I", confidence=0.9, local_key="G", local_key_mode="major", key_region_id=2),
        SliceAnalysis(slice_id=slices[3].slice_id, roman_numeral="V", confidence=0.9, local_key="G", local_key_mode="major", key_region_id=2),
    ]

    events = build_key_region_annotation_events(
        analyses,
        anchors,
        key_change_default_x=-10.0,
        key_change_horizontal_align="right",
        key_change_justify="right",
    )

    assert events[1].default_x == -10.0
    assert events[1].horizontal_align == "right"
    assert events[1].justify == "right"
