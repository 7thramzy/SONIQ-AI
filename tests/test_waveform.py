import numpy as np
import pytest

from audio_core.waveform import compact_waveform_envelope


def test_compact_waveform_envelope_preserves_timing_and_shape():
    times, values = compact_waveform_envelope(
        [0.0, 0.2, 0.4, 0.2], sample_rate=1000, hop_length=100
    )
    assert times == pytest.approx([0.0, 0.1, 0.2, 0.3])
    assert values == pytest.approx([0.0, 0.2, 0.4, 0.2])


def test_compact_waveform_envelope_is_bounded_and_spans_input():
    times, values = compact_waveform_envelope(
        np.linspace(0.0, 1.0, 5000), sample_rate=1000,
        hop_length=10, max_points=100
    )
    assert len(times) == len(values) <= 100
    assert times[0] == 0.0
    assert times[-1] == pytest.approx(49.99)


def test_compact_waveform_envelope_rejects_invalid_inputs():
    with pytest.raises(ValueError):
        compact_waveform_envelope([0.1, np.nan], sample_rate=1000, hop_length=100)
    with pytest.raises(ValueError):
        compact_waveform_envelope([0.1, -0.2], sample_rate=1000, hop_length=100)
    with pytest.raises(ValueError):
        compact_waveform_envelope([0.1], sample_rate=0, hop_length=100)
