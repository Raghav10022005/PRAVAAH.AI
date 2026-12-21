# Google Earth Engine setup (Windows)

Earth Engine access requires an eligible Google account, noncommercial Earth Engine registration, and a Google Cloud project registered for Earth Engine. See the official Earth Engine signup and authentication documentation for current eligibility and project requirements.

From the backend folder, install the package and authenticate interactively:

```powershell
python -m pip install -r requirements.txt
earthengine authenticate
```

Complete the browser flow with the Google account registered for Earth Engine. Copy `.env.example` to `.env` at the repository root and set:

```dotenv
EARTH_ENGINE_PROJECT=your_registered_cloud_project_id
EARTH_ENGINE_ENABLED=true
```

The application will start without Earth Engine configured; `/api/v1/satellite/status` reports the state and satellite searches return HTTP 503 until enabled and initialized. No key files belong in the repository. Developer credentials are stored by the Earth Engine client in the user's profile.

Start the local database, apply migrations, and launch the API using the root README instructions. Test status at `http://127.0.0.1:8000/api/v1/satellite/status`. To search, the water body must first have a verified Polygon or MultiPolygon boundary in PostGIS; create or update the record with a real GeoJSON boundary through a trusted data-loading workflow. This milestone does not invent boundaries or expose an unvalidated boundary-write API.

Common issues: `EARTH_ENGINE_PROJECT` missing means set the registered project ID; authentication errors mean rerun `earthengine authenticate` using the registered account; permission or registration errors require checking the project's Earth Engine registration and API access; a missing/invalid water-body boundary must be corrected with verified GeoJSON before querying.
