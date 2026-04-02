from pydantic import BaseModel, Field


class StructuralSegment(BaseModel):
    segment_id: str
    measure_start: int
    beat_start: float | None = None
    measure_end: int
    beat_end: float | None = None
    local_key: str
    key_region_id: int | None = None
    cadence_type: str | None = None
    harmonic_role: str | None = None
    progression_summary: str
    confidence_summary: str
    notable_events: list[str] = Field(default_factory=list)


class StorySegment(BaseModel):
    segment_id: str
    measure_start: int
    measure_end: int
    local_key: str
    title: str
    short_summary: str
    harmonic_role: str
    display_anchor_measure: int
    display_anchor_beat: float | None = None
    word_count: int
    target_staff_index: int = -1
    repeat_on_new_system: bool = False


class GlobalStory(BaseModel):
    title: str | None = None
    global_summary: str
    tonal_plan: list[str] = Field(default_factory=list)
    expressive_arc: str
    story_segments: list[StorySegment] = Field(default_factory=list)


class StoryDraftSegment(BaseModel):
    segment_id: str
    title: str
    short_summary: str
    harmonic_role: str


class StoryDraft(BaseModel):
    title: str | None = None
    global_summary: str
    tonal_plan: list[str] = Field(default_factory=list)
    expressive_arc: str
    story_segments: list[StoryDraftSegment] = Field(default_factory=list)
