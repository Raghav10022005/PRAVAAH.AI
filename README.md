# PRAVAAH.AI Backend

Backend-only FastAPI, PostgreSQL/PostGIS, and Google Earth Engine metadata ingestion foundation. Satellite analysis and AI agents are not implemented.

## Requirements

- Python 3.15 (preferred) or Python 3.12
- Windows PowerShell

## Windows quick start (PowerShell)

Prerequisites: Git, Python 3.15 or 3.12 available through the Windows `py` launcher, and Docker Desktop with Docker Compose. Setup prefers Python 3.15 and falls back to Python 3.12. It uses the selected interpreter to create a new virtual environment; an existing supported virtual environment is preserved. From the repository root:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\setup.ps1
.\scripts\start.ps1
```

`setup.ps1` creates `backend\.venv`, installs backend requirements, and creates `.env` only when it does not already exist. It generates a local database password without printing it. Existing `.env` files are preserved. `start.ps1` starts PostGIS and the API; the database is reachable from Windows on `localhost:5433`. The API docs are at `http://127.0.0.1:8000/docs`.

For a new local database only, apply migrations explicitly from `backend\` after checking the target connection and migration state:

```powershell
..\backend\.venv\Scripts\python.exe -m alembic upgrade head
```

Do not run this against an existing database until its schema and Alembic version have been reviewed. Stop project services with `..\scripts\stop.ps1`; this does not delete containers or volumes. GEE authentication is separate: configure your own project and credentials, then run `earthengine authenticate` explicitly when needed. Setup and startup do not authenticate with GEE.

## API access

The API is available at `http://127.0.0.1:8000`; Swagger docs at `/docs` and ReDoc at `/redoc`.

## API contract

`GET /api/v1/health` returns HTTP 200 with `{"status":"healthy","application":"PRAVAAH.AI","version":"1.0.0"}`. CORS origins are configurable through `CORS_ORIGINS` in `.env` (JSON list).

Database endpoints: `GET /api/v1/health/db`, `GET /api/v1/water-bodies?offset=0&limit=50`, `GET /api/v1/water-bodies/{water_body_id}`, and `POST /api/v1/water-bodies`. Upload a verified KML/KMZ boundary using the endpoint below; the stored PostGIS geometry is consumed by existing satellite searches. Analytical result tables include model-based estimate flags and provenance columns.

### Upload a KML/KMZ boundary

The backend accepts an original `.kml` or `.kmz` upload for an existing water body at `POST /api/v1/water-bodies/{water_body_id}/boundary` using multipart form field `file`. It validates Polygon/MultiGeometry polygons and WGS84 coordinates, combines all accepted feature geometries into the water body's PostGIS MultiPolygon, and preserves feature names/properties plus the original upload under ignored `data/raw/boundaries/`. Uploads are limited to 25 MiB; KMZ contents are checked for unsafe paths and expansion limits. Satellite searches use the stored PostGIS geometry directly; no manual GeoJSON conversion or GEE asset upload is needed.

After backing up and verifying the intended database and its current Alembic version, apply the additive `0002_boundary_upload` migration explicitly before using this endpoint. The application never runs migrations automatically. Example (replace the UUID with an existing water body ID):

```powershell
curl.exe -X POST "http://127.0.0.1:8000/api/v1/water-bodies/<water-body-id>/boundary" -F "file=@C:\path\to\boundary.kmz"
```

The API docs at `/docs` also provide an upload form. GEE authentication remains a separate developer setup step.

## Tests

From `backend/`, activate the virtual environment and run:

```powershell
python -m pytest
```

Tests must use a dedicated test database configured through `DATABASE_URL`; do not point tests at a development database.

## Earth Engine metadata searches

Follow [docs/GOOGLE_EARTH_ENGINE_SETUP.md](docs/GOOGLE_EARTH_ENGINE_SETUP.md) to register and authenticate Earth Engine. Configure `EARTH_ENGINE_PROJECT` and `EARTH_ENGINE_ENABLED=true`. Searches require a verified geometry stored for the water body. Status and endpoint details are documented in the setup guide. Sentinel-2 cloud metadata is only a scene filter and does not guarantee cloud-free imagery.
