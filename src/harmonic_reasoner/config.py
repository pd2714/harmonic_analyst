from enum import Enum

from pydantic import BaseModel, Field


class SliceGrid(str, Enum):
    beat = "beat"
    half_beat = "half-beat"
    quarter_beat = "quarter-beat"

    @property
    def quarter_length(self) -> float:
        return {
            SliceGrid.beat: 1.0,
            SliceGrid.half_beat: 0.5,
            SliceGrid.quarter_beat: 0.25,
        }[self]


class AnnotationDensity(str, Enum):
    every_slice = "every_slice"
    changes_only = "changes_only"
    strong_beats = "strong_beats"


class DecoderMode(str, Enum):
    fixed_global = "fixed_global"
    joint_local = "joint_local"


class KeyCandidateMode(str, Enum):
    related_only = "related_only"
    all_24 = "all_24"


class InterpretationMode(str, Enum):
    concise = "concise"
    detailed = "detailed"
    section_summary = "section-summary"


class StoryMode(str, Enum):
    rule = "rule"
    openai = "openai"


class StoryDisplayMode(str, Enum):
    segment_start = "segment_start"
    every_system = "every_system"
    json_only = "json_only"


class ScoringWeights(BaseModel):
    note_coverage_score: float = 8.0
    bass_match_bonus: float = 2.5
    chord_tone_attack_bonus: float = 1.5
    sustained_chord_tone_bonus: float = 1.0
    unmatched_note_penalty: float = 1.8
    weak_beat_extra_note_discount: float = 0.55
    short_duration_nonchord_discount: float = 0.5
    root_position_bonus: float = 0.8
    inversion_bonus: float = 0.4
    seventh_completeness_bonus: float = 0.8


class DecoderConfig(BaseModel):
    same_chord_bonus: float = 1.0
    common_motion_bonus: float = 1.5
    large_root_jump_penalty: float = 1.25
    weak_change_penalty: float = 0.35
    common_progressions: dict[tuple[str, str], float] = Field(
        default_factory=lambda: {
            ("ii", "V"): 1.5,
            ("ii6", "V"): 1.5,
            ("IV", "V"): 1.25,
            ("V", "I"): 1.5,
            ("V7", "I"): 1.7,
            ("I", "V6"): 0.8,
            ("I6", "IV"): 0.5,
        }
    )


class JointDecoderConfig(BaseModel):
    key_candidate_mode: KeyCandidateMode = KeyCandidateMode.related_only
    max_key_candidates_per_slice: int = 6
    max_joint_states_per_slice: int = 24
    top_chords_per_slice: int = 4
    top_keys_per_slice: int = 4
    beam_size: int = 24
    use_window_key_prior: bool = True
    local_key_window_radius_slices: int = 2
    weight_key_diatonicity: float = 2.0
    weight_applied_chord_bonus: float = 1.0
    weight_same_key_bonus: float = 1.1
    weight_related_key_penalty: float = 0.4
    weight_distant_key_penalty: float = 1.4
    weight_key_flip_penalty: float = 0.8
    weight_modulation_bonus: float = 1.0
    weight_tonicization_penalty: float = 0.9
    weight_cadence_bonus: float = 1.25
    weight_strong_beat_function_bonus: float = 0.8
    weight_weak_beat_nonstructural_discount: float = 0.45
    modulation_min_persistence_slices: int = 3
    modulation_cadence_bonus: float = 1.0
    tonicization_max_span: int = 2
    sandwiched_key_min_measures_to_keep: float = 2.0
    short_key_region_min_measures_to_keep: float = 1.0
    debug_joint_decoder: bool = False


class AnalysisConfig(BaseModel):
    grid: SliceGrid = SliceGrid.beat
    include_explanations: bool = False
    emit_markdown: bool = True
    max_candidates_per_slice: int = 8
    decoder_mode: DecoderMode = DecoderMode.fixed_global
    scoring: ScoringWeights = Field(default_factory=ScoringWeights)
    decoder: DecoderConfig = Field(default_factory=DecoderConfig)
    joint_decoder: JointDecoderConfig = Field(default_factory=JointDecoderConfig)


class MuseScoreAnnotationConfig(BaseModel):
    show_chord_symbols: bool = True
    show_roman_numerals: bool = True
    show_confidence: bool = False
    show_second_choice_when_close: bool = True
    second_choice_gap_threshold: float = 0.75
    show_key_region_annotations: bool = True
    collapse_repeated_labels: bool = True
    confidence_precision: int = 2
    chord_staff_index: int = 0
    roman_staff_index: int = 0
    roman_placement: str = "above"
    roman_font_size: int = 11
    roman_relative_y: int | None = 8
    roman_default_y: float | None = 24.0
    interpretation_staff_index: int = -1
    confidence_as_small_text: bool = True
    interpretation_font_size: int = 10
    interpretation_placement: str = "below"
    show_interpretation_summaries: bool = False
    interpretation_max_words: int = 30
    interpretation_wrap_words: int = 15
    show_story_summaries: bool = False
    story_staff_index: int = -1
    story_font_size: int = 10
    story_placement: str = "below"
    story_repeat_on_new_system: bool = True
    key_annotation_font_size: int = 10
    key_change_font_size: int = 9
    key_annotation_relative_y: int | None = 72
    key_change_relative_y: int | None = 108
    key_annotation_default_y: float | None = 96.0
    key_change_default_y: float | None = 128.0
    key_change_default_x: float | None = -10.0
    key_change_horizontal_align: str | None = "right"
    key_change_justify: str | None = "right"
    key_annotation_color: str = "#2D6A8A"
    key_change_color: str = "#9A5B44"
    key_annotation_font_style: str = "italic"
    label_when: AnnotationDensity = AnnotationDensity.every_slice


class StoryConfig(BaseModel):
    story_mode: StoryMode = StoryMode.rule
    display_mode: StoryDisplayMode = StoryDisplayMode.segment_start
    fallback_segment_measures: int = 4
    max_segment_measures: int = 8
    min_segment_measures: int = 2
    split_on_key_change: bool = True
    split_on_cadence: bool = True
    split_on_harmonic_rhythm_change: bool = True
    max_story_segment_words: int = 59
    target_staff_index: int = -1
    repeat_on_new_system: bool = False


class OpenAIInterpretationConfig(BaseModel):
    openai_enabled: bool = False
    openai_model: str = "gpt-5-mini"
    interpretation_mode: InterpretationMode = InterpretationMode.detailed
    interpretation_temperature: float = 0.3
    interpretation_max_output_tokens: int = 2200
    use_structured_output: bool = True
    include_alternative_candidates: bool = True
    second_opinion_enabled: bool = False
    span_measures_default: int = 4
    debug_openai: bool = False
    request_timeout_seconds: float = 60.0
    request_max_retries: int = 2
    second_opinion_confidence_threshold: float = 0.62
    max_second_opinion_items: int = 6
