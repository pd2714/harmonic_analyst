import re
import textwrap
from collections import defaultdict
from dataclasses import dataclass

from music21 import base, stream

from harmonic_reasoner.models import HarmonicSlice, SliceAnalysis


@dataclass(frozen=True)
class ScoreAnchor:
    slice_id: str
    start_qtr: float
    measure_number: int
    measure_index: int
    beat: float | None
    anchor_offset: float
    part_index: int
    anchor_element_repr: str | None


@dataclass(frozen=True)
class AnnotationEvent:
    slice_id: str
    start_qtr: float
    measure_number: int
    beat: float | None
    chord_symbol: str | None
    roman_numeral: str | None
    confidence_text: str | None
    chord_anchor: ScoreAnchor
    roman_anchor: ScoreAnchor


@dataclass(frozen=True)
class TextAnnotationEvent:
    text: str
    anchor: ScoreAnchor
    placement: str = "above"
    font_size: int | None = None
    horizontal_align: str | None = None
    relative_y: int | None = None
    default_x: float | None = None
    default_y: float | None = None
    justify: str | None = None
    color: str | None = None
    font_style: str | None = None


def map_slices_to_score(
    score: stream.Score,
    slices: list[HarmonicSlice],
    part_index: int = 0,
) -> list[ScoreAnchor]:
    resolved_part_index = _normalize_part_index(score, part_index)
    target_part = list(score.parts)[resolved_part_index]
    measures = list(target_part.getElementsByClass(stream.Measure))
    if not measures:
        return []

    measure_starts = [float(measure.getOffsetInHierarchy(score)) for measure in measures]
    measure_ranges = []
    for index, measure in enumerate(measures):
        measure_start = measure_starts[index]
        if index + 1 < len(measures):
            measure_end = measure_starts[index + 1]
        else:
            measure_end = float(measure_start + measure.barDuration.quarterLength)
        measure_ranges.append((measure, measure_start, measure_end))

    anchors: list[ScoreAnchor] = []
    for harmonic_slice in slices:
        measure_index, measure, measure_start, measure_end = _find_measure_for_slice(harmonic_slice.start_qtr, measure_ranges)
        local_offset = max(0.0, min(harmonic_slice.start_qtr - measure_start, measure_end - measure_start))
        anchor_element = _find_anchor_element(measure, local_offset)
        anchor_offset = (
            float(anchor_element.getOffsetInHierarchy(measure))
            if anchor_element is not None
            else round(local_offset, 6)
        )
        anchors.append(
            ScoreAnchor(
                slice_id=harmonic_slice.slice_id,
                start_qtr=harmonic_slice.start_qtr,
                measure_number=measure.number,
                measure_index=measure_index,
                beat=harmonic_slice.beat,
                anchor_offset=round(anchor_offset, 6),
                part_index=resolved_part_index,
                anchor_element_repr=anchor_element.classes[0] if anchor_element is not None else None,
            )
        )

    return anchors


def _normalize_part_index(score: stream.Score, part_index: int) -> int:
    parts = list(score.parts)
    if not parts:
        raise ValueError("Score has no parts available for annotation export.")
    if -len(parts) <= part_index < len(parts):
        return part_index % len(parts)
    if part_index < 0:
        return 0
    return len(parts) - 1


def _find_measure_for_slice(
    slice_start_qtr: float,
    measure_ranges: list[tuple[stream.Measure, float, float]],
) -> tuple[int, stream.Measure, float, float]:
    for index, (measure, measure_start, measure_end) in enumerate(measure_ranges):
        if measure_start <= slice_start_qtr < measure_end:
            return index, measure, measure_start, measure_end

    if slice_start_qtr >= measure_ranges[-1][1]:
        measure, measure_start, measure_end = measure_ranges[-1]
        return len(measure_ranges) - 1, measure, measure_start, measure_end
    measure, measure_start, measure_end = measure_ranges[0]
    return 0, measure, measure_start, measure_end


def _find_anchor_element(measure: stream.Measure, local_offset: float) -> base.Music21Object | None:
    notes_and_rests = list(measure.recurse().notesAndRests)
    if not notes_and_rests:
        return None

    offsets = [
        (element, float(element.getOffsetInHierarchy(measure)))
        for element in notes_and_rests
    ]
    at_or_after = [item for item in offsets if item[1] >= local_offset - 1e-6]
    if at_or_after:
        nearest = min(at_or_after, key=lambda item: (item[1] - local_offset, item[1]))
        return nearest[0]

    nearest = max(offsets, key=lambda item: item[1])
    return nearest[0]


def build_annotation_events(
    slices: list[HarmonicSlice],
    analyses: list[SliceAnalysis],
    chord_anchors: list[ScoreAnchor],
    roman_anchors: list[ScoreAnchor],
    chord_formatter,
    roman_formatter,
    confidence_formatter,
    label_when: str,
    collapse_repeated_labels: bool,
) -> list[AnnotationEvent]:
    events: list[AnnotationEvent] = []
    event_priorities: list[tuple[float, float, float]] = []
    roman_anchor_to_event_index: dict[tuple[int, int, float], int] = {}
    previous_label: tuple[str | None, str | None] | None = None

    for harmonic_slice, analysis, chord_anchor, roman_anchor in zip(slices, analyses, chord_anchors, roman_anchors):
        chord_symbol = chord_formatter(analysis.best_candidate) if analysis.best_candidate is not None else None
        roman_numeral = roman_formatter(analysis)
        label_key = (chord_symbol, roman_numeral)

        if chord_symbol is None and roman_numeral is None:
            previous_label = None
            continue

        if label_when == "strong_beats" and harmonic_slice.metrical_strength < 0.8:
            previous_label = label_key
            continue

        if label_when == "changes_only" and label_key == previous_label:
            previous_label = label_key
            continue

        if collapse_repeated_labels and label_key == previous_label:
            previous_label = label_key
            continue

        event = AnnotationEvent(
            slice_id=analysis.slice_id,
            start_qtr=harmonic_slice.start_qtr,
            measure_number=chord_anchor.measure_number,
            beat=harmonic_slice.beat,
            chord_symbol=chord_symbol,
            roman_numeral=roman_numeral,
            confidence_text=confidence_formatter(analysis.confidence),
            chord_anchor=chord_anchor,
            roman_anchor=roman_anchor,
        )
        priority = (analysis.confidence, harmonic_slice.metrical_strength, harmonic_slice.start_qtr)
        roman_anchor_key = _annotation_anchor_key(roman_anchor)
        existing_index = roman_anchor_to_event_index.get(roman_anchor_key)
        if existing_index is not None:
            if priority >= event_priorities[existing_index]:
                events[existing_index] = event
                event_priorities[existing_index] = priority
        else:
            roman_anchor_to_event_index[roman_anchor_key] = len(events)
            events.append(event)
            event_priorities.append(priority)
        previous_label = label_key

    return events


def _annotation_anchor_key(anchor: ScoreAnchor) -> tuple[int, int, float]:
    return (
        anchor.part_index,
        anchor.measure_index,
        round(anchor.anchor_offset, 6),
    )


def build_key_region_annotation_events(
    analyses: list[SliceAnalysis],
    anchors: list[ScoreAnchor],
    key_font_size: int = 10,
    key_change_font_size: int = 9,
    key_relative_y: int | None = None,
    key_change_relative_y: int | None = None,
    key_default_y: float | None = None,
    key_change_default_y: float | None = None,
    key_change_default_x: float | None = None,
    key_change_horizontal_align: str | None = None,
    key_change_justify: str | None = None,
    key_color: str | None = None,
    key_change_color: str | None = None,
    key_font_style: str | None = None,
) -> list[TextAnnotationEvent]:
    if not analyses or not anchors:
        return []

    slice_id_to_anchor = {anchor.slice_id: anchor for anchor in anchors}
    events: list[TextAnnotationEvent] = []

    regions: list[tuple[int, str, str, str, str]] = []
    for analysis in analyses:
        if not analysis.local_key or not analysis.local_key_mode:
            continue

        region_id = analysis.key_region_id or 0
        if regions and regions[-1][0] == region_id:
            regions[-1] = (
                region_id,
                regions[-1][1],
                analysis.slice_id,
                analysis.local_key,
                analysis.local_key_mode,
            )
        else:
            regions.append(
                (
                    region_id,
                    analysis.slice_id,
                    analysis.slice_id,
                    analysis.local_key,
                    analysis.local_key_mode,
                )
            )

    for index, (_, start_slice_id, end_slice_id, local_key, local_key_mode) in enumerate(regions):
        start_anchor = slice_id_to_anchor.get(start_slice_id)
        if index == 0 and start_anchor is not None:
            events.append(
                TextAnnotationEvent(
                    text=f"{local_key} {local_key_mode}",
                    anchor=start_anchor,
                    placement="above",
                    font_size=key_font_size,
                    relative_y=key_relative_y,
                    default_y=key_default_y,
                    color=key_color,
                    font_style=key_font_style,
                )
            )

        if index + 1 >= len(regions):
            continue

        _, next_start_slice_id, _, next_key, next_mode = regions[index + 1]
        next_start_anchor = slice_id_to_anchor.get(next_start_slice_id)
        if next_start_anchor is None:
            continue

        if (local_key, local_key_mode) == (next_key, next_mode):
            continue

        events.append(
            TextAnnotationEvent(
                text=f"{local_key} {local_key_mode} -> {next_key} {next_mode}",
                anchor=next_start_anchor,
                placement="above",
                font_size=key_change_font_size,
                relative_y=key_change_relative_y,
                default_x=key_change_default_x,
                default_y=key_change_default_y,
                horizontal_align=key_change_horizontal_align,
                justify=key_change_justify,
                color=key_change_color or key_color,
                font_style=key_font_style,
            )
        )

    return events


def build_interpretation_annotation_events(
    span_summaries: list[tuple[int, int, str]],
    anchors: list[ScoreAnchor],
    placement: str = "below",
    font_size: int | None = None,
    system_layouts: list[tuple[int, int, float]] | None = None,
    max_words: int = 30,
    wrap_words: int = 15,
) -> list[TextAnnotationEvent]:
    if not span_summaries or not anchors:
        return []

    if system_layouts:
        return _build_system_interpretation_annotation_events(
            span_summaries,
            anchors,
            system_layouts,
            placement=placement,
            font_size=font_size,
            max_words=max_words,
            wrap_words=wrap_words,
        )

    events: list[TextAnnotationEvent] = []
    for measure_start, _, summary_text in span_summaries:
        anchor = next((item for item in anchors if item.measure_number == measure_start), None)
        if anchor is None:
            continue
        events.append(
            TextAnnotationEvent(
                text=_compact_annotation_text([summary_text], max_words=max_words, wrap_words=wrap_words),
                anchor=anchor,
                placement=placement,
                font_size=font_size,
            )
        )

    return events


def _build_system_interpretation_annotation_events(
    span_summaries: list[tuple[int, int, str]],
    anchors: list[ScoreAnchor],
    system_layouts: list[tuple[int, int, float]],
    placement: str,
    font_size: int | None,
    max_words: int,
    wrap_words: int,
) -> list[TextAnnotationEvent]:
    measure_to_indices: dict[int, list[int]] = defaultdict(list)
    for anchor in anchors:
        measure_to_indices[anchor.measure_number].append(anchor.measure_index)

    span_ranges: list[tuple[int, int, str]] = []
    for measure_start, measure_end, summary_text in span_summaries:
        start_indices = measure_to_indices.get(measure_start)
        end_indices = measure_to_indices.get(measure_end)
        if not start_indices or not end_indices:
            continue
        span_ranges.append((min(start_indices), max(end_indices), summary_text))

    events: list[TextAnnotationEvent] = []
    for system_start, system_end, system_width in system_layouts:
        texts = [
            summary_text
            for span_start, span_end, summary_text in span_ranges
            if span_start <= system_end and span_end >= system_start
        ]
        if not texts and span_ranges:
            system_center = (system_start + system_end) / 2
            nearest = min(
                span_ranges,
                key=lambda item: abs(((item[0] + item[1]) / 2) - system_center),
            )
            texts = [nearest[2]]

        anchor = _system_start_anchor(anchors, system_start, system_end)
        if anchor is None:
            continue

        compact_text = _compact_annotation_text(texts, max_words=max_words, wrap_words=wrap_words)
        compact_text = _wrap_annotation_to_system_width(compact_text, system_width, font_size=font_size)
        if not compact_text:
            continue

        events.append(
            TextAnnotationEvent(
                text=compact_text,
                anchor=anchor,
                placement=placement,
                font_size=font_size,
                horizontal_align="left",
                justify="left",
                default_x=0.0,
                relative_y=-85,
            )
        )

    return events


def _compact_annotation_text(texts: list[str], max_words: int, wrap_words: int) -> str:
    segments: list[str] = []
    for text in texts:
        segment = _primary_meaningful_segment(text)
        if not segment:
            continue
        if not segments or segment != segments[-1]:
            segments.append(segment)

    if not segments:
        return ""

    selected: list[str] = []
    word_count = 0
    for segment in segments:
        segment_words = segment.split()
        if not segment_words:
            continue
        if not selected:
            if len(segment_words) > max_words:
                selected.append(" ".join(segment_words[:max_words]).rstrip(",;:"))
                break
            selected.append(segment)
            word_count = len(segment_words)
            continue

        if word_count + len(segment_words) <= max_words:
            selected.append(segment)
            word_count += len(segment_words)
            continue
        break

    combined = "; ".join(selected)
    combined = combined.rstrip(".")
    if combined:
        combined = f"{combined}."
    return combined


def _normalize_annotation_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\n", " ")).strip()


def _primary_meaningful_segment(text: str) -> str:
    normalized = _normalize_annotation_text(text)
    for clause in re.split(r"[.;:]\s*", normalized):
        cleaned = _clean_annotation_clause(clause)
        if cleaned:
            return cleaned
    return ""


def _clean_annotation_clause(clause: str) -> str:
    clause = clause.strip().rstrip(".")
    if not clause:
        return ""

    clause = re.sub(r"^(This span|The span)\s+", "", clause, flags=re.IGNORECASE)
    clause = re.sub(r"^Span\s+", "", clause, flags=re.IGNORECASE)
    clause = re.sub(r"^In [^,;:]+ centers on\s+", "Centered on ", clause, flags=re.IGNORECASE)
    clause = re.sub(r"^In [^,;:]+ with\s+", "", clause, flags=re.IGNORECASE)
    clause = re.sub(
        r"^Measures?\s+[0-9A-Za-z\-–]+(?:\s*[–-]\s*[0-9A-Za-z\-–]+)?\s+"
        r"(?:outline|outlines|present|presents|remain|remains|begin|begins|move|moves|feature|features)\s+",
        "",
        clause,
        flags=re.IGNORECASE,
    )
    clause = re.sub(
        r"^Measure\s+[0-9A-Za-z\-–]+\s+"
        r"(?:outline|outlines|present|presents|remain|remains|begin|begins|move|moves|feature|features)\s+",
        "",
        clause,
        flags=re.IGNORECASE,
    )
    clause = re.sub(
        r"^(?:features|outlines|presents|begins with|covers|establishes and prolongs|establishes|moves through)\s+",
        "",
        clause,
        flags=re.IGNORECASE,
    )

    if re.fullmatch(
        r"Measures?\s+[0-9A-Za-z\-–]+(?:\s*[–-]\s*[0-9A-Za-z\-–]+)?"
        r"(?:(?:,\s*|\s+)beats?\s+[0-9A-Za-z\-–]+(?:\s*[–-]\s*[0-9A-Za-z\-–]+)?)?",
        clause,
        flags=re.IGNORECASE,
    ):
        return ""

    clause = clause.strip(" ,;:")
    if not clause:
        return ""
    return clause[0].upper() + clause[1:]


def _wrap_annotation_text(text: str, wrap_words: int) -> str:
    words = text.split()
    if wrap_words <= 0 or len(words) <= wrap_words:
        return text

    split_at = min(max(1, wrap_words), len(words) - 1)
    first_line = " ".join(words[:split_at])
    second_line = " ".join(words[split_at:])
    return f"{first_line}\n{second_line}"


def _wrap_annotation_to_system_width(
    text: str,
    system_width: float,
    font_size: int | None = None,
) -> str:
    normalized = text.replace("\n", " ").strip()
    if not normalized:
        return ""

    resolved_font_size = font_size or 10

    # Estimate the visible character capacity from actual system width and
    # annotation font size. Narrower systems and larger fonts should wrap
    # earlier; wider systems can hold substantially more text.
    width_chars = max(45, min(180, int(system_width / max(7.5, resolved_font_size * 1.3))))
    wrapped = textwrap.wrap(
        normalized,
        width=width_chars,
        break_long_words=False,
        break_on_hyphens=False,
    )
    if not wrapped:
        return normalized
    return "\n".join(wrapped)


def _system_start_anchor(
    anchors: list[ScoreAnchor],
    system_start: int,
    system_end: int,
) -> ScoreAnchor | None:
    system_anchors = [
        anchor for anchor in anchors
        if system_start <= anchor.measure_index <= system_end
    ]
    if not system_anchors:
        return None

    return min(
        system_anchors,
        key=lambda anchor: (
            abs(anchor.measure_index - system_start),
            anchor.anchor_offset,
        ),
    )
