"""API and engine tests against a real server process. Run: python -m pytest tests -q"""
import io, json, os, pathlib, socket, subprocess, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import pytest, requests
from PIL import Image

BACKEND = pathlib.Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))
from app import layout, designs

def port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

def start(**env):
    p = port(); d = tempfile.mkdtemp()
    base = {k: v for k, v in os.environ.items() if not k.startswith(("AI_", "OPENAI", "OLLAMA", "COMFY"))}
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(p), "--log-level", "warning"],
        cwd=BACKEND, env={**base, "DATA_DIR": d, "ADMIN_EMAIL": "boss@example.com", "AUTH_RATE_LIMIT": "100",
                          "no_proxy": "127.0.0.1,localhost", **env})
    url = f"http://127.0.0.1:{p}"
    for _ in range(100):
        try: requests.get(url + "/api/config", timeout=1); break
        except requests.RequestException: time.sleep(0.1)
    return proc, url

@pytest.fixture(scope="module")
def server():
    proc, url = start(); yield url; proc.kill()

class C:
    def __init__(self, url, email=None):
        self.url = url; self.s = requests.Session(); self.s.trust_env = False; self.s.headers["x-interia"] = "1"
        if email:
            r = self.post("/api/auth/register", json={"email": email, "password": "password123"})
            assert r.status_code == 200, r.text
    def __getattr__(self, m):
        return lambda path, **kw: getattr(self.s, m)(self.url + path, **kw)

def image(fmt="PNG", size=(800, 600)):
    b = io.BytesIO(); Image.new("RGB", size, "#998877").save(b, fmt); return b.getvalue()

def room_scene(**extra):
    return {"room": {"width": 4.5, "depth": 4.0, "height": 2.7, "source": "measured"}, "wall_color": "#eeeeee",
            "floor_color": "#ccaa88", "cameras": [], "items": [], "openings": [
            {"id": "d", "type": "door", "wall": "front", "offset": 0.3, "width": 0.9, "height": 2.1, "sill": 0},
            {"id": "w", "type": "window", "wall": "back", "offset": 1.5, "width": 1.4, "height": 1.3, "sill": 0.9}], **extra}

def furnished():
    s = room_scene()
    s["items"] = [designs.make_item(k, "japandi", True) for k in ("sofa3", "coffee_table", "tv_stand", "bookshelf")]
    for n, i in enumerate(s["items"]):   # deliberately bad: stacked in one corner
        i["x"], i["z"] = 1.2, 1.0
    return s

def new_project(c, scene=None, kind="bedroom"):
    r = c.post("/api/projects", json={"name": "Room", "room_type": kind, "scene": scene or room_scene()})
    assert r.status_code == 201, r.text
    return r.json()

# ---------- engine ----------
def test_engine_resolves_overlaps():
    s = furnished()
    assert layout.validate(s)
    options = layout.arrangements(s)
    assert len(options) >= 2
    for o in options:
        assert not o["unplaced"] and not o["issues"], o
        assert [i["id"] for i in o["scene"]["items"]] == [i["id"] for i in s["items"]]
        assert [(i["w"], i["d"]) for i in o["scene"]["items"]] == [(i["w"], i["d"]) for i in s["items"]]

def test_engine_reports_what_cannot_fit():
    s = room_scene(); s["room"] = {"width": 1.6, "depth": 1.6, "height": 2.7, "source": "user"}; s["openings"] = []
    s["items"] = [designs.make_item("sofa3", "boho", True)]
    r = layout.arrange(s)
    assert r["unplaced"] == [s["items"][0]["id"]] and r["issues"]

def test_every_style_and_room_type_is_valid():
    for n, rt in enumerate(designs.ESSENTIAL):
        style = list(designs.STYLES)[n % 12]
        for c in designs.concepts(room_scene(), rt, style):
            assert not c["issues"], (rt, c["kind"], c["issues"])

# ---------- A: upload and analysis ----------
def test_a_upload_validation_and_privacy(server):
    c = C(server, "a@example.com"); p = new_project(c)
    url = f"/api/projects/{p['id']}/photos"
    for fmt in ("JPEG", "PNG", "WEBP"):
        r = c.post(url, files={"file": ("r." + fmt, image(fmt))}); assert r.status_code == 201, r.text
    assert c.post(url, files={"file": ("x.jpg", b"not an image")}).status_code == 415
    assert c.post(url, files={"file": ("g.gif", image("GIF"))}).status_code == 415
    assert c.post(url, files={"file": ("s.png", image(size=(100, 100)))}).status_code == 422
    assert c.post(url, files={"file": ("b.png", b"0" * (13 * 1024 * 1024))}).status_code == 413
    iid = r.json()["photos"][0]["id"]
    assert c.get(f"{url}/{iid}").headers["content-type"] == "image/jpeg"
    assert C(server).get(f"{url}/{iid}").status_code == 401
    assert C(server, "other@example.com").get(f"{url}/{iid}").status_code == 404

def test_j_no_provider_never_fakes(server):
    c = C(server, "j@example.com"); p = new_project(c)
    r = c.post(f"/api/projects/{p['id']}/analyze"); assert r.status_code == 409 and "not_configured" in r.json()["error"]
    assert c.get(f"/api/projects/{p['id']}").json()["analysis"] is None
    assert all(not v["configured"] for v in c.get("/api/config").json()["providers"].values())
    r = c.post(f"/api/projects/{p['id']}/concepts", json={"style": "japandi"}); assert r.status_code == 201
    cid = r.json()["concepts"][0]["id"]
    assert c.post(f"/api/projects/{p['id']}/concepts/{cid}/render").status_code == 409

# ---------- B, C, D ----------
def test_bcd_arrangements_and_concepts(server):
    c = C(server, "b@example.com"); p = new_project(c, furnished(), "living")
    assert len(c.post(f"/api/projects/{p['id']}/arrange").json()) >= 2
    got = {k["kind"]: k["data"] for k in c.post(f"/api/projects/{p['id']}/concepts", json={"style": "scandinavian"}).json()["concepts"]}
    ids = {i["id"] for i in p["scene"]["items"]}
    assert {i["id"] for i in got["optimize"]["scene"]["items"]} == ids and not got["optimize"]["new_items"]
    assert ids < {i["id"] for i in got["hybrid"]["scene"]["items"]} and got["hybrid"]["new_items"]
    assert not ids & {i["id"] for i in got["redesign"]["scene"]["items"]}

# ---------- H: persistence, versions, project management ----------
def test_h_save_reopen_versions(server):
    c = C(server, "h@example.com"); p = new_project(c, furnished(), "living")
    base = f"/api/projects/{p['id']}"
    c.post(base + "/versions", json={"label": "v1"})
    scene = p["scene"]; scene["items"][0].update(x=3.21, z=2.34, rot=90)
    r = c.patch(base, json={"scene": scene, "revision": p["revision"]}); assert r.status_code == 200
    assert c.patch(base, json={"scene": scene, "revision": p["revision"]}).status_code == 409
    again = C(server); again.post("/api/auth/login", json={"email": "h@example.com", "password": "password123"})
    q = again.get(base).json()
    assert (q["scene"]["items"][0]["x"], q["scene"]["items"][0]["z"], q["scene"]["items"][0]["rot"]) == (3.21, 2.34, 90)
    assert q["versions"][0]["scene"]["items"][0]["x"] == 1.2
    assert c.patch(base, json={"name": "New name"}).json()["name"] == "New name"
    d = c.post(base + "/duplicate").json(); assert d["id"] != p["id"] and d["scene"] == q["scene"]
    assert c.delete("/api/projects/" + d["id"]).status_code == 200 and c.get("/api/projects/" + d["id"]).status_code == 404
    for lang in ("uz", "en", "ru"):
        r = c.get(base + "/report.pdf?lang=" + lang); assert r.content[:4] == b"%PDF"

# ---------- I: authorization and security ----------
def test_i_admin_and_isolation(server):
    u = C(server, "i@example.com"); p = new_project(u)
    assert u.get("/api/admin").status_code == 403
    assert u.put("/api/admin/settings", json={"registration": "closed"}).status_code == 403
    assert C(server).get("/api/admin").status_code == 401
    admin = C(server, "boss@example.com")
    d = admin.get("/api/admin").json(); assert d["stats"]["users"] >= 2 and "password_hash" not in json.dumps(d)
    assert admin.get("/api/projects/" + p["id"]).status_code == 404
    uid = next(x["id"] for x in d["users"] if x["email"] == "i@example.com")
    admin.patch("/api/admin/users/" + uid, json={"disabled": True})
    assert u.get("/api/me").status_code == 401
    no_header = requests.post(server + "/api/auth/login", json={}, proxies={"http": None})
    assert no_header.status_code == 403
    assert C(server).post("/api/projects", json={"name": "x"}).status_code == 401
    bad = C(server, "v@example.com").post("/api/projects", json={"name": "x", "scene": room_scene(wall_color="red")})
    assert bad.status_code == 422

def test_auth_rate_limit():
    proc, url = start(AUTH_RATE_LIMIT="3")
    try:
        c = C(url); codes = [c.post("/api/auth/login", json={"email": "n@example.com", "password": "password123"}).status_code for _ in range(5)]
        assert codes == [401, 401, 401, 429, 429]
    finally: proc.kill()

# ---------- provider adapters against stand-in servers (protocol only, no model) ----------
class Fake(BaseHTTPRequestHandler):
    log_message = lambda *a: None
    def send(self, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(200); self.send_header("content-type", ctype); self.send_header("content-length", str(len(data))); self.end_headers(); self.wfile.write(data)
    def do_POST(self):
        raw = self.rfile.read(int(self.headers["content-length"]))
        if self.path == "/api/chat":
            req = json.loads(raw)
            if "images" in req["messages"][0]:
                content = json.dumps({"furniture": [{"name": "Stub sofa", "category": "sofa", "bbox": [0, 0, 1, 1], "confidence": .5, "width": 2, "height": .8, "depth": .9}]})
            else: content = "stub explanation"
            self.send({"message": {"content": content}})
        elif self.path == "/upload/image": self.send({"name": "room.png"})
        elif self.path == "/prompt":
            assert json.loads(raw)["prompt"]["7"]["inputs"]["denoise"] > 0; self.send({"prompt_id": "p1"})
    def do_GET(self):
        if self.path.startswith("/history"): self.send({"p1": {"outputs": {"9": {"images": [{"filename": "a.png", "subfolder": "", "type": "output"}]}}}})
        else: self.send(image(), "image/png")

def test_adapters_and_jobs():
    fake = ThreadingHTTPServer(("127.0.0.1", 0), Fake); threading.Thread(target=fake.serve_forever, daemon=True).start()
    u = f"http://127.0.0.1:{fake.server_port}"
    proc, url = start(AI_VISION_PROVIDER="ollama", AI_TEXT_PROVIDER="ollama", AI_IMAGE_PROVIDER="comfyui", OLLAMA_URL=u, COMFYUI_URL=u)
    try:
        c = C(url, "p@example.com"); p = new_project(c); base = f"/api/projects/{p['id']}"
        c.post(base + "/photos", files={"file": ("r.png", image())})
        cid = c.post(base + "/concepts", json={"style": "boho"}).json()["concepts"][0]["id"]
        def wait(r):
            assert r.status_code == 202, r.text
            for _ in range(100):
                j = c.get("/api/jobs/" + r.json()["id"]).json()
                if j["status"] in ("done", "failed"): assert j["status"] == "done", j; return
                time.sleep(0.1)
            raise AssertionError("job timeout")
        wait(c.post(base + "/analyze")); wait(c.post(f"{base}/concepts/{cid}/render")); wait(c.post(f"{base}/concepts/{cid}/explain"))
        q = c.get(base).json()
        assert q["analysis"]["furniture"][0]["name"] == "Stub sofa"
        assert c.get(f"{base}/concepts/{cid}/image").headers["content-type"] == "image/jpeg"
        fake.shutdown(); fake.server_close()
        r = c.post(base + "/analyze"); j = {}
        for _ in range(100):
            j = c.get("/api/jobs/" + r.json()["id"]).json()
            if j["status"] == "failed": break
            time.sleep(0.1)
        assert j["status"] == "failed" and j["error"]
    finally: proc.kill()

def test_translation_keys_match():
    d = BACKEND.parent / "frontend" / "src" / "i18n"
    keys = [set(json.loads((d / f"{l}.json").read_text())) for l in ("uz", "en", "ru")]
    assert keys[0] == keys[1] == keys[2]
