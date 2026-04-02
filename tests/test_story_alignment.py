from music21 import converter

from harmonic_reasoner.config import SliceGrid
from harmonic_reasoner.musescore_export import _extract_system_layouts
from harmonic_reasoner.parser import parse_musicxml
from harmonic_reasoner.slicer import build_slices
from harmonic_reasoner.story_alignment import build_story_annotation_events
from harmonic_reasoner.story_models import GlobalStory, StorySegment


def test_story_alignment_repeats_on_new_system_for_bwv16():
    score = converter.parse("data/downloaded_scores/bwv1.6.mxl")
    _, note_events = parse_musicxml("data/downloaded_scores/bwv1.6.mxl")
    slices = build_slices(note_events, SliceGrid.beat)

    story = GlobalStory(
        title="BWV 1.6",
        global_summary="Test summary.",
        tonal_plan=[],
        expressive_arc="Test arc.",
        story_segments=[
            StorySegment(
                segment_id="segment_001",
                measure_start=0,
                measure_end=20,
                local_key="F major",
                title="Full span",
                short_summary="A single story segment spans the whole chorale and should repeat on each new system.",
                harmonic_role="opening tonic region",
                display_anchor_measure=0,
                display_anchor_beat=1.0,
                word_count=14,
                target_staff_index=-1,
                repeat_on_new_system=True,
            )
        ],
    )

    events = build_story_annotation_events(
        story,
        score,
        slices,
        system_layouts=_extract_system_layouts("data/downloaded_scores/bwv1.6.mxl"),
        placement="below",
        font_size=10,
    )

    assert len(events) == 5
    assert all(event.horizontal_align == "left" for event in events)


def test_story_alignment_anchors_segment_to_start_of_containing_system_for_bwv16():
    score = converter.parse("data/downloaded_scores/bwv1.6.mxl")
    _, note_events = parse_musicxml("data/downloaded_scores/bwv1.6.mxl")
    slices = build_slices(note_events, SliceGrid.beat)

    story = GlobalStory(
        title="BWV 1.6",
        global_summary="Test summary.",
        tonal_plan=[],
        expressive_arc="Test arc.",
        story_segments=[
            StorySegment(
                segment_id="segment_001",
                measure_start=9,
                measure_end=10,
                local_key="F major",
                title="Mid-system span",
                short_summary="This summary should anchor at the start of the containing system, not at measure nine itself.",
                harmonic_role="tonic region",
                display_anchor_measure=9,
                display_anchor_beat=1.0,
                word_count=15,
                target_staff_index=-1,
                repeat_on_new_system=False,
            )
        ],
    )

    events = build_story_annotation_events(
        story,
        score,
        slices,
        system_layouts=_extract_system_layouts("data/downloaded_scores/bwv1.6.mxl"),
        placement="below",
        font_size=10,
    )

    assert len(events) == 1
    assert events[0].anchor.measure_number == 8
    assert events[0].horizontal_align == "left"
