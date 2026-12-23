"""Beat-synchronous Self-Similarity Matrix (SSM) seamless loop finder.

Zero heavy audio dependencies: relies strictly on NumPy + system FFmpeg.
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

import numpy as np


# Frame step for rhythm analysis (5.8 ms at 22.05 kHz)
ONSET_HOP = 128


@dataclass(frozen=True)
class LoopCandidate:
    bpm: float
    beats_per_bar: int
    loop_bars: int
    loop_start_sample: int
    loop_length_sample: int
    score: float
    rank: int

    @property
    def loop_end_sample(self) -> int:
        return self.loop_start_sample + self.loop_length_sample

    def loop_start_sec(self, sr: int = 48000) -> float:
        return self.loop_start_sample / float(sr)

    def loop_duration_sec(self, sr: int = 48000) -> float:
        return self.loop_length_sample / float(sr)


def require_ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise FileNotFoundError("ffmpeg not found in PATH. Please install FFmpeg.")
    return exe


def decode_pcm_f32(input_path: Path, sr: int = 22050, channels: int = 1) -> np.ndarray:
    """Decode any audio file supported by FFmpeg into float32 PCM in [-1, 1]."""
    ffmpeg = require_ffmpeg()
    cmd = [
        ffmpeg,
        "-v",
        "error",
        "-i",
        str(input_path),
        "-f",
        "f32le",
        "-acodec",
        "pcm_f32le",
        "-ac",
        str(channels),
        "-ar",
        str(sr),
        "pipe:1",
    ]
    res = subprocess.run(cmd, capture_output=True)
    if res.returncode != 0 or not res.stdout:
        err = res.stderr.decode("utf-8", errors="replace")[-400:]
        raise RuntimeError(f"ffmpeg decode failed for {input_path}: {err}")
    raw = np.frombuffer(res.stdout, dtype=np.float32)
    if channels > 1:
        n_frames = len(raw) // channels
        return raw[: n_frames * channels].reshape(n_frames, channels).copy()
    return raw.copy()


def compute_stft_features(
    mono: np.ndarray,
    sr: int = 22050,
    n_fft: int = 2048,
    hop: int = 512,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Compute (chroma[T,12], log_bands[T,8], onset_env[T], rms_env[T])."""
    if len(mono) < n_fft:
        pad = np.zeros(n_fft - len(mono), dtype=np.float32)
        mono = np.concatenate([mono, pad])

    windows = np.lib.stride_tricks.sliding_window_view(mono, n_fft)[::hop]
    hann = np.hanning(n_fft).astype(np.float32)
    spec = np.abs(np.fft.rfft(windows * hann[None, :], axis=1))
    power = spec ** 2

    freqs = np.fft.rfftfreq(n_fft, d=1.0 / sr)
    n_frames = spec.shape[0]

    # 12-bin chromagram (65 Hz - 2600 Hz)
    chroma = np.zeros((n_frames, 12), dtype=np.float32)
    valid = (freqs >= 65.0) & (freqs <= 2600.0)
    if np.any(valid):
        midi = 69.0 + 12.0 * np.log2(freqs[valid] / 440.0)
        pitch_classes = np.mod(np.round(midi).astype(np.int32), 12)
        valid_power = power[:, valid]
        for pc in range(12):
            mask = pitch_classes == pc
            if np.any(mask):
                chroma[:, pc] = valid_power[:, mask].sum(axis=1)
    c_norm = np.linalg.norm(chroma, axis=1, keepdims=True) + 1e-8
    chroma = chroma / c_norm

    # 8 log-spaced frequency bands (40 Hz - min(10000, sr/2))
    hi_hz = min(10000.0, sr * 0.48)
    edges = np.geomspace(40.0, hi_hz, 9)
    log_bands = np.zeros((n_frames, 8), dtype=np.float32)
    for b in range(8):
        b_mask = (freqs >= edges[b]) & (freqs < edges[b + 1])
        if np.any(b_mask):
            log_bands[:, b] = np.log1p(power[:, b_mask].mean(axis=1) * 100.0)

    # Half-wave rectified spectral flux onset envelope
    diff = np.diff(log_bands, axis=0, prepend=log_bands[:1])
    onset_env = np.maximum(diff, 0.0).sum(axis=1)
    onset_max = float(np.max(onset_env)) if len(onset_env) else 0.0
    if onset_max > 1e-8:
        onset_env = onset_env / onset_max

    rms_env = np.sqrt(np.mean(windows ** 2, axis=1) + 1e-12)
    return chroma, log_bands, onset_env, rms_env


def _onset_autocorrelation(onset_env: np.ndarray, fps: float) -> np.ndarray:
    """Unbiased autocorrelation of the onset envelope, normalized to 1.0 at lag 0."""
    n = len(onset_env)
    # Remove the slow loudness contour (~1 s) so only the rhythm correlates
    width = max(1, min(n, int(round(fps))))
    centered = onset_env - np.convolve(onset_env, np.ones(width) / width, mode="same")
    spec = np.fft.rfft(centered, 2 * n)
    ac = np.fft.irfft(spec * np.conj(spec))[:n] / np.arange(n, 0, -1)
    return ac / max(float(ac[0]), 1e-12)


def _measure_tempo(
    onset_env: np.ndarray,
    fps: float,
    hint_bpm: float | None,
    beats_per_bar: int,
) -> tuple[float, float]:
    """Return (bpm, confidence) from onset self-similarity over many bars.

    One beat is only a few analysis frames long, so its lag alone cannot resolve the
    tempo: at 156 BPM a 23 ms frame is a 6 % step, which moved 16-bar loops by over a
    beat. The same rounding spread over 16 bars is well below 0.1 %.
    """
    n = len(onset_env)
    ac = _onset_autocorrelation(onset_env, fps)
    if hint_bpm and hint_bpm > 30:
        # Generated tracks drift up to ~8 % from the tempo they were asked for
        center, span = float(hint_bpm), 0.10
    else:
        min_lag = max(1, int(round(fps * 60.0 / 185.0)))
        max_lag = min(n - 1, int(round(fps * 60.0 / 72.0)))
        if max_lag <= min_lag:
            return 120.0, 0.0
        center = 60.0 * fps / float(min_lag + int(np.argmax(ac[min_lag : max_lag + 1])))
        span = 0.04

    # Lags past 60 % of the audio average too little overlap to be trusted
    max_beats = 0.6 * n / fps * center / 60.0
    lag_beats = [bars * beats_per_bar for bars in (1, 2, 4, 8, 12, 16) if bars * beats_per_bar <= max_beats]
    if not lag_beats:
        return center, 0.0
    beats = np.asarray(lag_beats, dtype=np.float64)

    # Step the search so the longest lag moves by half a frame, or sharp onsets are skipped over
    step = 0.5 / (beats[-1] * 60.0 * fps / center)
    grid = center * np.arange(1.0 - span, 1.0 + span, step)
    lags = beats[None, :] * 60.0 * fps / grid[:, None]
    scores = np.interp(lags, np.arange(n), ac).mean(axis=1)
    top = int(np.argmax(scores))
    return round(float(grid[top]), 3), float(scores[top])


def estimate_bpm_and_beats(
    mono: np.ndarray,
    sr: int = 22050,
    hint_bpm: float | None = None,
    beats_per_bar: int = 4,
    hop: int = ONSET_HOP,
) -> tuple[float, float]:
    """Measure BPM and beat-grid phase offset (in seconds) via long-lag onset autocorrelation."""
    _, _, onset_env, _ = compute_stft_features(mono, sr=sr, hop=hop)
    fps = sr / float(hop)
    n = len(onset_env)
    if n < 32:
        return (float(hint_bpm) if hint_bpm else 120.0, 0.0)
    refined_bpm, _ = _measure_tempo(onset_env, fps, hint_bpm, beats_per_bar)

    # Estimate beat-grid phase maximizing onset energy on beat boundaries
    beat_frames = fps * 60.0 / refined_bpm
    step_count = max(8, int(round(beat_frames)))
    best_phase_frame = 0.0
    best_score = -1.0
    for s in range(step_count):
        offset = s * (beat_frames / step_count)
        positions = np.arange(offset, n - 1, beat_frames)
        idx = np.clip(np.round(positions).astype(np.int32), 0, n - 1)
        score = float(onset_env[idx].mean()) if len(idx) else 0.0
        if score > best_score:
            best_score = score
            best_phase_frame = offset

    phase_sec = best_phase_frame / fps
    return refined_bpm, phase_sec


def loop_beat_error(
    mono_loop: np.ndarray,
    sr: int,
    expected_beats: int,
    beats_per_bar: int = 4,
    min_confidence: float = 0.2,
) -> float | None:
    """Beats by which a loop misses its expected whole-bar length, or None without a clear pulse."""
    _, _, onset_env, _ = compute_stft_features(mono_loop, sr=sr, hop=ONSET_HOP)
    duration = len(mono_loop) / float(sr)
    if duration <= 0.0 or expected_beats <= 0 or len(onset_env) < 32:
        return None
    claimed_bpm = expected_beats * 60.0 / duration
    bpm, confidence = _measure_tempo(onset_env, sr / float(ONSET_HOP), claimed_bpm, beats_per_bar)
    if confidence < min_confidence:
        return None
    return round(duration * bpm / 60.0 - expected_beats, 3)


def _rhythm_match(onset_env: np.ndarray, start: int, end: int, width: int) -> float:
    """Correlation of the onsets that follow loop_start with those that follow loop_end."""
    width = min(width, len(onset_env) - end)
    if width < 16 or start < 0:
        return 0.0
    a = onset_env[start : start + width]
    b = onset_env[end : end + width]
    a = a - a.mean()
    b = b - b.mean()
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-12))


def _slice_mean(arr: np.ndarray, center: int, half_w: int) -> np.ndarray:
    lo = max(0, center - half_w)
    hi = min(len(arr), center + half_w)
    if hi <= lo:
        return arr[min(max(center, 0), len(arr) - 1)]
    return arr[lo:hi].mean(axis=0)


def find_best_loop_candidates(
    mono: np.ndarray,
    sr: int = 22050,
    bpm: float = 120.0,
    beats_per_bar: int = 4,
    candidate_bars: Sequence[int] = (16, 24, 32),
    min_intro_sec: float = 2.0,
    max_intro_sec: float = 16.0,
    top_k: int = 5,
    target_sr: int = 48000,
    hop: int = 512,
    phase_sec: float | None = None,
) -> list[LoopCandidate]:
    """Search bar-aligned seamless loop windows minimizing chroma + spectral + rhythm seam cost."""
    total_dur = len(mono) / float(sr)
    if total_dur < 6.0:
        raise ValueError(f"Audio too short ({total_dur:.2f}s) to extract seamless loop.")

    if phase_sec is None:
        bpm, phase_sec = estimate_bpm_and_beats(mono, sr=sr, hint_bpm=bpm, beats_per_bar=beats_per_bar)

    chroma, log_bands, _, rms_env = compute_stft_features(mono, sr=sr, hop=hop)
    # Normalize log_bands per feature dimension for balanced Euclidean distance
    lb_std = log_bands.std(axis=0, keepdims=True) + 1e-6
    lb_norm = (log_bands - log_bands.mean(axis=0, keepdims=True)) / lb_std

    _, _, onset_env, _ = compute_stft_features(mono, sr=sr, hop=ONSET_HOP)
    onset_fps = sr / float(ONSET_HOP)
    rhythm_width = int(round(4.0 * onset_fps))

    fps = sr / float(hop)
    beat_sec = 60.0 / bpm
    bar_sec = beat_sec * beats_per_bar
    beat_frames = max(2, int(round(beat_sec * fps)))

    # Keep safety margin at start (>=0.5s for 35ms crossfade) and end (avoid raw AI fade-out)
    safe_min_intro = max(0.5, min_intro_sec)
    end_margin = min(1.5, total_dur * 0.08)
    max_end_sec = total_dur - end_margin

    bar_choices = list(candidate_bars)
    if not any(safe_min_intro + b * bar_sec <= max_end_sec for b in bar_choices):
        bar_choices = [12, 8, 4] + bar_choices

    median_rms = float(np.median(rms_env)) + 1e-8
    raw_candidates: list[tuple[float, int, float, float]] = []

    k_start = 0
    while True:
        t_start = phase_sec + k_start * bar_sec
        k_start += 1
        if t_start < safe_min_intro:
            continue
        if t_start > min(max_intro_sec, total_dur * 0.45):
            break

        f_start = int(round(t_start * fps))
        if f_start - beat_frames < 0:
            continue

        for bars in bar_choices:
            loop_dur = bars * bar_sec
            t_end = t_start + loop_dur
            if t_end > max_end_sec:
                continue

            f_end = int(round(t_end * fps))
            if f_end + beat_frames >= len(chroma):
                continue

            # Reject windows whose ending collapses into silence / AI fade-out
            tail_rms = float(rms_env[max(f_start, f_end - beat_frames * 2) : f_end].mean())
            head_rms = float(rms_env[f_start : min(f_end, f_start + beat_frames * 2)].mean())
            if tail_rms < 0.25 * median_rms or head_rms < 0.25 * median_rms:
                continue

            # Compare beat BEFORE loop_start vs beat BEFORE loop_end (incoming context)
            c_pre_s = _slice_mean(chroma, f_start - beat_frames // 2, max(1, beat_frames // 2))
            c_pre_e = _slice_mean(chroma, f_end - beat_frames // 2, max(1, beat_frames // 2))
            b_pre_s = _slice_mean(lb_norm, f_start - beat_frames // 2, max(1, beat_frames // 2))
            b_pre_e = _slice_mean(lb_norm, f_end - beat_frames // 2, max(1, beat_frames // 2))

            # Compare beat AFTER loop_start vs beat AFTER loop_end (outgoing continuation)
            c_post_s = _slice_mean(chroma, f_start + beat_frames // 2, max(1, beat_frames // 2))
            c_post_e = _slice_mean(chroma, f_end + beat_frames // 2, max(1, beat_frames // 2))
            b_post_s = _slice_mean(lb_norm, f_start + beat_frames // 2, max(1, beat_frames // 2))
            b_post_e = _slice_mean(lb_norm, f_end + beat_frames // 2, max(1, beat_frames // 2))

            cos_pre = 1.0 - float(np.dot(c_pre_s, c_pre_e) / (np.linalg.norm(c_pre_s) * np.linalg.norm(c_pre_e) + 1e-8))
            cos_post = 1.0 - float(
                np.dot(c_post_s, c_post_e) / (np.linalg.norm(c_post_s) * np.linalg.norm(c_post_e) + 1e-8)
            )
            spec_dist = 0.5 * (
                float(np.linalg.norm(b_pre_s - b_pre_e)) + float(np.linalg.norm(b_post_s - b_post_e))
            ) / np.sqrt(8.0)

            rms_ratio = abs(np.log((tail_rms + 1e-6) / (head_rms + 1e-6)))
            # Mild preference for richer 24/32-bar loops when seam quality is comparable
            length_bonus = -0.04 if bars >= 24 else (-0.02 if bars >= 16 else 0.05)

            # The groove must carry on across the seam, not only the harmony
            o_start = int(round(t_start * onset_fps))
            rhythm = _rhythm_match(onset_env, o_start, int(round(t_end * onset_fps)), rhythm_width)

            cost = (
                0.45 * (cos_pre + cos_post)
                + 0.35 * spec_dist
                + 0.20 * rms_ratio
                + 0.30 * (1.0 - rhythm)
                + length_bonus
            )
            raw_candidates.append((cost, bars, t_start, loop_dur))

    # Fallback if track is unusually short or quiet at margins
    if not raw_candidates:
        t_start = max(0.5, min(2.0, total_dur * 0.1))
        bars = max(4, int((total_dur - t_start - 0.5) // bar_sec))
        loop_dur = min(bars * bar_sec, total_dur - t_start - 0.2)
        raw_candidates.append((9.9, bars, t_start, loop_dur))

    raw_candidates.sort(key=lambda item: item[0])

    selected: list[LoopCandidate] = []
    min_sep = max(0.75 * bar_sec, 1.0)
    for cost, bars, t_start, loop_dur in raw_candidates:
        start_sample = max(2400, int(round(t_start * target_sr)))
        length_sample = int(round(loop_dur * target_sr))
        # Ensure diversity among top-k candidates
        too_close = any(
            abs(c.loop_start_sec(target_sr) - t_start) < min_sep and c.loop_bars == bars for c in selected
        )
        if too_close:
            continue
        selected.append(
            LoopCandidate(
                bpm=bpm,
                beats_per_bar=beats_per_bar,
                loop_bars=bars,
                loop_start_sample=start_sample,
                loop_length_sample=length_sample,
                score=round(cost, 4),
                rank=len(selected) + 1,
            )
        )
        if len(selected) >= top_k:
            break

    return selected
