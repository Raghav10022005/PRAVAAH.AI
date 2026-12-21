import io
import zipfile

import pytest
from fastapi.testclient import TestClient
from shapely.geometry import MultiPolygon

from app.main import app
from app.database.session import get_session
from app.services.boundary_ingestion_service import BoundaryValidationError, parse_boundary


def _polygon(name: str, coordinates: str, extended: str = "") -> str:
    return f"""<Placemark><name>{name}</name>{extended}<Polygon><outerBoundaryIs><LinearRing>
      <coordinates>{coordinates}</coordinates></LinearRing></outerBoundaryIs></Polygon></Placemark>"""


def _kml(*features: str) -> bytes:
    body = "".join(features)
    return (f'<kml xmlns="http://www.opengis.net/kml/2.2"><Document>{body}</Document></kml>').encode()


def _kmz(kml_bytes: bytes, entry_name: str = "doc.kml") -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(entry_name, kml_bytes)
    return output.getvalue()


RING_A = "79.0,21.0,0 79.01,21.0,0 79.01,21.01,0 79.0,21.01,0 79.0,21.0,0"
RING_B = "79.02,21.0 79.03,21.0 79.03,21.01 79.02,21.01 79.02,21.0"


def test_parses_kml_polygon_and_metadata():
    source = _kml(_polygon("Test Lake", RING_A, '<ExtendedData><Data name="source"><value>survey</value></Data></ExtendedData>'))
    result = parse_boundary(source, "lake.kml")
    assert isinstance(result.geometry, MultiPolygon)
    assert result.geojson["type"] == "MultiPolygon"
    assert result.features == [{"name": "Test Lake", "properties": {"source": "survey"}, "source_kml": "lake.kml", "polygon_count": 1}]


def test_parses_kmz_and_multiple_features_without_dropping_names():
    source = _kml(_polygon("West", RING_A), _polygon("East", RING_B))
    result = parse_boundary(_kmz(source), "lake.kmz")
    assert len(result.geometry.geoms) == 2
    assert [feature["name"] for feature in result.features] == ["West", "East"]
    assert all(feature["source_kml"] == "doc.kml" for feature in result.features)


def test_parses_kml_multigeometry():
    source = _kml(f"<Placemark><name>Islands</name><MultiGeometry><Polygon><outerBoundaryIs><LinearRing><coordinates>{RING_A}</coordinates></LinearRing></outerBoundaryIs></Polygon><Polygon><outerBoundaryIs><LinearRing><coordinates>{RING_B}</coordinates></LinearRing></outerBoundaryIs></Polygon></MultiGeometry></Placemark>")
    result = parse_boundary(source, "islands.kml")
    assert len(result.geometry.geoms) == 2
    assert result.features[0]["polygon_count"] == 2


@pytest.mark.parametrize(("data", "filename", "message"), [
    (b"not a zip", "bad.kmz", "valid ZIP"),
    (b"<not-kml>", "bad.kml", "not valid KML/XML"),
    (b"<kml><Placemark><Point><coordinates>1,2</coordinates></Point></Placemark></kml>", "point.kml", "Unsupported KML geometry Point"),
    (_kml(_polygon("Outside", "181,21 182,21 182,22 181,22 181,21")), "outside.kml", "outside WGS84 bounds"),
    (_kml(_polygon("Bow tie", "0,0 1,1 0,1 1,0 0,0")), "invalid.kml", "Invalid geometry"),
])
def test_rejects_invalid_boundary_files(data, filename, message):
    with pytest.raises(BoundaryValidationError, match=message):
        parse_boundary(data, filename)


def test_rejects_kmz_path_traversal():
    with pytest.raises(BoundaryValidationError, match="unsafe archive path"):
        parse_boundary(_kmz(_kml(_polygon("Lake", RING_A)), "../doc.kml"), "unsafe.kmz")


def test_rejects_kml_entity_declarations():
    with pytest.raises(BoundaryValidationError, match="entities are not allowed"):
        parse_boundary(b'<!DOCTYPE kml [<!ENTITY x "boom">]><kml>&x;</kml>', "entity.kml")


def test_upload_endpoint_saves_original_and_persists_normalized_geometry(tmp_path, monkeypatch):
    water_body = type("WaterBodyStub", (), {"id": "lake-id", "geometry": None, "boundary_file_path": None,
                                           "boundary_original_filename": None, "boundary_features": None})()

    class SessionStub:
        async def get(self, model, record_id):
            return water_body

        async def commit(self):
            return None

        async def refresh(self, record):
            return None

        async def rollback(self):
            return None

    async def override_session():
        yield SessionStub()

    app.dependency_overrides[get_session] = override_session
    monkeypatch.setattr("app.api.routes.water_bodies.boundary_storage_dir", lambda: tmp_path)
    try:
        response = TestClient(app).post(
            "/api/v1/water-bodies/00000000-0000-0000-0000-000000000001/boundary",
            files={"file": ("original.kml", _kml(_polygon("Lake", RING_A)), "application/vnd.google-earth.kml+xml")},
        )
    finally:
        app.dependency_overrides.pop(get_session, None)
    assert response.status_code == 200, response.text
    assert response.json()["features"][0]["name"] == "Lake"
    assert water_body.geometry is not None
    assert water_body.boundary_original_filename == "original.kml"
    assert (tmp_path / water_body.boundary_file_path.rsplit("/", 1)[-1]).read_bytes().startswith(b"<kml")
