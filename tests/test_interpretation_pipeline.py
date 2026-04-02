from pathlib import Path

import pytest

from harmonic_reasoner.config import AnalysisConfig, OpenAIInterpretationConfig
from harmonic_reasoner.interpretation import export_interpretation, interpret_musicxml
from harmonic_reasoner.llm_models import PieceInterpretation, PieceOverview, SecondOpinionBatch, SecondOpinionComment, SpanInterpretation
from harmonic_reasoner.openai_client import OpenAIConfigurationError, OpenAIInterpretationClient
from harmonic_reasoner.span_builder import build_piece_interpretation_request
from harmonic_reasoner.parser import parse_musicxml
from harmonic_reasoner.slicer import build_slices
from harmonic_reasoner import analyze_musicxml


class _FakeResponses:
    def parse(self, **kwargs):
        text_format = kwargs["text_format"]
        if text_format.__name__ == "PieceInterpretation":
            payload = PieceInterpretation.model_validate(
                {
                    "title": None,
                    "global_summary": "A mocked global harmonic summary.",
                    "expressive_arc": "A mocked expressive arc.",
                    "key_regions_summary": ["C major: measures 1 to 1"],
                    "modulation_summary": "No modulation is mocked.",
                    "span_interpretations": [],
                }
            )
        else:
            payload = SecondOpinionBatch(
                comments=[
                    SecondOpinionComment(
                        slice_id="slice_001",
                        measure=1,
                        beat=2.0,
                        local_key="C major",
                        current_roman_numeral="IV",
                        current_chord_label="F major (root)",
                        reasonable=True,
                        alternative_interpretation=None,
                        explanation="The current label is plausible, though the voicing leaves some ambiguity.",
                    )
                ]
            )

        class _Response:
            def __init__(self, output_parsed):
                self.output_parsed = output_parsed

            def model_dump_json(self, indent=2):
                return self.output_parsed.model_dump_json(indent=indent)

        return _Response(payload)


class _FakeSDKClient:
    def __init__(self):
        self.responses = _FakeResponses()


class _FakeInterpretationClient:
    def interpret_piece(self, payload):
        assert payload.spans
        return PieceInterpretation.model_validate(
            {
                "title": payload.title,
                "global_summary": "Mocked interpretation over the symbolic backbone.",
                "expressive_arc": "Mocked expressive arc.",
                "key_regions_summary": payload.key_regions_summary,
                "modulation_summary": "No modulation in this mocked example.",
                "span_interpretations": [
                    {
                        "span_id": payload.spans[0].span_id,
                        "measure_start": payload.spans[0].measure_start,
                        "measure_end": payload.spans[0].measure_end,
                        "local_key": f"{payload.spans[0].local_key} {payload.spans[0].local_key_mode}",
                        "progression_summary": "I - IV - V7 - I.",
                        "function_narrative": "The span moves from tonic through predominant to dominant and back.",
                        "emotional_narrative": "This can sound stable, briefly energized, then resolved.",
                        "color_profile": {
                            "primary_color": "amber",
                            "secondary_colors": ["cream"],
                            "affect_keywords": ["stable", "warm"],
                            "tension_level": 0.45,
                            "stability_level": 0.75,
                        },
                        "harmonic_events": [],
                        "notable_features": ["Mocked cadence."],
                        "ambiguity_flags": [],
                        "confidence_summary": "Mocked confidence summary.",
                    }
                ],
            }
        )

    def interpret_piece_overview(self, payload):
        return PieceOverview(
            title=payload.title,
            global_summary="Mocked interpretation over the symbolic backbone.",
            expressive_arc="Mocked expressive arc.",
            key_regions_summary=payload.key_regions_summary,
            modulation_summary="No modulation in this mocked example.",
        )

    def interpret_span(self, span_payload):
        return SpanInterpretation.model_validate(
            {
                "span_id": span_payload.span_id,
                "measure_start": span_payload.measure_start,
                "measure_end": span_payload.measure_end,
                "local_key": f"{span_payload.local_key} {span_payload.local_key_mode}",
                "progression_summary": "I - IV - V7 - I.",
                "function_narrative": "The span moves from tonic through predominant to dominant and back.",
                "emotional_narrative": "This can sound stable, briefly energized, then resolved.",
                "color_profile": {
                    "primary_color": "amber",
                    "secondary_colors": ["cream"],
                    "affect_keywords": ["stable", "warm"],
                    "tension_level": 0.45,
                    "stability_level": 0.75,
                },
                "harmonic_events": [],
                "notable_features": ["Mocked cadence."],
                "ambiguity_flags": [],
                "confidence_summary": "Mocked confidence summary.",
                "score_annotation_text": "Mocked score annotation text for this span.",
            }
        )

    def request_second_opinions(self, items):
        assert items
        return SecondOpinionBatch(
            comments=[
                SecondOpinionComment(
                    slice_id=items[0].slice_id,
                    measure=items[0].measure,
                    beat=items[0].beat,
                    local_key=items[0].local_key,
                    current_roman_numeral=items[0].current_roman_numeral,
                    current_chord_label=items[0].current_chord_label,
                    reasonable=True,
                    alternative_interpretation=None,
                    explanation="Mocked second opinion comment.",
                )
            ]
        )


def test_openai_client_raises_when_api_key_is_missing(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    with pytest.raises(OpenAIConfigurationError):
        OpenAIInterpretationClient(config=OpenAIInterpretationConfig(openai_enabled=True))


def test_openai_client_parses_mocked_structured_response(simple_progression_path):
    result = analyze_musicxml(simple_progression_path, "C", AnalysisConfig())
    _, note_events = parse_musicxml(simple_progression_path)
    slices = build_slices(note_events, AnalysisConfig().grid)
    payload = build_piece_interpretation_request(result, slices, config=OpenAIInterpretationConfig())

    client = OpenAIInterpretationClient(
        config=OpenAIInterpretationConfig(openai_enabled=True),
        sdk_client=_FakeSDKClient(),
    )
    interpretation = client.interpret_piece(payload)

    assert interpretation.global_summary == "A mocked global harmonic summary."


def test_interpretation_pipeline_exports_mocked_outputs(simple_progression_path, tmp_path: Path):
    result, interpretation = interpret_musicxml(
        input_path=simple_progression_path,
        key_name="C",
        analysis_config=AnalysisConfig(),
        interpretation_config=OpenAIInterpretationConfig(
            openai_enabled=True,
            second_opinion_enabled=True,
            second_opinion_confidence_threshold=0.95,
        ),
        client=_FakeInterpretationClient(),
    )

    written = export_interpretation(result, interpretation, tmp_path)

    assert written["json"].exists()
    assert written["markdown"].exists()
    assert written["merged"].exists()
    markdown = written["markdown"].read_text(encoding="utf-8")
    assert "Mocked interpretation over the symbolic backbone." in markdown
    assert "## LLM Second Opinions" in markdown
