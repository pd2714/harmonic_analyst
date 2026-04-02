import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from harmonic_reasoner import analyze_musicxml
from harmonic_reasoner.config import AnalysisConfig, MuseScoreAnnotationConfig
from harmonic_reasoner.llm_models import PieceInterpretation
from harmonic_reasoner.musescore_export import (
    _extract_system_measure_ranges,
    export_musescore_annotations,
    format_chord_symbol,
    format_roman_annotation,
)


def _load_musicxml_root(path: Path) -> ET.Element:
    if path.suffix == ".mxl":
        with zipfile.ZipFile(path) as archive:
            container = ET.fromstring(archive.read("META-INF/container.xml"))
            rootfile = container.find(".//rootfile")
            assert rootfile is not None
            raw = archive.read(rootfile.attrib["full-path"])
        return ET.fromstring(raw)
    return ET.parse(path).getroot()


def test_format_chord_symbol_handles_supported_qualities():
    result = analyze_musicxml("data/sample_scores/simple_progression.musicxml", "C", AnalysisConfig())
    labels = [format_chord_symbol(item.best_candidate) for item in result.per_slice_results]

    assert labels[0] == "C"
    assert labels[1] == "F"
    assert labels[2] == "G7"
    assert labels[3] == "C"


def test_export_musescore_annotations_writes_musicxml_nodes(simple_progression_path, tmp_path):
    result = analyze_musicxml(simple_progression_path, "C", AnalysisConfig())
    result.per_slice_results[0].runner_up_roman_numeral = "vi"
    result.per_slice_results[0].runner_up_local_key = "C"
    result.per_slice_results[0].runner_up_local_key_mode = "major"
    result.per_slice_results[0].runner_up_gap = 0.2
    result.per_slice_results[2].local_key = "G"
    result.per_slice_results[2].local_key_mode = "major"
    result.per_slice_results[2].key_region_id = 2
    result.per_slice_results[2].key_change = True
    result.per_slice_results[3].local_key = "G"
    result.per_slice_results[3].local_key_mode = "major"
    result.per_slice_results[3].key_region_id = 2
    destination = export_musescore_annotations(
        input_path=simple_progression_path,
        output_dir=tmp_path,
        annotation_config=MuseScoreAnnotationConfig(),
        analysis_result=result,
    )

    assert destination.exists()
    assert destination.name.endswith(".annotated.musicxml")

    root = ET.parse(destination).getroot()
    harmonies = root.findall(".//harmony")
    words = root.findall(".//words")

    assert harmonies
    assert any((word.text or "") == "I (vi)" for word in words)
    assert any((word.text or "") == "C major" and word.attrib.get("color") == "#2D6A8A" for word in words)
    assert any((word.text or "") == "C major -> G major" and word.attrib.get("color") == "#9A5B44" for word in words)
    assert not any((word.text or "") == "G major" for word in words)
    assert not any((word.text or "") == "0.80" for word in words)
    assert 'direction placement="above"' in destination.read_text(encoding="utf-8")


def test_export_musescore_annotations_preserves_existing_midi_instrument(tmp_path: Path):
    sample_path = Path("data/sample_scores/simple_progression.musicxml")
    raw = sample_path.read_text(encoding="utf-8")
    patched_source = raw.replace(
        "</score-part>",
        "      <score-instrument id=\"P1-I1\">\n        <instrument-name>Voice</instrument-name>\n      </score-instrument>\n      <midi-instrument id=\"P1-I1\">\n        <midi-channel>1</midi-channel>\n        <midi-program>53</midi-program>\n      </midi-instrument>\n    </score-part>",
        1,
    )
    input_path = tmp_path / "with_midi.musicxml"
    input_path.write_text(patched_source, encoding="utf-8")

    result = analyze_musicxml(input_path, "C", AnalysisConfig())
    destination = export_musescore_annotations(
        input_path=input_path,
        output_dir=tmp_path,
        annotation_config=MuseScoreAnnotationConfig(show_confidence=False),
        analysis_result=result,
    )

    output_text = destination.read_text(encoding="utf-8")
    assert "<midi-instrument id=\"P1-I1\">" in output_text
    assert "<midi-program>53</midi-program>" in output_text


def test_export_musescore_annotations_preserves_bach_part_instruments_and_sound(tmp_path: Path):
    source_path = Path("data/downloaded_scores/bwv66.6.mxl")
    result = analyze_musicxml(source_path, "F# minor", AnalysisConfig())

    destination = export_musescore_annotations(
        input_path=source_path,
        output_dir=tmp_path,
        annotation_config=MuseScoreAnnotationConfig(show_confidence=False),
        analysis_result=result,
    )

    source_root = _load_musicxml_root(source_path)
    output_root = _load_musicxml_root(destination)

    source_part_list = ET.tostring(source_root.find("part-list"), encoding="unicode")
    output_part_list = ET.tostring(output_root.find("part-list"), encoding="unicode")

    source_sound = [ET.tostring(node, encoding="unicode") for node in source_root.findall(".//sound")]
    output_sound = [ET.tostring(node, encoding="unicode") for node in output_root.findall(".//sound")]

    assert source_part_list == output_part_list
    assert source_sound == output_sound


def test_format_roman_annotation_hides_runner_up_from_other_key():
    result = analyze_musicxml("data/sample_scores/simple_progression.musicxml", "C", AnalysisConfig())
    analysis = result.per_slice_results[0]
    analysis.runner_up_roman_numeral = "V"
    analysis.runner_up_local_key = "G"
    analysis.runner_up_local_key_mode = "major"
    analysis.runner_up_gap = 0.25

    assert format_roman_annotation(analysis, MuseScoreAnnotationConfig()) == "I"


def test_export_musescore_annotations_writes_interpretation_text(simple_progression_path, tmp_path):
    result = analyze_musicxml(simple_progression_path, "C", AnalysisConfig())
    interpretation = PieceInterpretation.model_validate(
        {
            "title": None,
            "global_summary": "A short harmonic summary.",
            "expressive_arc": "A short expressive arc.",
            "key_regions_summary": ["C major: measures 1 to 1"],
            "modulation_summary": "No modulation.",
            "span_interpretations": [
                {
                    "span_id": "span_001",
                    "measure_start": 1,
                    "measure_end": 1,
                    "local_key": "C major",
                    "progression_summary": "I - IV - V7 - I.",
                    "function_narrative": "A short functional reading.",
                    "emotional_narrative": "A short emotional reading.",
                    "color_profile": {
                        "primary_color": "amber",
                        "secondary_colors": [],
                        "affect_keywords": ["stable"],
                        "tension_level": 0.4,
                        "stability_level": 0.8,
                    },
                    "harmonic_events": [],
                    "notable_features": [],
                    "ambiguity_flags": [],
                    "confidence_summary": "High confidence.",
                    "score_annotation_text": (
                        "A compact tonic-to-dominant span that brightens, gathers tension, and resolves cleanly back to C. "
                        "A second sentence keeps the source text long enough to test clipping."
                    ),
                }
            ],
        }
    )

    destination = export_musescore_annotations(
        input_path=simple_progression_path,
        output_dir=tmp_path,
        annotation_config=MuseScoreAnnotationConfig(
            show_interpretation_summaries=True,
            interpretation_staff_index=-1,
            interpretation_font_size=10,
            interpretation_max_words=30,
            interpretation_wrap_words=15,
        ),
        analysis_result=result,
        interpretation_result=interpretation,
    )

    words_nodes = ET.parse(destination).getroot().findall(".//words")
    interpretation_nodes = [
        word for word in words_nodes
        if word.attrib.get("font-size") == "10"
        and word.attrib.get("halign") == "left"
        and word.attrib.get("justify") == "left"
        and word.attrib.get("default-x") == "0"
        and word.attrib.get("relative-y") == "-85"
    ]

    assert interpretation_nodes
    assert len((interpretation_nodes[0].text or "").replace("\n", " ").split()) <= 30


def test_export_musescore_annotations_emits_one_interpretation_block_per_system_for_bwv16(tmp_path):
    source_path = Path("data/downloaded_scores/bwv1.6.mxl")
    result = analyze_musicxml(source_path, "F", AnalysisConfig())
    interpretation = PieceInterpretation.model_validate(
        {
            "title": None,
            "global_summary": "Test summary.",
            "expressive_arc": "Test arc.",
            "key_regions_summary": [],
            "modulation_summary": "Test modulation.",
            "span_interpretations": [
                {
                    "span_id": "span_001",
                    "measure_start": 0,
                    "measure_end": 3,
                    "local_key": "F major",
                    "progression_summary": "I - V - I.",
                    "function_narrative": "Short reading.",
                    "emotional_narrative": "Short color.",
                    "color_profile": {
                        "primary_color": "amber",
                        "secondary_colors": [],
                        "affect_keywords": ["stable"],
                        "tension_level": 0.3,
                        "stability_level": 0.8,
                    },
                    "harmonic_events": [],
                    "notable_features": [],
                    "ambiguity_flags": [],
                    "confidence_summary": "High confidence.",
                    "score_annotation_text": "Opening line keeps a tonic-to-dominant cadence in view with warm, stable motion.",
                },
                {
                    "span_id": "span_002",
                    "measure_start": 4,
                    "measure_end": 8,
                    "local_key": "F major",
                    "progression_summary": "ii - V - I.",
                    "function_narrative": "Short reading.",
                    "emotional_narrative": "Short color.",
                    "color_profile": {
                        "primary_color": "gold",
                        "secondary_colors": [],
                        "affect_keywords": ["gentle"],
                        "tension_level": 0.4,
                        "stability_level": 0.7,
                    },
                    "harmonic_events": [],
                    "notable_features": [],
                    "ambiguity_flags": [],
                    "confidence_summary": "High confidence.",
                    "score_annotation_text": "Middle lines move through predominant tension and return with a clear, grounded release.",
                },
            ],
        }
    )

    destination = export_musescore_annotations(
        input_path=source_path,
        output_dir=tmp_path,
        annotation_config=MuseScoreAnnotationConfig(
            show_interpretation_summaries=True,
            interpretation_staff_index=-1,
            interpretation_font_size=10,
            interpretation_max_words=30,
            interpretation_wrap_words=15,
        ),
        analysis_result=result,
        interpretation_result=interpretation,
    )

    system_count = len(_extract_system_measure_ranges(source_path))
    words_nodes = ET.parse(destination).getroot().findall(".//words")
    interpretation_nodes = [
        word for word in words_nodes
        if word.attrib.get("font-size") == "10"
        and word.attrib.get("halign") == "left"
        and word.attrib.get("justify") == "left"
        and word.attrib.get("default-x") == "0"
        and word.attrib.get("relative-y") == "-85"
    ]

    assert len(interpretation_nodes) >= system_count


def test_extract_system_measure_ranges_splits_on_new_page_for_bwv16():
    source_path = Path("data/downloaded_scores/bwv1.6.mxl")

    assert _extract_system_measure_ranges(source_path) == [
        (0, 3),
        (4, 7),
        (8, 11),
        (12, 15),
        (16, 20),
    ]
