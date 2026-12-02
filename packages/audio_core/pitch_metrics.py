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
