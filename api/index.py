"""Vercel Python Serverless Function entrypoint for HostelOS AI backend."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("VERCEL", "1")
os.environ.setdefault("DATA_DIR", "/tmp/hostel_ai_data")
os.environ.setdefault("UPLOAD_DIR", "/tmp/hostel_ai_uploads")
os.environ.setdefault("SEED_DEMO_DATA", "true")
os.environ.setdefault("COOKIE_SECURE", "true")

from app import app  # noqa: E402
from db import init_db  # noqa: E402
from seed import seed_if_empty  # noqa: E402

# Ensure schema and demo data exist on cold start (serverless lifespan fallback)
init_db()
seed_if_empty()

__all__ = ["app"]
