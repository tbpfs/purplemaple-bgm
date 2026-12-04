#!/usr/bin/env python3
"""Fetch and SHA-256 verify same-origin preview audio bundles into dist/previews/.

In local dev, prefers local_masters/rendered/previews/ if SHA-256 matches.
On Cloudflare Pages / CI, downloads versioned preview ZIP bundles from GitHub Releases.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import ssl
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path


def _ssl_context() -> ssl.SSLContext:
    try:
        import certifi  # type: ignore

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


REPO_ROOT = Path(__file__).resolve().parent.parent
USER_AGENT = "PurpleMaple-BGM-Builder/1.0 (+https://bgm.ai-purplemaple.com/)"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_all_previews(lock: dict, dest_dir: Path) -> tuple[bool, list[str]]:
    missing_or_bad: list[str] = []
    for tr in lock.get("tracks", []):
        files = tr["files"]
        for path_key, hash_key in (("preview_ogg_path", "preview_ogg_sha256"), ("preview_m4a_path", "preview_m4a_sha256")):
            fname = Path(files[path_key]).name
            p = dest_dir / fname
            if not p.is_file():
                missing_or_bad.append(f"missing:{fname}")
            elif files[hash_key] and not files[hash_key].startswith("mock-") and sha256_file(p) != files[hash_key]:
                missing_or_bad.append(f"sha_mismatch:{fname}")
    return len(missing_or_bad) == 0, missing_or_bad


def main() -> int:
    p = argparse.ArgumentParser(description="Fetch & verify preview audio assets for static site build")
    p.add_argument("--lock", default=str(REPO_ROOT / "data" / "catalog.lock.json"))
    p.add_argument("--local-previews", default=str(REPO_ROOT / "local_masters" / "rendered" / "previews"))
    p.add_argument("--dest", default=str(REPO_ROOT / "dist" / "previews"))
    p.add_argument("--allow-mock", action="store_true", help="Skip remote download in offline CI contract tests")
    args = p.parse_args()

    lock = json.loads(Path(args.lock).read_text(encoding="utf-8"))
    dest_dir = Path(args.dest)
    dest_dir.mkdir(parents=True, exist_ok=True)
    local_dir = Path(args.local_previews)

    # 1. Fast path: local rendered previews match lockfile SHA-256
    if local_dir.is_dir():
        ok_local, _ = verify_all_previews(lock, local_dir)
        if ok_local:
            for tr in lock.get("tracks", []):
                for key in ("preview_ogg_path", "preview_m4a_path"):
                    fname = Path(tr["files"][key]).name
                    shutil.copy2(local_dir / fname, dest_dir / fname)
            print(f"[fetch_previews] Copied verified local previews -> {dest_dir}")
            return 0

    # 2. Already populated dist/previews matches lockfile
    ok_dest, _ = verify_all_previews(lock, dest_dir)
    if ok_dest:
        print(f"[fetch_previews] Existing {dest_dir} already verified.")
        return 0

    if args.allow_mock:
        print("[fetch_previews] --allow-mock enabled; skipping remote bundle download.")
        return 0

    # 3. Download versioned preview bundles from GitHub Releases (Cloudflare Pages CI path)
    base = lock["download_backend"]["github_release_base"].rstrip("/")
    bundles = lock.get("preview_bundles") or []
    if not bundles:
        print("[ERROR] No preview_bundles declared in catalog.lock.json", file=sys.stderr)
        return 1

    with tempfile.TemporaryDirectory() as tmpd:
        for b in bundles:
            url = f"{base}/{b['release_tag']}/{b['zip_filename']}"
            zip_tmp = Path(tmpd) / b["zip_filename"]
            print(f"[fetch_previews] Downloading {url} ...", flush=True)
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=180, context=_ssl_context()) as resp, open(zip_tmp, "wb") as f:
                shutil.copyfileobj(resp, f)
            got_sha = sha256_file(zip_tmp)
            if got_sha != b["zip_sha256"]:
                print(f"[ERROR] Preview bundle SHA-256 mismatch: got {got_sha}, expected {b['zip_sha256']}", file=sys.stderr)
                return 1
            with zipfile.ZipFile(zip_tmp, "r") as zf:
                for member in zf.namelist():
                    if member.endswith((".ogg", ".m4a")) and "/" not in member and "\\" not in member:
                        (dest_dir / member).write_bytes(zf.read(member))

    ok_final, errs = verify_all_previews(lock, dest_dir)
    if not ok_final:
        print(f"[ERROR] Preview verification failed: {errs[:10]}", file=sys.stderr)
        return 1
    print(f"[fetch_previews] Verified all preview assets in {dest_dir}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
