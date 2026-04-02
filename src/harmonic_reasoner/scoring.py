from harmonic_reasoner.config import AnalysisConfig
from harmonic_reasoner.models import ChordCandidate, HarmonicSlice
from harmonic_reasoner.utils import unique_note_names


def score_candidates(
    harmonic_slice: HarmonicSlice,
    candidates: list[ChordCandidate],
    config: AnalysisConfig,
) -> list[ChordCandidate]:
    scored = [_score_candidate(harmonic_slice, candidate, config) for candidate in candidates]
    return sorted(scored, key=lambda candidate: candidate.raw_score, reverse=True)


def _score_candidate(
    harmonic_slice: HarmonicSlice,
    candidate: ChordCandidate,
    config: AnalysisConfig,
) -> ChordCandidate:
    weights = config.scoring
    bonuses: dict[str, float] = {}
    penalties: dict[str, float] = {}
    pitch_classes = set(candidate.pitch_classes)

    matched_sounding = [note_event for note_event in harmonic_slice.sounding_notes if note_event.pitch_class in pitch_classes]
    unmatched_sounding = [note_event for note_event in harmonic_slice.sounding_notes if note_event.pitch_class not in pitch_classes]
    matched_attacks = [note_event for note_event in harmonic_slice.attacked_notes if note_event.pitch_class in pitch_classes]
    matched_sustains = [note_event for note_event in harmonic_slice.sustained_notes if note_event.pitch_class in pitch_classes]

    coverage_ratio = len({item.pitch_class for item in matched_sounding}) / max(1, len(candidate.pitch_classes))
    bonuses["note_coverage_score"] = round(coverage_ratio * weights.note_coverage_score, 4)

    if harmonic_slice.bass_note and harmonic_slice.bass_note.pitch_class in pitch_classes:
        bonuses["bass_match_bonus"] = weights.bass_match_bonus

    if harmonic_slice.attacked_notes:
        attack_ratio = len(matched_attacks) / len(harmonic_slice.attacked_notes)
        bonuses["chord_tone_attack_bonus"] = round(attack_ratio * weights.chord_tone_attack_bonus, 4)

    if harmonic_slice.sustained_notes:
        sustain_ratio = len(matched_sustains) / len(harmonic_slice.sustained_notes)
        bonuses["sustained_chord_tone_bonus"] = round(sustain_ratio * weights.sustained_chord_tone_bonus, 4)

    if candidate.seventh_quality and len({item.pitch_class for item in matched_sounding}) == 4:
        bonuses["seventh_completeness_bonus"] = weights.seventh_completeness_bonus

    if candidate.inversion == "root":
        bonuses["root_position_or_inversion_bonus"] = weights.root_position_bonus
    elif candidate.inversion in {"first", "second", "third"}:
        bonuses["root_position_or_inversion_bonus"] = weights.inversion_bonus

    unmatched_penalty = len(unique_note_names([item.pitch_name for item in unmatched_sounding])) * weights.unmatched_note_penalty
    if unmatched_penalty:
        discount = 0.0
        if harmonic_slice.metrical_strength < 0.6:
            discount += weights.weak_beat_extra_note_discount
            bonuses["weak_beat_extra_note_discount"] = round(weights.weak_beat_extra_note_discount, 4)

        short_unmatched = [
            item
            for item in unmatched_sounding
            if item.duration_qtr <= (harmonic_slice.end_qtr - harmonic_slice.start_qtr)
        ]
        if short_unmatched:
            short_ratio = len(short_unmatched) / len(unmatched_sounding)
            short_discount = short_ratio * weights.short_duration_nonchord_discount
            discount += short_discount
            bonuses["short_duration_nonchord_discount"] = round(short_discount, 4)

        effective_penalty = max(0.0, unmatched_penalty * max(0.0, 1.0 - discount))
        penalties["unmatched_note_penalty"] = round(effective_penalty, 4)

    scored_candidate = candidate.model_copy(deep=True)
    scored_candidate.matched_notes = unique_note_names([item.pitch_name for item in matched_sounding])
    scored_candidate.unmatched_notes = unique_note_names([item.pitch_name for item in unmatched_sounding])
    scored_candidate.bonuses = bonuses
    scored_candidate.penalties = penalties
    scored_candidate.raw_score = round(sum(bonuses.values()) - sum(penalties.values()), 4)
    return scored_candidate

