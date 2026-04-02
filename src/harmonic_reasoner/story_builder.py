from __future__ import annotations

import json
import re
from pathlib import Path

from harmonic_reasoner.config import AnalysisConfig, OpenAIInterpretationConfig, StoryConfig, StoryMode
from harmonic_reasoner.export import load_analysis_result
from harmonic_reasoner.models import AnalysisResult
from harmonic_reasoner.openai_client import OpenAIConfigurationError, OpenAIInterpretationClient
from harmonic_reasoner.parser import parse_musicxml
from harmonic_reasoner.segmenter import build_structural_segments
from harmonic_reasoner.slicer import build_slices
from harmonic_reasoner.span_builder import parse_slice_grid
from harmonic_reasoner.story_models import GlobalStory, StoryDraft, StorySegment, StructuralSegment
from harmonic_reasoner.utils import LOGGER


def build_story_musicxml(
    input_path: str | Path,
    key_name: str | None = None,
    analysis_result: AnalysisResult | None = None,
    analysis_path: str | Path | None = None,
    analysis_config: AnalysisConfig | None = None,
    story_config: StoryConfig | None = None,
    interpretation_config: OpenAIInterpretationConfig | None = None,
    client: OpenAIInterpretationClient | None = None,
) -> tuple[AnalysisResult, list[StructuralSegment], GlobalStory]:
    active_analysis_config = analysis_config or AnalysisConfig()
    active_story_config = story_config or StoryConfig()
    result = analysis_result or _load_or_run_analysis(input_path, key_name, analysis_path, active_analysis_config)

    _, note_events = parse_musicxml(input_path)
    slices = build_slices(note_events, parse_slice_grid(result.metadata.grid))
    segments = build_structural_segments(result, slices, active_story_config)
    story = build_global_story(
        result,
        segments,
        story_config=active_story_config,
        interpretation_config=interpretation_config,
        client=client,
    )
    return result, segments, story


def build_global_story(
    result: AnalysisResult,
    segments: list[StructuralSegment],
    story_config: StoryConfig | None = None,
    interpretation_config: OpenAIInterpretationConfig | None = None,
    client: OpenAIInterpretationClient | None = None,
) -> GlobalStory:
    active_story_config = story_config or StoryConfig()
    if active_story_config.story_mode == StoryMode.openai:
        story = _build_openai_story(result, segments, active_story_config, interpretation_config, client)
        if story is not None:
            return story
    return _build_rule_story(result, segments, active_story_config)


def count_words(text: str) -> int:
    return len(re.findall(r"\b\S+\b", text))


def enforce_segment_word_limit(text: str, max_words: int = 59) -> str:
    normalized = re.sub(r"\s+", " ", text.strip())
    if count_words(normalized) <= max_words:
        return normalized

    clauses = re.split(r"(?<=[.;:])\s+", normalized)
    selected: list[str] = []
    for clause in clauses:
        candidate = " ".join(selected + [clause]).strip()
        if count_words(candidate) <= max_words:
            selected.append(clause)
        elif not selected:
            selected.append(" ".join(clause.split()[:max_words]).rstrip(",;:"))
            break
        else:
            break

    compact = " ".join(selected).strip()
    compact = compact.rstrip(" ,;:")
    if count_words(compact) > max_words:
        compact = " ".join(compact.split()[:max_words]).rstrip(",;:")
    if compact and compact[-1] not in ".!?":
        compact += "."
    return compact


def _build_rule_story(
    result: AnalysisResult,
    segments: list[StructuralSegment],
    story_config: StoryConfig,
) -> GlobalStory:
    story_segments: list[StorySegment] = []
    for index, segment in enumerate(segments):
        role = _story_role(segment, index, segments)
        title = _segment_title(role, index)
        short_summary = enforce_segment_word_limit(
            _segment_summary(segment, role),
            max_words=story_config.max_story_segment_words,
        )
        story_segments.append(
            StorySegment(
                segment_id=segment.segment_id,
                measure_start=segment.measure_start,
                measure_end=segment.measure_end,
                local_key=segment.local_key,
                title=title,
                short_summary=short_summary,
                harmonic_role=role,
                display_anchor_measure=segment.measure_start,
                display_anchor_beat=segment.beat_start,
                word_count=count_words(short_summary),
                target_staff_index=story_config.target_staff_index,
                repeat_on_new_system=story_config.repeat_on_new_system,
            )
        )

    tonal_plan = [
        f"mm.{segment.measure_start}-{segment.measure_end}: {_story_role(segment, index, segments)} in {segment.local_key}"
        for index, segment in enumerate(segments)
    ]
    global_summary = _global_summary(result, story_segments)
    expressive_arc = _expressive_arc(story_segments)
    return GlobalStory(
        title=result.metadata.title or Path(result.metadata.input_path).stem,
        global_summary=global_summary,
        tonal_plan=tonal_plan,
        expressive_arc=expressive_arc,
        story_segments=story_segments,
    )


def _build_openai_story(
    result: AnalysisResult,
    segments: list[StructuralSegment],
    story_config: StoryConfig,
    interpretation_config: OpenAIInterpretationConfig | None,
    client: OpenAIInterpretationClient | None,
) -> GlobalStory | None:
    active_interpretation_config = interpretation_config or OpenAIInterpretationConfig(
        openai_enabled=True,
        interpretation_mode="concise",
    )
    try:
        active_client = client or OpenAIInterpretationClient(config=active_interpretation_config)
    except OpenAIConfigurationError:
        LOGGER.warning("OpenAI story mode requested but API key is unavailable. Falling back to rule mode.")
        return None

    payload = {
        "title": result.metadata.title,
        "file_name": Path(result.metadata.input_path).name,
        "global_key": result.global_key,
        "segments": [segment.model_dump(mode="json") for segment in segments],
        "constraints": {
            "max_segment_words": story_config.max_story_segment_words,
            "segment_summary_style": "concise, musical, readable on screen",
        },
    }
    system_prompt = (
        "You are a tonal-harmony analyst writing a top-down harmonic story from symbolic evidence. "
        "Treat the structural segments as the source of truth. "
        "Write concise, musically grounded segment summaries. "
        "Each segment short_summary must stay under 60 words and should usually be 15 to 40 words. "
        "Avoid generic poetry and avoid beat-by-beat narration."
    )
    user_prompt = "Build a global harmonic story from this structural analysis payload:\n\n" + json.dumps(payload, indent=2)

    try:
        draft = active_client.parse_structured(StoryDraft, system_prompt, user_prompt)
    except Exception as exc:
        LOGGER.warning("OpenAI story generation failed (%s). Falling back to rule mode.", exc)
        return None

    drafted_segments = {segment.segment_id: segment for segment in draft.story_segments}
    story_segments: list[StorySegment] = []
    for index, segment in enumerate(segments):
        role = drafted_segments.get(segment.segment_id).harmonic_role if segment.segment_id in drafted_segments else _story_role(segment, index, segments)
        title = drafted_segments.get(segment.segment_id).title if segment.segment_id in drafted_segments else _segment_title(role, index)
        short_summary = drafted_segments.get(segment.segment_id).short_summary if segment.segment_id in drafted_segments else _segment_summary(segment, role)
        short_summary = enforce_segment_word_limit(short_summary, max_words=story_config.max_story_segment_words)
        story_segments.append(
            StorySegment(
                segment_id=segment.segment_id,
                measure_start=segment.measure_start,
                measure_end=segment.measure_end,
                local_key=segment.local_key,
                title=title,
                short_summary=short_summary,
                harmonic_role=role,
                display_anchor_measure=segment.measure_start,
                display_anchor_beat=segment.beat_start,
                word_count=count_words(short_summary),
                target_staff_index=story_config.target_staff_index,
                repeat_on_new_system=story_config.repeat_on_new_system,
            )
        )

    return GlobalStory(
        title=draft.title or result.metadata.title or Path(result.metadata.input_path).stem,
        global_summary=draft.global_summary,
        tonal_plan=draft.tonal_plan,
        expressive_arc=draft.expressive_arc,
        story_segments=story_segments,
    )


def _load_or_run_analysis(
    input_path: str | Path,
    key_name: str | None,
    analysis_path: str | Path | None,
    analysis_config: AnalysisConfig,
) -> AnalysisResult:
    if analysis_path is not None:
        return load_analysis_result(analysis_path)
    from harmonic_reasoner import analyze_musicxml

    return analyze_musicxml(input_path, key_name, analysis_config)


def _story_role(segment: StructuralSegment, index: int, segments: list[StructuralSegment]) -> str:
    role = segment.harmonic_role or "sequential transition"
    tonic_centered = any(label.startswith(("I", "i", "vi")) for label in segment.progression_summary.split(" -> "))
    if index == 0 and tonic_centered:
        return "opening tonic region"
    if index == len(segments) - 1 and tonic_centered:
        return "tonic return"
    return role


def _segment_title(role: str, index: int) -> str:
    title_map = {
        "opening tonic region": "Opening Tonic",
        "tonic region": "Tonic Region",
        "tonic return": "Tonic Return",
        "predominant buildup": "Predominant Buildup",
        "dominant preparation": "Dominant Buildup",
        "cadential arrival": "Cadential Arrival",
        "modulation / pivot": "Modulation Pivot",
        "sequential transition": "Sequential Transition",
    }
    return title_map.get(role, f"Segment {index + 1}")


def _segment_summary(segment: StructuralSegment, role: str) -> str:
    if role == "opening tonic region":
        return (
            f"The piece opens in {segment.local_key} with {segment.progression_summary}, "
            f"establishing the tonic space before any broader departure."
        )
    if role == "tonic return":
        return (
            f"The music returns to {segment.local_key}, and {segment.progression_summary} "
            f"restores tonal balance with a grounded closing gesture."
        )
    if role == "cadential arrival":
        cadence = segment.cadence_type or "cadential"
        return (
            f"In {segment.local_key}, {segment.progression_summary} leads to a {cadence} arrival, "
            f"tightening the phrase and clarifying the harmonic goal."
        )
    if role == "modulation / pivot":
        return (
            f"This segment pivots through {segment.progression_summary} and redirects the music toward {segment.local_key}, "
            f"making the tonal plan noticeably shift."
        )
    if role == "dominant preparation":
        return (
            f"{segment.progression_summary} concentrates dominant energy in {segment.local_key}, "
            f"building tension and forward pull toward a later arrival."
        )
    if role == "predominant buildup":
        return (
            f"{segment.progression_summary} broadens the predominant space in {segment.local_key}, "
            f"preparing the line for stronger dominant pressure."
        )
    return (
        f"In {segment.local_key}, {segment.progression_summary} carries the music through a transitional span "
        f"without losing the larger tonal thread."
    )


def _global_summary(result: AnalysisResult, segments: list[StorySegment]) -> str:
    if not segments:
        return f"The piece remains centered on {result.global_key} without enough segment detail for a broader story."

    opening = segments[0]
    closing = segments[-1]
    if len(segments) == 1:
        return f"The piece stays in {opening.local_key}, presenting a compact harmonic design anchored by {opening.harmonic_role}."
    middle_roles = ", ".join(segment.harmonic_role for segment in segments[1:-1][:3])
    if middle_roles:
        return (
            f"The piece begins with {opening.harmonic_role}, moves through {middle_roles}, "
            f"and closes with {closing.harmonic_role}."
        )
    return f"The piece moves from {opening.harmonic_role} to {closing.harmonic_role} while staying oriented around its tonal plan."


def _expressive_arc(segments: list[StorySegment]) -> str:
    roles = [segment.harmonic_role for segment in segments]
    if any("dominant" in role for role in roles) and any("tonic return" == role or "cadential arrival" == role for role in roles):
        return "The arc moves from stability into tension, then releases into a more settled arrival."
    if any("modulation" in role for role in roles):
        return "The arc widens through tonal redirection before gathering itself into a clearer landing."
    return "The arc stays comparatively steady, with local tension shaping the phrase more than any drastic tonal swing."
