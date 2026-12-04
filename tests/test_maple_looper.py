"""Unit tests for maple_looper DSP, Vorbis LOOPSTART tags, truncation invariant & QA click detection."""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None  # type: ignore

HAS_AUDIO_DEPS = np is not None and shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


@unittest.skipUnless(HAS_AUDIO_DEPS, "Requires numpy + ffmpeg + ffprobe")
class TestMapleLooper(unittest.TestCase):
    def _write_synthetic_bgm(self, wav_path: Path, bpm: float = 120.0, duration_sec: float = 42.0, sr: int = 48000) -> None:
        """Create a deterministic 4-bar periodic anime-chord synth loop with rhythmic pulses."""
        n = int(round(duration_sec * sr))
        t = np.arange(n, dtype=np.float32) / float(sr)
        beat_sec = 60.0 / bpm
        bar_sec = 4.0 * beat_sec

        # 4-bar chord progression (Am - F - C - G) repeating seamlessly every 4 bars
        roots = [220.0, 174.61, 261.63, 196.0]
        bar_idx = (np.floor(t / bar_sec).astype(np.int32)) % 4
        f0 = np.array([roots[i] for i in bar_idx], dtype=np.float32)
        phase1 = np.cumsum(2.0 * np.pi * f0 / sr)
        phase2 = np.cumsum(2.0 * np.pi * (f0 * 1.5) / sr)

        # Beat pulse envelope (strong beat grid for autocorrelation)
        beat_pos = (t % beat_sec) / beat_sec
        pulse = 0.55 + 0.45 * np.exp(-beat_pos * 7.0)

        left = 0.28 * pulse * (np.sin(phase1) + 0.45 * np.sin(phase2))
        right = 0.28 * pulse * (np.sin(phase1 + 0.12) + 0.45 * np.sin(phase2 - 0.08))
        stereo = np.stack([left, right], axis=1).astype(np.float32)

        subprocess.run(
            [
                shutil.which("ffmpeg"),
                "-y",
                "-v",
                "error",
                "-f",
                "f32le",
                "-ar",
                str(sr),
                "-ac",
                "2",
                "-i",
                "pipe:0",
                "-c:a",
                "pcm_s16le",
                str(wav_path),
            ],
            input=stereo.tobytes(),
            check=True,
        )

    def test_end_to_end_cut_render_and_qa_pass(self) -> None:
        from maple_looper.cli import process_single_track
        from maple_looper.render import TrackMetadata

        with tempfile.TemporaryDirectory() as tmpd:
            tmp = Path(tmpd)
            wav = tmp / "synth.wav"
            self._write_synthetic_bgm(wav, bpm=120.0, duration_sec=44.0)

            meta = TrackMetadata(
                track_id="test-01-synth-loop",
                title="Test Synth Loop",
                license_id="CC-BY-4.0",
                bpm=120,
                musical_key="A Minor",
            )
            ok, rec = process_single_track(wav, tmp / "out", meta, hint_bpm=120.0, beats_per_bar=4, top_k=3)
            self.assertTrue(ok, f"Expected synthetic periodic track to pass QA, got: {rec}")
            # Verify Godot 4 EOF truncation invariant
            self.assertEqual(rec["loop_start_sample"] + rec["loop_length_sample"], rec["total_samples"])
            self.assertGreaterEqual(rec["loop_start_sample"], 1680)
            self.assertLessEqual(abs(rec["integrated_lufs"] - (-16.0)), 0.8)
            self.assertLessEqual(rec["true_peak_dbtp"], -0.95)
            # Verify dual previews & peaks file exist
            self.assertTrue((tmp / "out" / "previews" / "test-01-synth-loop.ogg").is_file())
            self.assertTrue((tmp / "out" / "previews" / "test-01-synth-loop.m4a").is_file())
            peaks = json.loads((tmp / "out" / "peaks" / "test-01-synth-loop.json").read_text(encoding="utf-8"))
            self.assertEqual(len(peaks["peaks"]), 120)

    def test_qa_catches_injected_seam_click(self) -> None:
        from maple_looper.qa import verify_loop_seam_qa
        from maple_looper.render import _encode_pcm_to_file

        with tempfile.TemporaryDirectory() as tmpd:
            tmp = Path(tmpd)
            sr = 48000
            n = 6 * sr
            t = np.arange(n, dtype=np.float32) / float(sr)
            # Smooth audio with a violent step discontinuity right at sample 0 vs sample -1
            sig = 0.2 * np.sin(2 * np.pi * 220.0 * t)
            stereo = np.stack([sig, sig], axis=1).astype(np.float32)
            stereo[:16] = 0.85
            stereo[-16:] = -0.85

            full_ogg = tmp / "bad.ogg"
            loop_ogg = tmp / "bad-loop.ogg"
            tags = {
                "TITLE": "Bad",
                "ARTIST": "AI王紫楓 (Purple Maple)",
                "LICENSE": "CC0-1.0",
                "LOOPSTART": "0",
                "LOOPLENGTH": str(n),
            }
            _encode_pcm_to_file(stereo, full_ogg, sr, ["-c:a", "libvorbis", "-q:a", "6"], tags)
            _encode_pcm_to_file(stereo, loop_ogg, sr, ["-c:a", "libvorbis", "-q:a", "6"], tags)

            rep = verify_loop_seam_qa(full_ogg, loop_ogg, 0, n, "CC0-1.0")
            self.assertFalse(rep.passed, "QA gate MUST reject violent boundary discontinuity")
            self.assertTrue(any("step" in f.lower() or "click" in f.lower() for f in rep.failures))


if __name__ == "__main__":
    unittest.main()
