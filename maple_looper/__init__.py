"""maple_looper — Beat-synchronous SSM seamless game BGM auto-looper."""

from .analysis import (
    LoopCandidate,
    compute_stft_features,
    decode_pcm_f32,
    estimate_bpm_and_beats,
    find_best_loop_candidates,
)
from .qa import SeamQAReport, verify_loop_seam_qa
from .render import RenderedBundle, TrackMetadata, render_game_ready_assets

__version__ = "1.0.0"

__all__ = [
    "__version__",
    "LoopCandidate",
    "TrackMetadata",
    "RenderedBundle",
    "SeamQAReport",
    "decode_pcm_f32",
    "compute_stft_features",
    "estimate_bpm_and_beats",
    "find_best_loop_candidates",
    "render_game_ready_assets",
    "verify_loop_seam_qa",
]
