from harmonic_reasoner.config import AnalysisConfig
from harmonic_reasoner.models import ChordCandidate, HarmonicSlice, SliceAnalysis
from harmonic_reasoner.romanize import candidate_to_roman, parse_global_key


def decode_sequence(
    slices: list[HarmonicSlice],
    candidate_pools: list[list[ChordCandidate]],
    key_name: str,
    config: AnalysisConfig,
) -> list[SliceAnalysis]:
    if not slices:
        return []
    analysis_key = parse_global_key(key_name)

    enriched_pools = [
        [_attach_roman(candidate, key_name) for candidate in candidate_pool]
        for candidate_pool in candidate_pools
    ]

    dynamic_scores: list[list[float]] = []
    backpointers: list[list[int | None]] = []

    for index, candidates in enumerate(enriched_pools):
        if not candidates:
            dynamic_scores.append([])
            backpointers.append([])
            continue

        current_scores: list[float] = []
        current_backpointers: list[int | None] = []

        if index == 0 or not dynamic_scores[index - 1]:
            for candidate in candidates:
                current_scores.append(candidate.raw_score)
                current_backpointers.append(None)
        else:
            previous_candidates = enriched_pools[index - 1]
            previous_scores = dynamic_scores[index - 1]
            for candidate in candidates:
                best_score = None
                best_pointer = None
                for previous_index, previous_candidate in enumerate(previous_candidates):
                    transition_score = _transition_bonus(
                        previous_candidate,
                        candidate,
                        slices[index],
                        config,
                    )
                    score = previous_scores[previous_index] + candidate.raw_score + transition_score
                    if best_score is None or score > best_score:
                        best_score = score
                        best_pointer = previous_index
                current_scores.append(best_score if best_score is not None else candidate.raw_score)
                current_backpointers.append(best_pointer)

        dynamic_scores.append(current_scores)
        backpointers.append(current_backpointers)

    best_indices = _trace_best_path(dynamic_scores, backpointers)
    analyses: list[SliceAnalysis] = []

    for index, harmonic_slice in enumerate(slices):
        if best_indices[index] is None or not enriched_pools[index]:
            analyses.append(
                SliceAnalysis(
                    slice_id=harmonic_slice.slice_id,
                    confidence=0.0,
                    local_key=analysis_key.tonic.name.replace("-", "b"),
                    local_key_mode=analysis_key.mode,
                )
            )
            continue

        winning_candidate = enriched_pools[index][best_indices[index]]
        runner_up_candidate = next(
            (
                candidate
                for pool_index, candidate in enumerate(enriched_pools[index])
                if pool_index != best_indices[index]
            ),
            None,
        )
        confidence = _confidence_from_pool(winning_candidate, enriched_pools[index])
        analyses.append(
            SliceAnalysis(
                slice_id=harmonic_slice.slice_id,
                best_candidate=winning_candidate,
                roman_numeral=winning_candidate.roman_numeral,
                confidence=confidence,
                local_key=analysis_key.tonic.name.replace("-", "b"),
                local_key_mode=analysis_key.mode,
                key_region_id=1,
                modulation_strength=0.0,
                runner_up_roman_numeral=runner_up_candidate.roman_numeral if runner_up_candidate else None,
                runner_up_local_key=analysis_key.tonic.name.replace("-", "b") if runner_up_candidate else None,
                runner_up_local_key_mode=analysis_key.mode if runner_up_candidate else None,
                runner_up_gap=round(abs(winning_candidate.raw_score - runner_up_candidate.raw_score), 4) if runner_up_candidate else None,
                score_breakdown={**winning_candidate.bonuses, **{f"-{name}": -value for name, value in winning_candidate.penalties.items()}},
            )
        )

    return analyses


def _attach_roman(candidate: ChordCandidate, key_name: str) -> ChordCandidate:
    copied = candidate.model_copy(deep=True)
    copied.roman_numeral = candidate_to_roman(candidate, key_name)
    return copied


def _transition_bonus(
    previous_candidate: ChordCandidate,
    current_candidate: ChordCandidate,
    current_slice: HarmonicSlice,
    config: AnalysisConfig,
) -> float:
    decoder_config = config.decoder
    bonus = 0.0

    if _same_harmony(previous_candidate, current_candidate):
        bonus += decoder_config.same_chord_bonus
    else:
        if current_slice.metrical_strength < 0.6:
            bonus -= decoder_config.weak_change_penalty

        motion_key = (previous_candidate.roman_numeral or "", current_candidate.roman_numeral or "")
        bonus += decoder_config.common_progressions.get(motion_key, 0.0)

        root_distance = _root_distance(previous_candidate.root_pc, current_candidate.root_pc)
        if root_distance > 5:
            bonus -= decoder_config.large_root_jump_penalty

    return round(bonus, 4)


def _same_harmony(first: ChordCandidate, second: ChordCandidate) -> bool:
    return (
        first.root_pc == second.root_pc
        and first.quality == second.quality
        and first.seventh_quality == second.seventh_quality
        and first.inversion == second.inversion
    )


def _root_distance(first_pc: int, second_pc: int) -> int:
    semitones = abs(first_pc - second_pc) % 12
    return min(semitones, 12 - semitones)


def _trace_best_path(
    dynamic_scores: list[list[float]],
    backpointers: list[list[int | None]],
) -> list[int | None]:
    best_indices: list[int | None] = [None] * len(dynamic_scores)
    if not dynamic_scores:
        return best_indices

    index = len(dynamic_scores) - 1
    while index >= 0:
        if not dynamic_scores[index]:
            index -= 1
            continue

        segment_end = index
        while index >= 0 and dynamic_scores[index]:
            index -= 1
        segment_start = index + 1

        best_indices[segment_end] = max(
            range(len(dynamic_scores[segment_end])),
            key=lambda idx: dynamic_scores[segment_end][idx],
        )
        for segment_index in range(segment_end, segment_start, -1):
            current_index = best_indices[segment_index]
            if current_index is None or not backpointers[segment_index]:
                continue
            best_indices[segment_index - 1] = backpointers[segment_index][current_index]

    return best_indices


def _confidence_from_pool(winner: ChordCandidate, candidate_pool: list[ChordCandidate]) -> float:
    ordered = sorted(candidate_pool, key=lambda item: item.raw_score, reverse=True)
    if len(ordered) == 1:
        return 0.95

    margin = winner.raw_score - ordered[1].raw_score
    confidence = 0.55 + (margin / 8.0)
    return round(max(0.05, min(0.99, confidence)), 3)
