from datetime import date
from pydantic import BaseModel


class EarthEngineStatusResponse(BaseModel):
    enabled: bool
    authenticated: bool
    project_configured: bool
    collections: list[str]
    error: str | None = None


class SceneResponse(BaseModel):
    scene_id: str
    satellite_name: str
    acquisition_date: date
    processing_status: str
    metadata: dict


class SyncResponse(BaseModel):
    discovered: int
    inserted: int
