from pydantic import BaseModel, Field


class InterpretationTone(BaseModel):
    primary_color: str
    secondary_colors: list[str] = Field(default_factory=list)
    affect_keywords: list[str] = Field(default_factory=list)
    tension_level: float = Field(ge=0.0, le=1.0)
    stability_level: float = Field(ge=0.0, le=1.0)


class ChordFunctionComment(BaseModel):
    roman_numeral: str
    function_label: str
    explanation: str
    uncertainty_note: str | None = None


class SecondOpinionComment(BaseModel):
    slice_id: str
    measure: int | None = None
    beat: float | None = None
    local_key: str
    current_roman_numeral: str | None = None
    current_chord_label: str | None = None
    reasonable: bool
    alternative_interpretation: str | None = None
    explanation: str


class SpanInterpretation(BaseModel):
    span_id: str
    measure_start: int
    measure_end: int
    local_key: str
    progression_summary: str
    function_narrative: str
    emotional_narrative: str
    color_profile: InterpretationTone
    harmonic_events: list[ChordFunctionComment] = Field(default_factory=list)
    notable_features: list[str] = Field(default_factory=list)
    ambiguity_flags: list[str] = Field(default_factory=list)
    confidence_summary: str
    score_annotation_text: str | None = None


class CompactSpanInterpretation(BaseModel):
    progression_summary: str
    function_narrative: str
    emotional_narrative: str
    primary_color: str
    affect_keywords: list[str] = Field(default_factory=list)
    tension_level: float = Field(ge=0.0, le=1.0)
    stability_level: float = Field(ge=0.0, le=1.0)
    notable_features: list[str] = Field(default_factory=list)
    ambiguity_flags: list[str] = Field(default_factory=list)
    confidence_summary: str
    score_annotation_text: str


class ScoreAnnotationOnly(BaseModel):
    score_annotation_text: str


class PieceOverview(BaseModel):
    title: str | None = None
    global_summary: str
    expressive_arc: str
    key_regions_summary: list[str] = Field(default_factory=list)
    modulation_summary: str


class PieceInterpretation(BaseModel):
    title: str | None = None
    global_summary: str
    expressive_arc: str
    key_regions_summary: list[str] = Field(default_factory=list)
    modulation_summary: str
    span_interpretations: list[SpanInterpretation] = Field(default_factory=list)
    second_opinions: list[SecondOpinionComment] = Field(default_factory=list)


class SecondOpinionBatch(BaseModel):
    comments: list[SecondOpinionComment] = Field(default_factory=list)


class SpanEventPayload(BaseModel):
    slice_id: str
    measure: int | None = None
    beat: float | None = None
    roman_numeral: str | None = None
    chord_label: str
    confidence: float
    alternatives: list[str] = Field(default_factory=list)
    key_change: bool = False


class InterpretationSpanPayload(BaseModel):
    span_id: str
    measure_start: int
    measure_end: int
    local_key: str
    local_key_mode: str | None = None
    progression: list[SpanEventPayload] = Field(default_factory=list)
    simplified_progression: list[str] = Field(default_factory=list)
    repeated_patterns: list[str] = Field(default_factory=list)
    cadence_markers: list[str] = Field(default_factory=list)
    ambiguity_flags: list[str] = Field(default_factory=list)
    confidence_average: float = 0.0
    confidence_min: float = 0.0
    key_change_in: str | None = None
    key_change_out: str | None = None


class PieceInterpretationRequest(BaseModel):
    title: str | None = None
    composer: str | None = None
    file_name: str
    global_key: str
    decoder_mode: str
    interpretation_mode: str
    key_regions_summary: list[str] = Field(default_factory=list)
    spans: list[InterpretationSpanPayload] = Field(default_factory=list)
    overall_confidence: float = 0.0


class SecondOpinionInput(BaseModel):
    slice_id: str
    measure: int | None = None
    beat: float | None = None
    local_key: str
    note_summary: str
    current_roman_numeral: str | None = None
    current_chord_label: str | None = None
    confidence: float
    alternative_candidates: list[str] = Field(default_factory=list)
    score_breakdown: dict[str, float] = Field(default_factory=dict)
