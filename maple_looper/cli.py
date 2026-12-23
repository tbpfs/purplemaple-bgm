"""Command-line interface for maple-looper (`cut`, `qa`, `batch`)."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

from .analysis import decode_pcm_f32, estimate_bpm_and_beats, find_best_loop_candidates
from .qa import verify_loop_seam_qa
from .render import TrackMetadata, render_game_ready_assets


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _format_iso8601_duration(sec: float) -> str:
    total = max(1, int(round(sec)))
    mins, rem = divmod(total, 60)
    if mins > 0:
        return f"PT{mins}M{rem}S"
    return f"PT{rem}S"


def process_single_track(
    input_wav: Path,
    out_dir: Path,
    meta: TrackMetadata,
    hint_bpm: float | None = None,
    beats_per_bar: int = 4,
    top_k: int = 5,
    target_lufs: float = -16.0,
) -> tuple[bool, dict[str, Any]]:
    """Run analysis -> render -> QA with automatic fallback across top_k loop candidates."""
    mono = decode_pcm_f32(input_wav, sr=22050, channels=1)
    bpm, phase = estimate_bpm_and_beats(mono, sr=22050, hint_bpm=hint_bpm, beats_per_bar=beats_per_bar)
    # Tag the measured tempo: generated audio can miss the requested one by several BPM
    meta = replace(meta, bpm=int(round(bpm)))
    candidates = find_best_loop_candidates(
        mono,
        sr=22050,
        bpm=bpm,
        beats_per_bar=beats_per_bar,
        top_k=top_k,
        target_sr=48000,
        phase_sec=phase,
    )

    last_report = None
    last_bundle = None
    last_cand = None

    for cand in candidates:
        try:
            bundle = render_game_ready_assets(
                input_path=input_wav,
                candidate=cand,
                out_dir=out_dir,
                metadata=meta,
                target_lufs=target_lufs,
            )
            report = verify_loop_seam_qa(
                full_ogg=bundle.full_ogg,
                loop_ogg=bundle.loop_ogg,
                expected_start=bundle.loop_start_sample,
                expected_len=bundle.loop_length_sample,
                expected_license=meta.license_id,
                expected_beats=cand.loop_bars * beats_per_bar,
                beats_per_bar=beats_per_bar,
            )
        except Exception as exc:
            last_report = {"passed": False, "failures": [str(exc)]}
            continue

        last_report = report
        last_bundle = bundle
        last_cand = cand
        if report.passed:
            dur_sec = round(bundle.total_samples / 48000.0, 2)
            record = {
                "id": meta.track_id,
                "bpm": int(round(cand.bpm)),
                "beats_per_bar": beats_per_bar,
                "musical_key": meta.musical_key,
                "sample_rate": 48000,
                "channels": 2,
                "total_samples": bundle.total_samples,
                "duration_sec": dur_sec,
                "duration_iso8601": _format_iso8601_duration(dur_sec),
                "loop_start_sample": bundle.loop_start_sample,
                "loop_length_sample": bundle.loop_length_sample,
                "loop_start_sec": round(bundle.loop_start_sample / 48000.0, 3),
                "loop_duration_sec": round(bundle.loop_length_sample / 48000.0, 3),
                "loop_bars": cand.loop_bars,
                "integrated_lufs": report.integrated_lufs,
                "true_peak_dbtp": report.true_peak_dbtp,
                "seam_step_dbfs": report.seam_step_dbfs,
                "seam_hf_excess_db": report.seam_hf_excess_db,
                "candidate_rank": cand.rank,
                "files": {
                    "preview_ogg_path": f"/previews/{meta.track_id}.ogg",
                    "preview_ogg_bytes": bundle.preview_ogg.stat().st_size,
                    "preview_ogg_sha256": _sha256_file(bundle.preview_ogg),
                    "preview_m4a_path": f"/previews/{meta.track_id}.m4a",
                    "preview_m4a_bytes": bundle.preview_m4a.stat().st_size,
                    "preview_m4a_sha256": _sha256_file(bundle.preview_m4a),
                    "m4a_trim_start_sec": bundle.m4a_trim_start_sec,
                    "m4a_loop_duration_sec": bundle.m4a_loop_duration_sec,
                    "peaks_path": f"/peaks/{meta.track_id}.json",
                    "peaks_sha256": _sha256_file(bundle.peaks_json),
                    "full_ogg_filename": bundle.full_ogg.name,
                    "full_ogg_bytes": bundle.full_ogg.stat().st_size,
                    "full_ogg_sha256": _sha256_file(bundle.full_ogg),
                    "loop_ogg_filename": bundle.loop_ogg.name,
                    "loop_ogg_bytes": bundle.loop_ogg.stat().st_size,
                    "loop_ogg_sha256": _sha256_file(bundle.loop_ogg),
                },
            }
            return True, record

    failures = (
        last_report.failures
        if hasattr(last_report, "failures")
        else (last_report or {}).get("failures", ["No valid candidates"])
    )
    return False, {
        "id": meta.track_id,
        "passed": False,
        "failures": failures,
        "last_candidate_rank": getattr(last_cand, "rank", None),
        "last_lufs": getattr(last_bundle, "integrated_lufs", None),
    }


def _cmd_cut(args: argparse.Namespace) -> int:
    meta = TrackMetadata(
        track_id=args.id,
        title=args.title or args.id,
        license_id=args.license,
        bpm=int(args.bpm or 120),
        musical_key=args.key,
    )
    try:
        ok, info = process_single_track(
            input_wav=Path(args.input),
            out_dir=Path(args.out_dir),
            meta=meta,
            hint_bpm=args.bpm,
            beats_per_bar=args.beats_per_bar,
            top_k=args.top_k,
            target_lufs=args.lufs,
        )
    except FileNotFoundError as exc:
        print(f"[maple-looper] {exc}", file=sys.stderr)
        return 3

    print(json.dumps(info, ensure_ascii=False, indent=2))
    return 0 if ok else 2


def _cmd_qa(args: argparse.Namespace) -> int:
    target = Path(args.target)
    if target.is_file() and target.suffix == ".json":
        draft = json.loads(target.read_text(encoding="utf-8"))
        base = Path(args.work_dir) if args.work_dir else target.parent
        all_ok = True
        for tr in draft.get("tracks", []):
            tid = tr["id"]
            rep = verify_loop_seam_qa(
                full_ogg=base / "tracks" / f"{tid}.ogg",
                loop_ogg=base / "tracks" / f"{tid}-loop.ogg",
                expected_start=int(tr["loop_start_sample"]),
                expected_len=int(tr["loop_length_sample"]),
                expected_license=str(tr["license"]),
                expected_beats=int(tr.get("loop_bars", 0)) * int(tr.get("beats_per_bar", 4)) or None,
                beats_per_bar=int(tr.get("beats_per_bar", 4)),
            )
            status = "PASS" if rep.passed else "FAIL"
            print(f"[{status}] {tid}: {rep.integrated_lufs} LUFS, peak {rep.true_peak_dbtp} dBTP, step {rep.seam_step_dbfs} dBFS, hf +{rep.seam_hf_excess_db} dB")
            if not rep.passed:
                for f in rep.failures:
                    print(f"    - {f}")
                all_ok = False
        return 0 if all_ok else 1

    print("[maple-looper] Provide a lock_draft.json or catalog.lock.json path for qa.", file=sys.stderr)
    return 1


def _cmd_batch(args: argparse.Namespace) -> int:
    specs_data = json.loads(Path(args.specs).read_text(encoding="utf-8"))
    raw_dir = Path(args.raw_dir)
    work_dir = Path(args.work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    published_date = args.date or dt.date.today().isoformat()

    existing_by_id: dict[str, dict[str, Any]] = {}
    if getattr(args, "existing_lock", ""):
        el_path = Path(args.existing_lock)
        if el_path.is_file():
            el_data = json.loads(el_path.read_text(encoding="utf-8"))
            for et in el_data.get("tracks", []):
                existing_by_id[et["id"]] = et

    rendered_tracks: list[dict[str, Any]] = []
    failed_tracks: list[dict[str, Any]] = []

    for spec in specs_data.get("tracks", []):
        tid = spec["id"]
        if tid in existing_by_id and not getattr(args, "force_rerender", False):
            et = existing_by_id[tid]
            files = et.get("files") or {}
            full_p = work_dir / "tracks" / str(files.get("full_ogg_filename", ""))
            loop_p = work_dir / "tracks" / str(files.get("loop_ogg_filename", ""))
            prev_ogg = work_dir / "previews" / f"{tid}.ogg"
            prev_m4a = work_dir / "previews" / f"{tid}.m4a"
            if (
                full_p.is_file()
                and loop_p.is_file()
                and prev_ogg.is_file()
                and prev_m4a.is_file()
                and _sha256_file(full_p) == files.get("full_ogg_sha256")
                and _sha256_file(loop_p) == files.get("loop_ogg_sha256")
            ):
                preserved = dict(et)
                preserved["number"] = int(spec["number"])
                rendered_tracks.append(preserved)
                print(f"[KEEP] #{preserved['number']:02d} {tid} (verified {preserved.get('release_tag', 'existing')})")
                continue

        wav_path = raw_dir / f"{tid}.wav"
        if not wav_path.exists():
            wav_path = raw_dir / f"{tid}.mp3"
        if not wav_path.exists():
            print(f"[SKIP] Missing raw audio for {tid}")
            failed_tracks.append({"id": tid, "failures": ["raw audio missing"]})
            continue

        # Read generated seed if sidecar exists
        seed = spec.get("seed", -1)
        sidecar = wav_path.with_suffix(".json")
        if sidecar.exists():
            try:
                sc = json.loads(sidecar.read_text(encoding="utf-8"))
                seed_val = (sc.get("result") or {}).get("seed_value") or (sc.get("request") or {}).get("seed")
                if seed_val is not None:
                    seed = int(seed_val)
            except Exception:
                pass

        meta = TrackMetadata(
            track_id=tid,
            title=spec.get("title_en", tid),
            license_id=spec["license"],
            bpm=int(spec.get("bpm", 120)),
            musical_key=spec.get("musical_key", "C Major"),
        )
        ok, rec = process_single_track(
            input_wav=wav_path,
            out_dir=work_dir,
            meta=meta,
            hint_bpm=float(spec.get("bpm", 120)),
            beats_per_bar=int(spec.get("time_signature", 4)),
            top_k=args.top_k,
        )
        if not ok:
            print(f"[FAIL] {tid}: {rec.get('failures')}")
            failed_tracks.append(rec)
            continue

        full_rec = {
            **rec,
            "number": int(spec["number"]),
            "pack_id": spec["pack_id"],
            "release_tag": args.release_tag,
            "license": spec["license"],
            "tier": spec["tier"],
            "dialogue_friendly": bool(spec.get("dialogue_friendly", False)),
            "engines": spec.get("engines", ["unity", "godot", "rpgmaker", "renpy", "html5"]),
            "provenance": {
                "model": "ACE-Step-1.5",
                "model_license": "MIT",
                "seed": seed,
                "curation_notes": (
                    "Flagship multi-pass curated anime arrangement + SSM seamless loop engineering + -16 LUFS game mastering"
                    if spec["tier"] == "flagship"
                    else "Local ACE-Step 1.5 instrumental generation + SSM seamless loop engineering + -16 LUFS game mastering"
                ),
                "steam_ai_disclosure_required": True,
            },
            "published_date": published_date,
        }
        rendered_tracks.append(full_rec)
        print(
            f"[PASS] #{full_rec['number']:02d} {tid} | {full_rec['bpm']} BPM | "
            f"{full_rec['loop_bars']} bars | {full_rec['integrated_lufs']} LUFS | "
            f"step {full_rec['seam_step_dbfs']} dBFS | m4a_trim {full_rec['files']['m4a_trim_start_sec']}s"
        )

    draft = {
        "schema_version": "1.0.0",
        "catalog_version": args.release_tag.lstrip("v"),
        "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "site_origin": "https://bgm.ai-purplemaple.com",
        "release_tag": args.release_tag,
        "tracks": sorted(rendered_tracks, key=lambda x: x["number"]),
        "failed_tracks": failed_tracks,
    }
    draft_path = work_dir / "lock_draft.json"
    draft_path.write_text(json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n[maple-looper] Batch complete: {len(rendered_tracks)} passed, {len(failed_tracks)} failed -> {draft_path}")
    return 0 if not failed_tracks else 2


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="maple-looper", description="Beat-synchronous SSM seamless game BGM auto-looper")
    sub = p.add_subparsers(dest="command", required=True)

    p_cut = sub.add_parser("cut", help="Cut and master a single track into game-ready seamless OGG/preview assets")
    p_cut.add_argument("input", help="Input audio path (wav/mp3/flac)")
    p_cut.add_argument("--out-dir", required=True, help="Output work directory")
    p_cut.add_argument("--id", required=True, help="Track slug ID")
    p_cut.add_argument("--title", default="", help="Track title for Vorbis metadata")
    p_cut.add_argument("--bpm", type=float, default=None, help="Hint BPM")
    p_cut.add_argument("--key", default="C Major", help="Musical key")
    p_cut.add_argument("--license", choices=["CC0-1.0", "CC-BY-4.0"], default="CC0-1.0")
    p_cut.add_argument("--beats-per-bar", type=int, default=4)
    p_cut.add_argument("--top-k", type=int, default=5)
    p_cut.add_argument("--lufs", type=float, default=-16.0)
    p_cut.set_defaults(func=_cmd_cut)

    p_qa = sub.add_parser("qa", help="Verify rendered OGG assets against a lock_draft.json or catalog.lock.json")
    p_qa.add_argument("target", help="Path to lock_draft.json or catalog.lock.json")
    p_qa.add_argument("--work-dir", default="", help="Base directory containing tracks/")
    p_qa.set_defaults(func=_cmd_qa)

    p_batch = sub.add_parser("batch", help="Batch cut & QA all tracks defined in track_specs.json")
    p_batch.add_argument("--specs", required=True, help="Path to data/track_specs.json")
    p_batch.add_argument("--raw-dir", required=True, help="Directory containing raw generated wav/mp3 files")
    p_batch.add_argument("--work-dir", required=True, help="Output directory for rendered assets and lock_draft.json")
    p_batch.add_argument("--release-tag", default="v1.0.0")
    p_batch.add_argument("--date", default="")
    p_batch.add_argument("--top-k", type=int, default=5)
    p_batch.add_argument("--existing-lock", default="", help="Preserve SHA-verified tracks from an existing catalog.lock.json")
    p_batch.add_argument("--force-rerender", action="store_true", help="Re-render even if present in --existing-lock")
    p_batch.set_defaults(func=_cmd_batch)

    return p


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
