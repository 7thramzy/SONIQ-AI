"""Continuous-pitch descriptors for non-12-TET vocal analysis.

These are exploratory measurements, not a maqam or note-identity classifier.
"""
from __future__ import annotations

import numpy as np


def estimate_quarter_tone_frame_ratio(
    f0_hz: np.ndarray | list[float],
    *,
    reference_hz: float = 440.0,
    tolerance_cents: float = 18.0,
) -> float | None:
    """Return the share of valid F0 frames near a 50-cent offset from 12-TET.

    The ratio is measured against A4=440 Hz and the nearest 100-cent grid.
    It is intentionally named a *frame ratio*: glides, vibrato, tuning drift,
    octave errors and non-quarter-tone ornamentation can affect it.
    """
    values = np.asarray(f0_hz, dtype=float).reshape(-1)
    values = values[np.isfinite(values) & (values > 0)]
    if values.size == 0:
        return None
    if not np.isfinite(reference_hz) or reference_hz <= 0:
        raise ValueError("reference_hz must be finite and positive")
    if not np.isfinite(tolerance_cents) or not 0 < tolerance_cents < 50:
        raise ValueError("tolerance_cents must be between 0 and 50")
    cents = 1200.0 * np.log2(values / reference_hz)
    distance_from_semitone = np.abs(((cents + 50.0) % 100.0) - 50.0)
    return float(np.mean(np.abs(distance_from_semitone - 50.0) <= tolerance_cents))
