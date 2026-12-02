from pathlib import Path
import pytest
from audio_core.separation import AudioSeparatorAdapter, DEFAULT_MODEL

def test_separation_rejects_unapproved_model_before_optional_import(tmp_path):
    source = tmp_path / "source.wav"
    source.write_bytes(b"fixture")
    with pytest.raises(ValueError, match="Unsupported separation model"):
        AudioSeparatorAdapter().separate(str(source), str(tmp_path / "out"), "arbitrary-model.ckpt")

def test_separation_requires_existing_source(tmp_path):
    with pytest.raises(FileNotFoundError):
        AudioSeparatorAdapter().separate(str(tmp_path / "missing.wav"), str(tmp_path / "out"), DEFAULT_MODEL)
