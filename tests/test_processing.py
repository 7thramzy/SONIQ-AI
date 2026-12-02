import numpy as np
import pytest

from audio_core.processing import AudioProcessingSettings, process_audio_array


def test_processing_returns_new_array_and_preserves_original():
    original = np.sin(np.linspace(0, 20, 4000)).astype(np.float64) * 0.2
    before = original.copy()
    result = process_audio_array(
        original, 8000,
        AudioProcessingSettings(makeup_gain_db=3.0, peak_target_dbfs=-1.0),
    )
    assert np.array_equal(original, before)
    assert result is not original
    assert np.max(np.abs(result)) == pytest.approx(10 ** (-1 / 20), rel=1e-5)


def test_highpass_reduces_low_frequency_energy():
    sr = 8000
    times = np.arange(sr, dtype=float) / sr
    audio = 0.5 * np.sin(2 * np.pi * 80 * times) + 0.2 * np.sin(2 * np.pi * 1000 * times)
    result = process_audio_array(audio, sr, AudioProcessingSettings(highpass_hz=200))
    assert np.std(result[1000:]) < np.std(audio[1000:])


def test_compressor_reduces_large_amplitude_peak():
    sr = 8000
    times = np.arange(sr, dtype=float) / sr
    audio = np.concatenate([
        0.05 * np.sin(2 * np.pi * 440 * times[:sr // 2]),
        0.9 * np.sin(2 * np.pi * 440 * times[:sr // 2]),
    ])
    result = process_audio_array(
        audio, sr,
        AudioProcessingSettings(compressor_threshold_db=-20, compressor_ratio=4),
    )
    assert np.max(np.abs(result[sr // 2:])) < np.max(np.abs(audio[sr // 2:]))


def test_processing_supports_stereo_and_validates_parameters():
    stereo = np.vstack([np.ones(1000) * 0.1, np.ones(1000) * 0.2])
    result = process_audio_array(stereo, 8000)
    assert result.shape == stereo.shape
    with pytest.raises(ValueError):
        process_audio_array(stereo, 8000, AudioProcessingSettings(highpass_hz=5000))
    with pytest.raises(ValueError):
        process_audio_array(np.array([0.1, np.nan]), 8000)
