from harmonic_reasoner.config import JointDecoderConfig
from harmonic_reasoner.models import ChordCandidate, HarmonicSlice, SliceAnalysis
from harmonic_reasoner.modulation import postprocess_modulations


def test_short_tonicization_does_not_become_full_key_region():
    slices = [
        HarmonicSlice(slice_id=f"slice_{index:03d}", start_qtr=float(index), end_qtr=float(index + 1), measure=1 + index // 4, beat=float((index % 4) + 1), metrical_strength=1.0 if index % 4 == 0 else 0.6)
        for index in range(5)
    ]
    analyses = [
        SliceAnalysis(slice_id="slice_000", confidence=0.8, local_key="C", local_key_mode="major", roman_numeral="I"),
        SliceAnalysis(slice_id="slice_001", confidence=0.8, local_key="C", local_key_mode="major", roman_numeral="V"),
        SliceAnalysis(slice_id="slice_002", confidence=0.8, local_key="G", local_key_mode="major", roman_numeral="V"),
        SliceAnalysis(slice_id="slice_003", confidence=0.8, local_key="C", local_key_mode="major", roman_numeral="I"),
        SliceAnalysis(slice_id="slice_004", confidence=0.8, local_key="C", local_key_mode="major", roman_numeral="I"),
    ]

    adjusted, key_regions = postprocess_modulations(slices, analyses, JointDecoderConfig(tonicization_max_span=1))

    assert all(analysis.local_key == "C" for analysis in adjusted)
    assert len(key_regions) == 1


def test_persistent_cadential_arrival_creates_new_key_region():
    slices = [
        HarmonicSlice(slice_id=f"slice_{index:03d}", start_qtr=float(index), end_qtr=float(index + 1), measure=1 + index // 4, beat=float((index % 4) + 1), metrical_strength=1.0 if index % 4 == 0 else 0.6)
        for index in range(6)
    ]
    analyses = [
        SliceAnalysis(slice_id="slice_000", confidence=0.8, local_key="C", local_key_mode="major", roman_numeral="I"),
        SliceAnalysis(slice_id="slice_001", confidence=0.8, local_key="C", local_key_mode="major", roman_numeral="V"),
        SliceAnalysis(slice_id="slice_002", confidence=0.8, local_key="G", local_key_mode="major", roman_numeral="V"),
        SliceAnalysis(slice_id="slice_003", confidence=0.8, local_key="G", local_key_mode="major", roman_numeral="I"),
        SliceAnalysis(slice_id="slice_004", confidence=0.8, local_key="G", local_key_mode="major", roman_numeral="ii"),
        SliceAnalysis(slice_id="slice_005", confidence=0.8, local_key="G", local_key_mode="major", roman_numeral="V"),
    ]

    adjusted, key_regions = postprocess_modulations(slices, analyses, JointDecoderConfig(modulation_min_persistence_slices=3))

    assert len(key_regions) == 2
    assert adjusted[2].key_change is True
    assert adjusted[2].local_key == "G"


def test_short_same_key_sandwich_is_collapsed_even_if_longer_than_slice_threshold():
    slices = [
        HarmonicSlice(
            slice_id=f"slice_{index:03d}",
            start_qtr=float(index),
            end_qtr=float(index + 1),
            measure=1 + index // 4,
            beat=float((index % 4) + 1),
            metrical_strength=1.0 if index % 4 == 0 else 0.6,
        )
        for index in range(12)
    ]
    analyses = [
        SliceAnalysis(slice_id="slice_000", confidence=0.8, local_key="F", local_key_mode="major", roman_numeral="I"),
        SliceAnalysis(slice_id="slice_001", confidence=0.8, local_key="F", local_key_mode="major", roman_numeral="V"),
        SliceAnalysis(slice_id="slice_002", confidence=0.8, local_key="F", local_key_mode="major", roman_numeral="I"),
        SliceAnalysis(slice_id="slice_003", confidence=0.8, local_key="F", local_key_mode="major", roman_numeral="IV"),
        SliceAnalysis(slice_id="slice_004", confidence=0.8, local_key="D", local_key_mode="minor", roman_numeral="i"),
        SliceAnalysis(slice_id="slice_005", confidence=0.8, local_key="D", local_key_mode="minor", roman_numeral="iv"),
        SliceAnalysis(slice_id="slice_006", confidence=0.8, local_key="D", local_key_mode="minor", roman_numeral="ii"),
        SliceAnalysis(slice_id="slice_007", confidence=0.8, local_key="D", local_key_mode="minor", roman_numeral="iv"),
        SliceAnalysis(slice_id="slice_008", confidence=0.8, local_key="F", local_key_mode="major", roman_numeral="I"),
        SliceAnalysis(slice_id="slice_009", confidence=0.8, local_key="F", local_key_mode="major", roman_numeral="ii"),
        SliceAnalysis(slice_id="slice_010", confidence=0.8, local_key="F", local_key_mode="major", roman_numeral="V"),
        SliceAnalysis(slice_id="slice_011", confidence=0.8, local_key="F", local_key_mode="major", roman_numeral="I"),
    ]

    adjusted, key_regions = postprocess_modulations(
        slices,
        analyses,
        JointDecoderConfig(
            tonicization_max_span=1,
            sandwiched_key_min_measures_to_keep=2.0,
        ),
    )

    assert all(analysis.local_key == "F" for analysis in adjusted)
    assert len(key_regions) == 1


def test_short_cross_barline_sandwich_uses_actual_duration_not_measure_labels():
    slices = [
        HarmonicSlice(slice_id="slice_000", start_qtr=0.0, end_qtr=1.0, measure=1, beat=1.0, metrical_strength=1.0),
        HarmonicSlice(slice_id="slice_001", start_qtr=1.0, end_qtr=2.0, measure=1, beat=2.0, metrical_strength=0.6),
        HarmonicSlice(slice_id="slice_002", start_qtr=2.0, end_qtr=3.0, measure=1, beat=3.0, metrical_strength=0.6),
        HarmonicSlice(slice_id="slice_003", start_qtr=3.0, end_qtr=4.0, measure=1, beat=4.0, metrical_strength=0.6),
        HarmonicSlice(slice_id="slice_004", start_qtr=4.0, end_qtr=5.0, measure=2, beat=1.0, metrical_strength=1.0),
        HarmonicSlice(slice_id="slice_005", start_qtr=5.0, end_qtr=6.0, measure=2, beat=2.0, metrical_strength=0.6),
        HarmonicSlice(slice_id="slice_006", start_qtr=6.0, end_qtr=7.0, measure=2, beat=3.0, metrical_strength=0.6),
        HarmonicSlice(slice_id="slice_007", start_qtr=7.0, end_qtr=8.0, measure=2, beat=4.0, metrical_strength=0.6),
    ]
    analyses = [
        SliceAnalysis(slice_id="slice_000", confidence=0.8, local_key="F", local_key_mode="major", roman_numeral="I"),
        SliceAnalysis(slice_id="slice_001", confidence=0.8, local_key="F", local_key_mode="major", roman_numeral="V"),
        SliceAnalysis(slice_id="slice_002", confidence=0.8, local_key="F", local_key_mode="major", roman_numeral="I"),
        SliceAnalysis(slice_id="slice_003", confidence=0.8, local_key="D", local_key_mode="minor", roman_numeral="i"),
        SliceAnalysis(slice_id="slice_004", confidence=0.8, local_key="D", local_key_mode="minor", roman_numeral="V"),
        SliceAnalysis(slice_id="slice_005", confidence=0.8, local_key="F", local_key_mode="major", roman_numeral="I"),
        SliceAnalysis(slice_id="slice_006", confidence=0.8, local_key="F", local_key_mode="major", roman_numeral="ii"),
        SliceAnalysis(slice_id="slice_007", confidence=0.8, local_key="F", local_key_mode="major", roman_numeral="V"),
    ]

    adjusted, key_regions = postprocess_modulations(
        slices,
        analyses,
        JointDecoderConfig(
            tonicization_max_span=1,
            sandwiched_key_min_measures_to_keep=1.0,
        ),
    )

    assert all(analysis.local_key == "F" for analysis in adjusted)
    assert len(key_regions) == 1


def test_sub_bar_region_merges_into_better_supported_neighbor_even_when_neighbors_differ():
    slices = [
        HarmonicSlice(slice_id=f"slice_{index:03d}", start_qtr=float(index), end_qtr=float(index + 1), measure=1 + index // 4, beat=float((index % 4) + 1), metrical_strength=1.0 if index % 4 == 0 else 0.6)
        for index in range(6)
    ]
    g_major = ChordCandidate(
        root="G",
        root_pc=7,
        quality="major",
        inversion="root",
        pitch_classes=[7, 11, 2],
    )
    analyses = [
        SliceAnalysis(slice_id="slice_000", confidence=0.35, local_key="C", local_key_mode="major", roman_numeral="I"),
        SliceAnalysis(slice_id="slice_001", confidence=0.8, local_key="E", local_key_mode="minor", roman_numeral="III", best_candidate=g_major),
        SliceAnalysis(slice_id="slice_002", confidence=0.9, local_key="G", local_key_mode="major", roman_numeral="V"),
        SliceAnalysis(slice_id="slice_003", confidence=0.9, local_key="G", local_key_mode="major", roman_numeral="I"),
        SliceAnalysis(slice_id="slice_004", confidence=0.85, local_key="G", local_key_mode="major", roman_numeral="ii"),
        SliceAnalysis(slice_id="slice_005", confidence=0.85, local_key="G", local_key_mode="major", roman_numeral="V"),
    ]

    adjusted, key_regions = postprocess_modulations(
        slices,
        analyses,
        JointDecoderConfig(
            tonicization_max_span=2,
            short_key_region_min_measures_to_keep=1.0,
        ),
    )

    assert adjusted[1].local_key == "G"
    assert adjusted[1].local_key_mode == "major"
    assert adjusted[1].roman_numeral == "I"
    assert len(key_regions) == 2


def test_sub_bar_region_with_cadential_support_is_kept():
    slices = [
        HarmonicSlice(slice_id=f"slice_{index:03d}", start_qtr=float(index), end_qtr=float(index + 1), measure=1 + index // 4, beat=float((index % 4) + 1), metrical_strength=1.0 if index % 4 == 0 else 0.6)
        for index in range(6)
    ]
    analyses = [
        SliceAnalysis(slice_id="slice_000", confidence=0.8, local_key="C", local_key_mode="major", roman_numeral="I"),
        SliceAnalysis(slice_id="slice_001", confidence=0.8, local_key="C", local_key_mode="major", roman_numeral="V"),
        SliceAnalysis(slice_id="slice_002", confidence=0.8, local_key="C", local_key_mode="major", roman_numeral="ii"),
        SliceAnalysis(slice_id="slice_003", confidence=0.8, local_key="C", local_key_mode="major", roman_numeral="V"),
        SliceAnalysis(slice_id="slice_004", confidence=0.85, local_key="G", local_key_mode="major", roman_numeral="V"),
        SliceAnalysis(slice_id="slice_005", confidence=0.85, local_key="G", local_key_mode="major", roman_numeral="I"),
    ]

    adjusted, key_regions = postprocess_modulations(
        slices,
        analyses,
        JointDecoderConfig(
            tonicization_max_span=2,
            short_key_region_min_measures_to_keep=1.0,
        ),
    )

    assert adjusted[4].local_key == "G"
    assert adjusted[5].local_key == "G"
    assert len(key_regions) == 2
