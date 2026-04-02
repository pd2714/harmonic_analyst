from harmonic_reasoner.config import AnalysisConfig, DecoderMode, JointDecoderConfig
from harmonic_reasoner.joint_decoder import decode_joint_sequence
from harmonic_reasoner.models import ChordCandidate, HarmonicSlice


def test_joint_decoder_avoids_slice_to_slice_key_flapping():
    slices = [
        HarmonicSlice(slice_id=f"slice_{index:03d}", start_qtr=float(index), end_qtr=float(index + 1), measure=1, beat=float(index + 1), metrical_strength=1.0 if index == 0 else 0.6)
        for index in range(4)
    ]
    c_major = ChordCandidate(root="C", root_pc=0, quality="major", inversion="root", pitch_classes=[0, 4, 7], raw_score=6.0)
    candidate_pools = [[c_major] for _ in slices]

    analyses, key_regions = decode_joint_sequence(
        slices,
        candidate_pools,
        key_name="C",
        config=AnalysisConfig(decoder_mode=DecoderMode.joint_local),
    )

    assert [analysis.local_key for analysis in analyses] == ["C", "C", "C", "C"]
    assert len(key_regions) == 1


def test_joint_decoder_detects_persistent_modulation_region():
    slices = [
        HarmonicSlice(slice_id=f"slice_{index:03d}", start_qtr=float(index), end_qtr=float(index + 1), measure=1 + index // 4, beat=float((index % 4) + 1), metrical_strength=1.0 if index % 4 == 0 else 0.6)
        for index in range(7)
    ]
    candidate_pools = [
        [ChordCandidate(root="C", root_pc=0, quality="major", inversion="root", pitch_classes=[0, 4, 7], raw_score=6.0)],
        [ChordCandidate(root="G", root_pc=7, quality="major", seventh_quality="minor7", inversion="root", pitch_classes=[7, 11, 2, 5], raw_score=6.3)],
        [ChordCandidate(root="C", root_pc=0, quality="major", inversion="root", pitch_classes=[0, 4, 7], raw_score=6.1)],
        [ChordCandidate(root="D", root_pc=2, quality="major", seventh_quality="minor7", inversion="root", pitch_classes=[2, 6, 9, 0], raw_score=6.2)],
        [ChordCandidate(root="G", root_pc=7, quality="major", inversion="root", pitch_classes=[7, 11, 2], raw_score=6.5)],
        [ChordCandidate(root="D", root_pc=2, quality="major", seventh_quality="minor7", inversion="root", pitch_classes=[2, 6, 9, 0], raw_score=6.2)],
        [ChordCandidate(root="G", root_pc=7, quality="major", inversion="root", pitch_classes=[7, 11, 2], raw_score=6.6)],
    ]

    analyses, key_regions = decode_joint_sequence(
        slices,
        candidate_pools,
        key_name="C",
        config=AnalysisConfig(
            decoder_mode=DecoderMode.joint_local,
            joint_decoder=JointDecoderConfig(modulation_min_persistence_slices=2),
        ),
    )

    assert [analysis.local_key for analysis in analyses[:3]] == ["C", "C", "C"]
    assert [analysis.local_key for analysis in analyses[3:]] == ["G", "G", "G", "G"]
    assert analyses[3].roman_numeral == "V7"
    assert analyses[4].roman_numeral == "I"
    assert len(key_regions) == 2
