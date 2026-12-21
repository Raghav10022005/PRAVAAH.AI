import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import WaterBody


async def list_water_bodies(session: AsyncSession, offset: int, limit: int) -> tuple[list[WaterBody], int]:
    rows = await session.scalars(select(WaterBody).order_by(WaterBody.name).offset(offset).limit(limit))
    total = await session.scalar(select(func.count()).select_from(WaterBody))
    return list(rows), total or 0


async def get_water_body(session: AsyncSession, water_body_id: uuid.UUID) -> WaterBody | None:
    return await session.get(WaterBody, water_body_id)


async def create_water_body(session: AsyncSession, values: dict) -> WaterBody:
    record = WaterBody(**values)
    session.add(record)
    await session.commit()
    await session.refresh(record)
    return record
