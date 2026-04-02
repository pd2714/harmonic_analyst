from pathlib import Path

from harmonic_reasoner import analyze_musicxml
from harmonic_reasoner.config import AnalysisConfig, DecoderMode, StoryConfig
from harmonic_reasoner.parser import parse_musicxml
from harmonic_reasoner.segmenter import build_structural_segments
from harmonic_reasoner.slicer import build_slices
from harmonic_reasoner.span_builder import parse_slice_grid
from harmonic_reasoner.story_builder import build_global_story
from harmonic_reasoner.story_export import export_story


def test_build_global_story_rule_mode(simple_progression_path, tmp_path: Path):
    result = analyze_musicxml(simple_progression_path, "C", AnalysisConfig())
    _, note_events = parse_musicxml(simple_progression_path)
    slices = build_slices(note_events, parse_slice_grid(result.metadata.grid))
    story_config = StoryConfig(fallback_segment_measures=1, min_segment_measures=1, max_segment_measures=2)
    segments = build_structural_segments(result, slices, story_config)

    story = build_global_story(result, segments, story_config=story_config)
    written = export_story(story, segments, tmp_path, "simple_progression")

    assert story.global_summary
    assert story.story_segments
    assert all(segment.word_count < 60 for segment in story.story_segments)
    assert written["json"].exists()
    assert written["markdown"].exists()
    assert written["sidecar"].exists()


def test_build_global_story_marks_tonic_return():
    result = analyze_musicxml(
        "data/sample_scores/modulating_progression.musicxml",
        "C",
        AnalysisConfig(decoder_mode=DecoderMode.joint_local),
    )
    _, note_events = parse_musicxml("data/sample_scores/modulating_progression.musicxml")
    slices = build_slices(note_events, parse_slice_grid(result.metadata.grid))
    story_config = StoryConfig(fallback_segment_measures=4, min_segment_measures=1, max_segment_measures=4)
    segments = build_structural_segments(result, slices, story_config)
    story = build_global_story(result, segments, story_config=story_config)

    assert any(segment.harmonic_role in {"opening tonic region", "tonic return"} for segment in story.story_segments)
