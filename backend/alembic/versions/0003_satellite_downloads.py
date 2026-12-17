"""Add satellite_downloads table for Sentinel-1 download and preprocessing lifecycle

Revision ID: 0003_satellite_downloads
Revises: 0002_backend_extensions
Create Date: 2026-12-17 19:20:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0003_satellite_downloads"
down_revision: Union[str, None] = "0002_backend_extensions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "satellite_downloads",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "incident_id",
            sa.String(64),
            sa.ForeignKey("disaster_incidents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "scene_id",
            sa.String(64),
            sa.ForeignKey("satellite_scenes.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("product_id", sa.String(255), nullable=False),
        sa.Column("product_name", sa.String(255), nullable=True),
        sa.Column("provider", sa.String(64), nullable=False, server_default="cdse"),
        sa.Column("status", sa.String(32), nullable=False, server_default="discovered"),
        sa.Column("local_path", sa.Text(), nullable=True),
        sa.Column("file_size_bytes", sa.Integer(), nullable=True),
        sa.Column("checksum", sa.String(128), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("progress_pct", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
    )
    op.create_index("ix_satellite_downloads_incident_id", "satellite_downloads", ["incident_id"])
    op.create_index("ix_satellite_downloads_scene_id", "satellite_downloads", ["scene_id"])
    op.create_index("ix_satellite_downloads_product_id", "satellite_downloads", ["product_id"])
    op.create_index("ix_satellite_downloads_status", "satellite_downloads", ["status"])


def downgrade() -> None:
    op.drop_table("satellite_downloads")
