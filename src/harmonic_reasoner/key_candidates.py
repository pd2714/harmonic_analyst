from music21 import interval, key as music21_key, pitch

from harmonic_reasoner.config import JointDecoderConfig, KeyCandidateMode


def all_24_keys() -> list[music21_key.Key]:
    tonics = ["C", "C#", "D", "E-", "E", "F", "F#", "G", "A-", "A", "B-", "B"]
    return [music21_key.Key(tonic, mode) for mode in ("major", "minor") for tonic in tonics]


def related_keys(base_key: music21_key.Key) -> list[music21_key.Key]:
    candidates = [
        base_key,
        music21_key.Key(base_key.tonic.name, "minor" if base_key.mode == "major" else "major"),
        _dominant_key(base_key),
        _subdominant_key(base_key),
        _relative_key(base_key),
    ]
    deduped: dict[tuple[str, str], music21_key.Key] = {}
    for candidate in candidates:
        deduped[(candidate.tonic.name, candidate.mode)] = candidate
    return list(deduped.values())


def propose_key_candidates(
    global_key: music21_key.Key,
    previous_keys: list[music21_key.Key],
    window_prior_keys: list[music21_key.Key],
    config: JointDecoderConfig,
) -> list[music21_key.Key]:
    if config.key_candidate_mode == KeyCandidateMode.all_24:
        universe = _rank_keys_by_prior(all_24_keys(), window_prior_keys)
        return universe[: config.max_key_candidates_per_slice]

    key_pool: dict[tuple[str, str], music21_key.Key] = {}
    for key_candidate in [global_key, *window_prior_keys]:
        key_pool[(key_candidate.tonic.name, key_candidate.mode)] = key_candidate
    if previous_keys:
        for previous_key in previous_keys[: config.top_keys_per_slice]:
            for related_key_candidate in related_keys(previous_key):
                key_pool[(related_key_candidate.tonic.name, related_key_candidate.mode)] = related_key_candidate
    else:
        for related_key_candidate in related_keys(global_key):
            key_pool[(related_key_candidate.tonic.name, related_key_candidate.mode)] = related_key_candidate

    ranked = _rank_keys_by_prior(list(key_pool.values()), window_prior_keys)
    return ranked[: config.max_key_candidates_per_slice]


def key_signature_distance(first: music21_key.Key, second: music21_key.Key) -> int:
    return abs(int(first.sharps) - int(second.sharps))


def _rank_keys_by_prior(
    candidates: list[music21_key.Key],
    prior_keys: list[music21_key.Key],
) -> list[music21_key.Key]:
    prior_order = {(candidate.tonic.name, candidate.mode): index for index, candidate in enumerate(prior_keys)}
    return sorted(
        candidates,
        key=lambda candidate: (
            prior_order.get((candidate.tonic.name, candidate.mode), len(prior_keys)),
            candidate.mode != "major",
            candidate.tonic.pitchClass,
        ),
    )


def _dominant_key(base_key: music21_key.Key) -> music21_key.Key:
    tonic = base_key.tonic.transpose(interval.Interval("P5")).name
    return music21_key.Key(tonic, base_key.mode)


def _subdominant_key(base_key: music21_key.Key) -> music21_key.Key:
    tonic = base_key.tonic.transpose(interval.Interval("P4")).name
    return music21_key.Key(tonic, base_key.mode)


def _relative_key(base_key: music21_key.Key) -> music21_key.Key:
    if base_key.mode == "major":
        tonic = base_key.tonic.transpose(interval.Interval("-m3")).name
        return music21_key.Key(tonic, "minor")
    tonic = base_key.tonic.transpose(interval.Interval("m3")).name
    return music21_key.Key(tonic, "major")
