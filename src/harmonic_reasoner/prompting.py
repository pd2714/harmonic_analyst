from __future__ import annotations

import json

from harmonic_reasoner.config import InterpretationMode
from harmonic_reasoner.llm_models import InterpretationSpanPayload, PieceInterpretationRequest, SecondOpinionInput


def build_interpretation_system_prompt(mode: InterpretationMode) -> str:
    mode_guidance = {
        InterpretationMode.concise: "Keep each span summary to 1-3 sentences and stay compact. Also write score_annotation_text as a very short score note under 30 words.",
        InterpretationMode.detailed: "Give a fuller progression narrative with grounded functional and expressive detail.",
        InterpretationMode.section_summary: "Emphasize larger harmonic trajectory and phrase/section-level shape over micro-details.",
    }[mode]
    return (
        "You are an expert tonal harmony analyst and music theorist. "
        "You are given symbolic harmonic analysis already produced by another engine. "
        "Treat that symbolic analysis as the primary evidence rather than recomputing harmony from scratch. "
        "Explain likely harmonic function, local-key behavior, modulation or tonicization, and the expressive effect of the harmonic motion. "
        "Do not invent unsupported claims. "
        "When confidence is low or the analysis is ambiguous, say so explicitly. "
        "Distinguish clearly between harmonic function, local key, modulation, tonicization, and emotional or color interpretation. "
        "Use emotional language as interpretation, not objective fact: phrases such as 'this can sound' or 'this suggests' are appropriate. "
        "Keep musical color language grounded in the actual harmonic events and key motion, not generic poetry. "
        "For each span, populate score_annotation_text as a short practical annotation for the score, suitable to print near the staff. "
        "That text should be concise, readable in notation software, and stay under 30 words. "
        f"{mode_guidance}"
    )


def build_interpretation_user_prompt(payload: PieceInterpretationRequest) -> str:
    return (
        "Explain the harmonic function of this progression in the local key. "
        "Describe the tension and release profile and emotional color grounded in the harmonic motion. "
        "Flag where interpretation is ambiguous because symbolic confidence is low. "
        "Return a structured interpretation that matches the requested schema.\n\n"
        "Input payload:\n"
        f"{payload.model_dump_json(indent=2)}"
    )


def build_piece_overview_user_prompt(payload: PieceInterpretationRequest) -> str:
    slim_payload = {
        "title": payload.title,
        "composer": payload.composer,
        "file_name": payload.file_name,
        "global_key": payload.global_key,
        "decoder_mode": payload.decoder_mode,
        "interpretation_mode": payload.interpretation_mode,
        "key_regions_summary": payload.key_regions_summary,
        "span_count": len(payload.spans),
        "span_ranges": [
            {
                "span_id": span.span_id,
                "measure_start": span.measure_start,
                "measure_end": span.measure_end,
                "local_key": f"{span.local_key} {span.local_key_mode or ''}".strip(),
                "simplified_progression": span.simplified_progression,
                "confidence_average": span.confidence_average,
                "ambiguity_flags": span.ambiguity_flags,
            }
            for span in payload.spans
        ],
    }
    return (
        "Summarize the overall harmonic and expressive trajectory of this piece while respecting the symbolic analysis as primary evidence. "
        "Keep the overview compact and grounded in the supplied key regions and span summaries.\n\n"
        f"Input payload:\n{json.dumps(slim_payload, indent=2)}"
    )


def build_span_interpretation_user_prompt(span: InterpretationSpanPayload) -> str:
    return (
        "Explain this span's harmonic function, local-key behavior, tension and release, and expressive color. "
        "Populate score_annotation_text as a short score-facing annotation under 30 words. "
        "Respect uncertainty notes and avoid unsupported claims.\n\n"
        f"Input payload:\n{span.model_dump_json(indent=2)}"
    )


def build_second_opinion_system_prompt() -> str:
    return (
        "You are an expert tonal harmony analyst reviewing uncertain harmonic labels. "
        "You are not the source of truth for the final labels. "
        "Given the engine's chosen label, note summary, local key, and alternatives, say whether the chosen label seems reasonable, "
        "what a plausible alternative would be if needed, and why. "
        "Keep the explanation short, evidence-based, and explicitly uncertainty-aware."
    )


def build_second_opinion_user_prompt(items: list[SecondOpinionInput]) -> str:
    payload = json.dumps([item.model_dump(mode="json") for item in items], indent=2)
    return (
        "Review these ambiguous harmonic slices. "
        "For each one, assess the current label, mention a plausible alternative only if warranted, "
        "and keep the commentary tied to the local key and note content.\n\n"
        f"Input payload:\n{payload}"
    )
