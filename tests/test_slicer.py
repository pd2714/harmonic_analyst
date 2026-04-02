from harmonic_reasoner.config import SliceGrid
from harmonic_reasoner.parser import parse_musicxml
from harmonic_reasoner.slicer import build_slices


def test_build_slices_tracks_sustained_notes(sustained_note_path):
    _, events = parse_musicxml(sustained_note_path)
    slices = build_slices(events, SliceGrid.beat)

    assert len(slices) == 2
    assert [note.pitch_name for note in slices[0].attacked_notes] == ["C3"]
    assert [note.pitch_name for note in slices[1].sustained_notes] == ["C3"]
    assert [note.pitch_name for note in slices[1].attacked_notes] == ["E4"]
    assert [note.pitch_name for note in slices[1].sounding_notes] == ["C3", "E4"]

