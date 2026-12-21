from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
import asyncio

import pytest
from fastapi.testclient import TestClient
from shapely.geometry import MultiPolygon, Polygon
from geoalchemy2.shape import from_shape

from app.core.config import Settings
from app.main import app
from app.satellite.authentication import EarthEngineUnavailable, initialize_earth_engine, require_earth_engine
from app.satellite.geometry import geometry_to_geojson
from app.satellite.scene_search import search_scenes
from app.services.satellite_ingestion_service import persist_scenes


def test_missing_earth_engine_project_reported():
    status = initialize_earth_engine(Settings(earth_engine_enabled=True, earth_engine_project=None))
    assert status.enabled and not status.authenticated and not status.project_configured
    with pytest.raises(EarthEngineUnavailable):
        require_earth_engine(Settings(earth_engine_enabled=True, earth_engine_project=None))


def test_authentication_initialization_failure_is_reported():
    authenticate = MagicMock(side_effect=RuntimeError("denied"))
    with patch.dict("sys.modules", {"ee": SimpleNamespace(Initialize=MagicMock(side_effect=RuntimeError("bad credentials")), Authenticate=authenticate)}):
        status = initialize_earth_engine(Settings(earth_engine_enabled=True, earth_engine_project="test-project"))
    assert not status.authenticated
    assert "initialization failed" in status.error
    authenticate.assert_not_called()


def test_geometry_validation():
    geometry = from_shape(MultiPolygon([Polygon([(0, 0), (1, 0), (1, 1), (0, 0)])]), srid=4326)
    assert geometry_to_geojson(geometry)["type"] == "MultiPolygon"
    with pytest.raises(ValueError, match="no verified boundary"):
        geometry_to_geojson(None)


@pytest.mark.parametrize(("key", "collection_id"), [
    ("sentinel-2", "COPERNICUS/S2_SR_HARMONIZED"),
    ("sentinel-1", "COPERNICUS/S1_GRD"),
    ("dynamic-world", "GOOGLE/DYNAMICWORLD/V1"),
])
def test_collection_query_construction(key, collection_id):
    image = MagicMock()
    image.toDictionary.return_value.getInfo.return_value = {"system:time_start": 1}
    image.id.return_value.getInfo.return_value = "scene-1"
    image.bandNames.return_value.getInfo.return_value = ["B2", "VV"]
    image.geometry.return_value.getInfo.return_value = {"type": "Polygon"}
    coll = MagicMock()
    coll.limit.return_value = coll
    coll.filter.return_value = coll
    coll.size.return_value.getInfo.return_value = 1
    coll.toList.return_value = MagicMock()
    coll.toList.return_value.get.return_value = image
    ee = MagicMock()
    ee.Image.side_effect = lambda value: value
    filtered = MagicMock()
    filtered.filterDate.return_value = coll
    ee.ImageCollection.return_value.filterBounds.return_value = filtered
    ee.Geometry.return_value = "geometry"
    result = search_scenes(ee, key, {}, date(2024, 1, 1), date(2024, 2, 1), 5, max_cloud_percentage=20)
    ee.ImageCollection.assert_called_once_with(collection_id)
    assert result[0]["scene_id"] == "scene-1"


def test_duplicate_scenes_are_not_inserted():
    session = MagicMock()
    async def existing(*args):
        return "existing-id"
    session.scalar = existing
    inserted = asyncio.run(persist_scenes(session, "body-id", [{"scene_id": "S2/A", "satellite_name": "sentinel-2", "system:time_start": 1704067200000}]))
    assert inserted == 0
    session.add.assert_not_called()
    session.commit.assert_not_called()


def test_satellite_routes_are_registered_and_validate():
    paths = set(app.openapi()["paths"])
    assert "/api/v1/satellite/status" in paths
    assert "/api/v1/satellite/sentinel-2/{water_body_id}" in paths
    assert "/api/v1/satellite/sentinel-1/{water_body_id}" in paths
    assert "/api/v1/satellite/dynamic-world/{water_body_id}" in paths
    assert "/api/v1/satellite/scenes/{scene_id}" in paths
    assert "/api/v1/satellite/sync/{water_body_id}" in paths
