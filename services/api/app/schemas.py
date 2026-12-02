from pydantic import BaseModel, Field
from datetime import datetime
class ProjectCreate(BaseModel): name: str = Field(min_length=1, max_length=160)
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
