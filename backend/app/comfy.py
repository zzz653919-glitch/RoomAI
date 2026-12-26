"""ComfyUI client and API-format workflows. Only built-in ComfyUI nodes are used."""
import io
import time
import urllib.parse
import uuid

from PIL import Image

from . import config, models
from .http import ServiceError, multipart, request


class Cancelled(Exception):
    pass


def upload(img_bytes: bytes) -> str:
    name = f"interior-{uuid.uuid4().hex}.png"
    body, headers = multipart({"overwrite": "true"}, {"image": (name, img_bytes)})
    res = request(f"{config.COMFYUI_URL}/upload/image", data=body, headers=headers)
    return res.get("name", name)


def node(class_type, **inputs):
    return {"class_type": class_type, "inputs": inputs}


def design_workflow(*, image, positive, negative, seed, denoise, structure, fast, mask=None):
    """SDXL img2img. `structure` > 0 adds Canny ControlNet; `mask` limits the edit."""
    g = {
        "ckpt": node("CheckpointLoaderSimple", ckpt_name=models.filename("sdxl")),
        "img": node("LoadImage", image=image),
    }
    model = ["ckpt", 0]
    if fast:
        g["lora"] = node("LoraLoaderModelOnly", model=model,
                         lora_name=models.filename("lightning"), strength_model=1.0)
        model = ["lora", 0]
    g["pos"] = node("CLIPTextEncode", text=positive, clip=["ckpt", 1])
    g["neg"] = node("CLIPTextEncode", text=negative, clip=["ckpt", 1])
    pos, neg = ["pos", 0], ["neg", 0]
    if structure > 0:
        g["canny"] = node("Canny", image=["img", 0], low_threshold=0.2, high_threshold=0.6)
        g["cnl"] = node("ControlNetLoader", control_net_name=models.filename("controlnet"))
        g["cnt"] = node("SetUnionControlNetType", control_net=["cnl", 0],
                        type="canny/lineart/anime_lineart/mlsd")
        g["cn"] = node("ControlNetApplyAdvanced", positive=pos, negative=neg,
                       control_net=["cnt", 0], image=["canny", 0], strength=round(structure, 2),
                       start_percent=0.0, end_percent=0.8, vae=["ckpt", 2])
        pos, neg = ["cn", 0], ["cn", 1]
    g["enc"] = node("VAEEncode", pixels=["img", 0], vae=["ckpt", 2])
    latent = ["enc", 0]
    if mask:
        g["maskimg"] = node("LoadImage", image=mask)
        g["mask"] = node("ImageToMask", image=["maskimg", 0], channel="red")
        g["masked"] = node("SetLatentNoiseMask", samples=latent, mask=["mask", 0])
        latent = ["masked", 0]
    g["sample"] = node(
        "KSampler", model=model, positive=pos, negative=neg, latent_image=latent, seed=seed,
        steps=8 if fast else 28, cfg=1.5 if fast else 6.0,
        sampler_name="euler" if fast else "dpmpp_2m",
        scheduler="sgm_uniform" if fast else "karras", denoise=round(denoise, 2))
    g["dec"] = node("VAEDecode", samples=["sample", 0], vae=["ckpt", 2])
    g["save"] = node("SaveImage", images=["dec", 0], filename_prefix="interior")
    return g


def upscale_workflow(image: str, width: int, height: int):
    return {
        "img": node("LoadImage", image=image),
        "um": node("UpscaleModelLoader", model_name=models.filename("upscaler")),
        "up": node("ImageUpscaleWithModel", upscale_model=["um", 0], image=["img", 0]),
        "fit": node("ImageScale", image=["up", 0], upscale_method="lanczos",
                    width=width, height=height, crop="disabled"),
        "save": node("SaveImage", images=["fit", 0], filename_prefix="interior-hd"),
    }


def run(workflow: dict, cancelled=lambda: False, timeout: int = 3600) -> Image.Image:
    res = request(f"{config.COMFYUI_URL}/prompt",
                  payload={"prompt": workflow, "client_id": uuid.uuid4().hex})
    prompt_id = res["prompt_id"]
    deadline = time.time() + timeout
    while time.time() < deadline:
        if cancelled():
            request(f"{config.COMFYUI_URL}/interrupt", payload={"prompt_id": prompt_id})
            request(f"{config.COMFYUI_URL}/queue", payload={"delete": [prompt_id]})
            raise Cancelled()
        entry = request(f"{config.COMFYUI_URL}/history/{prompt_id}").get(prompt_id)
        if entry:
            status = entry.get("status", {})
            if status.get("status_str") == "error":
                errors = [m[1].get("exception_message") for m in status.get("messages", [])
                          if m[0] == "execution_error"]
                raise ServiceError(f"ComfyUI failed: {errors[0] if errors else 'see ComfyUI console'}")
            for output in entry.get("outputs", {}).values():
                for info in output.get("images", []):
                    query = urllib.parse.urlencode(
                        {k: info.get(k, "") for k in ("filename", "subfolder", "type")})
                    data = request(f"{config.COMFYUI_URL}/view?{query}", raw=True)
                    return Image.open(io.BytesIO(data)).convert("RGB")
            if status.get("completed"):
                raise ServiceError("ComfyUI finished without producing an image.")
        time.sleep(1.0)
    raise ServiceError("Generation timed out.")


def free() -> None:
    try:
        request(f"{config.COMFYUI_URL}/free",
                payload={"unload_models": True, "free_memory": True}, timeout=30)
    except (ServiceError, ValueError):
        pass
