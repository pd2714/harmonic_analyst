from dataclasses import dataclass

from harmonic_reasoner.config import JointDecoderConfig
from harmonic_reasoner.models import HarmonicSlice, KeyRegion, SliceAnalysis
from harmonic_reasoner.romanize import analyze_candidate_in_key


@dataclass(frozen=True)
class RegionSpan:
    start: int
    end: int
    local_key: str
    local_key_mode: str

    @property
    def length(self) -> int:
        return self.end - self.start + 1


def postprocess_modulations(
    slices: list[HarmonicSlice],
    analyses: list[SliceAnalysis],
    config: JointDecoderConfig,
) -> tuple[list[SliceAnalysis], list[KeyRegion]]:
    if not analyses:
        return analyses, []

    adjusted = [analysis.model_copy(deep=True) for analysis in analyses]
    while True:
        spans = _build_region_spans(adjusted)
        changed = False

        for index, span in enumerate(spans):
            previous_span = spans[index - 1] if index > 0 else None
            next_span = spans[index + 1] if index + 1 < len(spans) else None

            replacement = _replacement_for_span(slices, adjusted, span, previous_span, next_span, config)
            if replacement is None:
                continue

            replacement_key, replacement_mode = replacement
            if (replacement_key, replacement_mode) == (span.local_key, span.local_key_mode):
                continue

            _replace_span_key(adjusted, span, replacement_key, replacement_mode)
            changed = True
            break

        if not changed:
            break

    final_spans = _build_region_spans(adjusted)
    key_regions: list[KeyRegion] = []
    for analysis in adjusted:
        analysis.key_region_id = 0
        analysis.key_change = False
        analysis.modulation_strength = None
    for region_id, span in enumerate(final_spans, start=1):
        region_strength = round(
            min(
                0.99,
                0.4
                + (0.1 * span.length)
                + (config.modulation_cadence_bonus if _has_cadential_support(adjusted, span) else 0.0),
            ),
            3,
        )
        key_regions.append(
            KeyRegion(
                region_id=region_id,
                local_key=span.local_key,
                local_key_mode=span.local_key_mode,
                start_slice_id=adjusted[span.start].slice_id,
                end_slice_id=adjusted[span.end].slice_id,
                start_measure=slices[span.start].measure,
                end_measure=slices[span.end].measure,
                persistent=span.length >= config.modulation_min_persistence_slices,
                modulation_strength=region_strength,
            )
        )
        for slice_index in range(span.start, span.end + 1):
            adjusted[slice_index].key_region_id = region_id
            adjusted[slice_index].modulation_strength = region_strength
            adjusted[slice_index].key_change = slice_index == span.start and region_id > 1

    return adjusted, key_regions


def _build_region_spans(analyses: list[SliceAnalysis]) -> list[RegionSpan]:
    spans: list[RegionSpan] = []
    current_start = 0
    current_key = analyses[0].local_key or "unknown"
    current_mode = analyses[0].local_key_mode or "unknown"

    for index, analysis in enumerate(analyses[1:], start=1):
        local_key = analysis.local_key or "unknown"
        local_mode = analysis.local_key_mode or "unknown"
        if local_key == current_key and local_mode == current_mode:
            continue
        spans.append(RegionSpan(start=current_start, end=index - 1, local_key=current_key, local_key_mode=current_mode))
        current_start = index
        current_key = local_key
        current_mode = local_mode

    spans.append(RegionSpan(start=current_start, end=len(analyses) - 1, local_key=current_key, local_key_mode=current_mode))
    return spans


def _has_cadential_support(analyses: list[SliceAnalysis], span: RegionSpan) -> bool:
    figures = [analysis.roman_numeral or "" for analysis in analyses[span.start : span.end + 1]]
    for previous_figure, current_figure in zip(figures, figures[1:]):
        if previous_figure.startswith(("V", "viio")) and current_figure.startswith(("I", "i")):
            return True
    return False


def _replacement_for_span(
    slices: list[HarmonicSlice],
    analyses: list[SliceAnalysis],
    span: RegionSpan,
    previous_span: RegionSpan | None,
    next_span: RegionSpan | None,
    config: JointDecoderConfig,
) -> tuple[str, str] | None:
    if previous_span is None:
        return None

    if _is_short_sandwiched_region(slices, span, previous_span, next_span, config):
        return previous_span.local_key, previous_span.local_key_mode

    if _has_cadential_support(analyses, span):
        return None

    if (
        previous_span is not None
        and next_span is not None
        and _measure_equivalent_span(slices, span) < config.short_key_region_min_measures_to_keep
    ):
        return _best_supported_neighbor(slices, analyses, previous_span, next_span)

    if span.length <= config.tonicization_max_span:
        if previous_span and next_span and previous_span.local_key == next_span.local_key and previous_span.local_key_mode == next_span.local_key_mode:
            return previous_span.local_key, previous_span.local_key_mode
        if next_span is not None:
            return _best_supported_neighbor(slices, analyses, previous_span, next_span)
        return previous_span.local_key, previous_span.local_key_mode

    return None


def _is_short_sandwiched_region(
    slices: list[HarmonicSlice],
    span: RegionSpan,
    previous_span: RegionSpan | None,
    next_span: RegionSpan | None,
    config: JointDecoderConfig,
) -> bool:
    if previous_span is None or next_span is None:
        return False
    if (previous_span.local_key, previous_span.local_key_mode) != (next_span.local_key, next_span.local_key_mode):
        return False
    return _measure_equivalent_span(slices, span) < config.sandwiched_key_min_measures_to_keep


def _measure_equivalent_span(slices: list[HarmonicSlice], span: RegionSpan) -> float:
    if span.start > span.end:
        return 0.0

    measure_windows: dict[int, tuple[float, float]] = {}
    for harmonic_slice in slices:
        if harmonic_slice.measure is None:
            continue
        current = measure_windows.get(harmonic_slice.measure)
        slice_window = (harmonic_slice.start_qtr, harmonic_slice.end_qtr)
        if current is None:
            measure_windows[harmonic_slice.measure] = slice_window
            continue
        measure_windows[harmonic_slice.measure] = (
            min(current[0], harmonic_slice.start_qtr),
            max(current[1], harmonic_slice.end_qtr),
        )

    span_start_qtr = slices[span.start].start_qtr
    span_end_qtr = slices[span.end].end_qtr
    if not measure_windows:
        return max(0.0, span_end_qtr - span_start_qtr)

    total = 0.0
    for measure_number, (measure_start_qtr, measure_end_qtr) in measure_windows.items():
        overlap_start = max(span_start_qtr, measure_start_qtr)
        overlap_end = min(span_end_qtr, measure_end_qtr)
        if overlap_end <= overlap_start:
            continue
        measure_duration = max(1e-6, measure_end_qtr - measure_start_qtr)
        total += (overlap_end - overlap_start) / measure_duration

    return round(total, 4)


def _best_supported_neighbor(
    slices: list[HarmonicSlice],
    analyses: list[SliceAnalysis],
    previous_span: RegionSpan,
    next_span: RegionSpan,
) -> tuple[str, str]:
    previous_support = _region_support_score(slices, analyses, previous_span)
    next_support = _region_support_score(slices, analyses, next_span)
    if previous_support >= next_support:
        return previous_span.local_key, previous_span.local_key_mode
    return next_span.local_key, next_span.local_key_mode


def _region_support_score(
    slices: list[HarmonicSlice],
    analyses: list[SliceAnalysis],
    span: RegionSpan,
) -> float:
    average_confidence = sum(analysis.confidence for analysis in analyses[span.start : span.end + 1]) / max(1, span.length)
    cadence_bonus = 0.75 if _has_cadential_support(analyses, span) else 0.0
    return _measure_equivalent_span(slices, span) + average_confidence + cadence_bonus


def _replace_span_key(
    analyses: list[SliceAnalysis],
    span: RegionSpan,
    replacement_key: str,
    replacement_mode: str,
) -> None:
    for slice_index in range(span.start, span.end + 1):
        analyses[slice_index].local_key = replacement_key
        analyses[slice_index].local_key_mode = replacement_mode
        if analyses[slice_index].best_candidate is not None:
            roman_analysis = analyze_candidate_in_key(
                analyses[slice_index].best_candidate,
                f"{replacement_key} {replacement_mode}",
            )
            analyses[slice_index].roman_numeral = roman_analysis.figure
        analyses[slice_index].runner_up_roman_numeral = None
        analyses[slice_index].runner_up_local_key = None
        analyses[slice_index].runner_up_local_key_mode = None
        analyses[slice_index].runner_up_gap = None
