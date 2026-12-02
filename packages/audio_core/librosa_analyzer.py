"""CPU analysis adapter; pitch stays continuous (not snapped to 12-TET)."""
from __future__ import annotations

import numpy as np
import librosa

from .base import AudioAnalysisResult
from .waveform import compact_waveform_envelope
from .pitch_metrics import (
    compact_f0_contour,
    estimate_pitch_ornaments,
    estimate_quarter_tone_frame_ratio,
    segment_voiced_phrases,
    detect_pitch_event_candidates,
)


class LibrosaAudioAnalyzer:
    name = "librosa-cpu-v1"

    def __init__(self, sample_rate: int = 22050, pitch_window_seconds: int = 45):
        if sample_rate <= 0:
            raise ValueError("sample_rate must be positive")
        if pitch_window_seconds <= 0:
            raise ValueError("pitch_window_seconds must be positive")
        self.sample_rate = sample_rate
        self.pitch_window_seconds = pitch_window_seconds

    def analyze(self, path: str) -> AudioAnalysisResult:
        y, sr = librosa.load(path, sr=self.sample_rate, mono=False)
        if y.size == 0:
            raise ValueError("Audio file contains no decodable samples")
        if y.ndim == 1:
            channels = 1
            mono = y
        else:
            channels = int(y.shape[0])
            mono = librosa.to_mono(y)
        duration = float(mono.size / sr)
        if duration < 0.5:
            raise ValueError("Audio is too short for reliable feature analysis (minimum 0.5 seconds)")
        hop = 512
        rms = librosa.feature.rms(y=mono, hop_length=hop)[0]
        waveform_times, waveform_rms = compact_waveform_envelope(rms, sample_rate=sr, hop_length=hop)
        centroid = librosa.feature.spectral_centroid(y=mono, sr=sr, hop_length=hop)[0]
        rolloff = librosa.feature.spectral_rolloff(y=mono, sr=sr, hop_length=hop)[0]
        zcr = librosa.feature.zero_crossing_rate(mono, hop_length=hop)[0]
        tempo, beat_frames = librosa.beat.beat_track(y=mono, sr=sr, hop_length=hop, units="frames")
        tempo_value = float(np.asarray(tempo).reshape(-1)[0]) if np.size(tempo) else None
        beat_intervals = np.diff(beat_frames) if len(beat_frames) > 1 else np.array([])
        confidence = None
        if beat_intervals.size:
            variability = float(np.std(beat_intervals) / max(np.mean(beat_intervals), 1e-9))
            confidence = float(max(0.0, min(1.0, 1.0 - variability)))

        # Analyze a bounded segment; keep the F0 contour continuous in Hz.
        pitch_audio = mono[: min(mono.size, self.pitch_window_seconds * sr)]
        f0, voiced, _ = librosa.pyin(
            pitch_audio,
            fmin=librosa.note_to_hz("C2"),
            fmax=librosa.note_to_hz("B6"),
            sr=sr,
            frame_length=2048,
            hop_length=hop,
        )
        voiced_mask = np.asarray(voiced, dtype=bool) & np.isfinite(f0) & (f0 > 0)
        valid = f0[voiced_mask]
        contour_times, contour_hz, voiced_ratio = compact_f0_contour(
            np.where(voiced_mask, f0, np.nan),
            sample_rate=sr,
            hop_length=hop,
        )

        # Estimate ornaments before contour downsampling so vibrato frequencies
        # are not lost when the API contour is compacted to 600 display points.
        full_f0_times = np.arange(f0.size, dtype=float) * hop / sr
        full_f0_hz = np.where(voiced_mask, f0, np.nan)
        glide_ratio, vibrato_rate, vibrato_extent = estimate_pitch_ornaments(
            full_f0_times, full_f0_hz
        )
        vocal_phrases = segment_voiced_phrases(full_f0_times, full_f0_hz)
        pitch_event_candidates = detect_pitch_event_candidates(full_f0_times, full_f0_hz)
        notes = ["Tempo and timbre features are estimates; review against the audio."]
        if voiced_ratio is None or voiced_ratio < 0.35:
            notes.append(
                "F0 tracking coverage is low; interpret pitch and ornament descriptors cautiously."
            )
        if duration > self.pitch_window_seconds:
            notes.append(f"F0 was sampled from the first {self.pitch_window_seconds} seconds only.")
        notes.append(
            "F0 remains continuous and is not quantized to 12-tone equal temperament; maqam classification is not included."
        )
        return AudioAnalysisResult(
            engine=self.name,
            duration_seconds=duration,
            sample_rate=sr,
            channels=channels,
            tempo_bpm=tempo_value,
            tempo_confidence=confidence,
            rms_mean=float(np.mean(rms)),
            peak=float(np.max(np.abs(mono))),
            spectral_centroid_hz=float(np.mean(centroid)),
            spectral_rolloff_hz=float(np.mean(rolloff)),
            zero_crossing_rate=float(np.mean(zcr)),
            f0_median_hz=float(np.median(valid)) if valid.size else None,
            f0_min_hz=float(np.min(valid)) if valid.size else None,
            f0_max_hz=float(np.max(valid)) if valid.size else None,
            f0_sample_rate_hz=float(sr / hop),
            f0_voiced_ratio=voiced_ratio,
            f0_contour_times_seconds=contour_times,
            f0_contour_hz=contour_hz,
            quarter_tone_frame_ratio=estimate_quarter_tone_frame_ratio(valid),
            glide_frame_ratio=glide_ratio,
            vibrato_rate_hz=vibrato_rate,
            vibrato_extent_cents=vibrato_extent,
            vocal_phrases=vocal_phrases,
            pitch_event_candidates=pitch_event_candidates,
            waveform_times_seconds=waveform_times,
            waveform_rms=waveform_rms,
            notes=notes,
        )
