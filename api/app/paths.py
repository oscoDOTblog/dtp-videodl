"""Shared path and environment helpers for VideoDL."""

from __future__ import annotations

import os
from pathlib import Path

DATA_DIR = Path(os.environ.get("DATA_DIR", "/data"))
COOKIES_DIR = Path(os.environ.get("COOKIES_DIR", "/cookies")).resolve()
COOKIES_FILE = COOKIES_DIR / "youtube.cookies.txt"
COOKIES_META_FILE = COOKIES_DIR / "youtube.cookies.meta.json"
JOBS_DIR = DATA_DIR / "jobs"
OUT_DIR = DATA_DIR / "out"
QUEUE_DB_PATH = DATA_DIR / "queue.sqlite3"

MAX_DOWNLOAD_WORKERS = max(0, int(os.environ.get("MAX_DOWNLOAD_WORKERS", "1")))
LEASE_SECONDS = int(os.environ.get("QUEUE_LEASE_SECONDS", "600"))


def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    JOBS_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    COOKIES_DIR.mkdir(parents=True, exist_ok=True)
