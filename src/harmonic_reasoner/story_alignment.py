from __future__ import annotations

from music21 import stream

from harmonic_reasoner.annotation_mapping import (
    ScoreAnchor,
    TextAnnotationEvent,
    _wrap_annotation_to_system_width,
    map_slices_to_score,
)
from harmonic_reasoner.models import HarmonicSlice
from harmonic_reasoner.story_models import GlobalStory


def build_story_annotation_events(
    story: GlobalStory,
    score: stream.Score,
    slices: list[HarmonicSlice],
    system_layouts: list[tuple[int, int, float]] | None = None,
    placement: str = "below",
    font_size: int = 10,
    staff_index_override: int | None = None,
    repeat_on_new_system_override: bool | None = None,
) -> list[TextAnnotationEvent]:
    if not story.story_segments:
        return []

    anchors_by_staff: dict[int, list[ScoreAnchor]] = {}
    events: list[TextAnnotationEvent] = []
    for segment in story.story_segments:
        staff_index = staff_index_override if staff_index_override is not None else segment.target_staff_index
        anchors = anchors_by_staff.setdefault(staff_index, map_slices_to_score(score, slices, staff_index))
        base_system = _system_for_measure(anchors, system_layouts, segment.display_anchor_measure)
        base_anchor = None
        base_width = None
        if base_system is not None:
            base_anchor = _system_start_anchor(anchors, base_system[0])
            base_width = base_system[2]
        if base_anchor is None:
            base_anchor = _find_anchor(anchors, segment.display_anchor_measure, segment.display_anchor_beat)
        if base_anchor is None:
            continue

        events.append(
            TextAnnotationEvent(
                text=_wrap_annotation_to_system_width(
                    segment.short_summary,
                    base_width or 640.0,
                    font_size=font_size,
                ),
                anchor=base_anchor,
                placement=placement,
                font_size=font_size,
                horizontal_align="left",
                justify="left",
                default_x=0.0,
                relative_y=-95,
            )
        )

        repeat_on_new_system = (
            repeat_on_new_system_override
            if repeat_on_new_system_override is not None
            else segment.repeat_on_new_system
        )
        if not repeat_on_new_system or not system_layouts:
            continue

        for system_start, _, system_width in system_layouts:
            repeated_anchor = _system_anchor_within_segment(
                anchors,
                system_start,
                segment.measure_start,
                segment.measure_end,
                base_anchor.measure_number,
            )
            if repeated_anchor is None:
                continue
            events.append(
                TextAnnotationEvent(
                    text=_wrap_annotation_to_system_width(
                        segment.short_summary,
                        system_width,
                        font_size=font_size,
                    ),
                    anchor=repeated_anchor,
                    placement=placement,
                    font_size=font_size,
                    horizontal_align="left",
                    justify="left",
                    default_x=0.0,
                    relative_y=-95,
                )
            )

    return events


def _find_anchor(
    anchors: list[ScoreAnchor],
    measure: int,
    beat: float | None,
) -> ScoreAnchor | None:
    same_measure = [anchor for anchor in anchors if anchor.measure_number == measure]
    if not same_measure:
        later = [anchor for anchor in anchors if anchor.measure_number > measure]
        return later[0] if later else (anchors[-1] if anchors else None)

    if beat is None:
        return same_measure[0]

    at_or_after = [anchor for anchor in same_measure if anchor.beat is None or anchor.beat >= beat]
    return at_or_after[0] if at_or_after else same_measure[-1]


def _system_for_measure(
    anchors: list[ScoreAnchor],
    system_layouts: list[tuple[int, int, float]] | None,
    measure_number: int,
) -> tuple[int, int, float] | None:
    if not system_layouts:
        return None

    matching_indices = [anchor.measure_index for anchor in anchors if anchor.measure_number == measure_number]
    if matching_indices:
        measure_index = min(matching_indices)
        for layout in system_layouts:
            if layout[0] <= measure_index <= layout[1]:
                return layout

    later_anchors = [anchor for anchor in anchors if anchor.measure_number >= measure_number]
    if later_anchors:
        measure_index = later_anchors[0].measure_index
        for layout in system_layouts:
            if layout[0] <= measure_index <= layout[1]:
                return layout
    return None


def _system_start_anchor(
    anchors: list[ScoreAnchor],
    system_start_index: int,
) -> ScoreAnchor | None:
    candidates = [anchor for anchor in anchors if anchor.measure_index == system_start_index]
    if candidates:
        return min(candidates, key=lambda anchor: anchor.anchor_offset)
    return None


def _system_anchor_within_segment(
    anchors: list[ScoreAnchor],
    system_start_index: int,
    segment_measure_start: int,
    segment_measure_end: int,
    base_measure: int,
) -> ScoreAnchor | None:
    candidates = [
        anchor for anchor in anchors
        if anchor.measure_index == system_start_index
        and segment_measure_start <= anchor.measure_number <= segment_measure_end
        and anchor.measure_number != base_measure
    ]
    if candidates:
        return candidates[0]
    return None
