from harmonic_reasoner.models import ChordCandidate
from harmonic_reasoner.romanize import analyze_candidate_in_key


def test_same_sonority_gets_different_roman_labels_under_different_keys():
    candidate = ChordCandidate(
        root="C",
        root_pc=0,
        quality="major",
        inversion="root",
        pitch_classes=[0, 4, 7],
    )

    in_c = analyze_candidate_in_key(candidate, "C")
    in_g = analyze_candidate_in_key(candidate, "G")

    assert in_c.figure == "I"
    assert in_g.figure == "IV"
