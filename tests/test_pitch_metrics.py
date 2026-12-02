import numpy as np
import pytest

from audio_core.pitch_metrics import (
    compact_f0_contour,
    estimate_pitch_ornaments,
    estimate_quarter_tone_frame_ratio,
    segment_voiced_phrases,
    detect_pitch_event_candidates,
)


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



def test_pitch_ornaments_detect_synthetic_vibrato():
    sample_rate = 50
    times = np.arange(0, 4, 1 / sample_rate)
    f0 = 440.0 * (2 ** ((25.0 * np.sin(2 * np.pi * 5.0 * times)) / 1200.0))
    glide_ratio, rate, extent = estimate_pitch_ornaments(times, f0)
    assert glide_ratio is not None and glide_ratio < 0.2
    assert rate == pytest.approx(5.0, abs=0.6)
    assert extent is not None and 35.0 < extent < 80.0


def test_pitch_ornaments_detects_continuous_glide_without_vibrato_claim():
    times = np.arange(0, 2, 1 / 50)
    f0 = np.geomspace(220.0, 440.0, times.size)
    glide_ratio, rate, extent = estimate_pitch_ornaments(times, f0)
    assert glide_ratio is not None and glide_ratio > 0.9
    assert rate is None
    assert extent is None


def test_pitch_ornaments_do_not_bridge_unvoiced_gaps():
    times = np.arange(0, 2, 1 / 50)
    f0 = np.full(times.size, 440.0)
    f0[30:55] = np.nan
    glide_ratio, rate, extent = estimate_pitch_ornaments(times, f0)
    assert glide_ratio == 0.0
    assert rate is None
    assert extent is None


def test_pitch_ornaments_validate_input_shapes_and_thresholds():
    with pytest.raises(ValueError):
        estimate_pitch_ornaments([0, 1], [440])
    with pytest.raises(ValueError):
        estimate_pitch_ornaments([0, 1], [440, 450], glide_threshold_cents_per_second=0)


def test_pitch_ornaments_reject_non_monotonic_or_invalid_timestamps():
    with pytest.raises(ValueError):
        estimate_pitch_ornaments([0.0, 0.02, 0.01], [440.0, 445.0, 450.0])
    with pytest.raises(ValueError):
        estimate_pitch_ornaments([0.0, np.nan], [440.0, 445.0])
    with pytest.raises(ValueError):
        estimate_pitch_ornaments([0.0, -0.02], [440.0, 445.0])



def test_segment_voiced_phrases_merges_short_gaps_and_splits_long_gaps():
    times = np.arange(0, 3, 0.02)
    f0 = np.full(times.size, np.nan)
    f0[5:35] = 220.0
    f0[38:65] = 330.0  # 60 ms gap: merge
    f0[80:120] = 440.0  # 300 ms gap: split
    phrases = segment_voiced_phrases(times, f0, merge_gap_seconds=0.18)
    assert len(phrases) == 2
    assert phrases[0]["start_seconds"] == pytest.approx(0.10)
    assert phrases[0]["end_seconds"] == pytest.approx(1.30)
    assert phrases[0]["median_f0_hz"] == pytest.approx(220.0)
    assert phrases[1]["start_seconds"] == pytest.approx(1.60)
    assert phrases[1]["median_f0_hz"] == pytest.approx(440.0)


def test_segment_voiced_phrases_filters_short_runs_and_caps_results():
    times = np.arange(0, 2, 0.02)
    f0 = np.full(times.size, np.nan)
    f0[0:5] = 220.0  # 100 ms: filtered
    f0[10:40] = 330.0
    f0[50:80] = 440.0
    phrases = segment_voiced_phrases(times, f0, max_phrases=1)
    assert len(phrases) == 1
    assert phrases[0]["index"] == 1
    assert phrases[0]["median_f0_hz"] == pytest.approx(330.0)


def test_segment_voiced_phrases_handles_empty_and_invalid_inputs():
    assert segment_voiced_phrases([0.0, 0.02], [np.nan, 0]) == []
    with pytest.raises(ValueError):
        segment_voiced_phrases([0.0, 0.02], [220.0])
    with pytest.raises(ValueError):
        segment_voiced_phrases([0.0, 0.02], [220.0, 230.0], merge_gap_seconds=-1)
    with pytest.raises(ValueError):
        segment_voiced_phrases([0.0, 0.02], [220.0, 230.0], max_phrases=0)


def test_pitch_event_candidates_find_stable_regions_around_a_glide():
    times = np.arange(0.0, 1.2, 0.02)
    f0 = np.full(times.size, 220.0)
    f0[25:40] = np.geomspace(220.0, 330.0, 15)
    f0[40:] = 330.0
    events = detect_pitch_event_candidates(times, f0, min_event_seconds=0.20)
    assert len(events) == 2
    assert events[0]["median_f0_hz"] == pytest.approx(220.0, abs=3.0)
    assert events[1]["median_f0_hz"] == pytest.approx(330.0, abs=3.0)
    assert events[0]["end_seconds"] < events[1]["start_seconds"]


def test_pitch_event_candidates_do_not_turn_a_continuous_glide_into_notes():
    times = np.arange(0.0, 1.0, 0.02)
    f0 = np.geomspace(220.0, 440.0, times.size)
    assert detect_pitch_event_candidates(times, f0, min_event_seconds=0.12) == []


def test_pitch_event_candidates_split_at_unvoiced_gaps_and_validate_inputs():
    times = np.arange(0.0, 1.0, 0.02)
    f0 = np.full(times.size, 220.0)
    f0[20:30] = np.nan
    events = detect_pitch_event_candidates(times, f0, min_event_seconds=0.12)
    assert len(events) == 2
    with pytest.raises(ValueError):
        detect_pitch_event_candidates([0.0, 0.02, 0.01], [220.0, 220.0, 220.0])
    with pytest.raises(ValueError):
        detect_pitch_event_candidates([0.0, 0.02], [220.0])
