from harmonic_reasoner.config import AnalysisConfig
from harmonic_reasoner.decoder import decode_sequence
from harmonic_reasoner.models import ChordCandidate, HarmonicSlice


def test_decoder_prefers_tonal_progression_with_transition_bonus():
    slices = [
        HarmonicSlice(slice_id="slice_000", start_qtr=0.0, end_qtr=1.0, measure=1, beat=1.0, metrical_strength=1.0),
        HarmonicSlice(slice_id="slice_001", start_qtr=1.0, end_qtr=2.0, measure=1, beat=2.0, metrical_strength=0.6),
        HarmonicSlice(slice_id="slice_002", start_qtr=2.0, end_qtr=3.0, measure=1, beat=3.0, metrical_strength=0.8),
    ]
    candidate_pools = [
        [
            ChordCandidate(root="D", root_pc=2, quality="minor", inversion="root", pitch_classes=[2, 5, 9], raw_score=4.0),
            ChordCandidate(root="A", root_pc=9, quality="minor", inversion="root", pitch_classes=[9, 0, 4], raw_score=4.4),
        ],
        [
            ChordCandidate(root="G", root_pc=7, quality="major", inversion="root", pitch_classes=[7, 11, 2], raw_score=4.0),
            ChordCandidate(root="C", root_pc=0, quality="major", inversion="root", pitch_classes=[0, 4, 7], raw_score=3.8),
        ],
        [
            ChordCandidate(root="C", root_pc=0, quality="major", inversion="root", pitch_classes=[0, 4, 7], raw_score=4.0),
            ChordCandidate(root="A", root_pc=9, quality="minor", inversion="root", pitch_classes=[9, 0, 4], raw_score=4.3),
        ],
    ]

    decoded = decode_sequence(slices, candidate_pools, "C", AnalysisConfig())

    assert [analysis.roman_numeral for analysis in decoded] == ["ii", "V", "I"]


def test_decoder_preserves_labels_across_empty_gap():
    slices = [
        HarmonicSlice(slice_id="slice_000", start_qtr=0.0, end_qtr=1.0, measure=1, beat=1.0, metrical_strength=1.0),
        HarmonicSlice(slice_id="slice_001", start_qtr=1.0, end_qtr=2.0, measure=1, beat=2.0, metrical_strength=0.6),
        HarmonicSlice(slice_id="slice_002", start_qtr=2.0, end_qtr=3.0, measure=1, beat=3.0, metrical_strength=0.8),
    ]
    candidate_pools = [
        [
            ChordCandidate(root="C", root_pc=0, quality="major", inversion="root", pitch_classes=[0, 4, 7], raw_score=5.0),
        ],
        [],
        [
            ChordCandidate(root="F", root_pc=5, quality="major", inversion="root", pitch_classes=[5, 9, 0], raw_score=5.0),
        ],
    ]

    decoded = decode_sequence(slices, candidate_pools, "F", AnalysisConfig())

    assert decoded[0].roman_numeral == "V"
    assert decoded[0].best_candidate is not None
    assert decoded[1].best_candidate is None
    assert decoded[2].roman_numeral == "I"
    assert decoded[2].best_candidate is not None
