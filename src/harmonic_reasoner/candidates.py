from dataclasses import dataclass

from harmonic_reasoner.models import ChordCandidate, HarmonicSlice
from harmonic_reasoner.utils import pc_to_name, unique_note_names


@dataclass(frozen=True)
class ChordTemplate:
    quality: str
    seventh_quality: str | None
    intervals: tuple[int, ...]


CHORD_TEMPLATES: tuple[ChordTemplate, ...] = (
    ChordTemplate("major", None, (0, 4, 7)),
    ChordTemplate("minor", None, (0, 3, 7)),
    ChordTemplate("diminished", None, (0, 3, 6)),
    ChordTemplate("augmented", None, (0, 4, 8)),
    ChordTemplate("major", "minor7", (0, 4, 7, 10)),
    ChordTemplate("major", "major7", (0, 4, 7, 11)),
    ChordTemplate("minor", "minor7", (0, 3, 7, 10)),
    ChordTemplate("diminished", "minor7", (0, 3, 6, 10)),
    ChordTemplate("diminished", "diminished7", (0, 3, 6, 9)),
)


def generate_candidates(harmonic_slice: HarmonicSlice, max_candidates: int = 8) -> list[ChordCandidate]:
    if not harmonic_slice.sounding_notes:
        return []

    sounding_pitch_classes = {note_event.pitch_class for note_event in harmonic_slice.sounding_notes}
    root_pool = set(sounding_pitch_classes)
    if harmonic_slice.bass_note:
        root_pool.add(harmonic_slice.bass_note.pitch_class)

    candidates: dict[tuple[int, str, str | None, str], ChordCandidate] = {}
    for root_pc in sorted(root_pool):
        for template in CHORD_TEMPLATES:
            chord_pitch_classes = sorted({(root_pc + interval) % 12 for interval in template.intervals})
            matched_events = [
                note_event
                for note_event in harmonic_slice.sounding_notes
                if note_event.pitch_class in chord_pitch_classes
            ]
            matched_pitch_classes = {event.pitch_class for event in matched_events}
            minimum_match_count = 2 if len(template.intervals) == 3 else 3
            if len(matched_pitch_classes) < minimum_match_count:
                continue

            inversion = _infer_inversion(root_pc, template.intervals, harmonic_slice.bass_note.pitch_class if harmonic_slice.bass_note else None)
            unmatched_events = [
                note_event
                for note_event in harmonic_slice.sounding_notes
                if note_event.pitch_class not in chord_pitch_classes
            ]
            candidate = ChordCandidate(
                root=pc_to_name(root_pc),
                root_pc=root_pc,
                quality=template.quality,
                seventh_quality=template.seventh_quality,
                inversion=inversion,
                pitch_classes=chord_pitch_classes,
                matched_notes=unique_note_names([event.pitch_name for event in matched_events]),
                unmatched_notes=unique_note_names([event.pitch_name for event in unmatched_events]),
            )
            key = (root_pc, template.quality, template.seventh_quality, inversion)
            existing = candidates.get(key)
            if existing is None or len(candidate.matched_notes) > len(existing.matched_notes):
                candidates[key] = candidate

    ranked = sorted(
        candidates.values(),
        key=lambda candidate: (
            len(candidate.matched_notes),
            1 if harmonic_slice.bass_note and harmonic_slice.bass_note.pitch_class in candidate.pitch_classes else 0,
            -len(candidate.unmatched_notes),
        ),
        reverse=True,
    )
    return ranked[:max_candidates]


def _infer_inversion(root_pc: int, intervals: tuple[int, ...], bass_pc: int | None) -> str:
    if bass_pc is None:
        return "unknown"

    ordered_chord_tones = [(root_pc + interval) % 12 for interval in intervals]
    if bass_pc not in ordered_chord_tones:
        return "unknown"

    inversion_map = {0: "root", 1: "first", 2: "second", 3: "third"}
    return inversion_map[ordered_chord_tones.index(bass_pc)]

