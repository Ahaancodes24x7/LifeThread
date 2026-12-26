"""Vercel entry point: serves the FastAPI app (backend/app) as one Python function for every /api/* route."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.main import app  # noqa: E402,F401  (Vercel looks for an ASGI callable named `app`)
