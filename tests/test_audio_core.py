import wave
import numpy as np
import pytest
from audio_core import LibrosaAudioAnalyzer

def test_audio_core_analyzes_generated_audio_fixture(tmp_path):
    path = tmp_path / "tone.wav"
    sr = 22050
    t = np.arange(sr * 3, dtype=np.float32) / sr
    signal = (0.25 * np.sin(2 * np.pi * 220 * t) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(sr)
        wav.writeframes(signal.tobytes())
    result = LibrosaAudioAnalyzer().analyze(str(path))
    assert result.duration_seconds == 3.0
    assert result.sample_rate == sr
    assert result.channels == 1
    assert result.f0_median_hz is not None
    assert abs(result.f0_median_hz - 220) < 8
    assert "not quantized" in " ".join(result.notes)
    assert result.f0_voiced_ratio is not None
    assert result.f0_voiced_ratio > 0.9
    assert len(result.f0_contour_hz) <= 600
    assert len(result.f0_contour_times_seconds) == len(result.f0_contour_hz)
    assert 0 < len(result.waveform_rms) <= 1200
    assert len(result.waveform_times_seconds) == len(result.waveform_rms)
    assert result.waveform_rms[0] >= 0
    assert result.f0_contour_hz[0] is not None
    assert len(result.vocal_phrases) == 1
    assert result.vocal_phrases[0]["median_f0_hz"] == pytest.approx(220, abs=8)
    assert len(result.pitch_event_candidates) >= 1
    assert result.pitch_event_candidates[0]["median_f0_hz"] == pytest.approx(220, abs=8)
