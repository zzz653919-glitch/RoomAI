"""Provider-independent AI layer. Nothing here fabricates results: with no provider
configured, calls raise NotConfigured and the UI shows demo mode."""
import base64, io, json, os, pathlib, random, time
import requests
from .schemas import Analysis

class NotConfigured(RuntimeError):
    pass

class ProviderError(RuntimeError):
    pass

PROMPT = ("You are analysing photographs of one room. Return ONLY JSON matching this schema. "
          "bbox is x1,y1,x2,y2 as fractions of the first photo the item appears in. Sizes are metres and are "
          "ESTIMATES. x_ratio/z_ratio are the item's floor position (0 = left/back wall, 1 = right/front). "
          "Report only what is visible.\nSchema: ")

def _json(text):
    a, b = text.find("{"), text.rfind("}")
    if a < 0 or b < a:
        raise ProviderError("model returned no JSON")
    return text[a:b+1]

def _post(url, **kw):
    try:
        r = requests.post(url, timeout=kw.pop("timeout", 300), **kw)
        r.raise_for_status()
        return r
    except requests.RequestException as e:
        raise ProviderError(f"{type(e).__name__}: {str(e)[:200]}") from e

class VisionProvider:
    name = "base"
    def analyze(self, images: list[bytes], hint: str) -> Analysis: raise NotConfigured("vision")

class TextReasoningProvider:
    name = "base"
    def explain(self, prompt: str) -> str: raise NotConfigured("text")

class ImageGenerationProvider:
    name = "base"
    def redesign(self, image: bytes, prompt: str, strength: float) -> bytes: raise NotConfigured("image")

class LocalModelProvider:
    """Marker for providers running on the user's own machine."""

class Ollama(VisionProvider, TextReasoningProvider, LocalModelProvider):
    name = "ollama"
    def __init__(self):
        self.url = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
        self.vision_model = os.getenv("OLLAMA_VISION_MODEL", "qwen2.5vl:7b")
        self.text_model = os.getenv("OLLAMA_TEXT_MODEL", "qwen2.5:7b")
    def _chat(self, model, content, images=None, fmt=None):
        msg = {"role": "user", "content": content}
        if images: msg["images"] = [base64.b64encode(i).decode() for i in images]
        body = {"model": model, "messages": [msg], "stream": False}
        if fmt: body["format"] = fmt
        return _post(f"{self.url}/api/chat", json=body).json()["message"]["content"]
    def analyze(self, images, hint):
        schema = Analysis.model_json_schema()
        out = self._chat(self.vision_model, PROMPT + json.dumps(schema) + "\n" + hint, images, schema)
        return Analysis.model_validate_json(_json(out))
    def explain(self, prompt):
        return self._chat(self.text_model, prompt)

class OpenAICompatible(VisionProvider, TextReasoningProvider):
    """Any /chat/completions server: OpenAI, LM Studio, vLLM and similar."""
    name = "openai"
    def __init__(self):
        self.url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        self.key = os.getenv("OPENAI_API_KEY", "")
        self.vision_model = os.getenv("OPENAI_VISION_MODEL", "")
        self.text_model = os.getenv("OPENAI_TEXT_MODEL", "")
        if not self.key: raise NotConfigured("OPENAI_API_KEY is empty")
    def _chat(self, model, content):
        if not model: raise NotConfigured("set OPENAI_VISION_MODEL / OPENAI_TEXT_MODEL")
        r = _post(f"{self.url}/chat/completions", headers={"Authorization": f"Bearer {self.key}"},
                  json={"model": model, "messages": [{"role": "user", "content": content}]})
        return r.json()["choices"][0]["message"]["content"]
    def analyze(self, images, hint):
        parts = [{"type": "text", "text": PROMPT + json.dumps(Analysis.model_json_schema()) + "\n" + hint}]
        parts += [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(i).decode()}}
                  for i in images]
        return Analysis.model_validate_json(_json(self._chat(self.vision_model, parts)))
    def explain(self, prompt):
        return self._chat(self.text_model, prompt)

class ComfyUI(ImageGenerationProvider, LocalModelProvider):
    name = "comfyui"
    def __init__(self):
        self.url = os.getenv("COMFYUI_URL", "http://127.0.0.1:8188").rstrip("/")
        self.workflow = pathlib.Path(os.getenv("COMFYUI_WORKFLOW",
                        pathlib.Path(__file__).resolve().parents[1] / "comfy_img2img.json"))
        self.checkpoint = os.getenv("COMFYUI_CHECKPOINT", "sd_xl_base_1.0.safetensors")
        self.wait = float(os.getenv("COMFYUI_TIMEOUT", "900"))
    def redesign(self, image, prompt, strength):
        name = _post(f"{self.url}/upload/image", files={"image": ("room.png", image, "image/png")},
                     data={"overwrite": "true"}).json()["name"]
        text = self.workflow.read_text()
        for k, v in {"__IMAGE__": json.dumps(name), "__PROMPT__": json.dumps(prompt),
                     "__CHECKPOINT__": json.dumps(self.checkpoint), "__SEED__": str(random.randrange(2**31)),
                     "__DENOISE__": str(strength)}.items():
            text = text.replace(k, v)
        pid = _post(f"{self.url}/prompt", json={"prompt": json.loads(text)}).json()["prompt_id"]
        end = time.time() + self.wait
        while time.time() < end:
            hist = requests.get(f"{self.url}/history/{pid}", timeout=30).json()
            if pid in hist:
                for node in hist[pid].get("outputs", {}).values():
                    for img in node.get("images", []):
                        r = requests.get(f"{self.url}/view", params=img, timeout=120); r.raise_for_status()
                        return r.content
                raise ProviderError("ComfyUI finished without an image; check its console")
            time.sleep(1)
        raise ProviderError("ComfyUI timed out")

REGISTRY = {"vision": {"ollama": Ollama, "openai": OpenAICompatible},
            "text": {"ollama": Ollama, "openai": OpenAICompatible},
            "image": {"comfyui": ComfyUI}}
ENV = {"vision": "AI_VISION_PROVIDER", "text": "AI_TEXT_PROVIDER", "image": "AI_IMAGE_PROVIDER"}

def get(kind: str):
    name = os.getenv(ENV[kind], "").strip().lower()
    if not name: raise NotConfigured(f"{ENV[kind]} is not set")
    if name not in REGISTRY[kind]: raise NotConfigured(f"unknown {kind} provider: {name}")
    return REGISTRY[kind][name]()

def status() -> dict:
    out = {}
    for kind in ENV:
        try: out[kind] = {"configured": True, "name": get(kind).name}
        except NotConfigured as e: out[kind] = {"configured": False, "reason": str(e)}
    return out
