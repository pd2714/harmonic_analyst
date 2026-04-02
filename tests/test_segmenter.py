from harmonic_reasoner import analyze_musicxml
from harmonic_reasoner.config import AnalysisConfig, DecoderMode, StoryConfig
from harmonic_reasoner.parser import parse_musicxml
from harmonic_reasoner.segmenter import build_structural_segments
from harmonic_reasoner.slicer import build_slices
from harmonic_reasoner.span_builder import parse_slice_grid


def test_segmenter_splits_on_key_change():
    result = analyze_musicxml(
        "data/sample_scores/modulating_progression.musicxml",
        "C",
        AnalysisConfig(decoder_mode=DecoderMode.joint_local),
    )
    _, note_events = parse_musicxml("data/sample_scores/modulating_progression.musicxml")
    slices = build_slices(note_events, parse_slice_grid(result.metadata.grid))

    segments = build_structural_segments(
        result,
        slices,
        StoryConfig(fallback_segment_measures=8, min_segment_measures=1, max_segment_measures=8),
    )

    local_keys = [segment.local_key for segment in segments]
    assert len(segments) >= 2
    assert any("C major" == key for key in local_keys)
    assert any("G major" == key for key in local_keys)


def test_segmenter_fallback_creates_multiple_segments_without_key_change():
    result = analyze_musicxml("data/sample_scores/modulating_progression.musicxml", "C", AnalysisConfig())
    _, note_events = parse_musicxml("data/sample_scores/modulating_progression.musicxml")
    slices = build_slices(note_events, parse_slice_grid(result.metadata.grid))

    segments = build_structural_segments(
        result,
        slices,
        StoryConfig(fallback_segment_measures=1, min_segment_measures=1, max_segment_measures=2),
    )

    assert len(segments) >= 2
