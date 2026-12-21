import uuid
from datetime import date, datetime

from geoalchemy2 import Geometry
from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class WaterBody(Base):
    __tablename__ = "water_bodies"
    __table_args__ = (Index("ix_water_bodies_geometry", "geometry", postgresql_using="gist"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    district: Mapped[str] = mapped_column(String(120), nullable=False, default="Nagpur")
    state: Mapped[str] = mapped_column(String(120), nullable=False, default="Maharashtra")
    country: Mapped[str] = mapped_column(String(120), nullable=False, default="India")
    description: Mapped[str | None] = mapped_column(Text)
    geometry: Mapped[object | None] = mapped_column(Geometry("MULTIPOLYGON", srid=4326, spatial_index=False))
    boundary_file_path: Mapped[str | None] = mapped_column(String(500))
    boundary_original_filename: Mapped[str | None] = mapped_column(String(255))
    boundary_features: Mapped[list | None] = mapped_column(JSONB)
    area_sq_km: Mapped[float | None] = mapped_column(Float)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class SatelliteScene(Base, TimestampMixin):
    __tablename__ = "satellite_scenes"
    __table_args__ = (UniqueConstraint("scene_id", name="uq_satellite_scenes_scene_id"),)
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    water_body_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("water_bodies.id", ondelete="CASCADE"), nullable=False, index=True)
    satellite_name: Mapped[str] = mapped_column(String(50), nullable=False)
    scene_id: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    acquisition_date: Mapped[date] = mapped_column(Date, nullable=False)
    processing_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cloud_percentage: Mapped[float | None] = mapped_column(Float)
    data_source: Mapped[str] = mapped_column(String(200), nullable=False)
    processing_status: Mapped[str] = mapped_column(String(40), nullable=False, default="pending")
    scene_metadata: Mapped[dict] = mapped_column("metadata", JSONB, nullable=False, default=dict)


class AnalysisMixin(TimestampMixin):
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    water_body_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("water_bodies.id", ondelete="CASCADE"), nullable=False, index=True)
    source_scene_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("satellite_scenes.id", ondelete="SET NULL"), index=True)
    acquisition_date: Mapped[date | None] = mapped_column(Date)
    processing_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    algorithm_name: Mapped[str | None] = mapped_column(String(120))
    algorithm_version: Mapped[str | None] = mapped_column(String(80))
    model_version: Mapped[str | None] = mapped_column(String(80))
    confidence: Mapped[float | None] = mapped_column(Float)
    uncertainty: Mapped[float | None] = mapped_column(Float)
    review_status: Mapped[str] = mapped_column(String(40), nullable=False, default="unreviewed")
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="completed")


class WaterQualityResult(AnalysisMixin, Base):
    __tablename__ = "water_quality_results"
    chlorophyll_a_estimate: Mapped[float | None] = mapped_column(Float)
    turbidity_estimate: Mapped[float | None] = mapped_column(Float)
    hotspot_information: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    estimates_are_model_based: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")


class ShorelineResult(AnalysisMixin, Base):
    __tablename__ = "shoreline_results"
    __table_args__ = (Index("ix_shoreline_candidate_geometry", "candidate_geometry", postgresql_using="gist"),)
    historical_area: Mapped[float | None] = mapped_column(Float)
    current_area: Mapped[float | None] = mapped_column(Float)
    affected_area: Mapped[float | None] = mapped_column(Float)
    change_percentage: Mapped[float | None] = mapped_column(Float)
    candidate_geometry: Mapped[object | None] = mapped_column(Geometry("MULTIPOLYGON", srid=4326, spatial_index=False))


class WaterSpreadResult(AnalysisMixin, Base):
    __tablename__ = "water_spread_results"
    __table_args__ = (Index("ix_water_spread_extent_geometry", "extent_geometry", postgresql_using="gist"),)
    water_surface_area: Mapped[float | None] = mapped_column(Float)
    satellite_source: Mapped[str | None] = mapped_column(String(50))
    extent_geometry: Mapped[object | None] = mapped_column(Geometry("MULTIPOLYGON", srid=4326, spatial_index=False))
    trend_information: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)


class Alert(Base, TimestampMixin):
    __tablename__ = "alerts"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    water_body_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("water_bodies.id", ondelete="CASCADE"), nullable=False, index=True)
    alert_type: Mapped[str] = mapped_column(String(80), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(40), nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float)
    source: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="open")


class ProcessingJob(Base, TimestampMixin):
    __tablename__ = "processing_jobs"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    water_body_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("water_bodies.id", ondelete="CASCADE"), nullable=False, index=True)
    module_name: Mapped[str] = mapped_column(String(80), nullable=False)
    job_type: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="queued")
    progress: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
