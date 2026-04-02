from harmonic_reasoner.candidates import generate_candidates
from harmonic_reasoner.models import HarmonicSlice, NoteEvent


def test_generate_candidates_finds_root_position_major_triad():
    notes = [
        NoteEvent(
            pitch_name="C4",
            midi=60,
            pitch_class=0,
            onset_qtr=0.0,
            duration_qtr=1.0,
            offset_qtr=1.0,
            measure=1,
            beat=1.0,
            part="Part 1",
            voice=None,
            tie_status=None,
        ),
        NoteEvent(
            pitch_name="E4",
            midi=64,
            pitch_class=4,
            onset_qtr=0.0,
            duration_qtr=1.0,
            offset_qtr=1.0,
            measure=1,
            beat=1.0,
            part="Part 1",
            voice=None,
            tie_status=None,
        ),
        NoteEvent(
            pitch_name="G4",
            midi=67,
            pitch_class=7,
            onset_qtr=0.0,
            duration_qtr=1.0,
            offset_qtr=1.0,
            measure=1,
            beat=1.0,
            part="Part 1",
            voice=None,
            tie_status=None,
        ),
    ]
    harmonic_slice = HarmonicSlice(
        slice_id="slice_000",
        start_qtr=0.0,
        end_qtr=1.0,
        measure=1,
        beat=1.0,
        metrical_strength=1.0,
        attacked_notes=notes,
        sustained_notes=[],
        sounding_notes=notes,
        bass_note=notes[0],
    )

    candidates = generate_candidates(harmonic_slice)

    assert any(candidate.root_pc == 0 and candidate.quality == "major" and candidate.inversion == "root" for candidate in candidates)

