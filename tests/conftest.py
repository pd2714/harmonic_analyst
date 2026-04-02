from pathlib import Path

import pytest
from music21 import chord, meter, note, stream


def write_score(
    tmp_path: Path,
    parts: list[list[list[object]]],
    file_name: str = "fixture.musicxml",
) -> Path:
    score = stream.Score()
    for part_index, measures in enumerate(parts, start=1):
        current_part = stream.Part(id=f"P{part_index}")
        current_part.partName = f"Part {part_index}"
        for measure_index, measure_events in enumerate(measures, start=1):
            current_measure = stream.Measure(number=measure_index)
            if measure_index == 1:
                current_measure.append(meter.TimeSignature("4/4"))
            for event in measure_events:
                current_measure.append(event)
            current_part.append(current_measure)
        score.append(current_part)

    output_path = tmp_path / file_name
    score.write("musicxml", fp=str(output_path))
    return output_path


@pytest.fixture
def simple_progression_path(tmp_path: Path) -> Path:
    return write_score(
        tmp_path,
        parts=[
            [
                [
                    chord.Chord(["C4", "E4", "G4"], quarterLength=1),
                    chord.Chord(["F4", "A4", "C5"], quarterLength=1),
                    chord.Chord(["G4", "B4", "D5", "F5"], quarterLength=1),
                    chord.Chord(["C4", "E4", "G4"], quarterLength=1),
                ]
            ]
        ],
        file_name="simple_progression.musicxml",
    )


@pytest.fixture
def sustained_note_path(tmp_path: Path) -> Path:
    return write_score(
        tmp_path,
        parts=[
            [[note.Note("C3", quarterLength=2)]],
            [[note.Rest(quarterLength=1), note.Note("E4", quarterLength=1)]],
        ],
        file_name="sustained.musicxml",
    )
