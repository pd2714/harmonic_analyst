import json
from pathlib import Path

from harmonic_reasoner.story_models import GlobalStory, StructuralSegment


def export_story(
    story: GlobalStory,
    segments: list[StructuralSegment],
    output_dir: str | Path,
    base_name: str,
) -> dict[str, Path]:
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    json_path = output_path / f"{base_name}.story.json"
    markdown_path = output_path / f"{base_name}.story.md"
    sidecar_path = output_path / f"{base_name}.story.sidecar.json"

    json_path.write_text(
        json.dumps(
            {
                "story": story.model_dump(mode="json"),
                "structural_segments": [segment.model_dump(mode="json") for segment in segments],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    markdown_path.write_text(story_to_markdown(story, segments), encoding="utf-8")
    sidecar_path.write_text(json.dumps(story_to_sidecar(story), indent=2), encoding="utf-8")
    return {"json": json_path, "markdown": markdown_path, "sidecar": sidecar_path}


def story_to_markdown(story: GlobalStory, segments: list[StructuralSegment]) -> str:
    lines = [
        f"# Harmonic Story: {story.title or 'Untitled'}",
        "",
        "## Global Summary",
        "",
        story.global_summary,
        "",
        "## Tonal Plan",
        "",
    ]
    lines.extend(f"- {item}" for item in story.tonal_plan)
    lines.extend(["", "## Expressive Arc", "", story.expressive_arc, "", "## Story Segments", ""])

    structural_by_id = {segment.segment_id: segment for segment in segments}
    for segment in story.story_segments:
        structural = structural_by_id.get(segment.segment_id)
        lines.extend(
            [
                f"### {segment.title} (mm. {segment.measure_start}-{segment.measure_end})",
                "",
                segment.short_summary,
                "",
                f"- Role: `{segment.harmonic_role}`",
                f"- Local key: `{segment.local_key}`",
                f"- Word count: `{segment.word_count}`",
            ]
        )
        if structural is not None:
            lines.extend(
                [
                    f"- Progression: `{structural.progression_summary}`",
                    f"- Confidence: `{structural.confidence_summary}`",
                ]
            )
            if structural.notable_events:
                lines.append(f"- Notable events: {', '.join(structural.notable_events)}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def story_to_sidecar(story: GlobalStory) -> list[dict[str, object]]:
    cues: list[dict[str, object]] = []
    for segment in story.story_segments:
        cues.append(
            {
                "segment_id": segment.segment_id,
                "measure_start": segment.measure_start,
                "measure_end": segment.measure_end,
                "display_anchor_measure": segment.display_anchor_measure,
                "display_anchor_beat": segment.display_anchor_beat,
                "title": segment.title,
                "text": segment.short_summary,
                "word_count": segment.word_count,
            }
        )
    return cues
