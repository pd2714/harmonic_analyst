from pathlib import Path

from harmonic_reasoner import analyze_musicxml
from harmonic_reasoner.config import AnalysisConfig
from harmonic_reasoner.export import export_analysis


def test_end_to_end_analysis_and_export(simple_progression_path, tmp_path: Path):
    result = analyze_musicxml(
        simple_progression_path,
        "C",
        AnalysisConfig(include_explanations=True),
    )
    written = export_analysis(result, tmp_path)

    assert len(result.per_slice_results) == 4
    assert result.per_slice_results[0].roman_numeral == "I"
    assert any((analysis.roman_numeral or "").startswith("V") for analysis in result.per_slice_results)
    assert written["json"].exists()
    assert written["csv"].exists()

