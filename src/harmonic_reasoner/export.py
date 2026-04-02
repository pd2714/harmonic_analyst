import json
from pathlib import Path

import pandas as pd

from harmonic_reasoner.models import AnalysisResult
from harmonic_reasoner.utils import chord_label


def export_analysis(
    result: AnalysisResult,
    output_dir: str | Path,
    base_name: str | None = None,
    emit_markdown: bool = True,
) -> dict[str, Path]:
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    stem = base_name or Path(result.metadata.input_path).stem

    json_path = output_path / f"{stem}.analysis.json"
    csv_path = output_path / f"{stem}.analysis.csv"
    markdown_path = output_path / f"{stem}.report.md"

    json_path.write_text(json.dumps(result.model_dump(mode="json"), indent=2), encoding="utf-8")
    analysis_to_dataframe(result).to_csv(csv_path, index=False)

    written = {"json": json_path, "csv": csv_path}
    if emit_markdown:
        markdown_path.write_text(_markdown_report(result), encoding="utf-8")
        written["markdown"] = markdown_path

    return written


def load_analysis_result(analysis_path: str | Path) -> AnalysisResult:
    payload = json.loads(Path(analysis_path).read_text(encoding="utf-8"))
    return AnalysisResult.model_validate(payload)


def analysis_to_dataframe(result: AnalysisResult) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    for analysis in result.per_slice_results:
        candidate = analysis.best_candidate
        rows.append(
            {
                "slice_id": analysis.slice_id,
                "local_key": analysis.local_key,
                "local_key_mode": analysis.local_key_mode,
                "roman_numeral": analysis.roman_numeral,
                "chord_label": chord_label(candidate),
                "root": candidate.root if candidate else None,
                "quality": candidate.quality if candidate else None,
                "seventh_quality": candidate.seventh_quality if candidate else None,
                "inversion": candidate.inversion if candidate else None,
                "confidence": analysis.confidence,
                "key_region_id": analysis.key_region_id,
                "key_change": analysis.key_change,
                "modulation_strength": analysis.modulation_strength,
                "matched_notes": ", ".join(candidate.matched_notes) if candidate else "",
                "unmatched_notes": ", ".join(candidate.unmatched_notes) if candidate else "",
                "bonuses": json.dumps(candidate.bonuses) if candidate else "{}",
                "penalties": json.dumps(candidate.penalties) if candidate else "{}",
                "score_breakdown": json.dumps(analysis.score_breakdown),
                "explanation": analysis.explanation,
            }
        )
    return pd.DataFrame(rows)


def _markdown_report(result: AnalysisResult) -> str:
    lines = [
        f"# Harmonic Analysis Report: {Path(result.metadata.input_path).name}",
        "",
        f"- Global key: `{result.global_key}`",
        f"- Decoder mode: `{result.metadata.decoder_mode}`",
        f"- Grid: `{result.metadata.grid}`",
        f"- Total slices: `{result.metadata.total_slices}`",
        f"- Average confidence: `{result.summary_statistics.get('average_confidence', 0.0)}`",
        "",
    ]

    lines.extend(["## Key Regions", ""])
    if result.key_regions:
        for region in result.key_regions:
            lines.append(
                f"- Region {region.region_id}: `{region.local_key} {region.local_key_mode}` "
                f"from `{region.start_slice_id}` to `{region.end_slice_id}`"
            )
    else:
        lines.append("- No local key regions detected.")

    lines.extend(
        [
            "",
            "## Per-slice Results",
            "",
            "| Slice | Key | Roman | Label | Confidence | Explanation |",
            "| --- | --- | --- | --- | ---: | --- |",
        ]
    )

    for analysis in result.per_slice_results:
        lines.append(
            "| "
            + " | ".join(
                [
                    analysis.slice_id,
                    f"{analysis.local_key or ''} {analysis.local_key_mode or ''}".strip(),
                    analysis.roman_numeral or "",
                    chord_label(analysis.best_candidate),
                    f"{analysis.confidence:.3f}",
                    (analysis.explanation or "").replace("|", "/"),
                ]
            )
            + " |"
        )

    return "\n".join(lines) + "\n"
