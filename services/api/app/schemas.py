from pydantic import BaseModel, Field
from datetime import datetime


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)


class ProjectOut(BaseModel):
    id: str
    name: str
    created_at: datetime
    model_config = {'from_attributes': True}


class AssetOut(BaseModel):
    id: str
    project_id: str
    filename: str
    content_type: str
    size_bytes: int
    model_config = {'from_attributes': True}


class JobOut(BaseModel):
    id: str
    project_id: str
    asset_id: str
    kind: str
    status: str
    result_json: str | None
    error: str | None
    model_config = {'from_attributes': True}


class AudioProcessRequest(BaseModel):
    """Explicit, bounded settings for a non-destructive render job."""
    highpass_hz: float | None = Field(default=None, gt=0, le=20000)
    compressor_threshold_db: float | None = Field(default=None, ge=-80, lt=0)
    compressor_ratio: float = Field(default=2.5, ge=1, le=20)
    attack_ms: float = Field(default=10.0, gt=0, le=500)
    release_ms: float = Field(default=100.0, gt=0, le=5000)
    makeup_gain_db: float = Field(default=0.0, ge=-24, le=24)
    peak_target_dbfs: float | None = Field(default=None, ge=-24, le=0)
