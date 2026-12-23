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

    @staticmethod
    def _drum_track(bpm: float, duration_sec: float = 45.0, sr: int = 22050) -> "np.ndarray":
        """Kick / snare / hi-hat pattern in 4/4 at an exactly known tempo."""
        rng = np.random.default_rng(7)
        out = rng.normal(0.0, 0.003, int(duration_sec * sr)).astype(np.float32)
        n = int(0.12 * sr)
        t = np.arange(n) / float(sr)
        kick = np.sin(2.0 * np.pi * 60.0 * t) * np.exp(-t * 40.0)
        snare = rng.normal(0.0, 0.5, n) * np.exp(-t * 40.0)
        hat = rng.normal(0.0, 0.12, n) * np.exp(-t * 90.0)
        for i in range(int(duration_sec * bpm / 30.0)):
            pos = int(round(i * 30.0 / bpm * sr))
            hit = (kick, hat, snare, hat)[i % 4]
            seg = out[pos : pos + n]
            seg += 0.5 * hit[: len(seg)]
        return out

    def test_tempo_is_exact_enough_for_long_loops(self) -> None:
        from maple_looper.analysis import estimate_bpm_and_beats, find_best_loop_candidates

        # (true BPM, requested BPM): generated tracks often miss the tempo they were asked for
        for true_bpm, hint in ((82.0, 87.0), (140.0, 140.0), (150.0, 156.0), (156.0, 156.0), (158.0, 158.0)):
            with self.subTest(true_bpm=true_bpm, hint=hint):
                mono = self._drum_track(true_bpm)
                bpm, phase = estimate_bpm_and_beats(mono, sr=22050, hint_bpm=hint)
                self.assertLess(abs(64.0 * true_bpm / bpm - 64.0), 0.05, f"measured {bpm} BPM")
                cand = find_best_loop_candidates(mono, sr=22050, bpm=bpm, phase_sec=phase)[0]
                beats = cand.loop_duration_sec() * true_bpm / 60.0
                self.assertLess(abs(beats - cand.loop_bars * 4), 0.05)

    def test_loop_beat_error_measures_misaligned_loops(self) -> None:
        from maple_looper.analysis import loop_beat_error

        sr = 22050
        mono = self._drum_track(158.0)
        good = mono[2 * sr :][: int(round(64 * 60.0 / 158.0 * sr))]
        short = mono[2 * sr :][: int(round(64 * 60.0 / 161.5 * sr))]
        self.assertLess(abs(loop_beat_error(good, sr, 64)), 0.05)
        self.assertAlmostEqual(loop_beat_error(short, sr, 64), 64 * 158.0 / 161.5 - 64, delta=0.05)

        # Without a pulse there is no beat grid to miss, so the gate must stay out of the way
        noise = np.random.default_rng(3).normal(0.0, 0.1, 30 * sr).astype(np.float32)
        self.assertIsNone(loop_beat_error(noise, sr, 64))

    def test_qa_rejects_clean_seam_off_the_beat_grid(self) -> None:
        from maple_looper.analysis import LoopCandidate
        from maple_looper.qa import verify_loop_seam_qa
        from maple_looper.render import TrackMetadata, _encode_pcm_to_file, render_game_ready_assets

        sr = 48000
        with tempfile.TemporaryDirectory() as tmpd:
            tmp = Path(tmpd)
            mono = self._drum_track(158.0, duration_sec=30.0, sr=sr)
            wav = tmp / "drums.wav"
            _encode_pcm_to_file(np.stack([mono, mono], axis=1), wav, sr, ["-c:a", "pcm_s16le"])
            meta = TrackMetadata(track_id="grid", title="Grid", license_id="CC0-1.0", bpm=158)
            for claimed_bpm, on_grid in ((158.0, True), (161.5, False)):
                with self.subTest(claimed_bpm=claimed_bpm):
                    length = int(round(64 * 60.0 / claimed_bpm * sr))
                    cand = LoopCandidate(claimed_bpm, 4, 16, 2 * sr, length, 0.0, 1)
                    out = render_game_ready_assets(wav, cand, tmp / str(claimed_bpm), meta)
                    rep = verify_loop_seam_qa(out.full_ogg, out.loop_ogg, 2 * sr, length, "CC0-1.0", expected_beats=64)
                    self.assertEqual(any("beat grid" in f for f in rep.failures), not on_grid, rep)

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
