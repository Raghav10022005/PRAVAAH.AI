from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import SatelliteScene
from app.satellite.authentication import require_earth_engine
from app.satellite.geometry import geometry_to_geojson
from app.satellite.scene_search import search_scenes


async def search_water_body_scenes(session: AsyncSession, water_body, collection_key: str, start_date: date, end_date: date, limit: int, **filters) -> list[dict]:
    if end_date <= start_date:
        raise ValueError("end_date must be after start_date")
    geometry = geometry_to_geojson(water_body.geometry)
    from app.core.config import get_settings
    ee = require_earth_engine(get_settings())
    return search_scenes(ee, collection_key, geometry, start_date, end_date, limit, **filters)


async def persist_scenes(session: AsyncSession, water_body_id, scenes: list[dict]) -> int:
    inserted = 0
    for scene in scenes:
        scene_id = scene.get("scene_id")
        if not scene_id:
            continue
        existing = await session.scalar(select(SatelliteScene.id).where(SatelliteScene.scene_id == scene_id))
        if existing:
            continue
        timestamp = scene.get("system:time_start")
        acquired = datetime.fromtimestamp(timestamp / 1000, timezone.utc).date() if timestamp else None
        if acquired is None:
            continue
        satellite = scene.get("satellite_name")
        cloud = scene.get("CLOUDY_PIXEL_PERCENTAGE")
        session.add(SatelliteScene(water_body_id=water_body_id, satellite_name=satellite, scene_id=scene_id,
            acquisition_date=acquired, processing_date=datetime.now(timezone.utc), cloud_percentage=cloud,
            data_source="Google Earth Engine", processing_status="metadata_ingested", scene_metadata=scene))
        inserted += 1
    if inserted:
        await session.commit()
    return inserted
