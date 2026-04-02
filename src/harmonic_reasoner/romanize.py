from dataclasses import dataclass

from music21 import chord as music21_chord
from music21 import key as music21_key
from music21 import roman
from music21 import stream

from harmonic_reasoner.models import ChordCandidate


@dataclass(frozen=True)
class RomanAnalysis:
    figure: str | None
    is_diatonic: bool
    is_applied: bool
    is_common_function: bool


def parse_global_key(key_name: str) -> music21_key.Key:
    cleaned = key_name.strip()
    normalized = (
        cleaned.replace("Bb", "B-")
        .replace("Eb", "E-")
        .replace("Ab", "A-")
        .replace("Db", "D-")
        .replace("Gb", "G-")
        .replace("Cb", "C-")
    )

    if normalized.lower().endswith(" minor"):
        tonic = normalized.split()[0]
        return music21_key.Key(tonic, "minor")
    if normalized.lower().endswith(" major"):
        tonic = normalized.split()[0]
        return music21_key.Key(tonic, "major")
    if cleaned.endswith("m") and len(cleaned) <= 3:
        tonic = cleaned[:-1].replace("Bb", "B-")
        return music21_key.Key(tonic, "minor")
    if cleaned and cleaned[0].islower():
        tonic = cleaned[0].upper() + cleaned[1:]
        return music21_key.Key(tonic, "minor")
    return music21_key.Key(normalized, "major")


def candidate_to_roman(candidate: ChordCandidate, key_name: str) -> str | None:
    return analyze_candidate_in_key(candidate, parse_global_key(key_name)).figure


def analyze_candidate_in_key(
    candidate: ChordCandidate,
    analysis_key: music21_key.Key | str,
) -> RomanAnalysis:
    key_object = parse_global_key(analysis_key) if isinstance(analysis_key, str) else analysis_key
    try:
        chord_object = music21_chord.Chord(candidate_pitch_names(candidate))
        roman_numeral = roman.romanNumeralFromChord(chord_object, key_object)
        figure = roman_numeral.figure.replace(" ", "")
        return RomanAnalysis(
            figure=figure,
            is_diatonic=_is_diatonic_figure(figure),
            is_applied="/" in figure,
            is_common_function=_is_common_function(figure),
        )
    except Exception:
        return RomanAnalysis(
            figure=_fallback_roman_label(candidate),
            is_diatonic=False,
            is_applied=False,
            is_common_function=False,
        )


def key_to_label(analysis_key: music21_key.Key | str) -> str:
    key_object = parse_global_key(analysis_key) if isinstance(analysis_key, str) else analysis_key
    tonic = key_object.tonic.name.replace("-", "b")
    return f"{tonic} {key_object.mode}"


def infer_global_key(score: stream.Score) -> music21_key.Key:
    inferred = score.analyze("key")
    if isinstance(inferred, music21_key.Key):
        return inferred
    return music21_key.Key("C", "major")


def candidate_pitch_names(candidate: ChordCandidate) -> list[str]:
    intervals = [0, 4, 7] if candidate.quality == "major" else [0, 3, 7]
    if candidate.quality == "diminished":
        intervals = [0, 3, 6]
    if candidate.quality == "augmented":
        intervals = [0, 4, 8]

    if candidate.seventh_quality == "minor7":
        intervals = [*intervals, 10]
    elif candidate.seventh_quality == "major7":
        intervals = [*intervals, 11]
    elif candidate.seventh_quality == "diminished7":
        intervals = [*intervals, 9]

    root_name = candidate.root.replace("-", "b")
    root_pitch = music21_chord.Chord([f"{root_name}4"]).root()
    return [root_pitch.transpose(interval).nameWithOctave for interval in intervals]


def _is_diatonic_figure(figure: str | None) -> bool:
    if not figure:
        return False
    if "/" in figure:
        return False
    return not any(symbol in figure for symbol in ("#", "b"))


def _is_common_function(figure: str | None) -> bool:
    if not figure:
        return False
    common_prefixes = (
        "I",
        "i",
        "ii",
        "iio",
        "IV",
        "iv",
        "V",
        "v",
        "vi",
        "VI",
        "viio",
    )
    return figure.startswith(common_prefixes)


def _fallback_roman_label(candidate: ChordCandidate) -> str:
    quality_map = {
        "major": "",
        "minor": "m",
        "diminished": "o",
        "augmented": "+",
    }
    seventh_suffix = {
        None: "",
        "minor7": "7",
        "major7": "M7",
        "diminished7": "o7",
    }
    return f"{candidate.root}{quality_map.get(candidate.quality, '')}{seventh_suffix.get(candidate.seventh_quality, '')}"
