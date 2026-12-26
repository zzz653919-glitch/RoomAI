"""Ollama client. Note: with some Qwen builds Ollama ignores `format` when
thinking is off, so JSON is requested in the prompt and parsed defensively."""
import base64
import json
import re

from . import config, models
from .http import ServiceError, request


def parse_json(text: str) -> dict:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    text = text.split("</think>")[-1]
    start = text.find("{")
    if start < 0:
        raise ValueError("no JSON object")
    value, _ = json.JSONDecoder().raw_decode(text[start:])
    return value


def chat_json(system: str, user: str, image: bytes | None = None) -> dict:
    model = models.llm_model()
    message = {"role": "user", "content": user}
    if image:
        message["images"] = [base64.b64encode(image).decode()]
    last = None
    for _ in range(2):
        res = request(
            f"{config.OLLAMA_URL}/api/chat",
            payload={
                "model": model, "stream": False, "think": False,
                "options": {"temperature": 0.4, "num_ctx": 4096},
                "messages": [{"role": "system", "content": system}, message],
            },
            timeout=600,
        )
        try:
            return parse_json(res["message"]["content"])
        except (ValueError, KeyError, TypeError) as exc:
            last = exc
    raise ServiceError(f"{model} did not return valid JSON: {last}")


def unload() -> None:
    """Free the LLM's memory before the image model loads."""
    try:
        request(f"{config.OLLAMA_URL}/api/generate",
                payload={"model": models.llm_model(), "keep_alive": 0}, timeout=30)
    except ServiceError:
        pass
