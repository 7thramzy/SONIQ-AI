"""Non-destructive starter DSP chain for vocal/audio cleanup.

This module operates on decoded floating-point arrays and never mutates its input.
It is a deterministic starter chain, not a replacement for listening or mastering.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.signal import butter, sosfilt


@dataclass(frozen=True, slots=True)
class AudioProcessingSettings:
    highpass_hz: float | None = None
    compressor_threshold_db: float | None = None
    compressor_ratio: float = 2.5
    attack_ms: float = 10.0
    release_ms: float = 100.0
    makeup_gain_db: float = 0.0
    peak_target_dbfs: float | None = None


def _db_to_linear(db: float) -> float:
    return float(10.0 ** (db / 20.0))


def _compress_channel(
    samples: np.ndarray,
    sample_rate: int,
    settings: AudioProcessingSettings,
) -> np.ndarray:
    threshold_db = settings.compressor_threshold_db
    if threshold_db is None:
        return samples
    threshold = _db_to_linear(threshold_db)
    attack = np.exp(-1.0 / max(1.0, settings.attack_ms * sample_rate / 1000.0))
    release = np.exp(-1.0 / max(1.0, settings.release_ms * sample_rate / 1000.0))
    envelope = np.empty(samples.size, dtype=np.float64)
    level = 0.0
    for index, sample in enumerate(np.abs(samples)):
        coefficient = attack if sample > level else release
        level = coefficient * level + (1.0 - coefficient) * float(sample)
        envelope[index] = level
    safe = np.maximum(envelope, 1e-12)
    over = safe > threshold
    gain = np.ones_like(safe)
    gain[over] = (threshold / safe[over]) ** (1.0 - 1.0 / settings.compressor_ratio)
    return samples * gain


def process_audio_array(
    audio: np.ndarray,
    sample_rate: int,
    settings: AudioProcessingSettings | None = None,
) -> np.ndarray:
    """Apply optional high-pass, compressor and gain to mono or channel-first audio.

    The caller retains the original array; a new float64 array is returned.
    Peak normalization is applied only when an explicit target is supplied.
    """
    if sample_rate <= 0:
        raise ValueError("sample_rate must be positive")
    config = settings or AudioProcessingSettings()
    source = np.asarray(audio, dtype=np.float64)
    if source.ndim not in (1, 2) or source.size == 0:
        raise ValueError("audio must be a non-empty mono or channel-first array")
    if source.ndim == 2 and source.shape[0] not in (1, 2):
        raise ValueError("audio must contain one or two channels")
    if not np.all(np.isfinite(source)):
        raise ValueError("audio samples must be finite")
    if config.highpass_hz is not None and (
        not np.isfinite(config.highpass_hz) or config.highpass_hz <= 0 or config.highpass_hz >= sample_rate / 2
    ):
        raise ValueError("highpass_hz must be between zero and Nyquist")
    if config.compressor_threshold_db is not None and (
        not np.isfinite(config.compressor_threshold_db) or config.compressor_threshold_db >= 0
    ):
        raise ValueError("compressor threshold must be finite and below 0 dBFS")
    if not np.isfinite(config.compressor_ratio) or config.compressor_ratio < 1:
        raise ValueError("compressor_ratio must be finite and at least 1")
    if not np.isfinite(config.attack_ms) or config.attack_ms <= 0:
        raise ValueError("attack_ms must be finite and positive")
    if not np.isfinite(config.release_ms) or config.release_ms <= 0:
        raise ValueError("release_ms must be finite and positive")
    if not np.isfinite(config.makeup_gain_db):
        raise ValueError("makeup_gain_db must be finite")
    if config.peak_target_dbfs is not None and (
        not np.isfinite(config.peak_target_dbfs) or config.peak_target_dbfs > 0
    ):
        raise ValueError("peak_target_dbfs must be finite and no greater than 0 dBFS")

    result = source.copy()
    channels = result[np.newaxis, :] if result.ndim == 1 else result
    if config.highpass_hz is not None:
        sos = butter(2, config.highpass_hz, btype="highpass", fs=sample_rate, output="sos")
        for channel in range(channels.shape[0]):
            channels[channel] = sosfilt(sos, channels[channel])
    for channel in range(channels.shape[0]):
        channels[channel] = _compress_channel(channels[channel], sample_rate, config)
    channels *= _db_to_linear(config.makeup_gain_db)
    if config.peak_target_dbfs is not None:
        peak = float(np.max(np.abs(channels)))
        if peak > 0:
            channels *= _db_to_linear(config.peak_target_dbfs) / peak
    return channels[0] if result.ndim == 1 else channels
