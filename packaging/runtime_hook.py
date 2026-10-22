"""Applied before any app module is imported in the packaged build."""
import os

# ONNX Runtime rejects the Hub's symlinked external-data files on Windows.
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS", "1")

# Fallback cache location when the build ships without weights: must be writable,
# the install directory usually is not.
if not os.environ.get("HF_HOME"):
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    os.environ["HF_HOME"] = os.path.join(base, "VieNeuTTS", "hf")

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
