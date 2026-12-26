"""One worker thread runs AI jobs in order, so two large models never run at once."""
import json
import queue
import secrets
import threading
import time

from . import comfy, db, images, models, ollama, prompts

_queue: "queue.Queue[str]" = queue.Queue()
_cancel: set[str] = set()
_worker = None


def submit(user_id: str, job_type: str, params: dict) -> str:
    job_id = db.insert("jobs", user_id=user_id, type=job_type, status="queued",
                       params=json.dumps(params))
    _queue.put(job_id)
    return job_id


def cancel(job_id: str) -> None:
    _cancel.add(job_id)
    db.run("UPDATE jobs SET status='cancelled', finished_at=? WHERE id=? AND status='queued'",
           (time.time(), job_id))


def start() -> None:
    global _worker
    db.run("UPDATE jobs SET status='failed', error='Interrupted by a server restart.' "
           "WHERE status IN ('queued','running')")
    if not (_worker and _worker.is_alive()):
        _worker = threading.Thread(target=_loop, daemon=True)
        _worker.start()


def _loop():
    while True:
        execute(_queue.get())


def execute(job_id: str) -> None:
    job = db.one("SELECT * FROM jobs WHERE id=? AND status='queued'", (job_id,))
    if not job:
        return
    db.run("UPDATE jobs SET status='running' WHERE id=?", (job_id,))
    stage = lambda text: db.run("UPDATE jobs SET stage=? WHERE id=?", (text, job_id))
    try:
        result = HANDLERS[job["type"]](job, json.loads(job["params"]), stage)
        db.run("UPDATE jobs SET status='done', stage='', result=?, finished_at=? WHERE id=?",
               (json.dumps(result), time.time(), job_id))
    except comfy.Cancelled:
        db.run("UPDATE jobs SET status='cancelled', finished_at=? WHERE id=?", (time.time(), job_id))
    except Exception as exc:
        db.log("error", f"{job['type']} job {job_id}: {type(exc).__name__}: {exc}")
        db.run("UPDATE jobs SET status='failed', error=?, finished_at=? WHERE id=?",
               (str(exc)[:1000], time.time(), job_id))
    finally:
        _cancel.discard(job_id)


def _low_memory() -> bool:
    return db.get_setting("unload_between_models", True)


def _vision_bytes(img) -> bytes:
    small = img.copy()
    small.thumbnail((896, 896))
    return images.png_bytes(small)


def analyze(job, params, stage):
    img = images.load(params["image_id"], job["user_id"])
    if not models.llm_enabled():
        raise RuntimeError("The vision model is disabled.")
    if _low_memory():
        comfy.free()
    stage("Analysing the room")
    raw = ollama.chat_json(prompts.VISION_SYSTEM, "Analyse this room.", _vision_bytes(img))
    return prompts.clean_analysis(raw)


def generate(job, s, stage):
    user = job["user_id"]
    original = images.load(s["image_id"], user)
    needs_mask = prompts.TOOLS[s["tool"]][1]
    mask = images.load_mask(s["mask_id"], user, original.size) if s.get("mask_id") else None
    if needs_mask and mask is None:
        raise RuntimeError("Select the area to change first.")
    fast = bool(s.get("fast"))
    # Removing or replacing objects must not be pinned to the old object's edges.
    structure = 0.0 if s["tool"] in ("furniture", "inpaint") else float(s.get("structure", 0.6))
    needed = ["sdxl"] + (["controlnet"] if structure > 0 else []) + (["lightning"] if fast else [])
    models.require(*needed)

    if models.llm_enabled():
        stage("Planning the design")
        if _low_memory():
            comfy.free()
        plan = prompts.clean_plan(
            ollama.chat_json(prompts.DESIGNER_SYSTEM, prompts.designer_request(s)), s)
        plan["source"] = models.llm_model()
        if _low_memory():
            ollama.unload()
    else:
        plan = prompts.clean_plan(prompts.template_prompt(s), s)
        plan["source"] = "template (language model disabled)"

    base = images.fit_for_model(original, 768 if s.get("low_memory") else 1024)
    stage("Uploading to ComfyUI")
    base_name = comfy.upload(images.png_bytes(base))
    mask_name = None
    if mask:
        mask_name = comfy.upload(images.png_bytes(images.grow(mask.resize(base.size)).convert("RGB")))

    count = s.get("count", 1)
    first_seed = s.get("seed") if s.get("seed") is not None else secrets.randbelow(2**48)
    design_ids = []
    for index in range(count):
        if job["id"] in _cancel:
            raise comfy.Cancelled()
        stage(f"Generating image {index + 1} of {count}")
        seed = first_seed + index
        workflow = comfy.design_workflow(
            image=base_name, mask=mask_name, positive=plan["positive"], negative=plan["negative"],
            seed=seed, denoise=float(s.get("strength", 0.8)), structure=structure, fast=fast)
        output = comfy.run(workflow, cancelled=lambda: job["id"] in _cancel)
        if mask:
            output = images.composite(original, output, mask)
        result_id = images.save(user, output, "result")
        design_ids.append(db.insert(
            "designs", user_id=user, job_id=job["id"], source_id=s["image_id"],
            result_id=result_id, project_id=s.get("project_id"),
            settings=json.dumps({**s, "seed": seed, "plan": plan})))
    return {"design_ids": design_ids, "plan": plan}


def enhance(job, params, stage):
    user = job["user_id"]
    design = db.one("SELECT * FROM designs WHERE id=? AND user_id=?", (params["design_id"], user))
    if not design:
        raise RuntimeError("Design not found.")
    models.require("upscaler")
    img = images.load(design["result_id"], user)
    scale = min(2.0, 3072 / max(img.size))
    if _low_memory():
        ollama.unload() if models.llm_enabled() else None
        comfy.free()
    stage("Enhancing")
    name = comfy.upload(images.png_bytes(img))
    output = comfy.run(comfy.upscale_workflow(name, round(img.width * scale), round(img.height * scale)),
                       cancelled=lambda: job["id"] in _cancel)
    result_id = images.save(user, output, "result")
    settings = {**json.loads(design["settings"]), "enhanced": True}
    new_id = db.insert("designs", user_id=user, job_id=job["id"], source_id=design["source_id"],
                       result_id=result_id, project_id=design["project_id"],
                       settings=json.dumps(settings))
    return {"design_ids": [new_id]}


HANDLERS = {"analyze": analyze, "generate": generate, "enhance": enhance}
