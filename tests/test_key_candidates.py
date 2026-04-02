from harmonic_reasoner.config import JointDecoderConfig, KeyCandidateMode
from harmonic_reasoner.key_candidates import all_24_keys, propose_key_candidates, related_keys
from harmonic_reasoner.romanize import parse_global_key


def test_related_keys_include_parallel_relative_and_dominant():
    c_major = parse_global_key("C")
    related = {(key.tonic.name, key.mode) for key in related_keys(c_major)}

    assert ("C", "major") in related
    assert ("C", "minor") in related
    assert ("A", "minor") in related
    assert ("G", "major") in related
    assert ("F", "major") in related


def test_all_24_keys_returns_complete_space():
    keys = all_24_keys()
    assert len(keys) == 24
    assert len({(key.tonic.name, key.mode) for key in keys}) == 24


def test_propose_key_candidates_supports_all_24_mode():
    config = JointDecoderConfig(key_candidate_mode=KeyCandidateMode.all_24, max_key_candidates_per_slice=8)
    candidates = propose_key_candidates(parse_global_key("C"), [], [], config)

    assert len(candidates) == 8
