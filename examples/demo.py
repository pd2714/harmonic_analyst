from pathlib import Path

from harmonic_reasoner import analyze_musicxml
from harmonic_reasoner.config import AnalysisConfig
from harmonic_reasoner.export import export_analysis
from harmonic_reasoner.utils import chord_label


def main() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    sample_path = repo_root / "data" / "sample_scores" / "simple_progression.musicxml"
    output_dir = repo_root / "outputs"

    result = analyze_musicxml(
        sample_path,
        "C",
        AnalysisConfig(include_explanations=True),
    )
    export_analysis(result, output_dir)

    print("Top per-slice results:")
    for analysis in result.per_slice_results[:8]:
        print(
            f"{analysis.slice_id}: {analysis.roman_numeral or 'N.C.'} | "
            f"{chord_label(analysis.best_candidate)} | "
            f"confidence={analysis.confidence:.3f}"
        )


if __name__ == "__main__":
    main()

