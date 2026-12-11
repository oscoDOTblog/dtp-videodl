"""Regression tests for VideoDL's metadata-only channel export."""

import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import youtube_catalog


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(youtube_catalog, "_jobs", {})
    app = FastAPI()
    app.include_router(youtube_catalog.router)
    with TestClient(app) as test_client:
        yield test_client


def test_catalog_uses_only_public_metadata_with_known_durations(client):
    entries = [
        {"id": "BFHsKTQdRuY", "duration": 114.5},
        {"id": "BFHsKTQdRuY", "duration": 120},
        {"id": "uncertain12", "duration": None},
        {"id": "restricted1", "duration": 200, "availability": "private"},
        None,
    ]
    result = subprocess.CompletedProcess([], 0, stdout=json.dumps({"entries": entries}))
    with patch.object(youtube_catalog.subprocess, "run", return_value=result) as run:
        started = client.post("/youtube/catalog", json={
            "channel_url": "https://youtube.com/@SummerDanceForever/featured?si=test",
        })
    assert started.status_code == 202
    job = started.json()
    assert job["status"] == "running"
    url = "https://www.youtube.com/@SummerDanceForever/videos"
    assert job["channelUrl"] == url
    cmd = run.call_args.args[0]
    assert cmd[-2:] == ["--", url]
    assert "--flat-playlist" in cmd and "--skip-download" in cmd
    assert "--cookies" not in cmd

    completed = client.get(f"/youtube/catalog/{job['jobId']}").json()
    assert completed["status"] == "completed"
    assert completed["entries"] == [{"id": "BFHsKTQdRuY", "durationSeconds": 114}]


@pytest.mark.parametrize("url", [
    "https://www.youtube.com.evil.example/@channel",
    "https://www.youtube.com@local.example/@channel",
    "https://www.youtube.com/watch?v=BFHsKTQdRuY",
    "https://www.youtube.com/@channel%2F..%2Fwatch",
])
def test_catalog_rejects_other_hosts_and_non_channel_paths(client, url):
    with patch.object(youtube_catalog.subprocess, "run") as run:
        assert client.post("/youtube/catalog", json={"channel_url": url}).status_code == 400
    run.assert_not_called()


def test_catalog_reports_extractor_timeout(client):
    with patch.object(youtube_catalog.subprocess, "run", side_effect=subprocess.TimeoutExpired([], 150)):
        started = client.post("/youtube/catalog", json={
            "channel_url": "https://www.youtube.com/@SummerDanceForever",
        })
    failed = client.get(f"/youtube/catalog/{started.json()['jobId']}").json()
    assert failed["status"] == "failed"
    assert "timed out" in failed["error"]
