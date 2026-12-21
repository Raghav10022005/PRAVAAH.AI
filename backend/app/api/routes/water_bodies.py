import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from geoalchemy2.shape import from_shape
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.repositories.water_bodies import (create_water_body, get_water_body, list_water_bodies,
                                                    update_water_body_boundary)
from app.database.session import get_session
from app.schemas.water_body import BoundaryUploadResponse, WaterBodyCreate, WaterBodyPage, WaterBodyResponse
from app.services.boundary_ingestion_service import (MAX_UPLOAD_BYTES, BoundaryValidationError,
                                                     boundary_storage_dir, parse_boundary)

router = APIRouter(prefix="/water-bodies", tags=["water bodies"])


@router.get("", response_model=WaterBodyPage)
async def get_water_bodies(offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100), session: AsyncSession = Depends(get_session)) -> WaterBodyPage:
    items, total = await list_water_bodies(session, offset, limit)
    return WaterBodyPage(items=items, total=total, offset=offset, limit=limit)


@router.get("/{water_body_id}", response_model=WaterBodyResponse)
async def get_water_body_by_id(water_body_id: uuid.UUID, session: AsyncSession = Depends(get_session)) -> WaterBodyResponse:
    record = await get_water_body(session, water_body_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Water body not found")
    return record


@router.post("", response_model=WaterBodyResponse, status_code=status.HTTP_201_CREATED)
async def post_water_body(payload: WaterBodyCreate, session: AsyncSession = Depends(get_session)) -> WaterBodyResponse:
    try:
        return await create_water_body(session, payload.model_dump())
    except Exception:
        await session.rollback()
        raise HTTPException(status_code=503, detail="Unable to save water body") from None


@router.post("/{water_body_id}/boundary", response_model=BoundaryUploadResponse,
             summary="Upload and validate a KML/KMZ water-body boundary")
async def upload_water_body_boundary(
    water_body_id: uuid.UUID,
    file: UploadFile = File(..., description="Original .kml or .kmz file"),
    session: AsyncSession = Depends(get_session),
) -> BoundaryUploadResponse:
    water_body = await get_water_body(session, water_body_id)
    if water_body is None:
        raise HTTPException(status_code=404, detail="Water body not found")
    original_filename = (file.filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    if Path(original_filename).suffix.lower() not in {".kml", ".kmz"}:
        raise HTTPException(status_code=422, detail="Upload must have a .kml or .kmz filename")
    contents = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(contents) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Upload exceeds the 25 MiB file limit")
    try:
        parsed = parse_boundary(contents, original_filename)
    except BoundaryValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    storage_dir = boundary_storage_dir()
    storage_dir.mkdir(parents=True, exist_ok=True)
    extension = Path(original_filename).suffix.lower()
    stored_name = f"{uuid.uuid4()}{extension}"
    stored_path = storage_dir / stored_name
    relative_path = (Path("data") / "raw" / "boundaries" / stored_name).as_posix()
    try:
        with stored_path.open("xb") as stored_file:
            stored_file.write(contents)
        await update_water_body_boundary(
            session, water_body, geometry=from_shape(parsed.geometry, srid=4326), file_path=relative_path,
            original_filename=original_filename[:255], features=parsed.features,
        )
    except Exception:
        stored_path.unlink(missing_ok=True)
        await session.rollback()
        raise HTTPException(status_code=503, detail="Boundary was validated but could not be stored") from None
    return BoundaryUploadResponse(
        water_body_id=water_body_id, original_filename=original_filename[:255], geometry_type="MultiPolygon",
        crs="EPSG:4326", feature_count=len(parsed.features), features=parsed.features,
        message="Boundary validated, stored and ready for satellite searches",
    )
