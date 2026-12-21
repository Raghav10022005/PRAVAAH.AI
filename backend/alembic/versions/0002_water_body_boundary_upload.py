"""Store original boundary upload references and KML feature metadata."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0002_boundary_upload"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("water_bodies", sa.Column("boundary_file_path", sa.String(500), nullable=True))
    op.add_column("water_bodies", sa.Column("boundary_original_filename", sa.String(255), nullable=True))
    op.add_column("water_bodies", sa.Column("boundary_features", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    raise RuntimeError("Boundary-upload metadata downgrade is disabled to preserve uploaded file references and feature data")
