"""Resumable model download against a local file server."""
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
import support

DATA = bytes(range(256)) * 20000


class Files(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        header = self.headers.get("Range")
        start = int(header.split("=")[1].rstrip("-")) if header else 0
        if start >= len(DATA):
            self.send_response(416)
            self.end_headers()
            return
        self.send_response(206 if header else 200)
        self.send_header("Content-Length", str(len(DATA) - start))
        self.end_headers()
        self.wfile.write(DATA[start:])


@pytest.mark.parametrize("already", [0, 1000, len(DATA) + 5])
def test_fetch_resumes(tmp_path, monkeypatch, already):
    from app import db, models

    server = ThreadingHTTPServer(("127.0.0.1", 0), Files)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    support.configure(tmp_path, "http://127.0.0.1:1")
    db.init()
    monkeypatch.setitem(models.CATALOG["upscaler"], "url", f"http://127.0.0.1:{server.server_port}/f")
    final = models.local_path("upscaler")
    final.unlink()
    if already:
        final.with_suffix(".pth.part").write_bytes((DATA + b"xxxxx")[:already])
    models._fetch_file("upscaler", {"done": 0, "total": 0})
    assert final.read_bytes() == DATA
    server.shutdown()
