import numpy as np
import pytest

from audio_core.pitch_metrics import estimate_quarter_tone_frame_ratio


def test_quarter_tone_frame_ratio_detects_50_cent_offsets():
    a4 = 440.0
    quarter_tone = a4 * 2 ** (50 / 1200)
    semitone = a4 * 2 ** (100 / 1200)
    result = estimate_quarter_tone_frame_ratio([a4, quarter_tone, semitone, quarter_tone])
    assert result == pytest.approx(0.5)


def test_quarter_tone_frame_ratio_ignores_invalid_unvoiced_frames():
    assert estimate_quarter_tone_frame_ratio([0, np.nan, np.inf]) is None


def test_quarter_tone_frame_ratio_respects_tolerance():
    a4 = 440.0
    near_quarter = a4 * 2 ** (65 / 1200)
    assert estimate_quarter_tone_frame_ratio([near_quarter], tolerance_cents=18) == 1.0
    assert estimate_quarter_tone_frame_ratio([near_quarter], tolerance_cents=10) == 0.0


def test_quarter_tone_frame_ratio_validates_parameters():
    with pytest.raises(ValueError):
        estimate_quarter_tone_frame_ratio([440], tolerance_cents=50)
    with pytest.raises(ValueError):
        estimate_quarter_tone_frame_ratio([440], reference_hz=0)
