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


def test_audio_core_preserves_synthetic_quarter_tone_pitch(tmp_path):
    path = tmp_path / "quarter-tone.wav"
    sr = 22050
    frequency = 440.0 * (2 ** (50.0 / 1200.0))
    t = np.arange(sr * 2, dtype=np.float32) / sr
    signal = (0.2 * np.sin(2 * np.pi * frequency * t) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sr)
        wav.writeframes(signal.tobytes())

    result = LibrosaAudioAnalyzer().analyze(str(path))

    assert result.f0_median_hz == pytest.approx(frequency, abs=4.0)
    assert result.quarter_tone_frame_ratio is not None
    assert result.quarter_tone_frame_ratio > 0.75
    assert "not quantized" in " ".join(result.notes)


@pytest.mark.parametrize("kwargs", [
    {"sample_rate": 0},
    {"sample_rate": -22050},
    {"pitch_window_seconds": 0},
    {"pitch_window_seconds": -1},
])
def test_audio_core_rejects_invalid_analyzer_configuration(kwargs):
    with pytest.raises(ValueError):
        LibrosaAudioAnalyzer(**kwargs)


def test_audio_core_rejects_audio_shorter_than_analysis_minimum(tmp_path):
    path = tmp_path / "too-short.wav"
    sr = 22050
    t = np.arange(sr // 4, dtype=np.float32) / sr
    signal = (0.2 * np.sin(2 * np.pi * 220 * t) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sr)
        wav.writeframes(signal.tobytes())

    with pytest.raises(ValueError, match="minimum 0.5 seconds"):
        LibrosaAudioAnalyzer().analyze(str(path))
