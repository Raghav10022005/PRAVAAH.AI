import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.repositories.water_bodies import create_water_body, get_water_body, list_water_bodies
from app.database.session import get_session
from app.schemas.water_body import WaterBodyCreate, WaterBodyPage, WaterBodyResponse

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
