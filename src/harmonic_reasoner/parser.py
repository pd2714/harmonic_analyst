from pathlib import Path

from music21 import chord, converter, note, stream

from harmonic_reasoner.models import NoteEvent


def parse_musicxml(input_path: str | Path) -> tuple[stream.Score, list[NoteEvent]]:
    score = converter.parse(str(input_path))
    events: list[NoteEvent] = []
    parts = list(score.parts) or [score]

    for part_index, part in enumerate(parts, start=1):
        part_name = getattr(part, "partName", None) or getattr(part, "id", None) or f"Part {part_index}"
        for element in part.recurse().notes:
            if isinstance(element, note.Note):
                events.append(_note_to_event(element, score, part_name))
            elif isinstance(element, chord.Chord):
                events.extend(_chord_to_events(element, score, part_name))

    events.sort(key=lambda item: (item.onset_qtr, item.midi, item.part or "", item.voice or ""))
    return score, events


def _note_to_event(element: note.Note, score: stream.Score, part_name: str) -> NoteEvent:
    voice_context = element.getContextByClass(stream.Voice)
    offset = float(element.getOffsetInHierarchy(score))
    duration = float(element.duration.quarterLength)
    tie_status = element.tie.type if element.tie else None
    return NoteEvent(
        pitch_name=element.pitch.nameWithOctave,
        midi=int(element.pitch.midi),
        pitch_class=int(element.pitch.pitchClass),
        onset_qtr=offset,
        duration_qtr=duration,
        offset_qtr=offset + duration,
        measure=element.measureNumber,
        beat=float(element.beat) if element.beat is not None else None,
        part=part_name,
        voice=str(voice_context.id) if voice_context and voice_context.id is not None else None,
        tie_status=tie_status,
    )


def _chord_to_events(element: chord.Chord, score: stream.Score, part_name: str) -> list[NoteEvent]:
    voice_context = element.getContextByClass(stream.Voice)
    offset = float(element.getOffsetInHierarchy(score))
    duration = float(element.duration.quarterLength)
    return [
        NoteEvent(
            pitch_name=component_pitch.nameWithOctave,
            midi=int(component_pitch.midi),
            pitch_class=int(component_pitch.pitchClass),
            onset_qtr=offset,
            duration_qtr=duration,
            offset_qtr=offset + duration,
            measure=element.measureNumber,
            beat=float(element.beat) if element.beat is not None else None,
            part=part_name,
            voice=str(voice_context.id) if voice_context and voice_context.id is not None else None,
            tie_status=None,
        )
        for component_pitch in element.pitches
    ]

