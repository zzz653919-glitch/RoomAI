import importlib.util
import os
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
USING_SHIM = importlib.util.find_spec("fastapi") is None
if USING_SHIM:
    sys.path.insert(0, str(HERE / "shim"))


def configure(tmp: Path, url: str):
    from app import config, models

    config.DATA_DIR = tmp / "data"
    config.OLLAMA_URL = config.COMFYUI_URL = url
    config.COMFYUI_DIR = str(tmp / "comfy")
    for model in models.CATALOG.values():
        if model["kind"] == "comfy":
            path = tmp / "comfy" / "models" / model["folder"] / model["file"]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"test placeholder")
