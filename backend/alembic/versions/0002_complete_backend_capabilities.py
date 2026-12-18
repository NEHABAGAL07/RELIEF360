"""Add satellite provenance, flood metadata, population resolution, watch sync status, and pgvector knowledge support

Revision ID: 0002_complete_backend_capabilities
Revises: 0001_initial_schema
Create Date: 2026-12-17 14:00:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
import geoalchemy2

revision: str = "0002_backend_extensions"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_available_extensions WHERE name = 'vector') THEN
                CREATE EXTENSION IF NOT EXISTS vector;
            END IF;
        END
        $$;
        """
    )

    # SatelliteScene provenance & download tracking
    op.add_column("satellite_scenes", sa.Column("product_type", sa.String(64), nullable=True))
    op.add_column("satellite_scenes", sa.Column("sensor_mode", sa.String(32), nullable=True))
    op.add_column("satellite_scenes", sa.Column("orbit_direction", sa.String(32), nullable=True))
    op.add_column("satellite_scenes", sa.Column("online_availability", sa.Boolean(), nullable=True))
    op.add_column(
        "satellite_scenes",
        sa.Column("download_status", sa.String(32), nullable=False, server_default="discovered"),
    )
    op.add_column("satellite_scenes", sa.Column("local_path", sa.Text(), nullable=True))
    op.add_column("satellite_scenes", sa.Column("product_size_mb", sa.Float(), nullable=True))

    # FloodResult provenance & method metadata
    op.add_column("flood_results", sa.Column("acquisition_date", sa.DateTime(timezone=True), nullable=True))
    op.add_column("flood_results", sa.Column("processing_method", sa.String(128), nullable=True))
    op.add_column("flood_results", sa.Column("uncertainty_notes", sa.Text(), nullable=True))
    op.add_column("flood_results", sa.Column("provenance", sa.JSON(), nullable=True))

    # PopulationExposure metadata
    op.add_column("population_exposures", sa.Column("spatial_resolution_m", sa.Float(), nullable=True))
    op.add_column("population_exposures", sa.Column("dataset_date", sa.String(64), nullable=True))

    # FieldReport attachments
    op.add_column("field_reports", sa.Column("attachments", sa.JSON(), nullable=True))

    # OfficialAlert spatial + external metadata
    op.add_column("official_alerts", sa.Column("external_id", sa.String(255), nullable=True))
    op.add_column("official_alerts", sa.Column("description", sa.Text(), nullable=True))
    op.add_column(
        "official_alerts",
        sa.Column("geom", geoalchemy2.Geometry("POINT", srid=4326, spatial_index=False), nullable=True),
    )
    op.create_index("idx_official_alerts_geom", "official_alerts", ["geom"], postgresql_using="gist")
    op.create_index("ix_official_alerts_issued_at", "official_alerts", ["issued_at"])

    # Disaster Watch provider sync tracking
    op.create_table(
        "provider_sync_statuses",
        sa.Column("provider_name", sa.String(64), primary_key=True),
        sa.Column("display_name", sa.String(128), nullable=False),
        sa.Column("feed_url", sa.Text(), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="not_configured"),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("records_fetched", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("records_inserted", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("provider_sync_statuses")
    op.drop_index("ix_official_alerts_issued_at", table_name="official_alerts")
    op.drop_index("idx_official_alerts_geom", table_name="official_alerts")
    op.drop_column("official_alerts", "geom")
    op.drop_column("official_alerts", "description")
    op.drop_column("official_alerts", "external_id")
    op.drop_column("field_reports", "attachments")
    op.drop_column("population_exposures", "dataset_date")
    op.drop_column("population_exposures", "spatial_resolution_m")
    op.drop_column("flood_results", "provenance")
    op.drop_column("flood_results", "uncertainty_notes")
    op.drop_column("flood_results", "processing_method")
    op.drop_column("flood_results", "acquisition_date")
    op.drop_column("satellite_scenes", "product_size_mb")
    op.drop_column("satellite_scenes", "local_path")
    op.drop_column("satellite_scenes", "download_status")
    op.drop_column("satellite_scenes", "online_availability")
    op.drop_column("satellite_scenes", "orbit_direction")
    op.drop_column("satellite_scenes", "sensor_mode")
    op.drop_column("satellite_scenes", "product_type")
