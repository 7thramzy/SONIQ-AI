import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "api"))

import json
import subprocess

import pytest

from app.audio_validation import AudioValidationError, inspect_audio


def test_inspect_audio_accepts_valid_audio(monkeypatch, tmp_path):
    audio = tmp_path / "sample.wav"
    audio.write_bytes(b"not-read-by-mocked-ffprobe")

    def fake_run(command, **kwargs):
        assert command[0] == "ffprobe"
        return subprocess.CompletedProcess(
            command, 0,
            stdout=json.dumps({
                "format": {"duration": "12.5"},
                "streams": [{"codec_type": "audio"}, {"codec_type": "video"}],
            }),
            stderr="",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    result = inspect_audio(audio, max_duration_seconds=60)
    assert result == {"duration_seconds": 12.5, "audio_stream_count": 1}


def test_inspect_audio_rejects_file_without_audio_stream(monkeypatch, tmp_path):
    def fake_run(command, **kwargs):
        return subprocess.CompletedProcess(
            command, 0,
            stdout=json.dumps({"format": {"duration": "3"}, "streams": []}),
            stderr="",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    with pytest.raises(AudioValidationError, match="No audio stream"):
        inspect_audio(tmp_path / "video.mp4", 60)


def test_inspect_audio_rejects_invalid_media(monkeypatch, tmp_path):
    def fake_run(command, **kwargs):
        raise subprocess.CalledProcessError(1, command, stderr="invalid data")

    monkeypatch.setattr(subprocess, "run", fake_run)
    with pytest.raises(AudioValidationError, match="not valid"):
        inspect_audio(tmp_path / "fake.wav", 60)


def test_inspect_audio_rejects_overlong_media(monkeypatch, tmp_path):
    def fake_run(command, **kwargs):
        return subprocess.CompletedProcess(
            command, 0,
            stdout=json.dumps({
                "format": {"duration": "90"},
                "streams": [{"codec_type": "audio"}],
            }),
            stderr="",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    with pytest.raises(AudioValidationError, match="duration limit"):
        inspect_audio(tmp_path / "long.wav", 60)
