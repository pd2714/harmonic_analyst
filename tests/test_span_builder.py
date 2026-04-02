from harmonic_reasoner import analyze_musicxml
from harmonic_reasoner.config import AnalysisConfig, OpenAIInterpretationConfig
from harmonic_reasoner.parser import parse_musicxml
from harmonic_reasoner.slicer import build_slices
from harmonic_reasoner.span_builder import (
    build_piece_interpretation_request,
    build_second_opinion_inputs,
    parse_slice_grid,
)


def test_build_piece_interpretation_request_packages_spans(simple_progression_path):
    result = analyze_musicxml(simple_progression_path, "C", AnalysisConfig())
    _, note_events = parse_musicxml(simple_progression_path)
    slices = build_slices(note_events, parse_slice_grid(result.metadata.grid))

    request = build_piece_interpretation_request(
        result,
        slices,
        config=OpenAIInterpretationConfig(span_measures_default=2),
    )

    assert request.file_name == "simple_progression.musicxml"
    assert request.global_key == "C"
    assert len(request.spans) == 1
    assert request.spans[0].measure_start == 1
    assert request.spans[0].simplified_progression[0] == "m.1 b.1: I"
    assert request.spans[0].local_key == "C"


def test_build_second_opinion_inputs_filters_low_confidence_slices(simple_progression_path):
    result = analyze_musicxml(simple_progression_path, "C", AnalysisConfig())
    result.per_slice_results[1].confidence = 0.25
    _, note_events = parse_musicxml(simple_progression_path)
    slices = build_slices(note_events, parse_slice_grid(result.metadata.grid))

    inputs = build_second_opinion_inputs(
        result,
        slices,
        config=OpenAIInterpretationConfig(second_opinion_confidence_threshold=0.5),
    )

    assert len(inputs) == 1
    assert inputs[0].slice_id == "slice_001"
    assert inputs[0].local_key == "C major"
