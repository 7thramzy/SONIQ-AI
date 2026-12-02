import json
import math
import subprocess
from pathlib import Path


class AudioValidationError(ValueError):
    """Raised when an uploaded file is not a readable audio file."""


def inspect_audio(path: str | Path, max_duration_seconds: int) -> dict:
    """Validate media contents with FFprobe; never trust filename or MIME type."""
    command = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration:stream=codec_type",
        "-of", "json", str(path),
    ]
    try:
        completed = subprocess.run(
            command, check=True, capture_output=True, text=True, timeout=30,
        )
        payload = json.loads(completed.stdout)
    except (subprocess.SubprocessError, json.JSONDecodeError, OSError) as exc:
        raise AudioValidationError("Uploaded file is not valid, readable audio") from exc

    streams = payload.get("streams") or []
    if not any(stream.get("codec_type") == "audio" for stream in streams):
        raise AudioValidationError("No audio stream found in uploaded file")

    try:
        duration = float((payload.get("format") or {}).get("duration") or 0)
    except (TypeError, ValueError) as exc:
        raise AudioValidationError("Audio duration could not be determined") from exc

    if not math.isfinite(duration) or duration <= 0:
        raise AudioValidationError("Audio duration is invalid")
    if duration > max_duration_seconds:
        raise AudioValidationError(
            f"Audio exceeds configured duration limit ({max_duration_seconds}s)"
        )
    return {"duration_seconds": duration, "audio_stream_count": sum(
        1 for stream in streams if stream.get("codec_type") == "audio"
    )}
