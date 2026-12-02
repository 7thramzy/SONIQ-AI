"""Compact, reusable waveform-envelope serialization."""
from __future__ import annotations

import numpy as np


def compact_waveform_envelope(
    rms_values: np.ndarray | list[float],
    *,
    sample_rate: int,
    hop_length: int,
    max_points: int = 1200,
) -> tuple[list[float], list[float]]:
    """Return bounded RMS envelope points with timestamps in seconds."""
    if sample_rate <= 0 or hop_length <= 0 or max_points <= 0:
        raise ValueError("sample_rate, hop_length and max_points must be positive")
    values = np.asarray(rms_values, dtype=float).reshape(-1)
    if values.size == 0:
        return [], []
    if not np.all(np.isfinite(values)) or np.any(values < 0):
        raise ValueError("RMS values must be finite and non-negative")
    indices = np.arange(values.size)
    if values.size > max_points:
        indices = np.unique(np.linspace(0, values.size - 1, max_points, dtype=int))
    times = (indices * hop_length / sample_rate).astype(float).tolist()
    envelope = values[indices].astype(float).tolist()
    return times, envelope
