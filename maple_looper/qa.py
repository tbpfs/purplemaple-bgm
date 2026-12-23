"""Deterministic audio QA gate for seamless game BGM loops."""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .analysis import decode_pcm_f32, loop_beat_error, require_ffmpeg
from .render import measure_ebur128


@dataclass(frozen=True)
class SeamQAReport:
    passed: bool
    seam_step_dbfs: float
    seam_hf_excess_db: float
    integrated_lufs: float
    true_peak_dbtp: float
    tags_verified: bool
    decode_clean: bool
    failures: list[str]
    beat_error: float | None = None


def _require_ffprobe() -> str:
    exe = shutil.which("ffprobe")
    if not exe:
        raise FileNotFoundError("ffprobe not found in PATH.")
    return exe


def _check_decode_clean(path: Path) -> bool:
    ffmpeg = require_ffmpeg()
    res = subprocess.run(
        [ffmpeg, "-v", "error", "-xerror", "-i", str(path), "-f", "null", "-"],
        capture_output=True,
    )
    return res.returncode == 0 and len(res.stderr.strip()) == 0


def _probe_stream_info(path: Path) -> dict:
    ffprobe = _require_ffprobe()
    res = subprocess.run(
        [ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if res.returncode != 0:
        raise RuntimeError(f"ffprobe failed on {path}: {res.stderr[-300:]}")
    return json.loads(res.stdout)


def _measure_seam_metrics(loop_pcm: np.ndarray, sr: int = 48000) -> tuple[float, float]:
    """Compute (seam_step_dbfs, seam_hf_excess_db) across the loop wrap boundary."""
    # 1. Direct boundary sample step (dBFS)
    step = float(np.max(np.abs(loop_pcm[-1] - loop_pcm[0])))
    seam_step_dbfs = float(20.0 * np.log10(max(step, 1e-6)))

    # 2. > 4 kHz STFT high-frequency transient click detector
    mono = loop_pcm.mean(axis=1) if loop_pcm.ndim == 2 else loop_pcm
    n_fft = 1024
    hop = 256
    freqs = np.fft.rfftfreq(n_fft, d=1.0 / sr)
    hf_mask = freqs >= 4000.0
    hann = np.hanning(n_fft).astype(np.float32)

    def _hf_frame_jumps(sig: np.ndarray) -> np.ndarray:
        if len(sig) < n_fft + hop:
            return np.array([0.0], dtype=np.float32)
        win = np.lib.stride_tricks.sliding_window_view(sig, n_fft)[::hop]
        mag = np.abs(np.fft.rfft(win * hann[None, :], axis=1))[:, hf_mask]
        hf_energy = np.sqrt(np.mean(mag ** 2, axis=1) + 1e-12)
        return np.abs(np.diff(hf_energy))

    # Measure baseline musical transient ceiling (p98 avoids false positives on sparse downbeat percussion like tambourine)
    body = mono[2048:-2048] if len(mono) > 8192 else mono
    body_jumps = _hf_frame_jumps(body)
    baseline = max(float(np.percentile(body_jumps, 98)), 1e-3)

    # Measure jumps directly across the wrap boundary
    wrap_half = min(2048, len(mono) // 2)
    wrap_sig = np.concatenate([mono[-wrap_half:], mono[:wrap_half]])
    wrap_jumps = _hf_frame_jumps(wrap_sig)
    center_idx = len(wrap_jumps) // 2
    seam_zone = wrap_jumps[max(0, center_idx - 2) : min(len(wrap_jumps), center_idx + 3)]
    seam_jump = float(np.max(seam_zone)) if len(seam_zone) else 0.0

    seam_hf_excess_db = float(20.0 * np.log10(max(seam_jump, 1e-6) / baseline))
    return round(seam_step_dbfs, 2), round(seam_hf_excess_db, 2)


def verify_loop_seam_qa(
    full_ogg: Path,
    loop_ogg: Path,
    expected_start: int,
    expected_len: int,
    expected_license: str,
    lufs_min: float = -16.8,
    lufs_max: float = -15.2,
    max_true_peak_dbtp: float = -0.95,
    max_seam_step_dbfs: float = -24.0,
    max_seam_hf_excess_db: float = 6.0,
    expected_beats: int | None = None,
    beats_per_bar: int = 4,
    max_beat_error: float = 0.25,
) -> SeamQAReport:
    """Run full mathematical & metadata verification on rendered OGG assets."""
    failures: list[str] = []

    decode_clean = _check_decode_clean(full_ogg) and _check_decode_clean(loop_ogg)
    if not decode_clean:
        failures.append("ffmpeg -xerror decode verification failed")

    # Verify stream-level metadata (Ogg Vorbis stores VorbisComments in streams[0].tags)
    info = _probe_stream_info(full_ogg)
    streams = info.get("streams") or []
    tags_verified = False
    if not streams:
        failures.append("No audio streams found in full_ogg")
    else:
        st = streams[0]
        if str(st.get("sample_rate")) != "48000":
            failures.append(f"Expected sample_rate 48000, got {st.get('sample_rate')}")
        if int(st.get("channels", 0)) != 2:
            failures.append(f"Expected 2 channels, got {st.get('channels')}")

        merged_tags = {}
        for src in (info.get("format", {}).get("tags") or {}, st.get("tags") or {}):
            for k, v in src.items():
                merged_tags[k.lower()] = str(v)

        got_start = merged_tags.get("loopstart")
        got_len = merged_tags.get("looplength")
        got_artist = merged_tags.get("artist", "")
        got_lic = merged_tags.get("license", "")

        tag_errs = []
        if got_start != str(expected_start):
            tag_errs.append(f"LOOPSTART mismatch: got {got_start}, expected {expected_start}")
        if got_len != str(expected_len):
            tag_errs.append(f"LOOPLENGTH mismatch: got {got_len}, expected {expected_len}")
        if "AI王紫楓" not in got_artist and "Purple Maple" not in got_artist:
            tag_errs.append(f"ARTIST missing brand attribution: {got_artist!r}")
        if got_lic != expected_license:
            tag_errs.append(f"LICENSE mismatch: got {got_lic!r}, expected {expected_license!r}")

        if tag_errs:
            failures.extend(tag_errs)
        else:
            tags_verified = True

    # Verify sample count invariance (truncated cleanly at loop_end, within Vorbis packet tolerance)
    full_pcm = decode_pcm_f32(full_ogg, sr=48000, channels=2)
    loop_pcm = decode_pcm_f32(loop_ogg, sr=48000, channels=2)
    expected_total = expected_start + expected_len
    if abs(len(full_pcm) - expected_total) > 256:
        failures.append(f"full_ogg length drift: {len(full_pcm)} vs expected {expected_total}")
    if abs(len(loop_pcm) - expected_len) > 256:
        failures.append(f"loop_ogg length drift: {len(loop_pcm)} vs expected {expected_len}")

    # Measure seam continuity on decoded loop_ogg
    seam_step_dbfs, seam_hf_excess_db = _measure_seam_metrics(loop_pcm, sr=48000)
    if seam_step_dbfs > max_seam_step_dbfs:
        failures.append(f"Seam amplitude step too high: {seam_step_dbfs} dBFS > {max_seam_step_dbfs}")
    if seam_hf_excess_db > max_seam_hf_excess_db:
        failures.append(f"Seam >4kHz click spike too high: +{seam_hf_excess_db} dB > +{max_seam_hf_excess_db}")

    # Verify the loop lasts a whole number of beats (a clean seam can still trip the groove)
    beat_error = None
    if expected_beats:
        mono_loop = decode_pcm_f32(loop_ogg, sr=22050, channels=1)
        beat_error = loop_beat_error(mono_loop, 22050, expected_beats, beats_per_bar)
        if beat_error is not None and abs(beat_error) > max_beat_error:
            failures.append(f"Loop length off the beat grid: {beat_error:+.2f} beats from {expected_beats}")

    # Verify Integrated Loudness & True Peak
    lufs, peak = measure_ebur128(loop_ogg)
    if not (lufs_min <= lufs <= lufs_max):
        failures.append(f"Loudness out of range: {lufs:.2f} LUFS (expected {lufs_min}..{lufs_max})")
    if peak > max_true_peak_dbtp:
        failures.append(f"True peak exceeds ceiling: {peak:.2f} dBTP > {max_true_peak_dbtp}")

    return SeamQAReport(
        passed=len(failures) == 0,
        seam_step_dbfs=seam_step_dbfs,
        seam_hf_excess_db=seam_hf_excess_db,
        integrated_lufs=round(lufs, 2),
        true_peak_dbtp=round(peak, 2),
        tags_verified=tags_verified,
        decode_clean=decode_clean,
        failures=failures,
        beat_error=beat_error,
    )
