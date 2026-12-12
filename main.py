"""Vercel entrypoint for the FastAPI app stored in the backend subdirectory."""

import os
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent / "AI-SEM-PRJ-backend"
sys.path.insert(0, str(BACKEND_ROOT))

# Backend model and dataset paths are relative to the backend project root.
os.chdir(BACKEND_ROOT)

from app.main import app  # noqa: E402

