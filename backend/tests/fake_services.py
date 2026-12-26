"""TEST-ONLY HTTP stand-ins for Ollama and ComfyUI. They check the requests the
app sends; they do NOT generate real images or text."""
import io
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from PIL import Image, ImageOps

SEEN = {"workflows": [], "uploads": {}, "results": {}, "calls": []}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, data, code=200, kind="application/json"):
        body = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_HEAD(self):
        self.send({}, 404)

    def do_GET(self):
        if self.path == "/api/tags":
            self.send({"models": [{"name": "qwen3.5:4b", "size": 3_400_000_000}]})
        elif self.path == "/api/version":
            self.send({"version": "fake"})
        elif self.path == "/system_stats":
            self.send({"devices": [{"type": "cpu"}]})
        elif self.path.startswith("/history/"):
            pid = self.path.rsplit("/", 1)[1]
            self.send({pid: {"status": {"status_str": "success", "completed": True}, "outputs": {
                "save": {"images": [{"filename": pid, "subfolder": "", "type": "output"}]}}}})
        elif self.path.startswith("/view"):
            pid = re.search(r"filename=([^&]+)", self.path).group(1)
            self.send(SEEN["results"][pid], kind="image/png")
        else:
            self.send({}, 404)

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        SEEN["calls"].append(self.path)
        if self.path == "/upload/image":
            name = re.search(rb'filename="([^"]+)"', raw).group(1).decode()
            start = raw.index(b"\x89PNG")
            SEEN["uploads"][name] = raw[start:]
            self.send({"name": name})
        elif self.path == "/prompt":
            graph = json.loads(raw)["prompt"]
            for node in graph.values():
                for value in node["inputs"].values():
                    if isinstance(value, list):
                        assert value[0] in graph, f"dangling link {value}"
            SEEN["workflows"].append(graph)
            pid = f"p{len(SEEN['workflows'])}"
            source = Image.open(io.BytesIO(SEEN["uploads"][graph["img"]["inputs"]["image"]]))
            out = io.BytesIO()
            ImageOps.invert(source.convert("RGB")).save(out, "PNG")
            SEEN["results"][pid] = out.getvalue()
            self.send({"prompt_id": pid})
        elif self.path == "/api/chat":
            system = json.loads(raw)["messages"][0]["content"]
            if "analyse a photo" in system:
                content = {"room_type": "Living room", "lighting": "daylight", "structure": "one window",
                           "items": [{"name": "sofa", "box": [100, 500, 600, 900]}],
                           "suggestions": ["Face the sofa to the window"]}
            else:
                content = {"positive": "japandi living room", "negative": "blurry",
                           "summary": "Calm oak and linen.", "palette": ["#d8cbb8"],
                           "furniture": ["Low oak table"], "arrangement": ["Keep the window clear"]}
            self.send({"message": {"content": "<think>x</think>\n```json\n" + json.dumps(content) + "\n```"}})
        else:
            self.send({})


def start(port=0):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_address[1]}"
