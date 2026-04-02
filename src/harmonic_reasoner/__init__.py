from pathlib import Path

from harmonic_reasoner.config import AnalysisConfig, DecoderMode
from harmonic_reasoner.decoder import decode_sequence
from harmonic_reasoner.explain import attach_explanations
from harmonic_reasoner.interpretation import export_interpretation, interpret_musicxml
from harmonic_reasoner.story_builder import build_story_musicxml
from harmonic_reasoner.story_export import export_story
from harmonic_reasoner.models import AnalysisMetadata, AnalysisResult
from harmonic_reasoner.joint_decoder import decode_joint_sequence
from harmonic_reasoner.musescore_export import export_musescore_annotations
from harmonic_reasoner.parser import parse_musicxml
from harmonic_reasoner.romanize import infer_global_key, key_to_label
from harmonic_reasoner.scoring import score_candidates
from harmonic_reasoner.slicer import build_slices
from harmonic_reasoner.candidates import generate_candidates
from harmonic_reasoner.utils import build_summary_statistics

__all__ = [
    "AnalysisConfig",
    "AnalysisResult",
    "analyze_musicxml",
    "export_interpretation",
    "export_story",
    "export_musescore_annotations",
    "interpret_musicxml",
    "build_story_musicxml",
]


def analyze_musicxml(
    input_path: str | Path,
    key_name: str | None = None,
    config: AnalysisConfig | None = None,
) -> AnalysisResult:
    active_config = config or AnalysisConfig()
    score, note_events = parse_musicxml(input_path)
    resolved_key = key_name or key_to_label(infer_global_key(score))
    harmonic_slices = build_slices(note_events, active_config.grid)

    candidate_pools = []
    for harmonic_slice in harmonic_slices:
        candidates = generate_candidates(harmonic_slice, active_config.max_candidates_per_slice)
        candidate_pools.append(score_candidates(harmonic_slice, candidates, active_config))

    key_regions = []
    if active_config.decoder_mode == DecoderMode.joint_local:
        analyses, key_regions = decode_joint_sequence(
            harmonic_slices,
            candidate_pools,
            key_name=resolved_key,
            config=active_config,
        )
    else:
        analyses = decode_sequence(
            harmonic_slices,
            candidate_pools,
            key_name=resolved_key,
            config=active_config,
        )

    if active_config.include_explanations:
        analyses = attach_explanations(harmonic_slices, analyses)

    metadata = AnalysisMetadata(
        input_path=str(Path(input_path)),
        title=getattr(score.metadata, "title", None) if score.metadata else None,
        composer=getattr(score.metadata, "composer", None) if score.metadata else None,
        global_key=resolved_key,
        grid=active_config.grid.value,
        total_notes=len(note_events),
        total_slices=len(harmonic_slices),
        decoder_mode=active_config.decoder_mode.value,
    )
    summary_statistics = build_summary_statistics(analyses, key_regions)

    return AnalysisResult(
        metadata=metadata,
        per_slice_results=analyses,
        global_key=resolved_key,
        key_regions=key_regions,
        summary_statistics=summary_statistics,
    )
