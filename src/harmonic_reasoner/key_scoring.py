from dataclasses import dataclass

from music21 import key as music21_key

from harmonic_reasoner.config import JointDecoderConfig
from harmonic_reasoner.models import ChordCandidate, HarmonicSlice
from harmonic_reasoner.romanize import RomanAnalysis, analyze_candidate_in_key


@dataclass(frozen=True)
class EmissionScore:
    total: float
    roman_analysis: RomanAnalysis
    breakdown: dict[str, float]


def score_joint_emission(
    harmonic_slice: HarmonicSlice,
    candidate: ChordCandidate,
    local_key: music21_key.Key,
    window_prior: float,
    config: JointDecoderConfig,
) -> EmissionScore:
    roman_analysis = analyze_candidate_in_key(candidate, local_key)
    breakdown: dict[str, float] = {
        "chord_note_fit_score": round(candidate.raw_score, 4),
        "window_key_prior": round(window_prior, 4),
    }

    diatonicity = _key_diatonicity_score(candidate, local_key)
    breakdown["key_diatonicity_score"] = round(diatonicity * config.weight_key_diatonicity, 4)

    if roman_analysis.is_applied:
        breakdown["applied_chord_bonus"] = config.weight_applied_chord_bonus

    if roman_analysis.is_common_function:
        breakdown["roman_plausibility_bonus"] = 0.8

    function_bonus = _function_specific_bonus(roman_analysis.figure)
    if function_bonus:
        breakdown["functional_role_bonus"] = function_bonus

    accidental_penalty = _accidental_penalty(harmonic_slice, local_key)
    if accidental_penalty:
        breakdown["accidental_penalty"] = round(-accidental_penalty, 4)

    if harmonic_slice.metrical_strength >= 0.8 and _is_structural_figure(roman_analysis.figure):
        breakdown["strong_beat_function_bonus"] = config.weight_strong_beat_function_bonus
    elif harmonic_slice.metrical_strength < 0.6 and not roman_analysis.is_diatonic:
        breakdown["weak_beat_nonstructural_discount"] = config.weight_weak_beat_nonstructural_discount

    total = round(sum(breakdown.values()), 4)
    return EmissionScore(total=total, roman_analysis=roman_analysis, breakdown=breakdown)


def window_key_prior_score(
    local_key: music21_key.Key,
    nearby_pitch_classes: list[int],
) -> float:
    if not nearby_pitch_classes:
        return 0.0

    scale_pitch_classes = {pitch.pitchClass for pitch in local_key.pitches}
    tonic_pc = local_key.tonic.pitchClass
    dominant_pc = (tonic_pc + 7) % 12
    in_scale_ratio = sum(1 for pitch_class in nearby_pitch_classes if pitch_class in scale_pitch_classes) / len(nearby_pitch_classes)
    tonic_dominant_presence = sum(1 for pitch_class in nearby_pitch_classes if pitch_class in {tonic_pc, dominant_pc}) / len(nearby_pitch_classes)
    return round((in_scale_ratio * 1.2) + (tonic_dominant_presence * 0.8), 4)


def _key_diatonicity_score(candidate: ChordCandidate, local_key: music21_key.Key) -> float:
    scale_pitch_classes = {pitch.pitchClass for pitch in local_key.pitches}
    matches = sum(1 for pitch_class in candidate.pitch_classes if pitch_class in scale_pitch_classes)
    return matches / max(1, len(candidate.pitch_classes))


def _accidental_penalty(harmonic_slice: HarmonicSlice, local_key: music21_key.Key) -> float:
    scale_pitch_classes = {pitch.pitchClass for pitch in local_key.pitches}
    foreign_count = sum(1 for note_event in harmonic_slice.sounding_notes if note_event.pitch_class not in scale_pitch_classes)
    if foreign_count == 0:
        return 0.0
    return foreign_count * 0.35


def _is_structural_figure(figure: str | None) -> bool:
    if not figure:
        return False
    return figure.startswith(("I", "i", "V", "v", "IV", "iv", "ii", "vi", "VI"))


def _function_specific_bonus(figure: str | None) -> float:
    if not figure:
        return 0.0
    if figure.startswith(("I", "i")):
        return 1.2
    if figure.startswith(("V", "v", "viio")):
        return 0.6
    if figure.startswith(("ii", "IV", "iv", "vi", "VI")):
        return 0.35
    return 0.0
