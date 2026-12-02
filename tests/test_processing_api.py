import pytest
from pydantic import ValidationError

from app.schemas import AudioMixRequest, AudioProcessRequest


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



def test_audio_mix_request_accepts_valid_stems():
    payload = AudioMixRequest(
        source_asset_id="source-asset",
        stems=[
            {"asset_id": "vocals", "gain_db": -2.5},
            {"asset_id": "music", "gain_db": 1.0},
        ],
    )
    assert len(payload.stems) == 2
    assert payload.peak_target_dbfs == -1.0


@pytest.mark.parametrize("payload", [
    {"source_asset_id": "source", "stems": [{"asset_id": "one"}]},
    {"source_asset_id": "source", "stems": [{"asset_id": "one"}, {"asset_id": "one"}]},
    {"source_asset_id": "source", "stems": [{"asset_id": "source"}, {"asset_id": "two"}]},
    {"source_asset_id": "source", "stems": [{"asset_id": "one", "muted": True}, {"asset_id": "two", "muted": True}]},
    {"source_asset_id": "source", "stems": [{"asset_id": "one", "gain_db": 20}, {"asset_id": "two"}]},
])
def test_audio_mix_request_rejects_invalid_stem_plans(payload):
    with pytest.raises(ValidationError):
        AudioMixRequest(**payload)
