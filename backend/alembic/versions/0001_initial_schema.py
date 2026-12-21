"""Initial PostGIS schema."""
from alembic import op
import sqlalchemy as sa
from geoalchemy2 import Geometry
from sqlalchemy.dialects import postgresql

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.create_table("water_bodies",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True), sa.Column("name", sa.String(200), nullable=False),
        sa.Column("district", sa.String(120), nullable=False), sa.Column("state", sa.String(120), nullable=False),
        sa.Column("country", sa.String(120), nullable=False), sa.Column("description", sa.Text()),
        sa.Column("geometry", Geometry("MULTIPOLYGON", srid=4326)), sa.Column("area_sq_km", sa.Float()),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    op.create_index("ix_water_bodies_name", "water_bodies", ["name"])
    op.create_index("ix_water_bodies_geometry", "water_bodies", ["geometry"], postgresql_using="gist")
    op.create_table("satellite_scenes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True), sa.Column("water_body_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("water_bodies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("satellite_name", sa.String(50), nullable=False), sa.Column("scene_id", sa.String(200), nullable=False),
        sa.Column("acquisition_date", sa.Date(), nullable=False), sa.Column("processing_date", sa.DateTime(timezone=True)),
        sa.Column("cloud_percentage", sa.Float()), sa.Column("data_source", sa.String(200), nullable=False),
        sa.Column("processing_status", sa.String(40), nullable=False), sa.Column("metadata", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("scene_id", name="uq_satellite_scenes_scene_id"))
    op.create_index("ix_satellite_scenes_water_body_id", "satellite_scenes", ["water_body_id"])
    op.create_index("ix_satellite_scenes_scene_id", "satellite_scenes", ["scene_id"])
    for name, cols in {
        "water_quality_results": [("chlorophyll_a_estimate", sa.Float()), ("turbidity_estimate", sa.Float()), ("hotspot_information", postgresql.JSONB()), ("estimates_are_model_based", sa.Boolean(), True)],
        "shoreline_results": [("historical_area", sa.Float()), ("current_area", sa.Float()), ("affected_area", sa.Float()), ("change_percentage", sa.Float()), ("candidate_geometry", Geometry("MULTIPOLYGON", srid=4326))],
        "water_spread_results": [("water_surface_area", sa.Float()), ("satellite_source", sa.String(50)), ("extent_geometry", Geometry("MULTIPOLYGON", srid=4326)), ("trend_information", postgresql.JSONB())],
    }.items():
        common = [sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True), sa.Column("water_body_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("water_bodies.id", ondelete="CASCADE"), nullable=False), sa.Column("source_scene_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("satellite_scenes.id", ondelete="SET NULL")), sa.Column("acquisition_date", sa.Date()), sa.Column("processing_date", sa.DateTime(timezone=True)), sa.Column("algorithm_name", sa.String(120)), sa.Column("algorithm_version", sa.String(80)), sa.Column("model_version", sa.String(80)), sa.Column("confidence", sa.Float()), sa.Column("uncertainty", sa.Float()), sa.Column("review_status", sa.String(40), nullable=False), sa.Column("status", sa.String(40), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())]
        for col in cols:
            common.append(sa.Column(col[0], col[1], nullable=(col[0] in ("hotspot_information", "trend_information", "estimates_are_model_based") and False), server_default=sa.true() if len(col) > 2 else None))
        op.create_table(name, *common)
        op.create_index(f"ix_{name}_water_body_id", name, ["water_body_id"])
        op.create_index(f"ix_{name}_source_scene_id", name, ["source_scene_id"])
    op.create_index("ix_shoreline_candidate_geometry", "shoreline_results", ["candidate_geometry"], postgresql_using="gist")
    op.create_index("ix_water_spread_extent_geometry", "water_spread_results", ["extent_geometry"], postgresql_using="gist")
    op.create_table("alerts", sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True), sa.Column("water_body_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("water_bodies.id", ondelete="CASCADE"), nullable=False), sa.Column("alert_type", sa.String(80), nullable=False), sa.Column("title", sa.String(200), nullable=False), sa.Column("description", sa.Text(), nullable=False), sa.Column("severity", sa.String(40), nullable=False), sa.Column("confidence", sa.Float()), sa.Column("source", sa.String(200)), sa.Column("status", sa.String(40), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    op.create_index("ix_alerts_water_body_id", "alerts", ["water_body_id"])
    op.create_table("processing_jobs", sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True), sa.Column("water_body_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("water_bodies.id", ondelete="CASCADE"), nullable=False), sa.Column("module_name", sa.String(80), nullable=False), sa.Column("job_type", sa.String(100), nullable=False), sa.Column("status", sa.String(40), nullable=False), sa.Column("progress", sa.Integer(), nullable=False), sa.Column("error_message", sa.Text()), sa.Column("started_at", sa.DateTime(timezone=True)), sa.Column("completed_at", sa.DateTime(timezone=True)), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    op.create_index("ix_processing_jobs_water_body_id", "processing_jobs", ["water_body_id"])


def downgrade() -> None:
    for table in ("processing_jobs", "alerts", "water_spread_results", "shoreline_results", "water_quality_results", "satellite_scenes", "water_bodies"):
        op.drop_table(table)
