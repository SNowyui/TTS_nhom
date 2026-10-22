"""First-run model download for the thin ("lite") build.

Brings the app from ~140 MB installed to working, on the user's machine, with
resumable downloads and real progress (the UI polls /api/status while this runs).
"""
from __future__ import annotations

import logging
import threading
import time
from pathlib import Path
from typing import Callable

log = logging.getLogger("vieneu.download")

MAIN_REPO = "pnnbao-ump/VieNeu-TTS-v3-Turbo"
CODEC_REPO = "OpenMOSS-Team/MOSS-Audio-Tokenizer-Nano-ONNX"
ROOT_FILES = ("speaker_encoder.onnx", "denoiser.onnx")


def build_plan(precision: str, target: Path) -> list[tuple[str, str, Path, int]]:
    from huggingface_hub import HfApi

    api = HfApi()
    sub = "onnx_int8" if precision == "int8" else "onnx_update"

    main = api.model_info(MAIN_REPO, files_metadata=True)
    plan: list[tuple[str, str, Path, int]] = []
    for f in main.siblings:
        name = f.rfilename
        if name.startswith(f"{sub}/") or name in ROOT_FILES:
            plan.append((MAIN_REPO, name, target, f.size or 0))

    codec = api.model_info(CODEC_REPO, files_metadata=True)
    for f in codec.siblings:
        plan.append((CODEC_REPO, f.rfilename, target / "codec", f.size or 0))

    missing = [name for _, name, _, _ in plan if name.startswith(f"{sub}/")]
    if not missing:
        raise RuntimeError(f"{MAIN_REPO} has no '{sub}' folder")
    return plan


def _dir_size(path: Path) -> int:
    total = 0
    for f in path.rglob("*"):
        try:
            if f.is_file():
                total += f.stat().st_size
        except OSError:
            pass  # file vanished mid-scan (download rename)
    return total


def ensure_models(
    target: Path,
    precision: str = "fp32",
    progress: Callable[[dict], None] | None = None,
) -> Path:
    """Download the model bundle into `target` unless it is already complete."""
    from huggingface_hub import hf_hub_download

    if (target / "onnx_update" / "config.json").is_file() and (target / "codec").is_dir():
        return target

    target.mkdir(parents=True, exist_ok=True)
    plan = build_plan(precision, target)
    total = sum(size for _, _, _, size in plan)

    stop = threading.Event()

    def monitor() -> None:
        while not stop.wait(0.4):
            if progress:
                progress({"active": True, "done": _dir_size(target), "total": total, "file": "", "error": None})

    thread = threading.Thread(target=monitor, daemon=True)
    thread.start()

    try:
        for repo, name, local_dir, _size in plan:
            if progress:
                progress({"active": True, "done": _dir_size(target), "total": total, "file": name, "error": None})
            hf_hub_download(repo_id=repo, filename=name, local_dir=str(local_dir))
        time.sleep(0.3)
    except Exception as exc:
        log.exception("model download failed")
        if progress:
            progress({"active": False, "done": _dir_size(target), "total": total, "file": "", "error": str(exc)})
        raise
    finally:
        stop.set()
        thread.join(timeout=2)

    if progress:
        progress({"active": False, "done": total, "total": total, "file": "", "error": None})
    log.info("model bundle ready: %s (%.0f MB)", target, total / 1e6)
    return target
