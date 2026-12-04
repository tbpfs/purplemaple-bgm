#!/usr/bin/env python3
"""Batch local BGM generator calling ACE-Step 1.5 REST API (127.0.0.1:8001).

Respects 12GB VRAM guardrails (batch_size=1, checkpoint resume, per-run limit).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


DEFAULT_API_URL = os.getenv("ACESTEP_API_URL", "http://127.0.0.1:8001")
DEFAULT_ACESTEP_HOME = Path(os.getenv("ACESTEP_HOME", r"F:\ACE-Step-1.5"))


def http_json(url: str, method: str = "GET", payload: dict[str, Any] | None = None, timeout: float = 30.0) -> dict[str, Any]:
    headers = {"Accept": "application/json"}
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def download_file(url: str, dest: Path, timeout: float = 120.0) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp, open(dest, "wb") as f:
        shutil.copyfileobj(resp, f)


def check_health(api_url: str) -> bool:
    try:
        res = http_json(f"{api_url.rstrip('/')}/health", timeout=5.0)
        return bool(res)
    except Exception:
        return False


def start_local_acestep(api_url: str, wait_sec: int = 180) -> bool:
    parsed = urllib.parse.urlparse(api_url)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or 8001
    exe = (
        DEFAULT_ACESTEP_HOME / ".venv" / "Scripts" / "acestep-api.exe"
        if sys.platform == "win32"
        else DEFAULT_ACESTEP_HOME / ".venv" / "bin" / "acestep-api"
    )
    if not exe.exists():
        print(f"[ERROR] ACE-Step API binary not found at {exe}", file=sys.stderr)
        return False

    log_dir = DEFAULT_ACESTEP_HOME / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "api_server.log"
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env.setdefault("HF_HOME", str(DEFAULT_ACESTEP_HOME / ".cache" / "huggingface"))

    print(f"[batch_generate] Booting local ACE-Step 1.5 API at {api_url} ...", flush=True)
    cflags = (subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS) if sys.platform == "win32" else 0
    with open(log_file, "a", encoding="utf-8") as lf:
        subprocess.Popen(
            [str(exe), "--host", host, "--port", str(port)],
            cwd=str(DEFAULT_ACESTEP_HOME),
            env=env,
            stdout=lf,
            stderr=subprocess.STDOUT,
            creationflags=cflags,
        )

    deadline = time.time() + wait_sec
    while time.time() < deadline:
        if check_health(api_url):
            print("[batch_generate] ACE-Step API server ready.", flush=True)
            return True
        time.sleep(2.5)
    print(f"[ERROR] Timed out waiting for ACE-Step API ({wait_sec}s).", file=sys.stderr)
    return False


def generate_one(api_url: str, spec: dict[str, Any], out_wav: Path, timeout_sec: int = 360) -> dict[str, Any]:
    seed = int(spec.get("seed", -1))
    payload = {
        "prompt": spec["prompt"],
        "lyrics": "[Instrumental]",
        "vocal_language": "unknown",
        "bpm": int(spec["bpm"]),
        "key_scale": spec["musical_key"],
        "time_signature": str(spec.get("time_signature", "4")),
        "audio_duration": float(spec.get("target_duration_sec", 78.0)),
        "audio_format": "wav",
        "inference_steps": int(spec.get("steps", 8)),
        "batch_size": 1,
        "thinking": True,
        "use_random_seed": seed < 0,
        "seed": seed,
    }
    t0 = time.time()
    resp = http_json(f"{api_url}/release_task", method="POST", payload=payload, timeout=60.0)
    task_id = (resp.get("data") or {}).get("task_id")
    if not task_id:
        raise RuntimeError(f"release_task failed: {resp}")

    deadline = time.time() + timeout_sec
    task_item: dict[str, Any] | None = None
    while time.time() < deadline:
        q = http_json(f"{api_url}/query_result", method="POST", payload={"task_id_list": [task_id]}, timeout=30.0)
        items = q.get("data") or []
        if items:
            task_item = items[0]
            st = task_item.get("status")
            if st == 1:
                break
            if st == 2:
                raise RuntimeError(f"Generation failed for {spec['id']}: {task_item}")
        time.sleep(2.0)
    else:
        raise TimeoutError(f"Timed out waiting for {spec['id']} ({timeout_sec}s)")

    raw_res = task_item.get("result")
    results = json.loads(raw_res) if isinstance(raw_res, str) else (raw_res or [])
    if not results or not results[0].get("file"):
        raise RuntimeError(f"Empty audio result for {spec['id']}: {task_item}")

    entry = results[0]
    rel = entry["file"]
    audio_url = rel if rel.startswith("http") else f"{api_url}{rel}"
    download_file(audio_url, out_wav)

    meta = {
        "track_id": spec["id"],
        "task_id": task_id,
        "elapsed_sec": round(time.time() - t0, 2),
        "request": payload,
        "result": entry,
    }
    out_wav.with_suffix(".json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    p = argparse.ArgumentParser(description="Batch generate raw BGM WAVs via local ACE-Step 1.5")
    p.add_argument("--specs", default="data/track_specs.json")
    p.add_argument("--raw-dir", default="local_masters/raw")
    p.add_argument("--api-url", default=DEFAULT_API_URL)
    p.add_argument("--max-tracks-per-run", type=int, default=30)
    p.add_argument("--ids", default="", help="Comma-separated track IDs to regenerate")
    p.add_argument("--force", action="store_true", help="Overwrite existing raw WAV files")
    p.add_argument("--auto-start", action="store_true", help="Auto-start local acestep-api if stopped")
    args = p.parse_args()

    api_url = args.api_url.rstrip("/")
    if not check_health(api_url):
        if args.auto_start:
            if not start_local_acestep(api_url):
                return 1
        else:
            print(f"[ERROR] ACE-Step API unreachable at {api_url}. Pass --auto-start or start server.", file=sys.stderr)
            return 1

    specs_data = json.loads(Path(args.specs).read_text(encoding="utf-8"))
    raw_dir = Path(args.raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    state_path = raw_dir.parent / "batch_state.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {"completed": {}}

    filter_ids = {s.strip() for s in args.ids.split(",") if s.strip()} if args.ids else None
    done_this_run = 0

    all_specs = specs_data.get("tracks", [])
    total_tracks = len(all_specs)
    for spec in all_specs:
        tid = spec["id"]
        if filter_ids and tid not in filter_ids:
            continue
        out_wav = raw_dir / f"{tid}.wav"
        if out_wav.exists() and not args.force and not filter_ids:
            continue
        if done_this_run >= args.max_tracks_per_run:
            print(f"[STOP] Reached --max-tracks-per-run={args.max_tracks_per_run}. Re-run to continue.", flush=True)
            break

        print(f"[{spec['number']:02d}/{total_tracks}] Generating {tid} ({spec['bpm']} BPM, {spec['musical_key']}, {spec['license']}) ...", flush=True)
        try:
            meta = generate_one(api_url, spec, out_wav)
            size_mb = out_wav.stat().st_size / (1024 * 1024)
            print(f"    -> OK in {meta['elapsed_sec']}s ({size_mb:.1f} MB)", flush=True)
            state["completed"][tid] = {"elapsed_sec": meta["elapsed_sec"], "seed": (meta.get("result") or {}).get("seed_value")}
            state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
            done_this_run += 1
        except Exception as exc:
            print(f"    -> FAILED: {exc}", file=sys.stderr, flush=True)

    print(f"\n[batch_generate] Finished {done_this_run} tracks this run. Remember to stop acestep-api after batching to reclaim VRAM.", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
