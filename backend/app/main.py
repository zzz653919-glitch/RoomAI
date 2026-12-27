import collections, hashlib, hmac, io, json, os, secrets, shutil, time, traceback, functools
from concurrent.futures import ThreadPoolExecutor
import jwt
from PIL import Image, ImageOps
from pydantic import ValidationError
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response, FileResponse
from starlette.routing import Route, Mount
from starlette.staticfiles import StaticFiles
from . import db, layout, designs, providers, pdf
from .catalog import CATALOG
from .schemas import *

db.init()
SECRET = os.getenv("SECRET_KEY") or ""
if len(SECRET) < 32:
    path = db.DATA / "secret.key"
    if not path.exists():
        path.write_text(secrets.token_hex(32)); path.chmod(0o600)
    SECRET = path.read_text().strip()
MAX_BYTES = int(os.getenv("MAX_UPLOAD_MB", "12")) * 1024 * 1024
MAX_PHOTOS = 12
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "0") == "1"
Image.MAX_IMAGE_PIXELS = 40_000_000
jobs_pool = ThreadPoolExecutor(max_workers=int(os.getenv("JOB_WORKERS", "1")))
# jobs cannot survive a restart
db.q("UPDATE ai_jobs SET status='failed', error='interrupted by restart' WHERE status IN ('queued','running')")

def fail(code, msg):
    raise HTTPException(code, msg)

def log_error(msg):
    db.q("INSERT INTO error_logs VALUES(?,?,?)", db.new_id(), msg[:2000], db.now())

# ---------- auth ----------
def hash_pw(pw, salt=None):
    salt = salt or secrets.token_bytes(16)
    return salt.hex() + ":" + hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1).hex()

def check_pw(pw, stored):
    return hmac.compare_digest(hash_pw(pw, bytes.fromhex(stored.split(":")[0])), stored)

hits = collections.defaultdict(collections.deque)
def rate(key, limit, per=60):
    q, t = hits[key], time.monotonic()
    while q and q[0] < t - per: q.popleft()
    if len(q) >= limit: fail(429, "rate_limited")
    q.append(t)

def user_of(request: Request):
    try:
        uid = jwt.decode(request.cookies.get("session", ""), SECRET, algorithms=["HS256"])["sub"]
    except jwt.PyJWTError:
        fail(401, "not_authenticated")
    u = db.one("SELECT * FROM users WHERE id=?", uid)
    if not u or u["disabled"]: fail(401, "not_authenticated")
    return u

def public(u):
    return {k: u[k] for k in ("id", "email", "role", "plan", "disabled", "created_at")}

def session(u):
    r = JSONResponse(public(u))
    token = jwt.encode({"sub": u["id"], "exp": int(time.time()) + 7*86400}, SECRET, algorithm="HS256")
    r.set_cookie("session", token, max_age=7*86400, httponly=True, samesite="strict", secure=COOKIE_SECURE)
    return r

async def body(request, model):
    try:
        return model.model_validate_json(await request.body())
    except ValidationError as e:
        fail(422, "; ".join(f'{".".join(map(str, x["loc"]))}: {x["msg"]}' for x in e.errors()[:4]))

async def register(request):
    rate(("auth", request.client.host), int(os.getenv("AUTH_RATE_LIMIT", "10")))
    c = await body(request, Credentials)
    closed = db.one("SELECT value FROM app_settings WHERE name='registration'")
    if closed and closed["value"] == "closed": fail(403, "registration_closed")
    email = c.email.lower()
    if db.one("SELECT 1 FROM users WHERE email=?", email): fail(409, "email_taken")
    role = "admin" if email == os.getenv("ADMIN_EMAIL", "").lower() and email else "user"
    uid = db.new_id()
    pw = await run_in_threadpool(hash_pw, c.password)
    db.q("INSERT INTO users(id,email,password_hash,role,created_at) VALUES(?,?,?,?,?)", uid, email, pw, role, db.now())
    return session(db.one("SELECT * FROM users WHERE id=?", uid))

async def login(request):
    rate(("auth", request.client.host), int(os.getenv("AUTH_RATE_LIMIT", "10")))
    c = await body(request, Credentials)
    u = db.one("SELECT * FROM users WHERE email=?", c.email.lower())
    if not u or u["disabled"] or not await run_in_threadpool(check_pw, c.password, u["password_hash"]):
        fail(401, "bad_credentials")
    return session(u)

async def logout(request):
    r = JSONResponse({}); r.delete_cookie("session"); return r

async def me(request):
    return JSONResponse(public(user_of(request)))

async def config(request):
    return JSONResponse({"providers": providers.status(), "catalog": CATALOG, "room_types": ROOM_TYPES,
                         "styles": {k: list(v[:5]) for k, v in designs.STYLES.items()},
                         "max_upload_mb": MAX_BYTES // 1024 // 1024})

# ---------- projects ----------
def owned(request):
    u = user_of(request)
    p = db.one("SELECT * FROM projects WHERE id=? AND user_id=?", request.path_params["pid"], u["id"])
    if not p: fail(404, "not_found")     # same answer for other users' projects
    p["scene"] = json.loads(p["scene"])
    return u, p

def concepts_of(pid):
    rows = db.q("SELECT * FROM design_concepts WHERE project_id=? ORDER BY created_at DESC, rowid DESC", pid)
    return [{**r, "data": json.loads(r["data"]), "image": bool(r["image"])} for r in rows]

def full(pid):
    p = db.one("SELECT * FROM projects WHERE id=?", pid); p["scene"] = json.loads(p["scene"])
    p["photos"] = db.q("SELECT id,filename,width,height,bytes FROM room_photos WHERE project_id=? ORDER BY created_at, rowid", pid)
    a = db.one("SELECT * FROM room_analysis WHERE project_id=? ORDER BY created_at DESC, rowid DESC LIMIT 1", pid)
    p["analysis"] = {"provider": a["provider"], **json.loads(a["result"])} if a else None
    p["concepts"] = concepts_of(pid)
    p["versions"] = [{**v, "scene": json.loads(v["scene"])} for v in
                     db.q("SELECT id,label,scene,created_at FROM project_versions WHERE project_id=? ORDER BY created_at DESC, rowid DESC", pid)]
    p["issues"] = layout.validate(p["scene"])
    return p

async def projects(request):
    u = user_of(request)
    if request.method == "GET":
        rows = db.q("""SELECT p.id,p.name,p.room_type,p.updated_at,
          (SELECT id FROM room_photos WHERE project_id=p.id LIMIT 1) AS cover
          FROM projects p WHERE user_id=? ORDER BY updated_at DESC""", u["id"])
        return JSONResponse(rows)
    b = await body(request, ProjectIn)
    if b.room_type not in ROOM_TYPES: fail(422, "bad_room_type")
    pid = db.new_id()
    db.q("INSERT INTO projects(id,user_id,name,room_type,description,scene,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
         pid, u["id"], b.name, b.room_type, b.description, (b.scene or Scene()).model_dump_json(), db.now(), db.now())
    return JSONResponse(full(pid), 201)

async def project(request):
    _, p = owned(request)
    if request.method == "DELETE":
        db.q("DELETE FROM projects WHERE id=?", p["id"])
        shutil.rmtree(db.UPLOADS / p["id"], ignore_errors=True)
        return JSONResponse({})
    if request.method == "PATCH":
        b = await body(request, ProjectPatch)
        if b.room_type and b.room_type not in ROOM_TYPES: fail(422, "bad_room_type")
        if b.revision is not None and b.revision != p["revision"]: fail(409, "stale_revision")
        db.q("UPDATE projects SET name=?,room_type=?,description=?,scene=?,revision=revision+1,updated_at=? WHERE id=?",
             b.name or p["name"], b.room_type or p["room_type"],
             p["description"] if b.description is None else b.description,
             b.scene.model_dump_json() if b.scene else json.dumps(p["scene"]), db.now(), p["id"])
    return JSONResponse(full(p["id"]))

async def duplicate(request):
    u, p = owned(request); pid = db.new_id()
    db.q("INSERT INTO projects(id,user_id,name,room_type,description,scene,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
         pid, u["id"], (p["name"] + " (2)")[:100], p["room_type"], p["description"], json.dumps(p["scene"]), db.now(), db.now())
    for r in db.q("SELECT * FROM room_photos WHERE project_id=?", p["id"]):
        nid = db.new_id(); (db.UPLOADS / pid).mkdir(exist_ok=True)
        shutil.copy(db.UPLOADS / p["id"] / r["id"], db.UPLOADS / pid / nid)
        db.q("INSERT INTO room_photos VALUES(?,?,?,?,?,?,?,?)", nid, pid, r["filename"], r["mime"], r["width"], r["height"], r["bytes"], db.now())
    return JSONResponse(full(pid), 201)

async def versions(request):
    _, p = owned(request)
    label = str((await request.json()).get("label") or db.now())[:80]
    db.q("INSERT INTO project_versions VALUES(?,?,?,?,?)", db.new_id(), p["id"], label, json.dumps(p["scene"]), db.now())
    return JSONResponse(full(p["id"]), 201)

# ---------- photos ----------
def process_image(raw):
    try:
        with Image.open(io.BytesIO(raw)) as im:
            if im.format not in ("JPEG", "PNG", "WEBP"): fail(415, "bad_type")
            if min(im.size) < 320: fail(422, "image_too_small")
            if max(im.size) > 8000: fail(422, "image_too_large")
            im = ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((2048, 2048))
            out = io.BytesIO(); im.save(out, "JPEG", quality=90)   # re-encoding strips EXIF/GPS
            return out.getvalue(), im.size
    except HTTPException:
        raise
    except Exception:
        fail(415, "bad_type")

async def upload(request):
    u, p = owned(request)
    rate(("upload", u["id"]), 60)
    if int(request.headers.get("content-length") or 0) > MAX_BYTES + 100_000: fail(413, "too_big")
    if db.one("SELECT COUNT(*) n FROM room_photos WHERE project_id=?", p["id"])["n"] >= MAX_PHOTOS: fail(422, "too_many_photos")
    form = await request.form(max_files=1)
    f = form.get("file")
    if f is None or isinstance(f, str): fail(422, "file_missing")
    raw = await f.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES: fail(413, "too_big")
    data, size = await run_in_threadpool(process_image, raw)
    nid = db.new_id(); (db.UPLOADS / p["id"]).mkdir(exist_ok=True)
    (db.UPLOADS / p["id"] / nid).write_bytes(data)
    db.q("INSERT INTO room_photos VALUES(?,?,?,?,?,?,?,?)", nid, p["id"], (f.filename or "photo")[:120], "image/jpeg", *size, len(data), db.now())
    return JSONResponse(full(p["id"]), 201)

async def photo(request):
    _, p = owned(request)
    r = db.one("SELECT * FROM room_photos WHERE id=? AND project_id=?", request.path_params["iid"], p["id"])
    if not r: fail(404, "not_found")
    path = db.UPLOADS / p["id"] / r["id"]
    if request.method == "DELETE":
        db.q("DELETE FROM room_photos WHERE id=?", r["id"]); path.unlink(missing_ok=True)
        return JSONResponse(full(p["id"]))
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=600"})

# ---------- layouts, concepts, AI jobs ----------
async def arrange(request):
    _, p = owned(request)
    return JSONResponse(await run_in_threadpool(layout.arrangements, p["scene"], 3))

async def make_concepts(request):
    u, p = owned(request)
    rate(("concepts", u["id"]), 20)
    b = await request.json()
    style = b.get("style")
    if style not in designs.STYLES: fail(422, "bad_style")
    for c in await run_in_threadpool(designs.concepts, p["scene"], p["room_type"], style):
        db.q("INSERT INTO design_concepts(id,project_id,kind,style,data,created_at) VALUES(?,?,?,?,?,?)",
             db.new_id(), p["id"], c["kind"], style, json.dumps(c), db.now())
    return JSONResponse(full(p["id"]), 201)

def set_job(jid, **kw):
    kw["updated_at"] = db.now()
    db.q(f"UPDATE ai_jobs SET {','.join(k + '=?' for k in kw)} WHERE id=?", *kw.values(), jid)

def start_job(u, p, kind, work):
    if db.one("SELECT COUNT(*) n FROM ai_jobs WHERE user_id=? AND status IN ('queued','running')", u["id"])["n"] >= 3:
        fail(429, "too_many_jobs")
    jid = db.new_id()
    db.q("INSERT INTO ai_jobs(id,user_id,project_id,kind,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
         jid, u["id"], p["id"], kind, "queued", db.now(), db.now())
    def run():
        try:
            set_job(jid, status="running", progress=10)
            result = work()
            set_job(jid, status="done", progress=100, result=json.dumps(result))
        except Exception as e:
            log_error(f"job {kind} {jid}: {e}\n{traceback.format_exc()[-800:]}")
            set_job(jid, status="failed", error=str(e)[:300])
    jobs_pool.submit(run)
    return JSONResponse({"id": jid, "status": "queued"}, 202)

def photo_bytes(pid, limit=4):
    return [(db.UPLOADS / pid / r["id"]).read_bytes() for r in
            db.q("SELECT id FROM room_photos WHERE project_id=? ORDER BY created_at, rowid LIMIT ?", pid, limit)]

def provider_or_409(kind):
    try: return providers.get(kind)
    except providers.NotConfigured as e: fail(409, f"not_configured: {e}")

async def analyze(request):
    u, p = owned(request)
    rate(("ai", u["id"]), 10)
    prov = provider_or_409("vision")
    imgs = photo_bytes(p["id"])
    if not imgs: fail(422, "no_photos")
    hint = f'Room type: {p["room_type"]}. User notes: {p["description"]}. User room size: {p["scene"]["room"]}'
    def work():
        a = prov.analyze(imgs, hint)
        db.q("INSERT INTO room_analysis VALUES(?,?,?,?,?)", db.new_id(), p["id"], prov.name, a.model_dump_json(), db.now())
        return {"furniture": len(a.furniture)}
    return start_job(u, p, "analysis", work)

async def render(request):
    u, p = owned(request)
    rate(("ai", u["id"]), 10)
    c = db.one("SELECT * FROM design_concepts WHERE id=? AND project_id=?", request.path_params["cid"], p["id"])
    if not c: fail(404, "not_found")
    prov = provider_or_409("image")
    imgs = photo_bytes(p["id"], 1)
    if not imgs: fail(422, "no_photos")
    data = json.loads(c["data"])
    prompt = (f'photorealistic interior photograph, {c["style"].replace("_", " ")} {p["room_type"]}, same room architecture, '
              f'same windows and doors, furniture: {", ".join(i["model"].replace("_", " ") for i in data["scene"]["items"])}')
    strength = {"optimize": 0.35, "hybrid": 0.55, "redesign": 0.72}[c["kind"]]
    def work():
        out = prov.redesign(imgs[0], prompt, strength)
        im = Image.open(io.BytesIO(out)).convert("RGB"); name = f"concept-{c['id']}.jpg"
        (db.UPLOADS / p["id"]).mkdir(exist_ok=True); im.save(db.UPLOADS / p["id"] / name, "JPEG", quality=92)
        db.q("UPDATE design_concepts SET image=? WHERE id=?", name, c["id"])
        return {"concept": c["id"]}
    return start_job(u, p, "image", work)

async def concept_image(request):
    _, p = owned(request)
    c = db.one("SELECT image FROM design_concepts WHERE id=? AND project_id=?", request.path_params["cid"], p["id"])
    if not c or not c["image"]: fail(404, "not_found")
    return FileResponse(db.UPLOADS / p["id"] / c["image"], media_type="image/jpeg")

async def explain(request):
    u, p = owned(request)
    rate(("ai", u["id"]), 10)
    c = db.one("SELECT * FROM design_concepts WHERE id=? AND project_id=?", request.path_params["cid"], p["id"])
    if not c: fail(404, "not_found")
    prov = provider_or_409("text")
    lang = {"uz": "Uzbek", "ru": "Russian", "en": "English"}.get(request.query_params.get("lang"), "Uzbek")
    data = json.loads(c["data"])
    prompt = f"Explain in {lang}, in under 120 words, this interior layout. Do not invent measurements. Data: " + json.dumps(data)[:6000]
    def work():
        data["explanation"] = prov.explain(prompt)[:2000]
        db.q("UPDATE design_concepts SET data=? WHERE id=?", json.dumps(data), c["id"])
        return {"concept": c["id"]}
    return start_job(u, p, "text", work)

async def job(request):
    u = user_of(request)
    j = db.one("SELECT id,kind,status,progress,error FROM ai_jobs WHERE id=? AND user_id=?", request.path_params["jid"], u["id"])
    if not j: fail(404, "not_found")
    return JSONResponse(j)

async def report(request):
    _, p = owned(request)
    data = await run_in_threadpool(pdf.report, p, concepts_of(p["id"])[:3], request.query_params.get("lang", "uz"))
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": 'attachment; filename="interia-report.pdf"'})

# ---------- admin ----------
def admin_only(fn):
    @functools.wraps(fn)
    async def wrapper(request):
        if user_of(request)["role"] != "admin": fail(403, "forbidden")
        return await fn(request)
    return wrapper

@admin_only
async def admin_overview(request):
    n = lambda sql: db.one(sql)["n"]
    s = db.one("SELECT value FROM app_settings WHERE name='registration'")
    return JSONResponse({
        "stats": {"users": n("SELECT COUNT(*) n FROM users"), "projects": n("SELECT COUNT(*) n FROM projects"),
                  "concepts": n("SELECT COUNT(*) n FROM design_concepts"), "ai_jobs": n("SELECT COUNT(*) n FROM ai_jobs"),
                  "ai_images": n("SELECT COUNT(*) n FROM design_concepts WHERE image IS NOT NULL"),
                  "storage_mb": round(sum(f.stat().st_size for f in db.UPLOADS.rglob("*") if f.is_file()) / 1e6, 2)},
        "providers": providers.status(),
        "users": db.q("SELECT id,email,role,plan,disabled,created_at FROM users ORDER BY created_at DESC LIMIT 200"),
        "jobs": db.q("SELECT id,kind,status,error,updated_at FROM ai_jobs ORDER BY updated_at DESC LIMIT 50"),
        "errors": db.q("SELECT message,created_at FROM error_logs ORDER BY created_at DESC LIMIT 50"),
        "settings": {"registration": s["value"] if s else "open"}})

@admin_only
async def admin_user(request):
    b = await request.json(); uid = request.path_params["uid"]
    if uid == user_of(request)["id"] and b.get("disabled"): fail(422, "cannot_disable_self")
    if "disabled" in b: db.q("UPDATE users SET disabled=? WHERE id=?", int(bool(b["disabled"])), uid)
    if b.get("plan") in ("free", "pro"): db.q("UPDATE users SET plan=? WHERE id=?", b["plan"], uid)
    return JSONResponse({})

@admin_only
async def admin_settings(request):
    v = (await request.json()).get("registration")
    if v not in ("open", "closed"): fail(422, "bad_value")
    db.q("INSERT INTO app_settings VALUES('registration',?) ON CONFLICT(name) DO UPDATE SET value=excluded.value", v)
    return JSONResponse({})

class Guard(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        # CSRF: state-changing API calls need a header that cross-site forms cannot send
        if request.url.path.startswith("/api/") and request.method not in ("GET", "HEAD") \
                and request.headers.get("x-interia") != "1":
            return JSONResponse({"error": "csrf"}, 403)
        try:
            r = await call_next(request)
        except Exception as e:
            log_error(f"{request.method} {request.url.path}: {e!r}")
            return JSONResponse({"error": "server_error"}, 500)
        r.headers["X-Content-Type-Options"] = "nosniff"
        r.headers["X-Frame-Options"] = "DENY"
        r.headers["Referrer-Policy"] = "no-referrer"
        return r

async def http_error(request, exc):
    return JSONResponse({"error": exc.detail}, exc.status_code)

P = "/api/projects/{pid}"
routes = [
    Route("/api/auth/register", register, methods=["POST"]), Route("/api/auth/login", login, methods=["POST"]),
    Route("/api/auth/logout", logout, methods=["POST"]), Route("/api/me", me), Route("/api/config", config),
    Route("/api/projects", projects, methods=["GET", "POST"]),
    Route(P, project, methods=["GET", "PATCH", "DELETE"]), Route(P + "/duplicate", duplicate, methods=["POST"]),
    Route(P + "/versions", versions, methods=["POST"]), Route(P + "/photos", upload, methods=["POST"]),
    Route(P + "/photos/{iid}", photo, methods=["GET", "DELETE"]),
    Route(P + "/arrange", arrange, methods=["POST"]), Route(P + "/concepts", make_concepts, methods=["POST"]),
    Route(P + "/analyze", analyze, methods=["POST"]),
    Route(P + "/concepts/{cid}/render", render, methods=["POST"]),
    Route(P + "/concepts/{cid}/explain", explain, methods=["POST"]),
    Route(P + "/concepts/{cid}/image", concept_image), Route(P + "/report.pdf", report),
    Route("/api/jobs/{jid}", job), Route("/api/admin", admin_overview),
    Route("/api/admin/users/{uid}", admin_user, methods=["PATCH"]),
    Route("/api/admin/settings", admin_settings, methods=["PUT"]),
]
DIST = db.ROOT.parent / "frontend" / "dist"
if DIST.exists():
    routes.append(Mount("/", StaticFiles(directory=DIST, html=True)))
app = Starlette(routes=routes, middleware=[Middleware(Guard)], exception_handlers={HTTPException: http_error})
