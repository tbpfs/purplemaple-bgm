#!/usr/bin/env python3
"""Idempotent release publisher: genre ZIP packs, preview bundle, GitHub Releases, HF Dataset & lockfile."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parent.parent
GITHUB_REPO = "tbpfs/purplemaple-bgm"
HF_DATASET_REPO = "AI-Purple-maple/purplemaple-anime-game-bgm"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _write_deterministic_zip(zip_path: Path, entries: list[tuple[str, bytes | Path]]) -> None:
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    fixed_dt = (2026, 12, 1, 0, 0, 0)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for arcname, payload in sorted(entries, key=lambda x: x[0]):
            zi = zipfile.ZipInfo(filename=arcname, date_time=fixed_dt)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            if isinstance(payload, Path):
                zf.writestr(zi, payload.read_bytes())
            else:
                zf.writestr(zi, payload)


def _build_pack_readme(pack_id: str, pack_tracks: list[dict[str, Any]]) -> str:
    cc0_list = [t["id"] for t in pack_tracks if t["license"] == "CC0-1.0"]
    ccby_list = [t["id"] for t in pack_tracks if t["license"] == "CC-BY-4.0"]
    lines = [
        f"Purple Maple Anime Game BGM Pack — {pack_id}",
        "Official Hub: https://bgm.ai-purplemaple.com/",
        "Creator: Purple Maple (AI王紫楓 / https://ai-purplemaple.com/)",
        "",
        "=== DUAL-TIER LICENSE STRUCTURE (READ BEFORE USE) ===",
        f"cc0/       ({len(cc0_list)} tracks) -> CC0 1.0 Universal (Public Domain; commercial use with no attribution required).",
        f"cc-by-4.0/ ({len(ccby_list)} tracks) -> CC BY 4.0 Flagship Curated (commercial use; attribution required).",
        "",
        "Recommended / Required Credit Line:",
        "  Music by AI王紫楓 (Purple Maple) — https://bgm.ai-purplemaple.com",
        "",
        "Steam Pre-Generated AI Content Disclosure Template:",
        "  Selected background music tracks were created using the open-source MIT-licensed ACE-Step 1.5",
        "  local model and curated, loop-engineered, and mastered (-16 LUFS) by Purple Maple (AI王紫楓)",
        "  at https://bgm.ai-purplemaple.com under open CC0 1.0 / CC BY 4.0 terms.",
        "",
        "=== TRACK LIST ===",
    ]
    for t in pack_tracks:
        lines.append(
            f"- {t['id']} | {t['license']} | {t['bpm']} BPM | {t['musical_key']} | "
            f"LOOPSTART={t['loop_start_sample']} LOOPLENGTH={t['loop_length_sample']} | {t['integrated_lufs']} LUFS"
        )
    lines.append("")
    lines.append("Need exclusive non-shared music or vocal themes? https://ai-purplemaple.com/music.html")
    return "\n".join(lines) + "\n"


def build_genre_zips(
    packs_order: list[dict[str, Any]],
    tracks: list[dict[str, Any]],
    work_dir: Path,
    zips_dir: Path,
    release_tag: str,
) -> list[dict[str, Any]]:
    by_pack: dict[str, list[dict[str, Any]]] = {}
    for tr in tracks:
        by_pack.setdefault(tr["pack_id"], []).append(tr)

    pack_records: list[dict[str, Any]] = []
    for pinfo in packs_order:
        pid = pinfo["pack_id"]
        order = int(pinfo["order"])
        ptracks = sorted(by_pack.get(pid, []), key=lambda x: x["number"])
        if not ptracks:
            continue
        zip_name = f"pm-bgm-{order:02d}-{pid}-{release_tag}.zip"
        zip_path = zips_dir / zip_name

        entries: list[tuple[str, bytes | Path]] = []
        manifest_items = []
        for t in ptracks:
            sub = "cc0" if t["license"] == "CC0-1.0" else "cc-by-4.0"
            full_p = work_dir / "tracks" / t["files"]["full_ogg_filename"]
            loop_p = work_dir / "tracks" / t["files"]["loop_ogg_filename"]
            entries.append((f"{sub}/{full_p.name}", full_p))
            entries.append((f"{sub}/{loop_p.name}", loop_p))
            manifest_items.append(
                {
                    "id": t["id"],
                    "license": t["license"],
                    "bpm": t["bpm"],
                    "musical_key": t["musical_key"],
                    "loop_start_sample": t["loop_start_sample"],
                    "loop_length_sample": t["loop_length_sample"],
                    "integrated_lufs": t["integrated_lufs"],
                    "full_ogg": f"{sub}/{full_p.name}",
                    "loop_ogg": f"{sub}/{loop_p.name}",
                }
            )
        entries.append(("README_LICENSE.txt", _build_pack_readme(pid, ptracks).encode("utf-8")))
        entries.append(("manifest.json", json.dumps({"pack_id": pid, "release_tag": release_tag, "tracks": manifest_items}, ensure_ascii=False, indent=2).encode("utf-8")))
        _write_deterministic_zip(zip_path, entries)

        pack_records.append(
            {
                "pack_id": pid,
                "order": order,
                "release_tag": release_tag,
                "zip_filename": zip_name,
                "zip_sha256": sha256_file(zip_path),
                "zip_bytes": zip_path.stat().st_size,
                "published_date": ptracks[0]["published_date"],
                "track_ids": [t["id"] for t in ptracks],
            }
        )
    return pack_records


def build_preview_bundle(tracks: list[dict[str, Any]], work_dir: Path, zips_dir: Path, release_tag: str) -> dict[str, Any]:
    zip_name = f"pm-bgm-previews-{release_tag}.zip"
    zip_path = zips_dir / zip_name
    entries: list[tuple[str, bytes | Path]] = []
    for t in tracks:
        ogg_p = work_dir / "previews" / f"{t['id']}.ogg"
        m4a_p = work_dir / "previews" / f"{t['id']}.m4a"
        entries.append((ogg_p.name, ogg_p))
        entries.append((m4a_p.name, m4a_p))
    _write_deterministic_zip(zip_path, entries)
    return {
        "release_tag": release_tag,
        "zip_filename": zip_name,
        "zip_sha256": sha256_file(zip_path),
        "zip_bytes": zip_path.stat().st_size,
    }


def sync_github_release(repo: str, tag: str, asset_paths: list[Path], dry_run: bool = False) -> None:
    if dry_run:
        print(f"[DRY-RUN] Would upload {len(asset_paths)} assets to GitHub Release {repo}@{tag}")
        return
    gh = shutil.which("gh")
    if not gh:
        raise FileNotFoundError("gh CLI not found in PATH.")

    view = subprocess.run([gh, "release", "view", tag, "-R", repo], capture_output=True, text=True)
    if view.returncode != 0:
        notes = (
            f"Purple Maple Anime Game BGM {tag} — Free seamless-loop OGG game audio assets "
            f"(dual-licensed CC0 1.0 & CC BY 4.0). Browse & audition at https://bgm.ai-purplemaple.com/"
        )
        subprocess.run(
            [gh, "release", "create", tag, "-R", repo, "--title", f"Purple Maple Anime Game BGM {tag}", "--notes", notes],
            check=True,
        )

    # Upload in chunks of 12 files for stability
    for i in range(0, len(asset_paths), 12):
        batch = [str(p) for p in asset_paths[i : i + 12]]
        print(f"[GitHub Release] Uploading {i + 1}-{i + len(batch)}/{len(asset_paths)} to {repo}@{tag} ...", flush=True)
        subprocess.run([gh, "release", "upload", tag, *batch, "-R", repo, "--clobber"], check=True)


def _build_hf_dataset_card(hf_repo: str, tracks: list[dict[str, Any]], packs: list[dict[str, Any]]) -> str:
    cc0_n = sum(1 for t in tracks if t.get("license") == "CC0-1.0")
    ccby_n = sum(1 for t in tracks if t.get("license") == "CC-BY-4.0")

    by_pack: dict[str, list[dict[str, Any]]] = {}
    for tr in tracks:
        by_pack.setdefault(str(tr.get("pack_id", "")), []).append(tr)

    pack_rows: list[str] = []
    for pk in sorted(packs, key=lambda x: int(x.get("order", 999))):
        pid = str(pk.get("pack_id") or "")
        ptracks = by_pack.get(pid, [])
        total_n = len(pk.get("track_ids") or ptracks)
        p_cc0 = sum(1 for t in ptracks if t.get("license") == "CC0-1.0")
        p_ccby = sum(1 for t in ptracks if t.get("license") == "CC-BY-4.0")
        pack_url = f"https://bgm.ai-purplemaple.com/packs/{pid}/?utm_source=huggingface&utm_medium=dataset_card"
        pack_rows.append(
            f"| {pk.get('order', '-')} | `{pid}` | {total_n} | {p_cc0} | {p_ccby} | [Audition & Engine Guides]({pack_url}) |"
        )
    pack_table = "\n".join(pack_rows)

    return f"""---
license: cc-by-4.0
task_categories:
  - audio-classification
  - text-to-audio
language:
  - en
  - zh
  - ja
  - ko
tags:
  - game-audio
  - bgm
  - anime
  - seamless-loop
  - jrpg
  - royalty-free
  - cc0
  - cc-by-4.0
  - game-dev
  - indie-game
  - audio-dataset
pretty_name: Purple Maple Anime Game BGM (Seamless Loop Dataset)
---

# Purple Maple Anime Game BGM — Seamless Loop Audio Dataset

Curated by **Purple Maple (AI王紫楓)** — Interactive web audition workbench, 0ms loop verification & 1-click game engine guides at **[bgm.ai-purplemaple.com](https://bgm.ai-purplemaple.com/?utm_source=huggingface&utm_medium=dataset_card)**.

- **Total Tracks**: {len(tracks)} anime-focused seamless-loop game BGM tracks across {len(packs)} genres (`{cc0_n}` CC0 1.0 + `{ccby_n}` CC BY 4.0 Flagship), stored as both full intro+loop and seamless loop-only OGG files (`{len(tracks) * 2}` audio assets).
- **Audio Spec**: 48 kHz Stereo OGG Vorbis, `-16.0 LUFS / <= -1.0 dBTP` game-ready loudness, strict EOF truncation (Godot 4 compatible), and stream-level `LOOPSTART` / `LOOPLENGTH` Vorbis tags (RPG Maker MV/MZ compatible).
- **Open-Source Auto-Looper**: [github.com/tbpfs/purplemaple-bgm](https://github.com/tbpfs/purplemaple-bgm) (`maple-looper` NumPy + FFmpeg CLI).
- **Creator Hub & Vocal Music**: [ai-purplemaple.com](https://ai-purplemaple.com/?utm_source=huggingface&utm_medium=dataset_card) | [Theme Music Hub](https://ai-purplemaple.com/music.html?utm_source=huggingface&utm_medium=dataset_card)

## 10 Genre Packs Index

| # | Pack ID | Tracks | CC0-1.0 | CC BY 4.0 | Web Audition & Engine Setup |
| :--- | :--- | :---: | :---: | :---: | :--- |
{pack_table}

## Quick Start (`datasets`)

```python
from datasets import load_dataset

ds = load_dataset("{hf_repo}", split="train")
sample = ds[0]
print(sample["track_id"], sample["pack_id"], sample["bpm"], sample["musical_key"], sample["license"])
audio = sample["audio"]  # dict with 'array' and 'sampling_rate' (48000 Hz)
```

## Attribution & Dual Licensing
- Tracks marked `CC0-1.0` in `metadata.jsonl` are dedicated to the public domain (commercial & non-commercial use with zero attribution required; optional credit appreciated).
- Tracks marked `CC-BY-4.0` are flagship curated arrangements requiring attribution:
  `Music by AI王紫楓 (Purple Maple) — https://bgm.ai-purplemaple.com`

## More Original Music & Official Channels
Looking for vocal soundtracks, theme playlists, or custom game audio commissions?

- **Official 4-Theme Streaming Hub (`#zen`, `#mecha`, `#dark`, `#kids`)**: [ai-purplemaple.com/music.html](https://ai-purplemaple.com/music.html?utm_source=huggingface&utm_medium=dataset_card)
- **Spotify Artist**: [Purple Maple on Spotify](https://open.spotify.com/artist/7D7CLJoxLhsMos8xI9H2kx) — [Zen](https://open.spotify.com/playlist/4G6iUvgAX41XT8hVeOAN2z) | [Mecha](https://open.spotify.com/playlist/27M5OLKLaaelSPM72QZyxB) | [Dark](https://open.spotify.com/playlist/5Yxl5AAfwgKmiKobigXtWb) | [Kids](https://open.spotify.com/playlist/5zOSRlYTgjr7HFk2GWerNM)
- **Apple Music Artist**: [Purple Maple on Apple Music](https://music.apple.com/tw/artist/purple-maple/1745241062) — [Steel Soul](https://geo.music.apple.com/album/1896261284?app=music) | [Apocrypha Horizon](https://geo.music.apple.com/album/1895208049?app=music) | [Heart Sutra](https://geo.music.apple.com/album/1886285756?app=music) | [Times Table](https://geo.music.apple.com/album/1767019402?app=music)
- **YouTube (`@PurpleMapleAI`)**: [Official Channel](https://www.youtube.com/@PurpleMapleAI) — [Original Mecha](https://www.youtube.com/playlist?list=PLOmJnr4Dmyas) | [Dark Fairy Tale MV](https://www.youtube.com/playlist?list=PLfvISAmY3Hk0) | [Sacred & Zen](https://www.youtube.com/playlist?list=PLaW3552fZviU) | [Kids Learning](https://www.youtube.com/playlist?list=PLJyMNgRtXdTY)
- **Facebook Official Pages**: [Purple Maple (`tbpfs2`)](https://www.facebook.com/tbpfs2/) | [Aily / 白瀬アイリ (`AilyAIAI`)](https://www.facebook.com/AilyAIAI/)

## Citation

```bibtex
@dataset{{purplemaple_anime_game_bgm_2026,
  author       = {{Purple Maple (AI王紫楓)}},
  title        = {{Purple Maple Anime Game BGM (Seamless Loop Dataset)}},
  year         = {{2026}},
  publisher    = {{Hugging Face}},
  url          = {{https://huggingface.co/datasets/{hf_repo}}}
}}
```
"""


def sync_hf_dataset(hf_repo: str, tracks: list[dict[str, Any]], packs: list[dict[str, Any]], work_dir: Path, dry_run: bool = False) -> None:
    staging = work_dir / "hf_staging"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True, exist_ok=True)

    meta_lines = []
    for t in tracks:
        pid = t["pack_id"]
        sub = staging / "audio" / pid
        sub.mkdir(parents=True, exist_ok=True)
        for fname_key in ("full_ogg_filename", "loop_ogg_filename"):
            fname = t["files"][fname_key]
            shutil.copy2(work_dir / "tracks" / fname, sub / fname)
        meta_lines.append(
            json.dumps(
                {
                    "file_name": f"audio/{pid}/{t['files']['full_ogg_filename']}",
                    "loop_only_file": f"audio/{pid}/{t['files']['loop_ogg_filename']}",
                    "track_id": t["id"],
                    "pack_id": pid,
                    "license": t["license"],
                    "tier": t["tier"],
                    "bpm": t["bpm"],
                    "musical_key": t["musical_key"],
                    "loop_start_sample": t["loop_start_sample"],
                    "loop_length_sample": t["loop_length_sample"],
                    "integrated_lufs": t["integrated_lufs"],
                    "dialogue_friendly": t["dialogue_friendly"],
                    "model": t["provenance"]["model"],
                    "attribution": "Music by AI王紫楓 (Purple Maple) — https://bgm.ai-purplemaple.com",
                },
                ensure_ascii=False,
            )
        )

    (staging / "metadata.jsonl").write_text("\n".join(meta_lines) + "\n", encoding="utf-8")
    (staging / "README.md").write_text(_build_hf_dataset_card(hf_repo, tracks, packs), encoding="utf-8")

    if dry_run:
        print(f"[DRY-RUN] Prepared Hugging Face Dataset staging at {staging} ({len(tracks)} tracks)")
        return

    from huggingface_hub import HfApi

    api = HfApi(token=os.getenv("HF_TOKEN") or None)
    api.create_repo(repo_id=hf_repo, repo_type="dataset", exist_ok=True, private=False)
    for attempt in range(1, 4):
        try:
            print(f"[Hugging Face] Uploading dataset folder to {hf_repo} (attempt {attempt}/3) ...", flush=True)
            api.upload_folder(
                folder_path=str(staging),
                repo_id=hf_repo,
                repo_type="dataset",
                commit_message=f"Publish {len(tracks)} seamless-loop anime game BGM tracks",
            )
            return
        except Exception as exc:
            if attempt == 3:
                raise
            wait = 4 * (2 ** (attempt - 1))
            print(f"[Hugging Face] Transient error: {exc}; retrying in {wait}s ...", file=sys.stderr)
            time.sleep(wait)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    p = argparse.ArgumentParser(description="Publish BGM packs & update catalog.lock.json atomically")
    p.add_argument("--draft", default="local_masters/rendered/lock_draft.json")
    p.add_argument("--specs", default="data/track_specs.json")
    p.add_argument("--work-dir", default="local_masters/rendered")
    p.add_argument("--release-tag", default="v1.0.0")
    p.add_argument("--github-repo", default=GITHUB_REPO)
    p.add_argument("--hf-repo", default=HF_DATASET_REPO)
    p.add_argument("--target", default="github,hf", help="Comma-separated targets: local, github, hf")
    p.add_argument("--hf-readme-only", action="store_true", help="Only regenerate and upload Hugging Face README.md from data/catalog.lock.json")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()

    if args.hf_readme_only:
        lock_path = REPO_ROOT / "data" / "catalog.lock.json"
        lock_data = json.loads(lock_path.read_text(encoding="utf-8"))
        tracks = lock_data.get("tracks") or []
        packs = lock_data.get("packs") or []
        readme_md = _build_hf_dataset_card(args.hf_repo, tracks, packs)
        if args.dry_run:
            print(f"[DRY-RUN] Generated HF Dataset README.md for {args.hf_repo} ({len(tracks)} tracks, {len(packs)} packs, {len(readme_md)} chars)")
            print(readme_md[:1200])
            return 0
        from huggingface_hub import HfApi

        api = HfApi(token=os.getenv("HF_TOKEN") or None)
        api.create_repo(repo_id=args.hf_repo, repo_type="dataset", exist_ok=True, private=False)
        for attempt in range(1, 4):
            try:
                print(f"[Hugging Face] Uploading README.md to {args.hf_repo} (attempt {attempt}/3) ...", flush=True)
                api.upload_file(
                    path_or_fileobj=readme_md.encode("utf-8"),
                    path_in_repo="README.md",
                    repo_id=args.hf_repo,
                    repo_type="dataset",
                    commit_message="Enrich Dataset Card with 10-pack index, load_dataset snippet and UTM links",
                )
                print(f"[Hugging Face] Updated https://huggingface.co/datasets/{args.hf_repo}")
                return 0
            except Exception as exc:
                if attempt == 3:
                    raise
                wait = 4 * (2 ** (attempt - 1))
                print(f"[Hugging Face] Transient error: {exc}; retrying in {wait}s ...", file=sys.stderr)
                time.sleep(wait)

    draft = json.loads(Path(args.draft).read_text(encoding="utf-8"))
    specs = json.loads(Path(args.specs).read_text(encoding="utf-8"))
    work_dir = Path(args.work_dir)
    zips_dir = work_dir / "zips"
    tracks = draft.get("tracks") or []
    if not tracks:
        print("[ERROR] lock_draft.json has zero passed tracks.", file=sys.stderr)
        return 1

    packs = build_genre_zips(specs["packs"], tracks, work_dir, zips_dir, args.release_tag)

    lock_path = REPO_ROOT / "data" / "catalog.lock.json"
    prior_bundles: list[dict[str, Any]] = []
    if lock_path.is_file():
        try:
            old_lock = json.loads(lock_path.read_text(encoding="utf-8"))
            prior_bundles = [
                b for b in (old_lock.get("preview_bundles") or [])
                if b.get("release_tag") != args.release_tag
            ]
        except Exception:
            prior_bundles = []

    wave_tracks = [t for t in tracks if t.get("release_tag") == args.release_tag]
    bundle_tracks = wave_tracks if (prior_bundles and wave_tracks) else tracks
    preview_bundle = build_preview_bundle(bundle_tracks, work_dir, zips_dir, args.release_tag)
    all_preview_bundles = [*prior_bundles, preview_bundle]

    targets = {t.strip().lower() for t in args.target.split(",") if t.strip()}

    if "github" in targets:
        assets: list[Path] = []
        upload_tracks = wave_tracks if wave_tracks else tracks
        for t in upload_tracks:
            assets.append(work_dir / "tracks" / t["files"]["full_ogg_filename"])
            assets.append(work_dir / "tracks" / t["files"]["loop_ogg_filename"])
        for pk in packs:
            assets.append(zips_dir / pk["zip_filename"])
        assets.append(zips_dir / preview_bundle["zip_filename"])
        sync_github_release(args.github_repo, args.release_tag, assets, dry_run=args.dry_run)

    if "hf" in targets:
        sync_hf_dataset(args.hf_repo, tracks, packs, work_dir, dry_run=args.dry_run)

    # Sync lightweight peaks JSON into static/peaks/
    peaks_dest = REPO_ROOT / "static" / "peaks"
    peaks_dest.mkdir(parents=True, exist_ok=True)
    for t in tracks:
        src_peak = work_dir / "peaks" / f"{t['id']}.json"
        if src_peak.exists():
            shutil.copy2(src_peak, peaks_dest / src_peak.name)

    lock_payload = {
        "schema_version": "1.0.0",
        "catalog_version": args.release_tag.lstrip("v"),
        "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "site_origin": "https://bgm.ai-purplemaple.com",
        "download_backend": {
            "active_provider": "github-releases",
            "github_release_base": f"https://github.com/{args.github_repo}/releases/download",
            "hf_dataset_repo": args.hf_repo,
            "hf_resolve_base": f"https://huggingface.co/datasets/{args.hf_repo}/resolve/main",
            "r2_backup_base": None,
        },
        "preview_bundles": all_preview_bundles,
        "packs": packs,
        "tracks": tracks,
    }

    tmp_lock = lock_path.with_suffix(".tmp")
    tmp_lock.write_text(json.dumps(lock_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp_lock.replace(lock_path)
    print(f"[publish_assets] Atomically updated {lock_path} ({len(tracks)} tracks, {len(packs)} packs).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
