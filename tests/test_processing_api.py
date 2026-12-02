import pytest
from pydantic import ValidationError

from app.schemas import AudioProcessRequest


def test_audio_process_request_accepts_bounded_settings():
    payload = AudioProcessRequest(
        highpass_hz=75,
        compressor_threshold_db=-18,
        compressor_ratio=3,
        peak_target_dbfs=-1,
    )
    assert payload.highpass_hz == 75
    assert payload.compressor_ratio == 3


@pytest.mark.parametrize("settings", [
    {"highpass_hz": 0},
    {"highpass_hz": 24000},
    {"compressor_threshold_db": 1},
    {"compressor_ratio": 0.5},
    {"attack_ms": 0},
    {"release_ms": 6000},
    {"makeup_gain_db": 30},
    {"peak_target_dbfs": 1},
])
def test_audio_process_request_rejects_out_of_range_settings(settings):
    with pytest.raises(ValidationError):
        AudioProcessRequest(**settings)
