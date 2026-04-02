from pathlib import Path

from harmonic_reasoner import analyze_musicxml
from harmonic_reasoner.config import AnalysisConfig, DecoderMode
from harmonic_reasoner.export import export_analysis
from harmonic_reasoner.utils import chord_label


def main() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    sample_path = repo_root / "data" / "sample_scores" / "modulating_progression.musicxml"
    output_dir = repo_root / "outputs" / "local_key_demo"

    result = analyze_musicxml(
        sample_path,
        "C",
        AnalysisConfig(
            include_explanations=True,
            decoder_mode=DecoderMode.joint_local,
        ),
    )
    export_analysis(result, output_dir)

    print("Detected key regions:")
    for region in result.key_regions:
        print(
            f"region {region.region_id}: {region.local_key} {region.local_key_mode} "
            f"({region.start_slice_id} -> {region.end_slice_id})"
        )

    print("\nTop per-slice results:")
    for analysis in result.per_slice_results[:12]:
        print(
            f"{analysis.slice_id}: {analysis.local_key} {analysis.local_key_mode} | "
            f"{analysis.roman_numeral or 'N.C.'} | {chord_label(analysis.best_candidate)} | "
            f"confidence={analysis.confidence:.3f}"
        )


if __name__ == "__main__":
    main()
