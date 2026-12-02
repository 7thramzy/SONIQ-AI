"""Stable contracts shared by workers, API adapters and future clients."""
from dataclasses import asdict, dataclass, field
from typing import Any, Protocol

@dataclass(slots=True)
class AudioAnalysisResult:
    engine: str
    duration_seconds: float
    sample_rate: int
    channels: int
    tempo_bpm: float | None = None
    tempo_confidence: float | None = None
    rms_mean: float | None = None
    peak: float | None = None
    spectral_centroid_hz: float | None = None
    spectral_rolloff_hz: float | None = None
    zero_crossing_rate: float | None = None
    f0_median_hz: float | None = None
    f0_min_hz: float | None = None
    f0_max_hz: float | None = None
    f0_sample_rate_hz: float | None = None
    f0_voiced_ratio: float | None = None
    f0_contour_times_seconds: list[float] = field(default_factory=list)
    f0_contour_hz: list[float | None] = field(default_factory=list)
    quarter_tone_frame_ratio: float | None = None
    glide_frame_ratio: float | None = None
    vibrato_rate_hz: float | None = None
    vibrato_extent_cents: float | None = None
    vocal_phrases: list[dict[str, float | int]] = field(default_factory=list)
    pitch_event_candidates: list[dict[str, float | int]] = field(default_factory=list)
    waveform_times_seconds: list[float] = field(default_factory=list)
    waveform_rms: list[float] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

class AudioAnalyzer(Protocol):
    """Plug-in contract: any analysis engine can implement this interface."""
    name: str
    def analyze(self, path: str) -> AudioAnalysisResult: ...
