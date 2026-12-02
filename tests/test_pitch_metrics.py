import numpy as np
import pytest

from audio_core.pitch_metrics import (\n    compact_f0_contour,\n    estimate_pitch_ornaments,\n    estimate_quarter_tone_frame_ratio,\n)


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



def test_compact_f0_contour_preserves_unvoiced_gaps_and_timestamps():
    times, contour, voiced_ratio = compact_f0_contour(
        [440.0, np.nan, 466.16, 0.0], sample_rate=1000, hop_length=100
    )
    assert times == pytest.approx([0.0, 0.1, 0.2, 0.3])
    assert contour[0] == pytest.approx(440.0)
    assert contour[1] is None
    assert contour[2] == pytest.approx(466.16)
    assert contour[3] is None
    assert voiced_ratio == pytest.approx(0.5)


def test_compact_f0_contour_is_bounded_and_spans_full_duration():
    times, contour, ratio = compact_f0_contour(
        np.linspace(200.0, 400.0, 5000), sample_rate=1000,
        hop_length=10, max_points=100
    )
    assert len(times) == len(contour) <= 100
    assert times[0] == 0.0
    assert times[-1] == pytest.approx(49.99)
    assert ratio == 1.0


def test_compact_f0_contour_validates_configuration():
    with pytest.raises(ValueError):
        compact_f0_contour([440.0], sample_rate=0, hop_length=100)
