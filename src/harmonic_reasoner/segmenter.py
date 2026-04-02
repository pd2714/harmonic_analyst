from __future__ import annotations

from collections import Counter

from harmonic_reasoner.config import StoryConfig
from harmonic_reasoner.models import AnalysisResult, HarmonicSlice, SliceAnalysis
from harmonic_reasoner.story_models import StructuralSegment


def build_structural_segments(
    result: AnalysisResult,
    slices: list[HarmonicSlice],
    config: StoryConfig | None = None,
) -> list[StructuralSegment]:
    active_config = config or StoryConfig()
    groups = _initial_segment_groups(result.per_slice_results, slices, active_config)
    groups = _merge_short_groups(groups, active_config)
    return [_materialize_segment(index, group) for index, group in enumerate(groups, start=1)]


def compress_progression(labels: list[str]) -> list[str]:
    compressed: list[str] = []
    for label in labels:
        if not label:
            continue
        if not compressed or compressed[-1] != label:
            compressed.append(label)
    return compressed


def _initial_segment_groups(
    analyses: list[SliceAnalysis],
    slices: list[HarmonicSlice],
    config: StoryConfig,
) -> list[list[tuple[HarmonicSlice, SliceAnalysis]]]:
    groups: list[list[tuple[HarmonicSlice, SliceAnalysis]]] = []
    current_group: list[tuple[HarmonicSlice, SliceAnalysis]] = []

    for harmonic_slice, analysis in zip(slices, analyses):
        if not current_group:
            current_group.append((harmonic_slice, analysis))
            continue

        previous_slice, previous_analysis = current_group[-1]
        if _should_start_new_segment(current_group, harmonic_slice, analysis, previous_slice, previous_analysis, config):
            groups.append(current_group)
            current_group = []
        current_group.append((harmonic_slice, analysis))

    if current_group:
        groups.append(current_group)
    return groups


def _should_start_new_segment(
    current_group: list[tuple[HarmonicSlice, SliceAnalysis]],
    harmonic_slice: HarmonicSlice,
    analysis: SliceAnalysis,
    previous_slice: HarmonicSlice,
    previous_analysis: SliceAnalysis,
    config: StoryConfig,
) -> bool:
    current_span_measures = _group_measure_span(current_group)
    current_measure = harmonic_slice.measure or previous_slice.measure or 0
    group_start_measure = current_group[0][0].measure or current_measure

    if current_span_measures >= config.max_segment_measures:
        return True

    if config.split_on_key_change:
        previous_key = (previous_analysis.local_key, previous_analysis.local_key_mode, previous_analysis.key_region_id)
        current_key = (analysis.local_key, analysis.local_key_mode, analysis.key_region_id)
        if previous_key != current_key and current_span_measures >= config.min_segment_measures:
            return True

    if config.split_on_cadence and _starts_cadential_arrival(previous_analysis, analysis):
        if current_measure != (previous_slice.measure or current_measure) and current_span_measures >= config.min_segment_measures:
            return True

    if config.split_on_harmonic_rhythm_change and current_measure != (previous_slice.measure or current_measure):
        if _strong_harmonic_rhythm_change(current_group, analysis) and current_span_measures >= config.min_segment_measures:
            return True

    if current_measure - group_start_measure >= config.fallback_segment_measures and current_measure != group_start_measure:
        return True

    return False


def _starts_cadential_arrival(previous_analysis: SliceAnalysis, current_analysis: SliceAnalysis) -> bool:
    previous_roman = previous_analysis.roman_numeral or ""
    current_roman = current_analysis.roman_numeral or ""
    if previous_roman.startswith(("V", "viio")) and current_roman.startswith(("I", "i")):
        return True
    if previous_roman.startswith("IV") and current_roman.startswith(("I", "i")):
        return True
    return False


def _strong_harmonic_rhythm_change(
    current_group: list[tuple[HarmonicSlice, SliceAnalysis]],
    incoming_analysis: SliceAnalysis,
) -> bool:
    recent = current_group[-4:]
    if len(recent) < 2:
        return False

    prior_changes = 0
    prior_label = None
    for _, analysis in recent:
        label = analysis.roman_numeral or ""
        if prior_label is not None and label != prior_label:
            prior_changes += 1
        prior_label = label

    incoming_label = incoming_analysis.roman_numeral or ""
    return prior_changes == 0 and incoming_label and incoming_label != prior_label


def _merge_short_groups(
    groups: list[list[tuple[HarmonicSlice, SliceAnalysis]]],
    config: StoryConfig,
) -> list[list[tuple[HarmonicSlice, SliceAnalysis]]]:
    if len(groups) <= 1:
        return groups

    merged: list[list[tuple[HarmonicSlice, SliceAnalysis]]] = []
    pending = [group[:] for group in groups]
    while pending:
        group = pending.pop(0)
        if _group_measure_span(group) >= config.min_segment_measures:
            merged.append(group)
            continue

        if pending and _group_key_identity(group) == _group_key_identity(pending[0]):
            next_group = pending.pop(0)
            pending.insert(0, group + next_group)
            continue

        if merged and _group_key_identity(group) == _group_key_identity(merged[-1]):
            merged[-1].extend(group)
            continue

        merged.append(group)

    return merged


def _materialize_segment(
    segment_index: int,
    group: list[tuple[HarmonicSlice, SliceAnalysis]],
) -> StructuralSegment:
    first_slice, first_analysis = group[0]
    last_slice, last_analysis = group[-1]
    local_key, _, key_region_id = _dominant_key(group)
    local_key_mode = _dominant_key_mode(group)
    cadence_type = _detect_cadence_type(group)
    harmonic_role = _infer_harmonic_role(group, cadence_type)
    progression = _progression_summary(group)

    return StructuralSegment(
        segment_id=f"segment_{segment_index:03d}",
        measure_start=first_slice.measure or 0,
        beat_start=first_slice.beat,
        measure_end=last_slice.measure or first_slice.measure or 0,
        beat_end=last_slice.beat,
        local_key=f"{local_key} {local_key_mode}".strip(),
        key_region_id=key_region_id,
        cadence_type=cadence_type,
        harmonic_role=harmonic_role,
        progression_summary=progression,
        confidence_summary=_confidence_summary(group),
        notable_events=_notable_events(group, cadence_type),
    )


def _dominant_key(group: list[tuple[HarmonicSlice, SliceAnalysis]]) -> tuple[str, str, int | None]:
    key_counter = Counter(
        (analysis.local_key or "Unknown", analysis.local_key_mode or "unknown", analysis.key_region_id)
        for _, analysis in group
    )
    return key_counter.most_common(1)[0][0]


def _dominant_key_mode(group: list[tuple[HarmonicSlice, SliceAnalysis]]) -> str:
    return _dominant_key(group)[1]


def _detect_cadence_type(group: list[tuple[HarmonicSlice, SliceAnalysis]]) -> str | None:
    romans = compress_progression([analysis.roman_numeral or "" for _, analysis in group])
    if len(romans) < 2:
        return None

    tail = romans[-2:]
    first, second = tail[0], tail[1]
    if first.startswith(("V", "viio")) and second.startswith(("I", "i")):
        return "authentic"
    if first.startswith(("V", "viio")) and second.startswith("vi"):
        return "deceptive"
    if first.startswith("IV") and second.startswith(("I", "i")):
        return "plagal"
    if romans[-1].startswith(("V", "viio")):
        return "half"
    return None


def _infer_harmonic_role(
    group: list[tuple[HarmonicSlice, SliceAnalysis]],
    cadence_type: str | None,
) -> str:
    romans = [analysis.roman_numeral or "" for _, analysis in group]
    roman_counts = Counter(romans)
    key_ids = {analysis.key_region_id for _, analysis in group}

    tonic_weight = sum(roman_counts[label] for label in roman_counts if label.startswith(("I", "i", "vi")))
    predominant_weight = sum(roman_counts[label] for label in roman_counts if label.startswith(("ii", "IV", "iv")))
    dominant_weight = sum(roman_counts[label] for label in roman_counts if label.startswith(("V", "viio")))

    if len(key_ids) > 1:
        return "modulation / pivot"
    if cadence_type in {"authentic", "plagal"}:
        return "cadential arrival"
    if dominant_weight >= max(2, tonic_weight):
        return "dominant preparation"
    if predominant_weight > dominant_weight and predominant_weight >= tonic_weight:
        return "predominant buildup"
    if tonic_weight >= predominant_weight and tonic_weight >= dominant_weight:
        return "tonic region"
    return "sequential transition"


def _progression_summary(group: list[tuple[HarmonicSlice, SliceAnalysis]]) -> str:
    romans = compress_progression([analysis.roman_numeral or "" for _, analysis in group])
    if not romans:
        return "N.C."
    return " -> ".join(romans[:6])


def _confidence_summary(group: list[tuple[HarmonicSlice, SliceAnalysis]]) -> str:
    confidences = [analysis.confidence for _, analysis in group]
    average = sum(confidences) / len(confidences)
    minimum = min(confidences)
    if average >= 0.75 and minimum >= 0.55:
        label = "high"
    elif average >= 0.55:
        label = "moderate"
    else:
        label = "cautious"
    return f"{label} confidence (avg {average:.2f}, min {minimum:.2f})"


def _notable_events(
    group: list[tuple[HarmonicSlice, SliceAnalysis]],
    cadence_type: str | None,
) -> list[str]:
    romans = [analysis.roman_numeral or "" for _, analysis in group]
    events: list[str] = []
    if any("/" in roman for roman in romans):
        events.append("applied dominant color")
    if cadence_type == "deceptive":
        events.append("deceptive move")
    if cadence_type in {"authentic", "plagal"}:
        events.append(f"{cadence_type} cadence")
    if sum(1 for roman in romans if roman.startswith(("V", "viio"))) >= 3:
        events.append("prolonged dominant")
    if len({analysis.key_region_id for _, analysis in group}) > 1:
        events.append("arrival in new key")
    return events


def _group_measure_span(group: list[tuple[HarmonicSlice, SliceAnalysis]]) -> int:
    first_measure = group[0][0].measure or 0
    last_measure = group[-1][0].measure or first_measure
    return max(1, last_measure - first_measure + 1)


def _group_key_identity(group: list[tuple[HarmonicSlice, SliceAnalysis]]) -> tuple[str | None, str | None, int]:
    analysis = group[0][1]
    return (analysis.local_key, analysis.local_key_mode, analysis.key_region_id)
