"""TEST-ONLY: run the API against the fake services (for UI checks)."""
import sys
import tempfile
from pathlib import Path

import support
import fake_services
import uvicorn

support.configure(Path(tempfile.mkdtemp()), fake_services.start())
from app import config
from app.main import app

config.FRONTEND_ORIGINS.append(f"http://127.0.0.1:{sys.argv[1]}")
