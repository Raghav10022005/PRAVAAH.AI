import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class WaterBodyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    district: str = Field(default="Nagpur", max_length=120)
    state: str = Field(default="Maharashtra", max_length=120)
    country: str = Field(default="India", max_length=120)
    description: str | None = None
    area_sq_km: float | None = Field(default=None, gt=0)
    is_active: bool = True


class WaterBodyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    district: str
    state: str
    country: str
    description: str | None
    area_sq_km: float | None
    is_active: bool
    created_at: datetime
    updated_at: datetime
    geometry: dict | None = None


class WaterBodyPage(BaseModel):
    items: list[WaterBodyResponse]
    total: int
    offset: int
    limit: int


class BoundaryUploadResponse(BaseModel):
    water_body_id: uuid.UUID
    original_filename: str
    geometry_type: str
    crs: str
    feature_count: int
    features: list[dict]
    message: str
