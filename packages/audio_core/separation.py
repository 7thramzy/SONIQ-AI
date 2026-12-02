"""Replaceable source-separation adapter contract and audio-separator backend."""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

DEFAULT_MODEL = "model_bs_roformer_ep_317_sdr_12.9755.ckpt"
SUPPORTED_MODELS = {DEFAULT_MODEL}

@dataclass(slots=True)
class SeparationResult:
    engine: str
    model: str
    output_files: list[str]

class SourceSeparator(Protocol):
    name: str
    def separate(self, input_path: str, output_dir: str, model: str = DEFAULT_MODEL,
                 model_dir: str = "/models") -> SeparationResult: ...

class AudioSeparatorAdapter:
    """CPU-capable adapter; the heavy optional dependency is loaded only when invoked."""
    name = "audio-separator"

    def separate(self, input_path: str, output_dir: str, model: str = DEFAULT_MODEL,
                 model_dir: str = "/models") -> SeparationResult:
        if model not in SUPPORTED_MODELS:
            raise ValueError("Unsupported separation model")
        source = Path(input_path).resolve()
        if not source.is_file():
            raise FileNotFoundError("Source audio asset does not exist")
        destination = Path(output_dir).resolve()
        destination.mkdir(parents=True, exist_ok=True)
        cache = Path(model_dir).resolve()
        cache.mkdir(parents=True, exist_ok=True)
        try:
            from audio_separator.separator import Separator
        except ImportError as exc:
            raise RuntimeError("Source separation worker is not installed; enable the separation Docker profile") from exc
        separator = Separator(output_dir=str(destination), model_file_dir=str(cache),
                              output_format="WAV", use_soundfile=True)
        separator.load_model(model_filename=model)
        outputs = separator.separate(str(source))
        safe_outputs: list[str] = []
        for output in outputs:
            candidate = Path(output)
            resolved = (candidate if candidate.is_absolute() else destination / candidate).resolve()
            if resolved.parent != destination or not resolved.is_file() or resolved.stat().st_size == 0:
                raise RuntimeError("Separator returned an invalid output artifact")
            safe_outputs.append(str(resolved))
        if not safe_outputs:
            raise RuntimeError("Separator produced no output stems")
        return SeparationResult(engine=self.name, model=model, output_files=safe_outputs)
