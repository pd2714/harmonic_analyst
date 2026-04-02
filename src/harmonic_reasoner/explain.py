from harmonic_reasoner.models import HarmonicSlice, SliceAnalysis
from harmonic_reasoner.utils import chord_label


def attach_explanations(
    slices: list[HarmonicSlice],
    analyses: list[SliceAnalysis],
    llm_mode: bool = False,
) -> list[SliceAnalysis]:
    explained: list[SliceAnalysis] = []
    slice_lookup = {harmonic_slice.slice_id: harmonic_slice for harmonic_slice in slices}

    for analysis in analyses:
        copied = analysis.model_copy(deep=True)
        harmonic_slice = slice_lookup.get(analysis.slice_id)
        copied.explanation = _explain_rule_based(harmonic_slice, analysis, llm_mode)
        explained.append(copied)

    return explained


def _explain_rule_based(
    harmonic_slice: HarmonicSlice | None,
    analysis: SliceAnalysis,
    llm_mode: bool = False,
) -> str | None:
    if llm_mode:
        return "LLM explanations are not enabled in v1. Use the rule-based explanation path."

    if analysis.best_candidate is None or harmonic_slice is None:
        return None

    candidate = analysis.best_candidate
    present_notes = ", ".join(candidate.matched_notes) or "no clear chord tones"
    bass_note = harmonic_slice.bass_note.pitch_name if harmonic_slice.bass_note else "no bass note"
    extras = ", ".join(candidate.unmatched_notes)
    label = analysis.roman_numeral or chord_label(candidate)
    key_context = (
        f" in {analysis.local_key} {analysis.local_key_mode}"
        if analysis.local_key and analysis.local_key_mode
        else ""
    )

    if extras:
        return (
            f"Chosen {label}{key_context} because {present_notes} are present, bass is {bass_note}, "
            f"and extra note(s) {extras} are treated as likely non-chord tones."
        )
    return f"Chosen {label}{key_context} because {present_notes} are present and the bass is {bass_note}."
