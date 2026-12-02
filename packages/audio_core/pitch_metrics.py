"""Continuous-pitch descriptors and bounded contour serialization.

These measurements support vocal inspection; they are not a maqam classifier.
"""
from __future__ import annotations

import numpy as np


def estimate_quarter_tone_frame_ratio(
    f0_hz: np.ndarray | list[float],
    *,
    reference_hz: float = 440.0,
    tolerance_cents: float = 18.0,
) -> float | None:
    """Return the share of valid F0 frames near a 50-cent offset from 12-TET."""
    if not np.isfinite(reference_hz) or reference_hz <= 0:
        raise ValueError("reference_hz must be finite and positive")
    if not np.isfinite(tolerance_cents) or not 0 < tolerance_cents < 50:
        raise ValueError("tolerance_cents must be between 0 and 50")
    values = np.asarray(f0_hz, dtype=float).reshape(-1)
    values = values[np.isfinite(values) & (values > 0)]
    if values.size == 0:
        return None
    cents = 1200.0 * np.log2(values / reference_hz)
    distance_from_semitone = np.abs(((cents + 50.0) % 100.0) - 50.0)
    return float(np.mean(np.abs(distance_from_semitone - 50.0) <= tolerance_cents))


def compact_f0_contour(
    f0_hz: np.ndarray | list[float],
    *,
    sample_rate: int,
    hop_length: int,
    max_points: int = 600,
) -> tuple[list[float], list[float | None], float]:
    """Serialize an F0 contour as bounded timestamps and Hz values.

    Unvoiced frames are represented by None, never by a fabricated zero pitch.
    Uniform index sampling preserves the full analyzed time span.
    """
    if sample_rate <= 0 or hop_length <= 0 or max_points <= 0:
        raise ValueError("sample_rate, hop_length and max_points must be positive")
    values = np.asarray(f0_hz, dtype=float).reshape(-1)
    if values.size == 0:
        return [], [], 0.0
    valid = np.isfinite(values) & (values > 0)
    indices = np.arange(values.size)
    if values.size > max_points:
        indices = np.unique(np.linspace(0, values.size - 1, max_points, dtype=int))
    times = (indices * hop_length / sample_rate).astype(float).tolist()
    contour = [float(values[i]) if valid[i] else None for i in indices]
    return times, contour, float(np.mean(valid))


def estimate_pitch_ornaments(
    times_seconds: np.ndarray | list[float],
    f0_hz: np.ndarray | list[float | None],
    *,
    glide_threshold_cents_per_second: float = 180.0,
) -> tuple[float | None, float | None, float | None]:
    """Return (glide_frame_ratio, vibrato_rate_hz, vibrato_extent_cents).

    Glide is a high-rate frame-to-frame pitch movement descriptor. Vibrato is
    estimated from the strongest contiguous voiced segment using detrended
    cents and a 3–9 Hz spectral peak. These are exploratory signal descriptors,
    not musical ornament labels or a maqam/performance-quality judgment.
    """
    if not np.isfinite(glide_threshold_cents_per_second) or glide_threshold_cents_per_second <= 0:
        raise ValueError("glide threshold must be finite and positive")
    times = np.asarray(times_seconds, dtype=float).reshape(-1)
    values = np.asarray(f0_hz, dtype=float).reshape(-1)
    if times.size != values.size:
        raise ValueError("times_seconds and f0_hz must have equal lengths")
    if not np.all(np.isfinite(times)) or np.any(times < 0):
        raise ValueError("timestamps must be finite and non-negative")
    if times.size > 1 and np.any(np.diff(times) <= 0):
        raise ValueError("timestamps must be strictly increasing")
    if times.size < 2:
        return None, None, None
    valid = np.isfinite(values) & (values > 0)
    pair_valid = valid[:-1] & valid[1:] & (np.diff(times) > 0)
    glide_ratio = None
    if np.any(pair_valid):
        all_cents_per_second = np.full(times.size - 1, np.nan)
        all_cents_per_second[pair_valid] = (
            1200.0 * np.log2(values[1:][pair_valid] / values[:-1][pair_valid])
            / np.diff(times)[pair_valid]
        )
        moving = pair_valid & (np.abs(all_cents_per_second) >= glide_threshold_cents_per_second)
        qualifying = np.zeros_like(moving, dtype=bool)
        index = 0
        while index < moving.size:
            if not moving[index]:
                index += 1
                continue
            direction = np.sign(all_cents_per_second[index])
            end = index + 1
            while (
                end < moving.size
                and moving[end]
                and np.sign(all_cents_per_second[end]) == direction
            ):
                end += 1
            run_duration = float(times[end] - times[index])
            if run_duration >= 0.20:
                qualifying[index:end] = True
            index = end
        glide_ratio = float(np.sum(qualifying) / np.sum(pair_valid))

    # Find the longest contiguous voiced run; never bridge unvoiced gaps.
    runs: list[tuple[int, int]] = []
    start = None
    for index, is_valid in enumerate(valid):
        if is_valid and start is None:
            start = index
        elif not is_valid and start is not None:
            runs.append((start, index))
            start = None
    if start is not None:
        runs.append((start, len(valid)))
    if not runs:
        return glide_ratio, None, None
    first, last = max(runs, key=lambda bounds: bounds[1] - bounds[0])
    segment_times = times[first:last]
    segment_f0 = values[first:last]
    if segment_f0.size < 24:
        return glide_ratio, None, None
    steps = np.diff(segment_times)
    dt = float(np.median(steps))
    if dt <= 0 or not np.allclose(steps, dt, rtol=0.03, atol=1e-6):
        return glide_ratio, None, None
    sample_rate = 1.0 / dt
    cents = 1200.0 * np.log2(segment_f0 / np.median(segment_f0))
    centered_time = segment_times - np.mean(segment_times)
    trend = np.polyval(np.polyfit(centered_time, cents, 1), centered_time)
    residual = cents - trend
    windowed = residual * np.hanning(residual.size)
    spectrum = np.abs(np.fft.rfft(windowed)) ** 2
    frequencies = np.fft.rfftfreq(windowed.size, d=dt)
    band = (frequencies >= 3.0) & (frequencies <= min(9.0, sample_rate / 2))
    if not np.any(band):
        return glide_ratio, None, None
    band_power = spectrum[band]
    total_power = float(np.sum(band_power))
    if total_power <= 1e-12:
        return glide_ratio, None, None
    peak_index = int(np.argmax(band_power))
    peak_share = float(band_power[peak_index] / total_power)
    if peak_share < 0.20:
        return glide_ratio, None, None
    vibrato_rate = float(frequencies[band][peak_index])
    vibrato_extent = float(2.0 * np.sqrt(2.0) * np.std(residual))
    return glide_ratio, vibrato_rate, vibrato_extent


def segment_voiced_phrases(
    times_seconds: np.ndarray | list[float],
    f0_hz: np.ndarray | list[float | None],
    *,
    min_phrase_seconds: float = 0.25,
    merge_gap_seconds: float = 0.18,
    max_phrases: int = 100,
) -> list[dict[str, float | int]]:
    """Segment voiced phrases from continuous F0 without quantizing pitch.

    Brief unvoiced gaps are merged (e.g. tracker dropouts); longer gaps split
    phrases. Each result carries timing and robust pitch summaries. This is a
    voiced-activity segmentation aid, not linguistic syllable/word alignment.
    """
    if not np.isfinite(min_phrase_seconds) or min_phrase_seconds <= 0:
        raise ValueError("min_phrase_seconds must be finite and positive")
    if not np.isfinite(merge_gap_seconds) or merge_gap_seconds < 0:
        raise ValueError("merge_gap_seconds must be finite and non-negative")
    if max_phrases <= 0:
        raise ValueError("max_phrases must be positive")
    times = np.asarray(times_seconds, dtype=float).reshape(-1)
    values = np.asarray(f0_hz, dtype=float).reshape(-1)
    if times.size != values.size:
        raise ValueError("times_seconds and f0_hz must have equal lengths")
    if times.size < 2:
        return []
    valid = np.isfinite(times) & (times >= 0) & np.isfinite(values) & (values > 0)
    if not np.any(valid):
        return []
    dt = float(np.median(np.diff(times)))
    if not np.isfinite(dt) or dt <= 0:
        raise ValueError("timestamps must be strictly increasing")
    if np.any(np.diff(times) <= 0):
        raise ValueError("timestamps must be strictly increasing")

    active = np.flatnonzero(valid)
    runs: list[tuple[int, int]] = []
    start = previous = int(active[0])
    for raw_index in active[1:]:
        index = int(raw_index)
        gap_seconds = float(times[index] - times[previous] - dt)
        if gap_seconds > merge_gap_seconds:
            runs.append((start, previous + 1))
            start = index
        previous = index
    runs.append((start, previous + 1))

    phrases: list[dict[str, float | int]] = []
    for first, last in runs:
        start_time = float(times[first])
        end_time = float(times[last - 1] + dt)
        duration = end_time - start_time
        if duration < min_phrase_seconds:
            continue
        segment = values[first:last]
        segment = segment[np.isfinite(segment) & (segment > 0)]
        if segment.size == 0:
            continue
        phrases.append({
            "index": len(phrases) + 1,
            "start_seconds": start_time,
            "end_seconds": end_time,
            "duration_seconds": duration,
            "median_f0_hz": float(np.median(segment)),
            "min_f0_hz": float(np.percentile(segment, 10)),
            "max_f0_hz": float(np.percentile(segment, 90)),
            "voiced_frames": int(segment.size),
        })
    return phrases[:max_phrases]


def detect_pitch_event_candidates(
    times_seconds: np.ndarray | list[float],
    f0_hz: np.ndarray | list[float | None],
    *,
    max_stable_slope_cents_per_second: float = 70.0,
    min_event_seconds: float = 0.12,
    smoothing_frames: int = 5,
    max_events: int = 200,
) -> list[dict[str, float | int]]:
    """Return stable-pitch-region candidates without assigning note names.

    A short median filter suppresses frame-level tracker jitter. Regions whose
    smoothed pitch slope stays below the configured threshold are emitted as
    candidates. Fast transitions and unvoiced gaps are deliberately excluded.
    This is not polyphonic transcription or musical note/onset recognition.
    """
    if not np.isfinite(max_stable_slope_cents_per_second) or max_stable_slope_cents_per_second <= 0:
        raise ValueError("stable slope threshold must be finite and positive")
    if not np.isfinite(min_event_seconds) or min_event_seconds <= 0:
        raise ValueError("min_event_seconds must be finite and positive")
    if smoothing_frames < 1 or smoothing_frames % 2 == 0:
        raise ValueError("smoothing_frames must be a positive odd integer")
    if max_events <= 0:
        raise ValueError("max_events must be positive")

    times = np.asarray(times_seconds, dtype=float).reshape(-1)
    values = np.asarray(f0_hz, dtype=float).reshape(-1)
    if times.size != values.size:
        raise ValueError("times_seconds and f0_hz must have equal lengths")
    if times.size < 3:
        return []
    if not np.all(np.isfinite(times)) or np.any(times < 0) or np.any(np.diff(times) <= 0):
        raise ValueError("timestamps must be finite, non-negative and strictly increasing")

    dt = float(np.median(np.diff(times)))
    if not np.allclose(np.diff(times), dt, rtol=0.03, atol=1e-6):
        raise ValueError("pitch-event detection requires a uniformly sampled time axis")
    valid = np.isfinite(values) & (values > 0)
    cents = np.full(values.size, np.nan, dtype=float)
    cents[valid] = 1200.0 * np.log2(values[valid] / 440.0)

    half = smoothing_frames // 2
    smoothed = np.full(cents.size, np.nan, dtype=float)
    for i in range(cents.size):
        left, right = max(0, i - half), min(cents.size, i + half + 1)
        window = cents[left:right]
        window = window[np.isfinite(window)]
        if valid[i] and window.size:
            smoothed[i] = float(np.median(window))

    slope = np.full(cents.size, np.nan, dtype=float)
    pair_valid = np.isfinite(smoothed[:-1]) & np.isfinite(smoothed[1:])
    slope[:-1][pair_valid] = np.abs(np.diff(smoothed)[pair_valid]) / np.diff(times)[pair_valid]
    if pair_valid[-1]:
        slope[-1] = slope[-2]
    stable = np.isfinite(smoothed) & (np.nan_to_num(slope, nan=np.inf) <= max_stable_slope_cents_per_second)

    candidates: list[dict[str, float | int]] = []
    index = 0
    while index < stable.size:
        if not stable[index]:
            index += 1
            continue
        end = index + 1
        while end < stable.size and stable[end]:
            end += 1
        start_time = float(times[index])
        end_time = float(times[end - 1] + dt)
        duration = end_time - start_time
        if duration >= min_event_seconds:
            segment = values[index:end]
            segment = segment[np.isfinite(segment) & (segment > 0)]
            segment_cents = smoothed[index:end]
            segment_cents = segment_cents[np.isfinite(segment_cents)]
            if segment.size and segment_cents.size:
                candidates.append({
                    "index": len(candidates) + 1,
                    "start_seconds": start_time,
                    "end_seconds": end_time,
                    "duration_seconds": duration,
                    "median_f0_hz": float(np.median(segment)),
                    "pitch_spread_cents": float(np.percentile(segment_cents, 90) - np.percentile(segment_cents, 10)),
                    "median_slope_cents_per_second": float(np.nanmedian(slope[index:end])),
                    "frames": int(segment.size),
                })
        index = end
        if len(candidates) >= max_events:
            break
    return candidates
