"""Metadata-only export of a public YouTube channel's Videos tab."""

from __future__ import annotations

import json
import logging
import re
import subprocess
import threading
import uuid
from urllib.parse import quote, unquote, urlsplit

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel, Field

from app.download_service import build_yt_dlp_cmd

router = APIRouter(prefix="/youtube/catalog")
logger = logging.getLogger("videodl.youtube_catalog")
_job_lock = threading.Lock()
_jobs: dict[str, dict] = {}


class CatalogRequest(BaseModel):
    channel_url: str = Field(max_length=512)


def normalize_channel_url(raw_url: str) -> str:
    try:
        url = urlsplit(raw_url.strip())
    except ValueError:
        raise HTTPException(400, "Enter a YouTube channel URL.") from None

    if url.scheme != "https" or url.netloc.lower() not in {
        "youtube.com", "www.youtube.com", "m.youtube.com",
    }:
        raise HTTPException(400, "Enter an https://youtube.com channel URL.")

    path = unquote(url.path).rstrip("/")
    match = re.fullmatch(
        r"/(@[^/\s\\?#]{1,100}|channel/UC[A-Za-z0-9_-]{22})(?:/(?:videos|featured))?",
        path,
    )
    if not match:
        raise HTTPException(400, "Enter a channel URL with @handle or /channel/UC…")
    return f"https://www.youtube.com/{quote(match[1], safe='@/')}/videos"


def extract_catalog(channel_url: str) -> list[dict]:
    cmd = build_yt_dlp_cmd(
        [
            "yt-dlp", "--ignore-config", "--flat-playlist", "--dump-single-json",
            "--skip-download", "--no-warnings", "--socket-timeout", "10",
            "--retries", "1", "--", channel_url,
        ],
        use_cookies=False,
    )
    result = subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=150)
    payload = json.loads(result.stdout)
    if not isinstance(payload, dict) or not isinstance(payload.get("entries"), list):
        raise ValueError("yt-dlp returned an invalid channel catalog")
    entries: dict[str, int] = {}
    for item in payload["entries"]:
        if not isinstance(item, dict):
            continue
        video_id = item.get("id")
        duration = item.get("duration")
        if (
            isinstance(video_id, str)
            and re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id)
            and type(duration) in (int, float)
            and 1 <= duration <= 2**31 - 1
            and item.get("availability") in (None, "public", "unlisted")
        ):
            entries.setdefault(video_id, int(duration))

    return [
        {"id": video_id, "durationSeconds": duration}
        for video_id, duration in entries.items()
    ]


def run_catalog_job(job_id: str, channel_url: str) -> None:
    try:
        entries = extract_catalog(channel_url)
        if entries:
            result = {"status": "completed", "entries": entries}
        else:
            result = {"status": "failed", "error": "No public uploads with a known duration were found."}
    except subprocess.TimeoutExpired:
        result = {"status": "failed", "error": "VideoDL timed out reading the channel. Try again."}
    except (subprocess.CalledProcessError, OSError, ValueError) as exc:
        logger.warning("YouTube catalog failed: %s", getattr(exc, "stderr", None) or exc)
        result = {"status": "failed", "error": "VideoDL couldn’t read this channel. Check the URL and try again."}

    with _job_lock:
        _jobs[job_id].update(result)


@router.post("", status_code=202)
def start_catalog(request: CatalogRequest, tasks: BackgroundTasks) -> dict:
    channel_url = normalize_channel_url(request.channel_url)
    with _job_lock:
        for job in _jobs.values():
            if job["status"] != "running":
                continue
            if job["channelUrl"] == channel_url:
                return dict(job)
            raise HTTPException(409, "VideoDL is already refreshing another channel.")

        if len(_jobs) >= 8:
            del _jobs[next(iter(_jobs))]
        job_id = uuid.uuid4().hex
        job = {"jobId": job_id, "channelUrl": channel_url, "status": "running"}
        _jobs[job_id] = job
        tasks.add_task(run_catalog_job, job_id, channel_url)
        return dict(job)


@router.get("/{job_id}")
def get_catalog(job_id: str) -> dict:
    with _job_lock:
        job = _jobs.get(job_id)
        if not job:
            raise HTTPException(404, "VideoDL no longer has this refresh. Try again.")
        return dict(job)
