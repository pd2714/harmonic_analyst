from harmonic_reasoner import analyze_musicxml
from harmonic_reasoner.config import AnalysisConfig
from harmonic_reasoner.interpretation import interpretation_to_markdown
from harmonic_reasoner.llm_models import PieceInterpretation


def test_piece_interpretation_schema_validates_nested_output():
    interpretation = PieceInterpretation.model_validate(
        {
            "title": "Demo",
            "global_summary": "The piece moves from tonic stability to dominant tension and back.",
            "expressive_arc": "It begins grounded, brightens through dominant pressure, and settles calmly.",
            "key_regions_summary": ["C major: measures 1 to 4"],
            "modulation_summary": "No strong modulation is suggested.",
            "span_interpretations": [
                {
                    "span_id": "span_001",
                    "measure_start": 1,
                    "measure_end": 2,
                    "local_key": "C major",
                    "progression_summary": "I moves through IV to V7 and resolves to I.",
                    "function_narrative": "The span traces a textbook tonic-predominant-dominant-tonic arc.",
                    "emotional_narrative": "This can sound open at first, then more urgent before release.",
                    "color_profile": {
                        "primary_color": "gold",
                        "secondary_colors": ["ivory"],
                        "affect_keywords": ["stable", "bright"],
                        "tension_level": 0.4,
                        "stability_level": 0.8,
                    },
                    "harmonic_events": [
                        {
                            "roman_numeral": "V7",
                            "function_label": "dominant",
                            "explanation": "The seventh intensifies the dominant pull toward tonic.",
                        }
                    ],
                    "notable_features": ["Clear authentic cadence."],
                    "ambiguity_flags": [],
                    "confidence_summary": "Mostly high confidence.",
                }
            ],
        }
    )

    assert interpretation.span_interpretations[0].color_profile.primary_color == "gold"
    assert interpretation.span_interpretations[0].harmonic_events[0].function_label == "dominant"


def test_interpretation_markdown_report_includes_core_sections(simple_progression_path):
    result = analyze_musicxml(simple_progression_path, "C", AnalysisConfig())
    interpretation = PieceInterpretation.model_validate(
        {
            "title": None,
            "global_summary": "A short tonic-to-dominant and back pattern.",
            "expressive_arc": "It moves from balance into tension and back to balance.",
            "key_regions_summary": ["C major: measures 1 to 1"],
            "modulation_summary": "No modulation is present.",
            "span_interpretations": [
                {
                    "span_id": "span_001",
                    "measure_start": 1,
                    "measure_end": 1,
                    "local_key": "C major",
                    "progression_summary": "I - IV - V7 - I.",
                    "function_narrative": "A compact tonic-predominant-dominant-tonic phrase.",
                    "emotional_narrative": "This can sound centered, briefly charged, then released.",
                    "color_profile": {
                        "primary_color": "amber",
                        "secondary_colors": ["cream"],
                        "affect_keywords": ["centered"],
                        "tension_level": 0.5,
                        "stability_level": 0.7,
                    },
                    "harmonic_events": [],
                    "notable_features": ["Clear return to tonic."],
                    "ambiguity_flags": ["Low confidence on the predominant slice."],
                    "confidence_summary": "One slice is uncertain, the rest are stable.",
                }
            ],
        }
    )

    report = interpretation_to_markdown(result, interpretation)

    assert "## Global Summary" in report
    assert "## Expressive Arc" in report
    assert "## span_001: mm. 1-1 in C major" in report
    assert "Low confidence on the predominant slice." in report
