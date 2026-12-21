import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.database.models import SatelliteScene, WaterBody
from app.database.session import get_session
from app.satellite.authentication import EarthEngineUnavailable, initialize_earth_engine
from app.schemas.satellite import EarthEngineStatusResponse, SceneResponse, SyncResponse
from app.services.satellite_ingestion_service import persist_scenes, search_water_body_scenes

router = APIRouter(prefix="/satellite", tags=["satellite"])


async def _body(session: AsyncSession, body_id: uuid.UUID) -> WaterBody:
    body = await session.get(WaterBody, body_id)
    if body is None:
        raise HTTPException(404, "Water body not found")
    return body


@router.get("/status", response_model=EarthEngineStatusResponse)
async def ee_status() -> EarthEngineStatusResponse:
    return EarthEngineStatusResponse(**initialize_earth_engine(get_settings()).__dict__)


async def _search(collection: str, body_id: uuid.UUID, start_date: date, end_date: date, limit: int, session: AsyncSession, **filters):
    body = await _body(session, body_id)
    try:
        return await search_water_body_scenes(session, body, collection, start_date, end_date, limit, **filters)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except EarthEngineUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(502, f"Satellite search failed: {exc}") from None


@router.get("/sentinel-2/{water_body_id}")
async def sentinel2(water_body_id: uuid.UUID, start_date: date, end_date: date, max_cloud_percentage: float = Query(30, ge=0, le=100), limit: int = Query(20, ge=1, le=100), session: AsyncSession = Depends(get_session)):
    return await _search("sentinel-2", water_body_id, start_date, end_date, limit, session, max_cloud_percentage=max_cloud_percentage)


@router.get("/sentinel-1/{water_body_id}")
async def sentinel1(water_body_id: uuid.UUID, start_date: date, end_date: date, orbit_direction: str | None = Query(None, pattern="^(ASCENDING|DESCENDING)$"), limit: int = Query(20, ge=1, le=100), session: AsyncSession = Depends(get_session)):
    return await _search("sentinel-1", water_body_id, start_date, end_date, limit, session, orbit_direction=orbit_direction)


@router.get("/dynamic-world/{water_body_id}")
async def dynamic_world(water_body_id: uuid.UUID, start_date: date, end_date: date, limit: int = Query(20, ge=1, le=100), session: AsyncSession = Depends(get_session)):
    return await _search("dynamic-world", water_body_id, start_date, end_date, limit, session)


@router.get("/scenes/{scene_id}", response_model=SceneResponse)
async def scene_details(scene_id: str, session: AsyncSession = Depends(get_session)):
    record = await session.scalar(select(SatelliteScene).where(SatelliteScene.scene_id == scene_id))
    if record is None:
        raise HTTPException(404, "Satellite scene not found")
    return SceneResponse(scene_id=record.scene_id, satellite_name=record.satellite_name, acquisition_date=record.acquisition_date, processing_status=record.processing_status, metadata=record.scene_metadata)


@router.post("/sync/{water_body_id}", response_model=SyncResponse)
async def sync(water_body_id: uuid.UUID, start_date: date, end_date: date, collection: str = Query("sentinel-2", pattern="^(sentinel-1|sentinel-2|dynamic-world)$"), limit: int = Query(20, ge=1, le=100), session: AsyncSession = Depends(get_session)):
    scenes = await _search(collection, water_body_id, start_date, end_date, limit, session)
    count = await persist_scenes(session, water_body_id, scenes)
    return SyncResponse(discovered=len(scenes), inserted=count)
