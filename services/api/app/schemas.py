from pydantic import BaseModel, Field, field_validator, model_validator
from datetime import datetime


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Project name must contain visible characters")
        return normalized


class ProjectUpdate(ProjectCreate):
    """The editable project metadata accepted by PATCH."""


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
    created_at: datetime
    model_config = {'from_attributes': True}


class JobOut(BaseModel):
    id: str
    project_id: str
    asset_id: str
    kind: str
    status: str
    result_json: str | None
    error: str | None
    created_at: datetime
    updated_at: datetime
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



class MixStemInput(BaseModel):
    asset_id: str = Field(min_length=1, max_length=36)
    gain_db: float = Field(default=0.0, ge=-60, le=12)
    muted: bool = False


class AudioMixRequest(BaseModel):
    source_asset_id: str = Field(min_length=1, max_length=36)
    stems: list[MixStemInput] = Field(min_length=2, max_length=16)
    peak_target_dbfs: float | None = Field(default=-1.0, ge=-24, le=0)

    @model_validator(mode="after")
    def validate_mix(self):
        ids = [stem.asset_id for stem in self.stems]
        if len(ids) != len(set(ids)):
            raise ValueError("Each stem asset may appear only once in a mix")
        if self.source_asset_id in ids:
            raise ValueError("The source asset cannot also be used as a stem")
        if all(stem.muted for stem in self.stems):
            raise ValueError("At least one stem must be audible")
        return self


class MixPlanCreate(AudioMixRequest):
    name: str = Field(min_length=1, max_length=120)

    @field_validator("name")
    @classmethod
    def normalize_plan_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Mix plan name must contain visible characters")
        return normalized


class MixPlanOut(BaseModel):
    id: str
    project_id: str
    name: str
    source_asset_id: str
    stems: list[MixStemInput]
    peak_target_dbfs: float | None
    created_at: datetime
    updated_at: datetime


class UploadIntentCreate(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(default="application/octet-stream", max_length=120)
    size_bytes: int = Field(gt=0)


class UploadFinalize(BaseModel):
    upload_id: str = Field(min_length=36, max_length=36)
    size_bytes: int = Field(gt=0)
    filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(default="application/octet-stream", max_length=120)
