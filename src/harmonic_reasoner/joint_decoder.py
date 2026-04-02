from dataclasses import dataclass

from music21 import key as music21_key

from harmonic_reasoner.config import AnalysisConfig
from harmonic_reasoner.key_candidates import key_signature_distance, propose_key_candidates, related_keys
from harmonic_reasoner.key_scoring import EmissionScore, score_joint_emission, window_key_prior_score
from harmonic_reasoner.models import ChordCandidate, HarmonicSlice, SliceAnalysis
from harmonic_reasoner.modulation import postprocess_modulations
from harmonic_reasoner.romanize import analyze_candidate_in_key, key_to_label, parse_global_key


@dataclass
class JointPathState:
    key_obj: music21_key.Key
    candidate: ChordCandidate
    roman_numeral: str | None
    emission: EmissionScore
    total_score: float
    backpointer: int | None
    key_run_length: int


def decode_joint_sequence(
    slices: list[HarmonicSlice],
    candidate_pools: list[list[ChordCandidate]],
    key_name: str,
    config: AnalysisConfig,
) -> tuple[list[SliceAnalysis], list]:
    if not slices:
        return [], []
    _EMISSION_CACHE.clear()

    global_key = parse_global_key(key_name)
    top_chords = [candidate_pool[: config.joint_decoder.top_chords_per_slice] for candidate_pool in candidate_pools]
    analyses: list[SliceAnalysis] = [
        SliceAnalysis(slice_id=harmonic_slice.slice_id, confidence=0.0)
        for harmonic_slice in slices
    ]

    all_states: list[list[JointPathState]] = [[] for _ in slices]
    segment_start = 0
    while segment_start < len(slices):
        while segment_start < len(slices) and not top_chords[segment_start]:
            segment_start += 1
        if segment_start >= len(slices):
            break

        segment_end = segment_start
        while segment_end < len(slices) and top_chords[segment_end]:
            segment_end += 1

        segment_states = _decode_segment(
            slices[segment_start:segment_end],
            top_chords[segment_start:segment_end],
            global_key,
            config,
        )
        for offset, state in enumerate(segment_states):
            all_states[segment_start + offset] = state
            if not state:
                continue
            best_state = state[0]
            runner_up_state = next(
                (
                    alternative
                    for alternative in state[1:]
                    if (
                        alternative.roman_numeral != best_state.roman_numeral
                        or alternative.key_obj.tonic.name != best_state.key_obj.tonic.name
                        or alternative.key_obj.mode != best_state.key_obj.mode
                    )
                ),
                None,
            )
            analyses[segment_start + offset] = SliceAnalysis(
                slice_id=slices[segment_start + offset].slice_id,
                best_candidate=best_state.candidate,
                roman_numeral=best_state.roman_numeral,
                confidence=_confidence_from_states(best_state, state),
                local_key=best_state.key_obj.tonic.name.replace("-", "b"),
                local_key_mode=best_state.key_obj.mode,
                modulation_strength=round(best_state.emission.total - best_state.candidate.raw_score, 3),
                runner_up_roman_numeral=runner_up_state.roman_numeral if runner_up_state else None,
                runner_up_local_key=runner_up_state.key_obj.tonic.name.replace("-", "b") if runner_up_state else None,
                runner_up_local_key_mode=runner_up_state.key_obj.mode if runner_up_state else None,
                runner_up_gap=round(abs(best_state.total_score - runner_up_state.total_score), 4) if runner_up_state else None,
                score_breakdown=best_state.emission.breakdown,
            )
        segment_start = segment_end

    adjusted, key_regions = postprocess_modulations(slices, analyses, config.joint_decoder)
    for analysis in adjusted:
        if not analysis.local_key:
            analysis.local_key = global_key.tonic.name.replace("-", "b")
            analysis.local_key_mode = global_key.mode
    return adjusted, key_regions


def _decode_segment(
    slices: list[HarmonicSlice],
    candidate_pools: list[list[ChordCandidate]],
    global_key: music21_key.Key,
    config: AnalysisConfig,
) -> list[list[JointPathState]]:
    beam_per_slice: list[list[JointPathState]] = []
    window_cache: dict[tuple[int, str, str], float] = {}

    for slice_index, (harmonic_slice, candidates) in enumerate(zip(slices, candidate_pools)):
        if slice_index == 0:
            previous_states: list[JointPathState] = []
            candidate_keys = propose_key_candidates(
                global_key=global_key,
                previous_keys=[],
                window_prior_keys=_top_window_prior_keys(slices, slice_index, global_key, config, window_cache),
                config=config.joint_decoder,
            )
        else:
            previous_states = beam_per_slice[slice_index - 1]
            candidate_keys = propose_key_candidates(
                global_key=global_key,
                previous_keys=[state.key_obj for state in previous_states],
                window_prior_keys=_top_window_prior_keys(slices, slice_index, global_key, config, window_cache),
                config=config.joint_decoder,
            )

        best_by_signature: dict[tuple[str, str, int, str, str | None, str], JointPathState] = {}
        for key_obj in candidate_keys:
            for candidate in candidates:
                emission = _emission_for_state(
                    slice_index,
                    harmonic_slice,
                    candidate,
                    key_obj,
                    slices,
                    config,
                    window_cache,
                )
                if slice_index == 0 or not previous_states:
                    state = JointPathState(
                        key_obj=key_obj,
                        candidate=candidate.model_copy(deep=True),
                        roman_numeral=emission.roman_analysis.figure,
                        emission=emission,
                        total_score=emission.total + (0.75 if _same_key(key_obj, global_key) else 0.0),
                        backpointer=None,
                        key_run_length=1,
                    )
                    _store_state(best_by_signature, state)
                    continue

                previous_key_scores = {
                    key_to_label(previous_state.key_obj): _emission_for_state(
                        slice_index,
                        harmonic_slice,
                        candidate,
                        previous_state.key_obj,
                        slices,
                        config,
                        window_cache,
                    ).total
                    for previous_state in previous_states
                }
                for previous_index, previous_state in enumerate(previous_states):
                    transition_score, next_run_length = _transition_score(
                        previous_state,
                        key_obj,
                        emission.roman_analysis.figure,
                        candidate,
                        previous_key_scores.get(key_to_label(previous_state.key_obj)),
                        config,
                    )
                    state = JointPathState(
                        key_obj=key_obj,
                        candidate=candidate.model_copy(deep=True),
                        roman_numeral=emission.roman_analysis.figure,
                        emission=emission,
                        total_score=previous_state.total_score + emission.total + transition_score,
                        backpointer=previous_index,
                        key_run_length=next_run_length,
                    )
                    _store_state(best_by_signature, state)

        ranked_states = sorted(best_by_signature.values(), key=lambda state: state.total_score, reverse=True)
        beam_per_slice.append(ranked_states[: config.joint_decoder.beam_size])

    best_path = _backtrack_segment(beam_per_slice)
    if not best_path:
        return [[] for _ in slices]

    finalized: list[list[JointPathState]] = []
    for slice_index, beam in enumerate(beam_per_slice):
        if slice_index < len(best_path):
            winning_state = best_path[slice_index]
            alternatives = [winning_state, *[state for state in beam if state is not winning_state]]
            finalized.append(alternatives)
        else:
            finalized.append(beam)
    return finalized


def _emission_for_state(
    slice_index: int,
    harmonic_slice: HarmonicSlice,
    candidate: ChordCandidate,
    key_obj: music21_key.Key,
    slices: list[HarmonicSlice],
    config: AnalysisConfig,
    window_cache: dict[tuple[int, str, str], float],
) -> EmissionScore:
    cache_key = (slice_index, key_obj.tonic.name, key_obj.mode, candidate.root_pc, candidate.quality, candidate.seventh_quality or "", candidate.inversion)
    if cache_key in _EMISSION_CACHE:
        return _EMISSION_CACHE[cache_key]

    window_prior = 0.0
    if config.joint_decoder.use_window_key_prior:
        nearby_pcs = _window_pitch_classes(slices, slice_index, config.joint_decoder.local_key_window_radius_slices)
        prior_key = (slice_index, key_obj.tonic.name, key_obj.mode)
        if prior_key not in window_cache:
            window_cache[prior_key] = window_key_prior_score(key_obj, nearby_pcs)
        window_prior = window_cache[prior_key]

    emission = score_joint_emission(harmonic_slice, candidate, key_obj, window_prior, config.joint_decoder)
    _EMISSION_CACHE[cache_key] = emission
    return emission


def _transition_score(
    previous_state: JointPathState,
    current_key: music21_key.Key,
    current_roman: str | None,
    current_candidate: ChordCandidate,
    previous_key_emission: float | None,
    config: AnalysisConfig,
) -> tuple[float, int]:
    joint_config = config.joint_decoder
    score = 0.0
    same_key = _same_key(previous_state.key_obj, current_key)
    next_run_length = previous_state.key_run_length + 1 if same_key else 1

    if same_key:
        score += joint_config.weight_same_key_bonus
    else:
        if _is_related_key(previous_state.key_obj, current_key):
            score -= joint_config.weight_related_key_penalty
        else:
            score -= joint_config.weight_distant_key_penalty
        if previous_state.key_run_length == 1:
            score -= joint_config.weight_key_flip_penalty
        if previous_key_emission is not None and previous_state.emission.total + joint_config.weight_modulation_bonus < previous_key_emission:
            score -= joint_config.weight_tonicization_penalty

    if _same_chord(previous_state.candidate, current_candidate):
        score += config.decoder.same_chord_bonus

    previous_roman_in_current_key = previous_state.roman_numeral or ""
    if not same_key:
        previous_roman_in_current_key = analyze_candidate_in_key(previous_state.candidate, current_key).figure or ""

    motion_key = (previous_roman_in_current_key, current_roman or "")
    if same_key:
        score += config.decoder.common_progressions.get(motion_key, 0.0)
    if motion_key[0].startswith(("V", "viio")) and motion_key[1].startswith(("I", "i")):
        score += joint_config.weight_cadence_bonus
        if not same_key:
            score += joint_config.modulation_cadence_bonus

    root_distance = abs(previous_state.candidate.root_pc - current_candidate.root_pc) % 12
    root_distance = min(root_distance, 12 - root_distance)
    if root_distance > 5:
        score -= config.decoder.large_root_jump_penalty

    return round(score, 4), next_run_length


def _top_window_prior_keys(
    slices: list[HarmonicSlice],
    slice_index: int,
    global_key: music21_key.Key,
    config: AnalysisConfig,
    window_cache: dict[tuple[int, str, str], float],
) -> list[music21_key.Key]:
    if not config.joint_decoder.use_window_key_prior:
        return [global_key]

    candidate_keys = related_keys(global_key)
    if config.joint_decoder.key_candidate_mode.value == "all_24":
        from harmonic_reasoner.key_candidates import all_24_keys

        candidate_keys = all_24_keys()

    nearby_pcs = _window_pitch_classes(slices, slice_index, config.joint_decoder.local_key_window_radius_slices)
    scored = []
    for key_obj in candidate_keys:
        cache_key = (slice_index, key_obj.tonic.name, key_obj.mode)
        if cache_key not in window_cache:
            window_cache[cache_key] = window_key_prior_score(key_obj, nearby_pcs)
        scored.append((window_cache[cache_key], key_obj))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [key_obj for _, key_obj in scored[: config.joint_decoder.top_keys_per_slice]]


def _window_pitch_classes(
    slices: list[HarmonicSlice],
    center_index: int,
    radius: int,
) -> list[int]:
    pcs: list[int] = []
    for slice_index in range(max(0, center_index - radius), min(len(slices), center_index + radius + 1)):
        pcs.extend(note_event.pitch_class for note_event in slices[slice_index].sounding_notes)
    return pcs


def _same_key(first: music21_key.Key, second: music21_key.Key) -> bool:
    return first.tonic.name == second.tonic.name and first.mode == second.mode


def _is_related_key(first: music21_key.Key, second: music21_key.Key) -> bool:
    return key_signature_distance(first, second) <= 1 or _same_key(first, second)


def _same_chord(first: ChordCandidate, second: ChordCandidate) -> bool:
    return (
        first.root_pc == second.root_pc
        and first.quality == second.quality
        and first.seventh_quality == second.seventh_quality
        and first.inversion == second.inversion
    )


def _store_state(
    best_by_signature: dict[tuple[str, str, int, str, str | None, str], JointPathState],
    state: JointPathState,
) -> None:
    key_signature = (
        state.key_obj.tonic.name,
        state.key_obj.mode,
        state.candidate.root_pc,
        state.candidate.quality,
        state.candidate.seventh_quality,
        state.candidate.inversion,
    )
    existing = best_by_signature.get(key_signature)
    if existing is None or state.total_score > existing.total_score:
        best_by_signature[key_signature] = state


def _backtrack_segment(beam_per_slice: list[list[JointPathState]]) -> list[JointPathState]:
    if not beam_per_slice or not beam_per_slice[-1]:
        return []

    best_path: list[JointPathState] = [beam_per_slice[-1][0]]
    current_state = beam_per_slice[-1][0]
    for slice_index in range(len(beam_per_slice) - 1, 0, -1):
        if current_state.backpointer is None:
            break
        current_state = beam_per_slice[slice_index - 1][current_state.backpointer]
        best_path.append(current_state)
    best_path.reverse()
    return best_path


def _confidence_from_states(winner: JointPathState, states: list[JointPathState]) -> float:
    if len(states) == 1:
        return 0.95
    margin = winner.total_score - states[1].total_score
    confidence = 0.55 + (margin / 10.0)
    return round(max(0.05, min(0.99, confidence)), 3)


_EMISSION_CACHE: dict[tuple[object, ...], EmissionScore] = {}
