"""HTTP API (FastAPI)."""
import json
import re
import shutil
import time
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from . import config, db, images, jobs, models, prompts, security, speech
from .http import ServiceError

COOKIE = "session"


@asynccontextmanager
async def lifespan(_app):
    db.init()
    jobs.start()
    yield


app = FastAPI(title="AI Interior Designer", lifespan=lifespan)


@app.middleware("http")
async def check_origin(request: Request, call_next):
    """Block cross-site writes (CSRF) on top of the SameSite cookie."""
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD", "OPTIONS") and origin and origin not in config.FRONTEND_ORIGINS:
        return JSONResponse({"detail": "Origin not allowed."}, status_code=403)
    return await call_next(request)


# ---------- auth ----------
def current_user(request: Request):
    user = security.user_for_token(request.cookies.get(COOKIE))
    if not user:
        raise HTTPException(401, "Please sign in.")
    return user


def admin_user(user=Depends(current_user)):
    if not user["is_admin"]:
        raise HTTPException(403, "Admin only.")
    return user


class Credentials(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=200)
    name: str = Field(default="", max_length=80)


def public_user(u):
    return {"id": u["id"], "email": u["email"], "name": u["name"], "is_admin": bool(u["is_admin"])}


def _login(response: Response, user):
    response.set_cookie(COOKIE, security.create_session(user["id"]), httponly=True,
                        samesite="lax", max_age=config.SESSION_DAYS * 86400, path="/")
    return public_user(user)


@app.post("/api/auth/register")
def register(body: Credentials, response: Response):
    email = body.email.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(400, "Enter a valid email address.")
    if len(body.password) < 8:
        raise HTTPException(400, "Password needs at least 8 characters.")
    with db.tx():  # the first account must be the only automatic admin
        first = not db.one("SELECT 1 FROM users LIMIT 1")
        if not first and not db.get_setting("allow_registration", True):
            raise HTTPException(403, "Registration is closed.")
        if db.one("SELECT 1 FROM users WHERE email=?", (email,)):
            raise HTTPException(409, "This email is already registered.")
        user_id = db.insert("users", email=email, name=body.name.strip() or email.split("@")[0],
                            password_hash=security.hash_password(body.password), is_admin=int(first))
    return _login(response, db.one("SELECT * FROM users WHERE id=?", (user_id,)))


@app.post("/api/auth/login")
def login(body: Credentials, response: Response):
    email = body.email.strip().lower()
    if security.too_many_attempts(email):
        raise HTTPException(429, "Too many attempts. Wait five minutes.")
    user = db.one("SELECT * FROM users WHERE email=?", (email,))
    if not user or user["disabled"] or not security.verify_password(body.password, user["password_hash"]):
        security.record_failure(email)
        raise HTTPException(401, "Wrong email or password.")
    return _login(response, user)


@app.post("/api/auth/logout")
def logout(request: Request, response: Response):
    security.end_session(request.cookies.get(COOKIE))
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@app.get("/api/auth/me")
def me(user=Depends(current_user)):
    return public_user(user)


class PasswordChange(BaseModel):
    current: str = Field(max_length=200)
    new: str = Field(min_length=8, max_length=200)


@app.post("/api/auth/password")
def change_password(body: PasswordChange, response: Response, user=Depends(current_user)):
    if not security.verify_password(body.current, user["password_hash"]):
        raise HTTPException(400, "Current password is wrong.")
    db.run("UPDATE users SET password_hash=? WHERE id=?",
           (security.hash_password(body.new), user["id"]))
    db.run("DELETE FROM sessions WHERE user_id=?", (user["id"],))
    return _login(response, user)


# ---------- images, masks, jobs ----------
@app.get("/api/options")
def options(user=Depends(current_user)):
    return {"rooms": prompts.ROOMS, "styles": prompts.STYLES,
            "tools": [{"id": k, "label": v[0], "needs_mask": v[1]} for k, v in prompts.TOOLS.items()],
            "hardware": models.hardware(), "services": models.services(),
            "fast_available": models.enabled("lightning") and models.is_installed("lightning"),
            "speech": speech.available()}


def _bad(exc):
    return HTTPException(400, str(exc))


async def _read_limited(file: UploadFile) -> bytes:
    data = await file.read(config.MAX_UPLOAD_BYTES + 1)
    if len(data) > config.MAX_UPLOAD_BYTES:
        raise HTTPException(413, "File is larger than 15 MB.")
    return data


@app.post("/api/images")
async def upload_image(file: UploadFile = File(...), user=Depends(current_user)):
    try:
        img = images.open_upload(await _read_limited(file))
    except images.ImageError as exc:
        raise _bad(exc)
    return {"id": images.save(user["id"], img, "upload"), "width": img.width, "height": img.height}


@app.post("/api/masks")
async def upload_mask(file: UploadFile = File(...), user=Depends(current_user)):
    try:
        img = images.open_upload(await _read_limited(file))
    except images.ImageError as exc:
        raise _bad(exc)
    return {"id": images.save(user["id"], img, "mask")}


class Box(BaseModel):
    image_id: str
    box: list[float] = Field(min_length=4, max_length=4)


@app.post("/api/masks/smart")
def smart_mask(body: Box, user=Depends(current_user)):
    try:
        mask = images.smart_mask(images.load(body.image_id, user["id"]), body.box)
    except images.ImageError as exc:
        raise _bad(exc)
    return {"id": images.save(user["id"], mask.convert("RGB"), "mask")}


@app.get("/api/images/{image_id}")
def get_image(image_id: str, download: int = 0, user=Depends(current_user)):
    row = images.record(image_id, user["id"])
    if not row:
        raise HTTPException(404, "Image not found.")
    return FileResponse(images.path_of(row), media_type="image/png",
                        filename=f"interior-{image_id[:8]}.png" if download else None)


class Analyze(BaseModel):
    image_id: str


@app.post("/api/analyze")
def analyze(body: Analyze, user=Depends(current_user)):
    if not images.record(body.image_id, user["id"]):
        raise HTTPException(404, "Image not found.")
    return {"job_id": jobs.submit(user["id"], "analyze", {"image_id": body.image_id})}


class Generate(BaseModel):
    image_id: str
    mask_id: str | None = None
    project_id: str | None = None
    tool: str = "redesign"
    room_type: str
    style: str
    colors: list[str] = Field(default=[], max_length=6)
    furniture_style: str = Field(default="", max_length=60)
    description: str = Field(default="", max_length=1000)
    analysis: str = Field(default="", max_length=800)
    count: int = Field(default=1, ge=1, le=4)
    strength: float = Field(default=0.8, ge=0.2, le=1.0)
    structure: float = Field(default=0.6, ge=0.0, le=1.0)
    fast: bool = True
    low_memory: bool = False
    seed: int | None = Field(default=None, ge=0, le=2**52)


@app.post("/api/generate")
def generate(body: Generate, user=Depends(current_user)):
    if body.tool not in prompts.TOOLS or body.room_type not in prompts.ROOMS or body.style not in prompts.STYLES:
        raise HTTPException(400, "Unknown tool, room type or style.")
    if not images.record(body.image_id, user["id"]):
        raise HTTPException(404, "Image not found.")
    if prompts.TOOLS[body.tool][1] and not (body.mask_id and images.record(body.mask_id, user["id"])):
        raise HTTPException(400, "Select the area to change first.")
    if body.project_id:
        _own_project(body.project_id, user)
    busy = db.one("SELECT COUNT(*) AS n FROM jobs WHERE user_id=? AND status IN ('queued','running')",
                  (user["id"],))
    if busy["n"] >= 3:
        raise HTTPException(429, "You already have three jobs waiting.")
    return {"job_id": jobs.submit(user["id"], "generate", body.model_dump())}


class Paint(BaseModel):
    image_id: str
    mask_id: str
    color: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    room_type: str = "Living room"


@app.post("/api/paint")
def paint(body: Paint, user=Depends(current_user)):
    """Instant, deterministic recolouring of a selected area (not AI)."""
    try:
        original = images.load(body.image_id, user["id"])
        mask = images.load_mask(body.mask_id, user["id"], original.size)
    except images.ImageError as exc:
        raise _bad(exc)
    result_id = images.save(user["id"], images.paint(original, mask, body.color), "result")
    design_id = db.insert(
        "designs", user_id=user["id"], job_id="", source_id=body.image_id, result_id=result_id,
        settings=json.dumps({"tool": "paint", "style": "Exact paint", "room_type": body.room_type,
                             "colors": [body.color]}))
    return {"design_id": design_id}


def _job(job_id, user):
    job = db.one("SELECT * FROM jobs WHERE id=? AND user_id=?", (job_id, user["id"]))
    if not job:
        raise HTTPException(404, "Job not found.")
    return job


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str, user=Depends(current_user)):
    job = _job(job_id, user)
    return {k: job[k] for k in ("id", "type", "status", "stage", "error")} | {
        "result": json.loads(job["result"])}


@app.post("/api/jobs/{job_id}/cancel")
def job_cancel(job_id: str, user=Depends(current_user)):
    _job(job_id, user)
    jobs.cancel(job_id)
    return {"ok": True}


@app.post("/api/transcribe")
async def transcribe(file: UploadFile = File(...), user=Depends(current_user)):
    if not speech.available():
        raise HTTPException(501, "Speech recognition is not installed.")
    data = await _read_limited(file)
    try:
        return {"text": speech.transcribe(data)}
    except Exception as exc:
        db.log("error", f"Whisper: {exc}")
        raise HTTPException(503, "Whisper failed. See the README to download its weights.")


# ---------- designs and projects ----------
def _design_out(row):
    return {"id": row["id"], "source_id": row["source_id"], "result_id": row["result_id"],
            "project_id": row["project_id"], "saved": bool(row["saved"]),
            "created_at": row["created_at"], "settings": json.loads(row["settings"])}


def _design(design_id, user):
    row = db.one("SELECT * FROM designs WHERE id=? AND user_id=?", (design_id, user["id"]))
    if not row:
        raise HTTPException(404, "Design not found.")
    return row


@app.get("/api/designs")
def list_designs(saved: int = 0, project_id: str = "", ids: str = "", user=Depends(current_user)):
    sql, args = "SELECT * FROM designs WHERE user_id=?", [user["id"]]
    if saved:
        sql += " AND saved=1"
    if project_id:
        sql += " AND project_id=?"
        args.append(project_id)
    if ids:
        wanted = ids.split(",")[:20]
        sql += f" AND id IN ({','.join('?' for _ in wanted)})"
        args += wanted
    return [_design_out(r) for r in db.all_(sql + " ORDER BY created_at DESC LIMIT 200", args)]


class DesignUpdate(BaseModel):
    saved: bool
    project_id: str | None = None


@app.patch("/api/designs/{design_id}")
def update_design(design_id: str, body: DesignUpdate, user=Depends(current_user)):
    _design(design_id, user)
    if body.project_id:
        _own_project(body.project_id, user)
    db.run("UPDATE designs SET saved=?, project_id=? WHERE id=?",
           (int(body.saved), body.project_id, design_id))
    return _design_out(_design(design_id, user))


@app.delete("/api/designs/{design_id}")
def delete_design(design_id: str, user=Depends(current_user)):
    row = _design(design_id, user)
    db.run("DELETE FROM designs WHERE id=?", (design_id,))
    image = images.record(row["result_id"], user["id"])
    if image:
        (config.images_dir() / image["filename"]).unlink(missing_ok=True)
        db.run("DELETE FROM images WHERE id=?", (image["id"],))
    return {"ok": True}


@app.post("/api/designs/{design_id}/enhance")
def enhance_design(design_id: str, user=Depends(current_user)):
    _design(design_id, user)
    return {"job_id": jobs.submit(user["id"], "enhance", {"design_id": design_id})}


def _own_project(project_id, user):
    row = db.one("SELECT * FROM projects WHERE id=? AND user_id=?", (project_id, user["id"]))
    if not row:
        raise HTTPException(404, "Project not found.")
    return row


class Project(BaseModel):
    name: str = Field(min_length=1, max_length=80)


@app.get("/api/projects")
def list_projects(user=Depends(current_user)):
    return db.all_(
        "SELECT p.id, p.name, p.created_at, COUNT(d.id) AS designs FROM projects p "
        "LEFT JOIN designs d ON d.project_id=p.id WHERE p.user_id=? "
        "GROUP BY p.id, p.name, p.created_at ORDER BY p.created_at DESC", (user["id"],))


@app.post("/api/projects")
def create_project(body: Project, user=Depends(current_user)):
    return {"id": db.insert("projects", user_id=user["id"], name=body.name.strip())}


@app.delete("/api/projects/{project_id}")
def delete_project(project_id: str, user=Depends(current_user)):
    _own_project(project_id, user)
    db.run("UPDATE designs SET project_id=NULL WHERE project_id=?", (project_id,))
    db.run("DELETE FROM projects WHERE id=?", (project_id,))
    return {"ok": True}


# ---------- admin ----------
@app.get("/api/admin/overview")
def overview(user=Depends(admin_user)):
    count = lambda sql, *a: db.one(sql, a)["n"]
    files = [f for f in config.images_dir().iterdir() if f.is_file()]
    disk = shutil.disk_usage(config.DATA_DIR)
    return {
        "users": count("SELECT COUNT(*) AS n FROM users"),
        "designs": count("SELECT COUNT(*) AS n FROM designs"),
        "jobs": {r["status"]: r["n"] for r in db.all_("SELECT status, COUNT(*) AS n FROM jobs GROUP BY status")},
        "last_24h": count("SELECT COUNT(*) AS n FROM jobs WHERE type='generate' AND created_at>?",
                          time.time() - 86400),
        "storage": {"images": len(files), "bytes": sum(f.stat().st_size for f in files),
                    "disk_free": disk.free, "disk_total": disk.total},
        "hardware": models.hardware(), "services": models.services(),
    }


@app.get("/api/admin/users")
def admin_users(user=Depends(admin_user)):
    return db.all_("SELECT id,email,name,is_admin,disabled,created_at FROM users ORDER BY created_at")


class UserUpdate(BaseModel):
    is_admin: bool
    disabled: bool


@app.patch("/api/admin/users/{user_id}")
def admin_update_user(user_id: str, body: UserUpdate, user=Depends(admin_user)):
    if user_id == user["id"]:
        raise HTTPException(400, "You cannot change your own role.")
    if not db.run("UPDATE users SET is_admin=?, disabled=? WHERE id=?",
                  (int(body.is_admin), int(body.disabled), user_id)):
        raise HTTPException(404, "User not found.")
    if body.disabled:
        db.run("DELETE FROM sessions WHERE user_id=?", (user_id,))
    return {"ok": True}


@app.get("/api/admin/logs")
def admin_logs(user=Depends(admin_user)):
    return db.all_("SELECT * FROM logs ORDER BY created_at DESC LIMIT 200")


class AppSettings(BaseModel):
    allow_registration: bool
    unload_between_models: bool
    llm_id: str
    comfyui_dir: str = Field(max_length=500)


@app.get("/api/admin/settings")
def get_settings(user=Depends(admin_user)):
    return {"allow_registration": db.get_setting("allow_registration", True),
            "unload_between_models": db.get_setting("unload_between_models", True),
            "llm_id": db.get_setting("llm_id", "qwen3.5-4b"),
            "comfyui_dir": str(models.comfy_dir())}


@app.put("/api/admin/settings")
def put_settings(body: AppSettings, user=Depends(admin_user)):
    if models.CATALOG.get(body.llm_id, {}).get("kind") != "llm":
        raise HTTPException(400, "Unknown language model.")
    for key, value in body.model_dump().items():
        db.set_setting(key, value)
    return {"ok": True}


@app.get("/api/admin/models")
def admin_models(user=Depends(admin_user)):
    return models.status()


def _model(model_id):
    if model_id not in models.CATALOG:
        raise HTTPException(404, "Unknown model.")


@app.get("/api/admin/models/{model_id}/size")
def model_size(model_id: str, user=Depends(admin_user)):
    _model(model_id)
    size, exact = models.exact_size(model_id)
    return {"size_bytes": size, "exact": exact, "disk_free_gb": models.hardware()["disk_free_gb"]}


class Confirm(BaseModel):
    confirm: bool = False


@app.post("/api/admin/models/{model_id}/download")
def model_download(model_id: str, body: Confirm, user=Depends(admin_user)):
    _model(model_id)
    if not body.confirm:
        raise HTTPException(400, "Download must be confirmed after reviewing its size.")
    try:
        models.start_download(model_id)
    except ServiceError as exc:
        raise _bad(exc)
    return {"ok": True}


class Toggle(BaseModel):
    enabled: bool


@app.patch("/api/admin/models/{model_id}")
def model_toggle(model_id: str, body: Toggle, user=Depends(admin_user)):
    _model(model_id)
    models.set_enabled(model_id, body.enabled)
    return {"ok": True}
