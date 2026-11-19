"""Model provisioning for the installed app.

The default (thin) install ships no weights: on first launch this fetches them
into ``%LOCALAPPDATA%\\VieNeuTTS\\models\\bundle``, resumably and with real
progress (the UI polls ``/api/status`` while it runs). Nothing is fetched again
once the bundle is complete.

"Complete" is decided by ``bundle_ready``: every file the engine opens must be
present at the size recorded in ``model-manifest.json``. A download killed
half-way therefore gets repaired instead of being mistaken for a finished one,
which would otherwise fail later with an opaque ONNX Runtime error.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from pathlib import Path
from typing import Callable

log = logging.getLogger("vieneu.download")

MAIN_REPO = "pnnbao-ump/VieNeu-TTS-v3-Turbo"
CODEC_REPO = "OpenMOSS-Team/MOSS-Audio-Tokenizer-Nano-ONNX"
ROOT_FILES = ("speaker_encoder.onnx", "denoiser.onnx")
MANIFEST = "model-manifest.json"
SUBFOLDERS = {"fp32": "onnx_update", "int8": "onnx_int8"}


def bundle_subdir(precision: str) -> str:
    """Folder holding the graphs for a precision (anything unknown -> fp32)."""
    return SUBFOLDERS.get((precision or "fp32").lower(), SUBFOLDERS["fp32"])


def required_files(precision: str = "fp32") -> list[str]:
    """Every file the ONNX engine opens, relative to the bundle root.

    Read from the engine's own lists, so a graph added upstream cannot be
    forgotten here.
    """
    from vieneu._v3_turbo_engine import onnx_runtime_lite as orl

    sub = bundle_subdir(precision)
    return (
        [f"{sub}/{name}" for name in orl._GRAPH_FILES]
        + [f"codec/{name}" for name in orl._CODEC_FILES]
        + list(ROOT_FILES)
    )


def read_manifest(target: Path) -> dict[str, int]:
    """Sizes recorded by the last complete download; empty when unreadable."""
    try:
        data = json.loads((Path(target) / MANIFEST).read_text(encoding="utf-8"))
        return {str(name): int(size) for name, size in data.get("files", {}).items()}
    except (OSError, ValueError, TypeError):
        return {}


def write_manifest(target: Path, precision: str = "fp32") -> Path:
    """Record the size of every required file, so truncation is detectable."""
    target = Path(target)
    files = {name: (target / name).stat().st_size for name in required_files(precision)}
    path = target / MANIFEST
    path.write_text(
        json.dumps({"precision": precision, "files": files}, indent=2),
        encoding="utf-8",
    )
    return path


def bundle_ready(target: Path, precision: str = "fp32") -> bool:
    """True when every required file is on disk at the recorded size."""
    target = Path(target)
    if not (target / bundle_subdir(precision)).is_dir():
        return False
    sizes = read_manifest(target)
    for name in required_files(precision):
        try:
            size = (target / name).stat().st_size
        except OSError:
            return False
        if size == 0 or (name in sizes and sizes[name] != size):
            return False
    return True


def build_plan(precision: str, target: Path) -> list[tuple[str, str, Path, int]]:
    """(repo, filename, local dir, expected size) for every file to fetch."""
    from huggingface_hub import HfApi

    api = HfApi()
    sub = bundle_subdir(precision)

    main = api.model_info(MAIN_REPO, files_metadata=True)
    plan: list[tuple[str, str, Path, int]] = []
    for f in main.siblings:
        if f.rfilename.startswith(f"{sub}/") or f.rfilename in ROOT_FILES:
            plan.append((MAIN_REPO, f.rfilename, target, f.size or 0))

    if not any(name.startswith(f"{sub}/") for _, name, _, _ in plan):
        raise RuntimeError(f"{MAIN_REPO} has no {sub!r} folder (precision {precision!r})")

    codec = api.model_info(CODEC_REPO, files_metadata=True)
    for f in codec.siblings:
        plan.append((CODEC_REPO, f.rfilename, target / "codec", f.size or 0))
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


def _drop_if_wrong_size(path: Path, expected: int) -> None:
    """Delete a file a killed download left truncated, so it is fetched again."""
    if expected <= 0:
        return
    try:
        if path.is_file() and path.stat().st_size != expected:
            log.warning("discarding incomplete %s (%d of %d bytes)", path.name,
                        path.stat().st_size, expected)
            path.unlink()
    except OSError:
        pass


def _fetch(repo: str, name: str, local_dir: Path, expected: int, attempts: int = 2) -> None:
    """Download one file, retrying once on a size mismatch."""
    from huggingface_hub import hf_hub_download

    dest = local_dir / name
    _drop_if_wrong_size(dest, expected)
    for attempt in range(1, attempts + 1):
        hf_hub_download(repo_id=repo, filename=name, local_dir=str(local_dir))
        if expected <= 0:
            return
        try:
            got = dest.stat().st_size
        except OSError:
            got = -1
        if got == expected:
            return
        log.warning("%s/%s: got %d bytes, expected %d (attempt %d)", repo, name, got, expected, attempt)
        _drop_if_wrong_size(dest, expected)
    raise RuntimeError(f"could not download {repo}/{name} (size mismatch)")


def ensure_models(
    target: Path,
    precision: str = "fp32",
    progress: Callable[[dict], None] | None = None,
) -> Path:
    """Download the model bundle into `target` unless it is already complete."""
    target = Path(target)
    if bundle_ready(target, precision):
        log.info("model bundle already complete: %s", target)
        return target

    target.mkdir(parents=True, exist_ok=True)
    plan = build_plan(precision, target)
    total = sum(size for *_, size in plan)

    stop = threading.Event()

    def monitor() -> None:
        while not stop.wait(0.4):
            if progress:
                progress({"active": True, "done": _dir_size(target), "total": total,
                          "file": "", "error": None})

    thread = threading.Thread(target=monitor, daemon=True)
    thread.start()

    try:
        for repo, name, local_dir, size in plan:
            if progress:
                progress({"active": True, "done": _dir_size(target), "total": total,
                          "file": name, "error": None})
            _fetch(repo, name, local_dir, size)
        try:
            write_manifest(target, precision)
        except OSError as exc:
            raise RuntimeError(f"downloaded bundle is incomplete: {exc}") from exc
        time.sleep(0.3)
    except Exception as exc:
        log.exception("model download failed")
        if progress:
            progress({"active": False, "done": _dir_size(target), "total": total,
                      "file": "", "error": str(exc)})
        raise
    finally:
        stop.set()
        thread.join(timeout=2)

    if progress:
        progress({"active": False, "done": total, "total": total, "file": "", "error": None})
    log.info("model bundle ready: %s (%.0f MB)", target, total / 1e6)
    return target
