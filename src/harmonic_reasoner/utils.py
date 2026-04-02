import logging
from collections import Counter

from music21 import pitch

from harmonic_reasoner.models import ChordCandidate, KeyRegion, SliceAnalysis

LOGGER = logging.getLogger("harmonic_reasoner")


def configure_logging(level: int = logging.INFO) -> None:
    if LOGGER.handlers:
        LOGGER.setLevel(level)
        return

    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    LOGGER.addHandler(handler)
    LOGGER.setLevel(level)


def pc_to_name(pitch_class: int) -> str:
    music21_pitch = pitch.Pitch(midi=60 + (pitch_class % 12))
    return music21_pitch.name


def unique_note_names(names: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for name in names:
        if name not in seen:
            seen.add(name)
            ordered.append(name)
    return ordered


def chord_label(candidate: ChordCandidate | None) -> str:
    if candidate is None:
        return "N.C."

    quality_label = candidate.quality
    if candidate.seventh_quality:
        quality_label = f"{quality_label}/{candidate.seventh_quality}"
    return f"{candidate.root} {quality_label} ({candidate.inversion})"


def build_summary_statistics(analyses: list[SliceAnalysis], key_regions: list[KeyRegion] | None = None) -> dict[str, object]:
    labels = [analysis.roman_numeral for analysis in analyses if analysis.roman_numeral]
    confidences = [analysis.confidence for analysis in analyses]
    local_keys = [f"{analysis.local_key} {analysis.local_key_mode}" for analysis in analyses if analysis.local_key and analysis.local_key_mode]
    regions = key_regions or []
    return {
        "slice_count": len(analyses),
        "average_confidence": round(sum(confidences) / len(confidences), 3) if confidences else 0.0,
        "roman_numeral_counts": dict(Counter(labels)),
        "local_key_counts": dict(Counter(local_keys)),
        "key_change_count": max(0, len(regions) - 1),
        "key_regions": [region.model_dump(mode="json") for region in regions],
    }
