#!/usr/bin/env python3
"""Exercise the running Compose API -> upload -> Celery worker -> analysis path.

Uses only the Python standard library so the smoke test can run on a clean
GitHub Actions runner. The audio fixture is generated locally and contains no
user recording or external dependency.
"""
from __future__ import annotations

import array
import json
import math
import os
import time
import urllib.error
import urllib.request
import uuid
import wave
from pathlib import Path


BASE_URL = os.environ.get("SONIQ_API_URL", "http://127.0.0.1:8000").rstrip("/")
API_KEY = os.environ.get("API_KEY", "")
TIMEOUT_SECONDS = int(os.environ.get("SONIQ_SMOKE_TIMEOUT_SECONDS", "240"))


def request(path: str, *, method: str = "GET", payload: bytes | None = None,
            content_type: str | None = None, json_payload: object | None = None):
    headers = {}
    if API_KEY:
        headers["Authorization"] = f"Bearer {API_KEY}"
    if json_payload is not None:
        payload = json.dumps(json_payload).encode("utf-8")
        content_type = "application/json"
    if content_type:
        headers["Content-Type"] = content_type
    req = urllib.request.Request(
        f"{BASE_URL}{path}", data=payload, headers=headers, method=method
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            raw = response.read()
            return json.loads(raw) if raw else None
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"{method} {path} returned HTTP {exc.code}: {detail}") from exc


def make_fixture(path: Path) -> None:
    sample_rate = 22050
    frames = sample_rate * 2
    samples = array.array(
        "h",
        (
            int(0.22 * 32767 * math.sin(2 * math.pi * 220 * i / sample_rate))
            for i in range(frames)
        ),
    )
    if os.sys.byteorder != "little":
        samples.byteswap()
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(samples.tobytes())


def upload(project_id: str, path: Path):
    boundary = f"soniq-{uuid.uuid4().hex}"
    audio = path.read_bytes()
    body = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="file"; filename="ci-tone.wav"\r\n'
        "Content-Type: audio/wav\r\n\r\n"
    ).encode() + audio + f"\r\n--{boundary}--\r\n".encode()
    return request(
        f"/v1/projects/{project_id}/assets",
        method="POST",
        payload=body,
        content_type=f"multipart/form-data; boundary={boundary}",
    )


def main() -> None:
    deadline = time.monotonic() + TIMEOUT_SECONDS
    while True:
        try:
            ready = request("/ready")
            if ready.get("status") == "ready":
                break
        except Exception:
            if time.monotonic() >= deadline:
                raise
            time.sleep(2)

    project = request(
        "/v1/projects", method="POST",
        json_payload={"name": "CI runtime smoke"},
    )
    project_id = project["id"]

    fixture = Path(f"/tmp/soniq-smoke-{uuid.uuid4().hex}.wav")
    try:
        make_fixture(fixture)
        asset = upload(project_id, fixture)
        job = request(
            f"/v1/projects/{project_id}/assets/{asset['id']}/analyze",
            method="POST",
        )

        while time.monotonic() < deadline:
            current = request(f"/v1/jobs/{job['id']}")
            if current["status"] == "completed":
                result = json.loads(current["result_json"])
                features = result["features"]
                assert abs(features["duration_seconds"] - 2.0) < 0.05
                assert features["sample_rate"] == 22050
                assert features["f0_median_hz"] is not None
                assert abs(features["f0_median_hz"] - 220.0) < 10.0
                assert len(features["f0_contour_hz"]) <= 600
                assert len(features["f0_contour_times_seconds"]) == len(features["f0_contour_hz"])
                print(json.dumps({
                    "status": "passed",
                    "project_id": project_id,
                    "asset_id": asset["id"],
                    "job_id": job["id"],
                    "duration_seconds": features["duration_seconds"],
                    "f0_median_hz": features["f0_median_hz"],
                    "voiced_ratio": features["f0_voiced_ratio"],
                }))
                return
            if current["status"] == "failed":
                raise RuntimeError(f"Analysis job failed: {current.get('error')}")
            time.sleep(2)

        raise TimeoutError(f"Analysis job {job['id']} did not finish within {TIMEOUT_SECONDS}s")
    finally:
        fixture.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
