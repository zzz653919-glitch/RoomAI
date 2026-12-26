"""Model catalogue, installation status, confirmed downloads, hardware checks."""
import json
import os
import platform
import shutil
import subprocess
import threading
import urllib.error
import urllib.request
from pathlib import Path

from . import config, db
from .http import ServiceError, request

GB = 1024**3
HF = "https://huggingface.co"

# size_bytes is approximate; the exact size is read from the server before download.
CATALOG = {
    "qwen3.5-4b": dict(name="Qwen3.5 4B (text + vision)", kind="llm", tag="qwen3.5:4b",
        size_bytes=int(3.4 * GB), ram_gb=8, license="Apache-2.0", required=True,
        note="Default. Understands requests and analyses room photos."),
    "qwen3.5-2b": dict(name="Qwen3.5 2B (lighter)", kind="llm", tag="qwen3.5:2b",
        size_bytes=int(2.7 * GB), ram_gb=6, license="Apache-2.0", required=False,
        note="For machines short of memory."),
    "sdxl": dict(name="Stable Diffusion XL 1.0", kind="comfy", folder="checkpoints",
        file="sd_xl_base_1.0.safetensors", size_bytes=6_938_000_000, ram_gb=16,
        license="CreativeML OpenRAIL++-M (commercial use allowed, use restrictions apply)",
        url=f"{HF}/stabilityai/stable-diffusion-xl-base-1.0/resolve/main/sd_xl_base_1.0.safetensors",
        required=True, note="Image generation."),
    "controlnet": dict(name="ControlNet Union SDXL ProMax", kind="comfy", folder="controlnet",
        file="controlnet-union-sdxl-promax.safetensors", size_bytes=2_513_000_000, ram_gb=16,
        license="Apache-2.0",
        url=f"{HF}/xinsir/controlnet-union-sdxl-1.0/resolve/main/diffusion_pytorch_model_promax.safetensors",
        required=True, note="Keeps walls, windows and layout."),
    "lightning": dict(name="SDXL-Lightning 8-step LoRA", kind="comfy", folder="loras",
        file="sdxl_lightning_8step_lora.safetensors", size_bytes=394_000_000, ram_gb=16,
        license="CreativeML OpenRAIL++-M",
        url=f"{HF}/ByteDance/SDXL-Lightning/resolve/main/sdxl_lightning_8step_lora.safetensors",
        required=False, note="Fast / low-memory mode (far fewer steps)."),
    "upscaler": dict(name="Real-ESRGAN x4plus", kind="comfy", folder="upscale_models",
        file="RealESRGAN_x4plus.pth", size_bytes=67_000_000, ram_gb=8, license="BSD-3-Clause",
        url="https://github.com/xinntao/Real-ESRGAN/releases/download/v0.1.0/RealESRGAN_x4plus.pth",
        required=False, note="Image enhancement."),
}

downloads: dict[str, dict] = {}
_lock = threading.Lock()


def comfy_dir() -> Path:
    return Path(db.get_setting("comfyui_dir") or config.COMFYUI_DIR).expanduser()


def filename(model_id: str) -> str:
    return CATALOG[model_id]["file"]


def enabled(model_id: str) -> bool:
    return model_id not in db.get_setting("disabled_models", [])


def set_enabled(model_id: str, value: bool) -> None:
    disabled = set(db.get_setting("disabled_models", []))
    disabled.discard(model_id) if value else disabled.add(model_id)
    db.set_setting("disabled_models", sorted(disabled))


def llm_enabled() -> bool:
    return any(enabled(i) for i, m in CATALOG.items() if m["kind"] == "llm")


def llm_model() -> str:
    """Preferred LLM: the admin's choice if enabled, else the first enabled one."""
    chosen = db.get_setting("llm_id", "qwen3.5-4b")
    ids = [chosen] + [i for i, m in CATALOG.items() if m["kind"] == "llm"]
    for model_id in ids:
        if CATALOG.get(model_id, {}).get("kind") == "llm" and enabled(model_id):
            return CATALOG[model_id]["tag"]
    raise ServiceError("All language models are disabled. An admin can enable one in Model Manager.")


def installed_ollama() -> dict:
    try:
        res = request(f"{config.OLLAMA_URL}/api/tags", timeout=3)
    except (ServiceError, ValueError):
        return {}
    return {m["name"]: m.get("size", 0) for m in res.get("models", [])}


def local_path(model_id: str) -> Path:
    m = CATALOG[model_id]
    return comfy_dir() / "models" / m["folder"] / m["file"]


def is_installed(model_id: str, tags=None) -> bool:
    m = CATALOG[model_id]
    if m["kind"] == "llm":
        return m["tag"] in (installed_ollama() if tags is None else tags)
    return local_path(model_id).is_file()


def require(*ids: str) -> None:
    """Fail early with a useful message instead of a cryptic ComfyUI error."""
    for model_id in ids:
        name = CATALOG[model_id]["name"]
        if not enabled(model_id):
            raise ServiceError(f"{name} is disabled. An admin can enable it in Model Manager.")
        if not is_installed(model_id):
            raise ServiceError(f"{name} is not installed. An admin can download it in Model Manager.")


def status() -> list[dict]:
    tags = installed_ollama()
    total = hardware()["ram_gb"]
    out = []
    for model_id, m in CATALOG.items():
        installed = is_installed(model_id, tags)
        size = m["size_bytes"]
        if installed:
            size = tags[m["tag"]] if m["kind"] == "llm" else local_path(model_id).stat().st_size
        out.append(dict(
            id=model_id, name=m["name"], kind=m["kind"], license=m["license"], note=m["note"],
            required=m["required"], ram_gb=m["ram_gb"], size_bytes=size, installed=installed,
            enabled=enabled(model_id), compatible=not total or total >= m["ram_gb"],
            download=downloads.get(model_id),
        ))
    return out


def exact_size(model_id: str) -> tuple[int, bool]:
    """(bytes, exact?) as reported by the download server."""
    m = CATALOG[model_id]
    if m["kind"] == "comfy":
        try:
            req = urllib.request.Request(m["url"], method="HEAD")
            with urllib.request.urlopen(req, timeout=15) as res:
                length = int(res.headers.get("Content-Length") or 0)
            if length > 1_000_000:
                return length, True
        except (OSError, ValueError):
            pass
    return m["size_bytes"], False


def start_download(model_id: str) -> None:
    m = CATALOG[model_id]
    with _lock:
        if downloads.get(model_id, {}).get("state") == "downloading":
            return
        if m["kind"] == "comfy" and not (comfy_dir() / "models").is_dir():
            raise ServiceError(f"ComfyUI folder not found at {comfy_dir()}. Set it in Admin > Settings.")
        target = comfy_dir() if m["kind"] == "comfy" else Path.home()
        if shutil.disk_usage(target).free < m["size_bytes"] + 2 * GB:
            raise ServiceError("Not enough free disk space for this model.")
        downloads[model_id] = dict(state="downloading", done=0, total=m["size_bytes"], error="")
    threading.Thread(target=_download, args=(model_id,), daemon=True).start()


def _download(model_id: str) -> None:
    m, progress = CATALOG[model_id], downloads[model_id]
    try:
        _pull_ollama(m, progress) if m["kind"] == "llm" else _fetch_file(model_id, progress)
        progress["state"] = "done"
        db.log("info", f"Downloaded {m['name']}")
    except Exception as exc:  # surfaced in the UI and the error log
        progress.update(state="error", error=str(exc))
        db.log("error", f"Download of {m['name']} failed: {exc}")


def _pull_ollama(m, progress):
    req = urllib.request.Request(
        f"{config.OLLAMA_URL}/api/pull", data=json.dumps({"model": m["tag"]}).encode(),
        headers={"Content-Type": "application/json"})
    layers, success = {}, False
    with urllib.request.urlopen(req, timeout=600) as res:
        for line in res:
            event = json.loads(line)
            if event.get("error"):
                raise ServiceError(event["error"])
            if event.get("total"):
                layers[event.get("digest")] = (event.get("completed", 0), event["total"])
                progress["done"] = sum(d for d, _ in layers.values())
                progress["total"] = sum(t for _, t in layers.values())
            success = success or event.get("status") == "success"
    if not success:
        raise ServiceError("Ollama ended the download before reporting success.")


def _fetch_file(model_id, progress):
    """Resumable download into <file>.part, renamed only when complete."""
    final = local_path(model_id)
    final.parent.mkdir(parents=True, exist_ok=True)
    part = final.with_suffix(final.suffix + ".part")
    start = part.stat().st_size if part.exists() else 0
    req = urllib.request.Request(CATALOG[model_id]["url"],
                                 headers={"Range": f"bytes={start}-"} if start else {})
    try:
        response = urllib.request.urlopen(req, timeout=60)
    except urllib.error.HTTPError as exc:
        if exc.code != 416 or not start:
            raise
        part.unlink()  # stale partial file: start again from zero
        return _fetch_file(model_id, progress)
    with response as res:
        if start and res.status != 206:
            start = 0
        length = int(res.headers.get("Content-Length") or 0)
        progress.update(done=start, total=start + length or progress["total"])
        with open(part, "ab" if start else "wb") as out:
            while chunk := res.read(1024 * 1024):
                out.write(chunk)
                progress["done"] += len(chunk)
    if length and part.stat().st_size != start + length:
        raise ServiceError("Download was cut off. Press Download again to resume.")
    os.replace(part, final)


def hardware() -> dict:
    ram = 0
    try:
        ram = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (ValueError, OSError, AttributeError):
        try:
            ram = int(subprocess.check_output(["sysctl", "-n", "hw.memsize"]))
        except Exception:
            pass
    apple = platform.system() == "Darwin" and platform.machine() == "arm64"
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    return dict(system=platform.system(), machine=platform.machine(), apple_silicon=apple,
                ram_gb=round(ram / GB), disk_free_gb=round(shutil.disk_usage(config.DATA_DIR).free / GB, 1),
                recommend_fast=bool(ram) and ram / GB <= 18)


def services() -> dict:
    out = {"ollama": {"ok": False}, "comfyui": {"ok": False}}
    try:
        out["ollama"] = {"ok": True, **request(f"{config.OLLAMA_URL}/api/version", timeout=3)}
    except (ServiceError, ValueError):
        pass
    try:
        stats = request(f"{config.COMFYUI_URL}/system_stats", timeout=3)
        out["comfyui"] = {"ok": True, "devices": [d.get("type") for d in stats.get("devices", [])]}
    except (ServiceError, ValueError):
        pass
    return out
