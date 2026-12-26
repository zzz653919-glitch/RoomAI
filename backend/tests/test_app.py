import io
import json
import socket
import threading
import time
import urllib.error
import urllib.request

import pytest
import support
import fake_services
import uvicorn
from PIL import Image, ImageChops, ImageDraw


class Client:
    def __init__(self, base):
        self.base, self.cookie = base, ""

    def call(self, method, path, body=None, png=None, headers=None):
        headers, data = dict(headers or {}), None
        if body is not None:
            data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
        if png is not None:
            from app.http import multipart
            data, extra = multipart({}, {"file": ("a.png", png)})
            headers.update(extra)
        if self.cookie:
            headers["Cookie"] = self.cookie
        req = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            res = urllib.request.urlopen(req, timeout=30)
        except urllib.error.HTTPError as exc:
            res = exc
        if res.headers.get("set-cookie"):
            self.cookie = res.headers["set-cookie"].split(";")[0]
        raw = res.read()
        if res.headers.get("content-type", "").startswith("application/json"):
            return res.status, json.loads(raw)
        return res.status, raw

    def wait(self, job_id):
        for _ in range(200):
            _, job = self.call("GET", f"/api/jobs/{job_id}")
            if job["status"] not in ("queued", "running"):
                return job
            time.sleep(0.05)
        raise AssertionError("job stuck")


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    support.configure(tmp_path_factory.mktemp("t"), fake_services.start())
    from app.main import app

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    server = uvicorn.Server(uvicorn.Config(app, port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    admin, other = Client(f"http://127.0.0.1:{port}"), Client(f"http://127.0.0.1:{port}")
    creds = {"email": "a@example.com", "password": "password123"}
    assert admin.call("POST", "/api/auth/register", creds)[1]["is_admin"]
    status, user = other.call("POST", "/api/auth/register",
                              {"email": "b@example.com", "password": "password123"})
    assert status == 200 and not user["is_admin"]
    yield admin, other
    server.should_exit = True


def photo():
    img = Image.new("RGB", (900, 600), (200, 190, 180))
    ImageDraw.Draw(img).rectangle((200, 300, 600, 500), fill=(60, 80, 140))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def upload(client):
    return client.call("POST", "/api/images", png=photo())[1]["id"]


def base(image_id, **extra):
    return {"image_id": image_id, "room_type": "Living room", "style": "Japandi", **extra}


def test_auth_and_access_control(env):
    admin, other = env
    anon = Client(admin.base)
    assert anon.call("GET", "/api/designs")[0] == 401
    assert other.call("GET", "/api/admin/overview")[0] == 403
    image = upload(admin)
    assert other.call("GET", f"/api/images/{image}")[0] == 404
    assert admin.call("GET", f"/api/images/{image}")[0] == 200
    assert admin.call("POST", "/api/projects", {"name": "x"},
                      headers={"Origin": "https://evil.example"})[0] == 403


def test_bad_upload_rejected(env):
    assert env[0].call("POST", "/api/images", png=b"not an image")[0] == 400


def test_full_redesign_variations_save_download_delete(env):
    admin, _ = env
    image = upload(admin)
    _, res = admin.call("POST", "/api/generate", base(image, count=2, seed=5))
    job = admin.wait(res["job_id"])
    assert job["status"] == "done", job
    assert len(job["result"]["design_ids"]) == 2
    graph = fake_services.SEEN["workflows"][-1]
    assert graph["sample"]["inputs"]["seed"] == 6 and "cn" in graph and "lora" in graph
    assert "/free" in fake_services.SEEN["calls"]
    project = admin.call("POST", "/api/projects", {"name": "Flat"})[1]["id"]
    design = job["result"]["design_ids"][0]
    _, saved = admin.call("PATCH", f"/api/designs/{design}", {"saved": True, "project_id": project})
    assert saved["saved"] and saved["settings"]["plan"]["source"] == "qwen3.5:4b"
    assert admin.call("GET", "/api/projects")[1][0]["designs"] == 1
    status, png = admin.call("GET", f"/api/images/{saved['result_id']}?download=1")
    assert status == 200 and png[:4] == b"\x89PNG"
    _, up = admin.call("POST", f"/api/designs/{design}/enhance")
    assert admin.wait(up["job_id"])["status"] == "done"
    assert admin.call("DELETE", f"/api/designs/{design}")[0] == 200
    assert admin.call("GET", f"/api/images/{saved['result_id']}")[0] == 404


def test_masked_edit_keeps_outside_pixels_and_paint(env):
    admin, _ = env
    image = upload(admin)
    assert admin.call("POST", "/api/generate", base(image, tool="floor"))[0] == 400
    _, mask = admin.call("POST", "/api/masks/smart", {"image_id": image, "box": [0.2, 0.45, 0.7, 0.87]})
    _, res = admin.call("POST", "/api/generate", base(image, tool="furniture", mask_id=mask["id"]))
    job = admin.wait(res["job_id"])
    assert job["status"] == "done", job
    graph = fake_services.SEEN["workflows"][-1]
    assert "masked" in graph and "cn" not in graph
    _, designs = admin.call("GET", f"/api/designs?ids={job['result']['design_ids'][0]}")
    original = Image.open(io.BytesIO(admin.call("GET", f"/api/images/{image}")[1])).convert("RGB")
    result = Image.open(io.BytesIO(admin.call("GET", f"/api/images/{designs[0]['result_id']}")[1])).convert("RGB")
    assert result.getpixel((20, 20)) == original.getpixel((20, 20))
    assert ImageChops.difference(result, original).getbbox()
    assert result.getpixel((400, 400)) != original.getpixel((400, 400))
    status, painted = admin.call("POST", "/api/paint",
                                 {"image_id": image, "mask_id": mask["id"], "color": "#8b5cf6"})
    assert status == 200 and painted["design_id"]


def test_analyse(env):
    admin, _ = env
    _, res = admin.call("POST", "/api/analyze", {"image_id": upload(admin)})
    job = admin.wait(res["job_id"])
    assert job["status"] == "done", job
    assert job["result"]["items"][0]["box"] == [0.1, 0.5, 0.6, 0.9]


def test_admin_models_settings_logs(env):
    admin, other = env
    _, listing = admin.call("GET", "/api/admin/models")
    assert {m["id"] for m in listing} >= {"sdxl", "controlnet", "qwen3.5-4b"}
    assert admin.call("POST", "/api/admin/models/sdxl/download", {"confirm": False})[0] == 400
    admin.call("PATCH", "/api/admin/models/controlnet", {"enabled": False})
    _, res = admin.call("POST", "/api/generate", base(upload(admin)))
    job = admin.wait(res["job_id"])
    assert job["status"] == "failed" and "disabled" in job["error"]
    admin.call("PATCH", "/api/admin/models/controlnet", {"enabled": True})
    assert any("disabled" in row["message"] for row in admin.call("GET", "/api/admin/logs")[1])
    assert admin.call("GET", "/api/admin/overview")[1]["users"] == 2
    _, current = admin.call("GET", "/api/admin/settings")
    assert admin.call("PUT", "/api/admin/settings", {**current, "allow_registration": False})[0] == 200
    late = Client(admin.base)
    assert late.call("POST", "/api/auth/register",
                     {"email": "c@example.com", "password": "password123"})[0] == 403
