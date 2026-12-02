"""Reusable non-destructive stem mixing primitives."""
from __future__ import annotations

import numpy as np


def mix_audio_arrays(
    stems: list[np.ndarray],
    gains_db: list[float],
    peak_target_dbfs: float | None = -1.0,
) -> np.ndarray:
    """Sum mono/stereo channel-first stems with per-stem gain and optional peak ceiling.

    Short stems are zero-padded to the longest stem. Mono stems are duplicated
    when any input is stereo. Inputs are never mutated.
    """
    if not stems or len(stems) != len(gains_db):
        raise ValueError("stems and gains_db must be non-empty and have equal lengths")
    if peak_target_dbfs is not None and (
        not np.isfinite(peak_target_dbfs) or peak_target_dbfs > 0 or peak_target_dbfs < -60
    ):
        raise ValueError("peak_target_dbfs must be finite and between -60 and 0 dBFS")

    arrays: list[np.ndarray] = []
    channels = 1
    max_frames = 0
    for stem, gain in zip(stems, gains_db):
        data = np.asarray(stem, dtype=np.float64)
        if data.ndim == 1:
            data = data[np.newaxis, :]
        if data.ndim != 2 or data.shape[0] not in (1, 2) or data.shape[1] == 0:
            raise ValueError("each stem must be a non-empty mono or stereo channel-first array")
        if not np.all(np.isfinite(data)) or not np.isfinite(gain) or gain < -60 or gain > 12:
            raise ValueError("stem samples and gains must be finite and gains between -60 and 12 dB")
        channels = max(channels, data.shape[0])
        max_frames = max(max_frames, data.shape[1])
        arrays.append(data.copy())

    result = np.zeros((channels, max_frames), dtype=np.float64)
    for data, gain in zip(arrays, gains_db):
        if channels == 2 and data.shape[0] == 1:
            data = np.repeat(data, 2, axis=0)
        scale = 10.0 ** (float(gain) / 20.0)
        result[:, :data.shape[1]] += data * scale

    if not np.all(np.isfinite(result)):
        raise ValueError("mixed output contains non-finite samples")
    if peak_target_dbfs is not None:
        peak = float(np.max(np.abs(result)))
        if peak > 0:
            result *= 10.0 ** (peak_target_dbfs / 20.0) / peak
    return result
