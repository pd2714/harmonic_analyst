from __future__ import annotations

import os
from typing import TypeVar

from openai import OpenAI

from harmonic_reasoner.config import OpenAIInterpretationConfig
from harmonic_reasoner.llm_models import CompactSpanInterpretation, InterpretationTone, PieceInterpretation, PieceOverview, ScoreAnnotationOnly, SecondOpinionBatch, SpanInterpretation
from harmonic_reasoner.prompting import (
    build_interpretation_system_prompt,
    build_interpretation_user_prompt,
    build_piece_overview_user_prompt,
    build_span_interpretation_user_prompt,
    build_second_opinion_system_prompt,
    build_second_opinion_user_prompt,
)
from harmonic_reasoner.utils import LOGGER

StructuredT = TypeVar("StructuredT")


class OpenAIConfigurationError(RuntimeError):
    pass


class OpenAIInterpretationError(RuntimeError):
    pass


class OpenAIInterpretationClient:
    def __init__(
        self,
        config: OpenAIInterpretationConfig | None = None,
        api_key: str | None = None,
        sdk_client: object | None = None,
    ) -> None:
        self.config = config or OpenAIInterpretationConfig(openai_enabled=True)
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        self._client = sdk_client

        if self._client is None:
            if not self.api_key:
                raise OpenAIConfigurationError(
                    "OPENAI_API_KEY is not set. The symbolic analyzer still works, but the interpretation layer needs an API key."
                )
            self._client = OpenAI(
                api_key=self.api_key,
                timeout=self.config.request_timeout_seconds,
                max_retries=self.config.request_max_retries,
            )

    def interpret_piece(self, payload) -> PieceInterpretation:
        return self.parse_structured(
            schema_model=PieceInterpretation,
            system_prompt=build_interpretation_system_prompt(self.config.interpretation_mode),
            user_prompt=build_interpretation_user_prompt(payload),
        )

    def request_second_opinions(self, items) -> SecondOpinionBatch:
        return self.parse_structured(
            schema_model=SecondOpinionBatch,
            system_prompt=build_second_opinion_system_prompt(),
            user_prompt=build_second_opinion_user_prompt(items),
        )

    def interpret_piece_overview(self, payload) -> PieceOverview:
        return self.parse_structured(
            schema_model=PieceOverview,
            system_prompt=build_interpretation_system_prompt(self.config.interpretation_mode),
            user_prompt=build_piece_overview_user_prompt(payload),
        )

    def interpret_span(self, span_payload) -> SpanInterpretation:
        if self.config.interpretation_mode.value == "concise":
            try:
                compact = self.parse_structured(
                    schema_model=CompactSpanInterpretation,
                    system_prompt=build_interpretation_system_prompt(self.config.interpretation_mode),
                    user_prompt=build_span_interpretation_user_prompt(span_payload),
                )
                return SpanInterpretation(
                    span_id=span_payload.span_id,
                    measure_start=span_payload.measure_start,
                    measure_end=span_payload.measure_end,
                    local_key=f"{span_payload.local_key} {span_payload.local_key_mode}".strip(),
                    progression_summary=compact.progression_summary,
                    function_narrative=compact.function_narrative,
                    emotional_narrative=compact.emotional_narrative,
                    color_profile=InterpretationTone(
                        primary_color=compact.primary_color,
                        secondary_colors=[],
                        affect_keywords=compact.affect_keywords,
                        tension_level=compact.tension_level,
                        stability_level=compact.stability_level,
                    ),
                    harmonic_events=[],
                    notable_features=compact.notable_features,
                    ambiguity_flags=compact.ambiguity_flags,
                    confidence_summary=compact.confidence_summary,
                    score_annotation_text=compact.score_annotation_text,
                )
            except OpenAIInterpretationError:
                fallback = self.parse_structured(
                    schema_model=ScoreAnnotationOnly,
                    system_prompt=build_interpretation_system_prompt(self.config.interpretation_mode),
                    user_prompt=build_span_interpretation_user_prompt(span_payload),
                )
                return SpanInterpretation(
                    span_id=span_payload.span_id,
                    measure_start=span_payload.measure_start,
                    measure_end=span_payload.measure_end,
                    local_key=f"{span_payload.local_key} {span_payload.local_key_mode}".strip(),
                    progression_summary="; ".join(span_payload.simplified_progression),
                    function_narrative=(
                        f"In {span_payload.local_key} {span_payload.local_key_mode}, "
                        f"the span moves through {', '.join(item.roman_numeral or item.chord_label for item in span_payload.progression[:4])}."
                    ),
                    emotional_narrative=fallback.score_annotation_text,
                    color_profile=InterpretationTone(
                        primary_color="neutral",
                        secondary_colors=[],
                        affect_keywords=[],
                        tension_level=0.5,
                        stability_level=0.5,
                    ),
                    harmonic_events=[],
                    notable_features=span_payload.cadence_markers,
                    ambiguity_flags=span_payload.ambiguity_flags,
                    confidence_summary=(
                        f"Average confidence {span_payload.confidence_average:.2f}; "
                        f"minimum {span_payload.confidence_min:.2f}."
                    ),
                    score_annotation_text=fallback.score_annotation_text,
                )

        return self.parse_structured(
            schema_model=SpanInterpretation,
            system_prompt=build_interpretation_system_prompt(self.config.interpretation_mode),
            user_prompt=build_span_interpretation_user_prompt(span_payload),
        )

    def parse_structured(self, schema_model: type[StructuredT], system_prompt: str, user_prompt: str) -> StructuredT:
        if not self.config.use_structured_output:
            raise OpenAIInterpretationError("Plain-text interpretation mode is not implemented for the CLI pipeline.")

        if self.config.debug_openai:
            LOGGER.info("OpenAI system prompt:\n%s", system_prompt)
            LOGGER.info("OpenAI user prompt:\n%s", user_prompt)

        request_kwargs = {
            "model": self.config.openai_model,
            "instructions": system_prompt,
            "input": user_prompt,
            "text_format": schema_model,
            "text": {"verbosity": _verbosity_for_mode(self.config)},
            "temperature": self.config.interpretation_temperature,
            "max_output_tokens": self.config.interpretation_max_output_tokens,
            "timeout": self.config.request_timeout_seconds,
        }

        try:
            response = self._client.responses.parse(**request_kwargs)
        except Exception as exc:
            if _should_retry_without_temperature(exc):
                request_kwargs.pop("temperature", None)
                try:
                    response = self._client.responses.parse(**request_kwargs)
                except Exception as retry_exc:
                    if _should_retry_with_medium_verbosity(retry_exc):
                        request_kwargs["text"] = {"verbosity": "medium"}
                        response = self._client.responses.parse(**request_kwargs)
                    else:
                        raise OpenAIInterpretationError(f"OpenAI interpretation request failed: {retry_exc}") from retry_exc
            elif _should_retry_with_medium_verbosity(exc):
                request_kwargs["text"] = {"verbosity": "medium"}
                response = self._client.responses.parse(**request_kwargs)
            else:
                raise OpenAIInterpretationError(f"OpenAI interpretation request failed: {exc}") from exc

        parsed = getattr(response, "output_parsed", None)
        if parsed is None:
            raise OpenAIInterpretationError("OpenAI returned no structured interpretation payload.")

        if self.config.debug_openai:
            LOGGER.info("OpenAI raw response:\n%s", response.model_dump_json(indent=2))

        return parsed


def _verbosity_for_mode(config: OpenAIInterpretationConfig) -> str:
    if config.interpretation_mode.value == "concise":
        return "low"
    if config.interpretation_mode.value == "section-summary":
        return "low"
    return "medium"


def _should_retry_without_temperature(exc: Exception) -> bool:
    message = str(exc)
    return "Unsupported parameter: 'temperature'" in message or "'temperature' is not supported" in message


def _should_retry_with_medium_verbosity(exc: Exception) -> bool:
    return "text.verbosity" in str(exc) and "Supported values are: 'medium'" in str(exc)
