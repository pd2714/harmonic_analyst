import math

from harmonic_reasoner.config import SliceGrid
from harmonic_reasoner.models import HarmonicSlice, NoteEvent


def build_slices(note_events: list[NoteEvent], grid: SliceGrid = SliceGrid.beat) -> list[HarmonicSlice]:
    if not note_events:
        return []

    step = grid.quarter_length
    piece_end = max(event.offset_qtr for event in note_events)
    slice_count = max(1, int(math.ceil(piece_end / step)))
    slices: list[HarmonicSlice] = []

    for index in range(slice_count):
        start_qtr = round(index * step, 6)
        end_qtr = round(min(piece_end, start_qtr + step), 6)
        attacked_notes = _sort_notes(
            [
                event
                for event in note_events
                if start_qtr <= event.onset_qtr < end_qtr
            ]
        )
        sustained_notes = _sort_notes(
            [
                event
                for event in note_events
                if event.onset_qtr < start_qtr and event.offset_qtr > start_qtr
            ]
        )
        sounding_notes = _sort_notes(
            [
                event
                for event in note_events
                if event.onset_qtr < end_qtr and event.offset_qtr > start_qtr
            ]
        )
        anchor = attacked_notes[0] if attacked_notes else (sounding_notes[0] if sounding_notes else None)
        beat = anchor.beat if anchor and anchor.beat is not None else _default_beat(start_qtr)
        bass_note = min(sounding_notes, key=lambda item: (item.midi, item.onset_qtr), default=None)

        slices.append(
            HarmonicSlice(
                slice_id=f"slice_{index:03d}",
                start_qtr=start_qtr,
                end_qtr=end_qtr,
                measure=anchor.measure if anchor else None,
                beat=beat,
                metrical_strength=_metrical_strength(beat),
                attacked_notes=attacked_notes,
                sustained_notes=sustained_notes,
                sounding_notes=sounding_notes,
                bass_note=bass_note,
            )
        )

    return slices


def _sort_notes(notes: list[NoteEvent]) -> list[NoteEvent]:
    return sorted(notes, key=lambda item: (item.onset_qtr, item.midi))


def _default_beat(start_qtr: float) -> float:
    return 1.0 + float(start_qtr % 4)


def _metrical_strength(beat: float | None) -> float:
    if beat is None:
        return 0.5
    if abs(beat - 1.0) < 1e-6:
        return 1.0
    if abs(beat - 3.0) < 1e-6:
        return 0.8
    if abs(beat - round(beat)) < 1e-6:
        return 0.6
    return 0.35

