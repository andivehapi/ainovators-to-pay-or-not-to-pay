"""Settings from the environment (.env), with the names the template asks for."""

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

LLM_NAME = os.getenv("LLM_NAME", "apertus-v1-5-70b")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://gateway.keera.ch/api/v1").rstrip("/")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")

DATA = ROOT / "data"
CACHE = ROOT / "cache"  # every model answer, so a rerun gives the same submission
LOGS = ROOT / "logs"
WORKERS = int(os.getenv("WORKERS", "6"))
