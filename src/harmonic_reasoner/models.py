from pydantic import BaseModel, Field


class NoteEvent(BaseModel):
    pitch_name: str
    midi: int
    pitch_class: int
    onset_qtr: float
    duration_qtr: float
    offset_qtr: float
    measure: int | None = None
    beat: float | None = None
    part: str | None = None
    voice: str | None = None
    tie_status: str | None = None


class HarmonicSlice(BaseModel):
    slice_id: str
    start_qtr: float
    end_qtr: float
    measure: int | None = None
    beat: float | None = None
    metrical_strength: float
    attacked_notes: list[NoteEvent] = Field(default_factory=list)
    sustained_notes: list[NoteEvent] = Field(default_factory=list)
    sounding_notes: list[NoteEvent] = Field(default_factory=list)
    bass_note: NoteEvent | None = None


class ChordCandidate(BaseModel):
    root: str
    root_pc: int
    quality: str
    seventh_quality: str | None = None
    inversion: str
    pitch_classes: list[int]
    matched_notes: list[str] = Field(default_factory=list)
    unmatched_notes: list[str] = Field(default_factory=list)
    raw_score: float = 0.0
    penalties: dict[str, float] = Field(default_factory=dict)
    bonuses: dict[str, float] = Field(default_factory=dict)
    roman_numeral: str | None = None


class SliceAnalysis(BaseModel):
    slice_id: str
    best_candidate: ChordCandidate | None = None
    roman_numeral: str | None = None
    confidence: float
    local_key: str | None = None
    local_key_mode: str | None = None
    key_region_id: int = 0
    key_change: bool = False
    modulation_strength: float | None = None
    runner_up_roman_numeral: str | None = None
    runner_up_local_key: str | None = None
    runner_up_local_key_mode: str | None = None
    runner_up_gap: float | None = None
    score_breakdown: dict[str, float] = Field(default_factory=dict)
    explanation: str | None = None


class KeyRegion(BaseModel):
    region_id: int
    local_key: str
    local_key_mode: str
    start_slice_id: str
    end_slice_id: str
    start_measure: int | None = None
    end_measure: int | None = None
    persistent: bool = True
    modulation_strength: float | None = None


class AnalysisMetadata(BaseModel):
    input_path: str
    title: str | None = None
    composer: str | None = None
    global_key: str
    grid: str
    total_notes: int
    total_slices: int
    decoder_mode: str = "fixed_global"


class AnalysisResult(BaseModel):
    metadata: AnalysisMetadata
    per_slice_results: list[SliceAnalysis]
    global_key: str
    key_regions: list[KeyRegion] = Field(default_factory=list)
    summary_statistics: dict[str, object] = Field(default_factory=dict)
