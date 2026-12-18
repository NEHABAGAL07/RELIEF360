"""Production schema hardening, 11 new domain tables, FKs, JSONB, constraints, FTS & indexes

Revision ID: 0005_production_schema
Revises: 0004_copilot2
Create Date: 2026-12-17 23:55:00.000000
"""

from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
import geoalchemy2
from sqlalchemy.dialects import postgresql

revision: str = "0005_production_schema"
down_revision: Union[str, None] = "0004_copilot2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _alter_to_jsonb(table: str, columns: list[str], nullable_map: dict[str, bool] | None = None) -> None:
    nullable_map = nullable_map or {}
    for col in columns:
        op.alter_column(
            table,
            col,
            existing_type=sa.JSON(),
            type_=postgresql.JSONB(astext_type=sa.Text()),
            postgresql_using=f"{col}::jsonb",
            existing_nullable=nullable_map.get(col, True),
        )


def _alter_to_json(table: str, columns: list[str], nullable_map: dict[str, bool] | None = None) -> None:
    nullable_map = nullable_map or {}
    for col in columns:
        op.alter_column(
            table,
            col,
            existing_type=postgresql.JSONB(astext_type=sa.Text()),
            type_=sa.JSON(),
            postgresql_using=f"{col}::json",
            existing_nullable=nullable_map.get(col, True),
        )


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")

    # ------------------------------------------------------------------
    # 1. Create 11 new normalized tables
    # ------------------------------------------------------------------
    op.create_table(
        "organizations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False, server_default=sa.text("gen_random_uuid()")),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("short_code", sa.String(32), nullable=False),
        sa.Column("org_type", sa.String(32), nullable=False, server_default="other"),
        sa.Column("contact_email", sa.String(255), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("short_code", name="uq_organizations_short_code"),
        sa.CheckConstraint(
            "org_type IN ('ndma','sdma','ndrf','sdrf','ngo','local_gov','research','other')",
            name="ck_organizations_org_type",
        ),
    )

    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False, server_default=sa.text("gen_random_uuid()")),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("username", sa.String(64), nullable=False),
        sa.Column("full_name", sa.String(255), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("role", sa.String(32), nullable=False, server_default="viewer"),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="SET NULL", name="fk_users_organization_id"),
        sa.UniqueConstraint("email", name="uq_users_email"),
        sa.UniqueConstraint("username", name="uq_users_username"),
        sa.CheckConstraint("role IN ('admin','operator','field_team','viewer')", name="ck_users_role"),
    )
    op.create_index("ix_users_organization_id", "users", ["organization_id"])
    op.create_index("ix_users_active_role", "users", ["role"], postgresql_where=sa.text("is_active = true"))

    op.create_table(
        "user_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False, server_default=sa.text("gen_random_uuid()")),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("token_hash", sa.String(128), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ip_address", sa.String(64), nullable=True),
        sa.Column("user_agent", sa.String(512), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE", name="fk_user_sessions_user_id"),
        sa.UniqueConstraint("token_hash", name="uq_user_sessions_token_hash"),
    )
    op.create_index("ix_user_sessions_user_id", "user_sessions", ["user_id"])
    op.create_index("ix_user_sessions_active", "user_sessions", ["expires_at"], postgresql_where=sa.text("revoked_at IS NULL"))

    op.create_table(
        "admin_regions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False, server_default=sa.text("gen_random_uuid()")),
        sa.Column("parent_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("country_code", sa.String(8), nullable=False, server_default="IN"),
        sa.Column("region_level", sa.String(32), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("lgd_code", sa.String(64), nullable=True),
        sa.Column("centroid_geom", geoalchemy2.Geometry("POINT", srid=4326, spatial_index=False), nullable=True),
        sa.Column("boundary_geom", geoalchemy2.Geometry("MULTIPOLYGON", srid=4326, spatial_index=False), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["parent_id"], ["admin_regions.id"], ondelete="SET NULL", name="fk_admin_regions_parent_id"),
        sa.UniqueConstraint("country_code", "region_level", "name", "parent_id", name="uq_admin_regions_hierarchy"),
        sa.CheckConstraint(
            "region_level IN ('country','state','district','subdistrict','region')",
            name="ck_admin_regions_level",
        ),
    )
    op.create_index("ix_admin_regions_parent_id", "admin_regions", ["parent_id"])
    op.create_index("ix_admin_regions_level_name", "admin_regions", ["region_level", "name"])
    op.create_index("idx_admin_regions_centroid_geom", "admin_regions", ["centroid_geom"], postgresql_using="gist")
    op.create_index("idx_admin_regions_boundary_geom", "admin_regions", ["boundary_geom"], postgresql_using="gist")

    op.create_table(
        "monitoring_stations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False, server_default=sa.text("gen_random_uuid()")),
        sa.Column("station_code", sa.String(64), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("station_type", sa.String(32), nullable=False),
        sa.Column("source_agency", sa.String(64), nullable=False),
        sa.Column("river_basin", sa.String(128), nullable=True),
        sa.Column("admin_region_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("geom", geoalchemy2.Geometry("POINT", srid=4326, spatial_index=False), nullable=False),
        sa.Column("warning_level_m", sa.Float(), nullable=True),
        sa.Column("danger_level_m", sa.Float(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["admin_region_id"], ["admin_regions.id"], ondelete="SET NULL", name="fk_monitoring_stations_region"),
        sa.UniqueConstraint("station_code", name="uq_monitoring_stations_code"),
        sa.CheckConstraint(
            "station_type IN ('river_gauge','weather_station','rain_gauge','aws')",
            name="ck_monitoring_stations_type",
        ),
    )
    op.create_index("ix_monitoring_stations_admin_region_id", "monitoring_stations", ["admin_region_id"])
    op.create_index("ix_monitoring_stations_type_active", "monitoring_stations", ["station_type", "is_active"])
    op.create_index("idx_monitoring_stations_geom", "monitoring_stations", ["geom"], postgresql_using="gist")

    op.create_table(
        "hydro_weather_observations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False, server_default=sa.text("gen_random_uuid()")),
        sa.Column("station_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("incident_id", sa.String(64), nullable=True),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("water_level_m", sa.Float(), nullable=True),
        sa.Column("discharge_cumecs", sa.Float(), nullable=True),
        sa.Column("rainfall_mm_24h", sa.Float(), nullable=True),
        sa.Column("temperature_c", sa.Float(), nullable=True),
        sa.Column("wind_speed_kmh", sa.Float(), nullable=True),
        sa.Column("humidity_pct", sa.Float(), nullable=True),
        sa.Column("alert_status", sa.String(32), nullable=False, server_default="normal"),
        sa.Column("raw_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["station_id"], ["monitoring_stations.id"], ondelete="CASCADE", name="fk_hydro_obs_station"),
        sa.ForeignKeyConstraint(["incident_id"], ["disaster_incidents.id"], ondelete="SET NULL", name="fk_hydro_obs_incident"),
        sa.UniqueConstraint("station_id", "observed_at", name="uq_hydro_obs_station_time"),
        sa.CheckConstraint("rainfall_mm_24h IS NULL OR rainfall_mm_24h >= 0", name="ck_hydro_obs_rainfall_nonneg"),
        sa.CheckConstraint("wind_speed_kmh IS NULL OR wind_speed_kmh >= 0", name="ck_hydro_obs_wind_nonneg"),
        sa.CheckConstraint("humidity_pct IS NULL OR (humidity_pct >= 0 AND humidity_pct <= 100)", name="ck_hydro_obs_humidity_bounds"),
        sa.CheckConstraint("alert_status IN ('normal','above_warning','above_danger','extreme')", name="ck_hydro_obs_alert_status"),
    )
    op.create_index("ix_hydro_obs_station_time", "hydro_weather_observations", ["station_id", "observed_at"])
    op.create_index("ix_hydro_obs_incident_time", "hydro_weather_observations", ["incident_id", "observed_at"])

    op.create_table(
        "weather_forecasts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False, server_default=sa.text("gen_random_uuid()")),
        sa.Column("admin_region_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("incident_id", sa.String(64), nullable=True),
        sa.Column("issuer", sa.String(128), nullable=False),
        sa.Column("forecast_for_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("forecast_for_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("rainfall_mm_expected", sa.Float(), nullable=True),
        sa.Column("wind_speed_max_kmh", sa.Float(), nullable=True),
        sa.Column("severity", sa.String(32), nullable=False, server_default="moderate"),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("geom", geoalchemy2.Geometry("GEOMETRY", srid=4326, spatial_index=False), nullable=True),
        sa.Column("raw_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["admin_region_id"], ["admin_regions.id"], ondelete="SET NULL", name="fk_weather_forecasts_region"),
        sa.ForeignKeyConstraint(["incident_id"], ["disaster_incidents.id"], ondelete="SET NULL", name="fk_weather_forecasts_incident"),
        sa.CheckConstraint("forecast_for_end >= forecast_for_start", name="ck_weather_forecasts_window"),
        sa.CheckConstraint("severity IN ('low','moderate','high','critical')", name="ck_weather_forecasts_severity"),
    )
    op.create_index("ix_weather_forecasts_admin_region_id", "weather_forecasts", ["admin_region_id"])
    op.create_index("ix_weather_forecasts_incident_id", "weather_forecasts", ["incident_id"])
    op.create_index("ix_weather_forecasts_window", "weather_forecasts", ["forecast_for_start", "forecast_for_end"])
    op.create_index("idx_weather_forecasts_geom", "weather_forecasts", ["geom"], postgresql_using="gist")

    op.create_table(
        "shelter_statuses",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False, server_default=sa.text("gen_random_uuid()")),
        sa.Column("asset_id", sa.String(64), nullable=False),
        sa.Column("incident_id", sa.String(64), nullable=False),
        sa.Column("total_capacity", sa.Integer(), nullable=True),
        sa.Column("current_occupancy", sa.Integer(), nullable=True),
        sa.Column("medical_aid_available", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("water_supply_status", sa.String(32), nullable=False, server_default="unknown"),
        sa.Column("power_backup", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("updated_by", sa.String(128), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["asset_id"], ["infrastructure_assets.id"], ondelete="CASCADE", name="fk_shelter_statuses_asset"),
        sa.ForeignKeyConstraint(["incident_id"], ["disaster_incidents.id"], ondelete="CASCADE", name="fk_shelter_statuses_incident"),
        sa.UniqueConstraint("asset_id", name="uq_shelter_statuses_asset_id"),
        sa.CheckConstraint("total_capacity IS NULL OR total_capacity >= 0", name="ck_shelter_statuses_capacity_nonneg"),
        sa.CheckConstraint("current_occupancy IS NULL OR current_occupancy >= 0", name="ck_shelter_statuses_occupancy_nonneg"),
        sa.CheckConstraint(
            "total_capacity IS NULL OR current_occupancy IS NULL OR current_occupancy <= total_capacity",
            name="ck_shelter_statuses_occupancy_le_capacity",
        ),
        sa.CheckConstraint(
            "water_supply_status IN ('available','limited','unavailable','unknown')",
            name="ck_shelter_statuses_water_supply",
        ),
    )
    op.create_index("ix_shelter_statuses_incident_id", "shelter_statuses", ["incident_id"])

    op.create_table(
        "resource_allocations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False, server_default=sa.text("gen_random_uuid()")),
        sa.Column("resource_id", sa.String(64), nullable=False),
        sa.Column("incident_id", sa.String(64), nullable=False),
        sa.Column("mission_id", sa.String(64), nullable=True),
        sa.Column("target_settlement_id", sa.String(64), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="reserved"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("allocated_by", sa.String(128), nullable=False, server_default="operator"),
        sa.Column("allocated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["resource_id"], ["resource_inventories.id"], ondelete="CASCADE", name="fk_res_alloc_resource"),
        sa.ForeignKeyConstraint(["incident_id"], ["disaster_incidents.id"], ondelete="CASCADE", name="fk_res_alloc_incident"),
        sa.ForeignKeyConstraint(["mission_id"], ["rescue_missions.id"], ondelete="SET NULL", name="fk_res_alloc_mission"),
        sa.ForeignKeyConstraint(["target_settlement_id"], ["settlements.id"], ondelete="SET NULL", name="fk_res_alloc_settlement"),
        sa.CheckConstraint("quantity > 0", name="ck_resource_allocations_qty_pos"),
        sa.CheckConstraint(
            "status IN ('reserved','dispatched','delivered','returned','cancelled')",
            name="ck_resource_allocations_status",
        ),
    )
    op.create_index("ix_resource_allocations_inc_time", "resource_allocations", ["incident_id", "allocated_at"])
    op.create_index("ix_resource_allocations_res_status", "resource_allocations", ["resource_id", "status"])

    op.create_table(
        "evacuation_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False, server_default=sa.text("gen_random_uuid()")),
        sa.Column("incident_id", sa.String(64), nullable=False),
        sa.Column("settlement_id", sa.String(64), nullable=True),
        sa.Column("shelter_asset_id", sa.String(64), nullable=True),
        sa.Column("mission_id", sa.String(64), nullable=True),
        sa.Column("headcount", sa.Integer(), nullable=False),
        sa.Column("vulnerable_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("vulnerability_tags", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("masked_contact", sa.String(64), nullable=True),
        sa.Column("contact_hash", sa.String(128), nullable=True),
        sa.Column("priority_level", sa.String(32), nullable=False, server_default="high"),
        sa.Column("status", sa.String(32), nullable=False, server_default="requested"),
        sa.Column("geom", geoalchemy2.Geometry("POINT", srid=4326, spatial_index=False), nullable=True),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["incident_id"], ["disaster_incidents.id"], ondelete="CASCADE", name="fk_evac_incident"),
        sa.ForeignKeyConstraint(["settlement_id"], ["settlements.id"], ondelete="SET NULL", name="fk_evac_settlement"),
        sa.ForeignKeyConstraint(["shelter_asset_id"], ["infrastructure_assets.id"], ondelete="SET NULL", name="fk_evac_shelter"),
        sa.ForeignKeyConstraint(["mission_id"], ["rescue_missions.id"], ondelete="SET NULL", name="fk_evac_mission"),
        sa.CheckConstraint("headcount > 0", name="ck_evac_headcount_pos"),
        sa.CheckConstraint("vulnerable_count >= 0 AND vulnerable_count <= headcount", name="ck_evac_vulnerable_bounds"),
        sa.CheckConstraint("priority_level IN ('critical','high','moderate','low')", name="ck_evac_priority"),
        sa.CheckConstraint("status IN ('requested','triaged','assigned','evacuated','cancelled')", name="ck_evac_status"),
    )
    op.create_index("ix_evacuation_requests_inc_status_pri", "evacuation_requests", ["incident_id", "status", "priority_level"])
    op.create_index("idx_evacuation_requests_geom", "evacuation_requests", ["geom"], postgresql_using="gist")

    op.create_table(
        "notification_deliveries",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False, server_default=sa.text("gen_random_uuid()")),
        sa.Column("notification_id", sa.String(64), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("channel", sa.String(32), nullable=False, server_default="in_app"),
        sa.Column("delivery_status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["notification_id"], ["app_notifications.id"], ondelete="CASCADE", name="fk_notif_delivery_notif"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL", name="fk_notif_delivery_user"),
        sa.CheckConstraint("channel IN ('in_app','websocket','email','sms','webhook')", name="ck_notification_deliveries_channel"),
        sa.CheckConstraint("delivery_status IN ('pending','sent','delivered','failed')", name="ck_notification_deliveries_status"),
    )
    op.create_index("ix_notification_deliveries_notification_id", "notification_deliveries", ["notification_id"])
    op.create_index("ix_notification_deliveries_user_created", "notification_deliveries", ["user_id", "created_at"])

    # ------------------------------------------------------------------
    # 2. Add new columns to existing tables
    # ------------------------------------------------------------------
    op.add_column("disaster_incidents", sa.Column("admin_region_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key("fk_disaster_incidents_admin_region", "disaster_incidents", "admin_regions", ["admin_region_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_disaster_incidents_admin_region_id", "disaster_incidents", ["admin_region_id"])

    op.add_column("saved_incidents", sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key("fk_saved_incidents_user_id", "saved_incidents", "users", ["user_id"], ["id"], ondelete="CASCADE")
    op.create_index("ix_saved_incidents_user_id", "saved_incidents", ["user_id"])

    op.add_column("audit_logs", sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key("fk_audit_logs_user_id", "audit_logs", "users", ["user_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_audit_logs_user_id", "audit_logs", ["user_id"])

    op.add_column("app_notifications", sa.Column("target_user_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("app_notifications", sa.Column("read_at", sa.DateTime(timezone=True), nullable=True))
    op.create_foreign_key("fk_app_notifications_target_user", "app_notifications", "users", ["target_user_id"], ["id"], ondelete="CASCADE")
    op.create_index("ix_app_notifications_target_user_id", "app_notifications", ["target_user_id"])

    op.add_column("satellite_scenes", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")))
    op.add_column("infrastructure_assets", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")))
    op.add_column("settlements", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")))
    op.add_column("road_segments", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")))

    op.add_column("vulnerability_assessments", sa.Column("admin_region_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key("fk_vuln_admin_region", "vulnerability_assessments", "admin_regions", ["admin_region_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_vulnerability_assessments_admin_region_id", "vulnerability_assessments", ["admin_region_id"])

    op.add_column("rescue_teams", sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("rescue_teams", sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")))
    op.create_foreign_key("fk_rescue_teams_org", "rescue_teams", "organizations", ["organization_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_rescue_teams_organization_id", "rescue_teams", ["organization_id"])

    op.add_column("resource_inventories", sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")))
    op.add_column("provider_sync_statuses", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")))
    op.add_column("knowledge_documents", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")))

    op.execute(
        "ALTER TABLE knowledge_chunks ADD COLUMN search_vector tsvector "
        "GENERATED ALWAYS AS (to_tsvector('english', content)) STORED"
    )

    op.add_column("situation_reports", sa.Column("reviewed_by_user_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key("fk_sitrep_reviewed_by_user", "situation_reports", "users", ["reviewed_by_user_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_situation_reports_reviewed_by_user_id", "situation_reports", ["reviewed_by_user_id"])

    op.add_column("copilot_conversations", sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key("fk_copilot_conv_user_id", "copilot_conversations", "users", ["user_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_copilot_conversations_user_id", "copilot_conversations", ["user_id"])

    # ------------------------------------------------------------------
    # 3. Column type upgrades (BIGINT & JSON -> JSONB)
    # ------------------------------------------------------------------
    op.alter_column(
        "satellite_downloads",
        "file_size_bytes",
        existing_type=sa.Integer(),
        type_=sa.BigInteger(),
        existing_nullable=True,
    )

    _alter_to_jsonb("disaster_incidents", ["place_names", "data_availability", "provenance"])
    _alter_to_jsonb("incident_sources", ["raw_metadata"])
    _alter_to_jsonb("places", ["bbox"])
    _alter_to_jsonb("audit_logs", ["details"])
    _alter_to_jsonb("app_notifications", ["metadata_json"])
    _alter_to_jsonb("satellite_scenes", ["metadata_json"])
    _alter_to_jsonb("satellite_downloads", ["metadata_json"])
    _alter_to_jsonb("processing_jobs", ["parameters", "result_summary"])
    _alter_to_jsonb("flood_results", ["provenance"])
    _alter_to_jsonb("infrastructure_assets", ["attributes"])
    _alter_to_jsonb("connectivity_results", ["details"])
    _alter_to_jsonb("priority_assessments", ["factor_breakdown", "weights_used"], {"factor_breakdown": False, "weights_used": False})
    _alter_to_jsonb("field_reports", ["attachments"])
    _alter_to_jsonb("official_alerts", ["raw_payload"])
    _alter_to_jsonb("knowledge_chunks", ["metadata_json"])
    _alter_to_jsonb("situation_reports", ["content_json"], {"content_json": False})
    _alter_to_jsonb("copilot_conversations", ["context_json"], {"context_json": False})
    _alter_to_jsonb("copilot_messages", ["tool_calls_json", "metadata_json"])
    _alter_to_jsonb(
        "copilot_action_proposals",
        ["resources_involved", "warnings", "payload_json", "execution_result_json"],
        {"payload_json": False},
    )

    # ------------------------------------------------------------------
    # 4. Sanitize orphaned legacy refs & add missing Foreign Keys
    # ------------------------------------------------------------------
    op.execute("UPDATE audit_logs SET incident_id = NULL WHERE incident_id IS NOT NULL AND incident_id NOT IN (SELECT id FROM disaster_incidents)")
    op.execute("DELETE FROM app_notifications WHERE incident_id IS NOT NULL AND incident_id NOT IN (SELECT id FROM disaster_incidents)")
    op.execute("UPDATE flood_results SET job_id = NULL WHERE job_id IS NOT NULL AND job_id NOT IN (SELECT id FROM processing_jobs)")
    op.execute("UPDATE validation_runs SET flood_result_id = NULL WHERE flood_result_id IS NOT NULL AND flood_result_id NOT IN (SELECT id FROM flood_results)")
    op.execute("UPDATE vulnerability_assessments SET incident_id = NULL WHERE incident_id IS NOT NULL AND incident_id NOT IN (SELECT id FROM disaster_incidents)")
    op.execute("UPDATE rescue_missions SET target_settlement_id = NULL WHERE target_settlement_id IS NOT NULL AND target_settlement_id NOT IN (SELECT id FROM settlements)")
    op.execute("UPDATE rescue_missions SET assigned_team_id = NULL WHERE assigned_team_id IS NOT NULL AND assigned_team_id NOT IN (SELECT id FROM rescue_teams)")
    op.execute("UPDATE rescue_routes SET mission_id = NULL WHERE mission_id IS NOT NULL AND mission_id NOT IN (SELECT id FROM rescue_missions)")
    op.execute("DELETE FROM priority_assessments WHERE settlement_id NOT IN (SELECT id FROM settlements)")
    op.execute("UPDATE field_reports SET team_id = NULL WHERE team_id IS NOT NULL AND team_id NOT IN (SELECT id FROM rescue_teams)")
    op.execute("UPDATE news_items SET incident_id = NULL WHERE incident_id IS NOT NULL AND incident_id NOT IN (SELECT id FROM disaster_incidents)")
    op.execute("UPDATE official_alerts SET incident_id = NULL WHERE incident_id IS NOT NULL AND incident_id NOT IN (SELECT id FROM disaster_incidents)")
    op.execute("UPDATE copilot_conversations SET active_settlement_id = NULL WHERE active_settlement_id IS NOT NULL AND active_settlement_id NOT IN (SELECT id FROM settlements)")

    op.create_foreign_key("fk_audit_logs_incident_id", "audit_logs", "disaster_incidents", ["incident_id"], ["id"], ondelete="SET NULL")
    op.create_foreign_key("fk_app_notifications_incident_id", "app_notifications", "disaster_incidents", ["incident_id"], ["id"], ondelete="CASCADE")
    op.create_foreign_key("fk_flood_results_job_id", "flood_results", "processing_jobs", ["job_id"], ["id"], ondelete="SET NULL")
    op.create_foreign_key("fk_validation_runs_flood_result_id", "validation_runs", "flood_results", ["flood_result_id"], ["id"], ondelete="SET NULL")
    op.create_foreign_key("fk_vulnerability_incident_id", "vulnerability_assessments", "disaster_incidents", ["incident_id"], ["id"], ondelete="SET NULL")
    op.create_foreign_key("fk_rescue_missions_target_stl", "rescue_missions", "settlements", ["target_settlement_id"], ["id"], ondelete="SET NULL")
    op.create_foreign_key("fk_rescue_missions_assigned_team", "rescue_missions", "rescue_teams", ["assigned_team_id"], ["id"], ondelete="SET NULL")
    op.create_foreign_key("fk_rescue_routes_mission_id", "rescue_routes", "rescue_missions", ["mission_id"], ["id"], ondelete="SET NULL")
    op.create_foreign_key("fk_priority_assessments_settlement", "priority_assessments", "settlements", ["settlement_id"], ["id"], ondelete="CASCADE")
    op.create_foreign_key("fk_field_reports_team_id", "field_reports", "rescue_teams", ["team_id"], ["id"], ondelete="SET NULL")
    op.create_foreign_key("fk_news_items_incident_id", "news_items", "disaster_incidents", ["incident_id"], ["id"], ondelete="SET NULL")
    op.create_foreign_key("fk_official_alerts_incident_id", "official_alerts", "disaster_incidents", ["incident_id"], ["id"], ondelete="SET NULL")
    op.create_foreign_key("fk_copilot_conv_active_stl", "copilot_conversations", "settlements", ["active_settlement_id"], ["id"], ondelete="SET NULL")

    op.create_index("ix_flood_results_job_id", "flood_results", ["job_id"])
    op.create_index("ix_validation_runs_flood_result_id", "validation_runs", ["flood_result_id"])
    op.create_index("ix_rescue_missions_target_settlement_id", "rescue_missions", ["target_settlement_id"])
    op.create_index("ix_rescue_missions_assigned_team_id", "rescue_missions", ["assigned_team_id"])
    op.create_index("ix_field_reports_team_id", "field_reports", ["team_id"])

    # ------------------------------------------------------------------
    # 5. Unique & Check Constraints + Performance Indexes
    # ------------------------------------------------------------------
    op.create_unique_constraint("uq_satellite_scene_inc_prov", "satellite_scenes", ["incident_id", "provider", "scene_id"])
    op.create_unique_constraint("uq_resource_inc_type_loc", "resource_inventories", ["incident_id", "resource_type", "location_name"])
    op.create_unique_constraint("uq_knowledge_chunk_doc_idx", "knowledge_chunks", ["document_id", "chunk_index"])

    op.create_check_constraint("ck_incidents_mode", "disaster_incidents", "mode IN ('active','historical','demo')")
    op.create_check_constraint(
        "ck_incidents_data_role",
        "disaster_incidents",
        "data_role IN ('official_reported','satellite_observed','model_estimate','validation_reference','field_confirmed','demo')",
    )
    op.create_check_constraint(
        "ck_incidents_analysis_status",
        "disaster_incidents",
        "analysis_status IN ('not_started','processing','completed','failed','unavailable')",
    )
    op.create_check_constraint(
        "ck_incidents_severity",
        "disaster_incidents",
        "severity IS NULL OR severity IN ('low','moderate','high','critical')",
    )
    op.create_check_constraint("ck_incidents_confidence", "disaster_incidents", "confidence IS NULL OR (confidence >= 0.0 AND confidence <= 1.0)")
    op.create_check_constraint("ck_incidents_version", "disaster_incidents", "version >= 1")
    op.create_check_constraint("ck_incidents_date_window", "disaster_incidents", "end_date IS NULL OR start_date IS NULL OR end_date >= start_date")

    op.create_check_constraint(
        "ck_incident_sources_verification_status",
        "incident_sources",
        "official_verification_status IN ('official_verified','field_confirmed','unverified','disputed','resolved','demo')",
    )
    op.create_check_constraint("ck_places_lat_bounds", "places", "lat >= -90.0 AND lat <= 90.0")
    op.create_check_constraint("ck_places_lon_bounds", "places", "lon >= -180.0 AND lon <= 180.0")
    op.create_check_constraint("ck_app_notifications_severity", "app_notifications", "severity IN ('info','warning','high','critical')")

    op.create_check_constraint("ck_satellite_scenes_role", "satellite_scenes", "role IN ('pre_event','post_event')")
    op.create_check_constraint("ck_satellite_scenes_cloud_pct", "satellite_scenes", "cloud_cover_pct IS NULL OR (cloud_cover_pct >= 0.0 AND cloud_cover_pct <= 100.0)")
    op.create_check_constraint("ck_satellite_scenes_size_mb", "satellite_scenes", "product_size_mb IS NULL OR product_size_mb >= 0.0")
    op.create_check_constraint("ck_processing_jobs_progress", "processing_jobs", "progress_pct >= 0 AND progress_pct <= 100")

    op.create_check_constraint("ck_flood_results_area_nonneg", "flood_results", "total_area_km2 IS NULL OR total_area_km2 >= 0.0")
    op.create_check_constraint("ck_flood_results_confidence", "flood_results", "confidence IS NULL OR (confidence >= 0.0 AND confidence <= 1.0)")
    op.create_check_constraint("ck_flood_results_no_validation_ref", "flood_results", "data_role <> 'validation_reference'")

    op.create_check_constraint("ck_flood_polygons_area_nonneg", "flood_polygons", "area_km2 >= 0.0")
    op.create_check_constraint("ck_flood_polygons_confidence", "flood_polygons", "confidence IS NULL OR (confidence >= 0.0 AND confidence <= 1.0)")
    op.create_check_constraint("ck_flood_polygons_no_validation_ref", "flood_polygons", "data_role <> 'validation_reference'")

    op.create_check_constraint("ck_infra_confidence", "infrastructure_assets", "confidence IS NULL OR (confidence >= 0.0 AND confidence <= 1.0)")
    op.create_check_constraint("ck_settlements_pop_nonneg", "settlements", "population_estimate IS NULL OR population_estimate >= 0")
    op.create_check_constraint("ck_pop_exp_total_nonneg", "population_exposures", "total_exposed IS NULL OR total_exposed >= 0")
    op.create_check_constraint("ck_pop_exp_low_nonneg", "population_exposures", "uncertainty_low IS NULL OR uncertainty_low >= 0")
    op.create_check_constraint("ck_pop_exp_high_nonneg", "population_exposures", "uncertainty_high IS NULL OR uncertainty_high >= 0")
    op.create_check_constraint("ck_road_segments_length_nonneg", "road_segments", "length_m IS NULL OR length_m >= 0.0")
    op.create_check_constraint("ck_road_segments_speed_pos", "road_segments", "max_speed_kmh IS NULL OR max_speed_kmh > 0.0")

    op.create_check_constraint("ck_validation_runs_data_role", "validation_runs", "data_role = 'validation_reference'")
    op.create_check_constraint("ck_validation_runs_iou", "validation_runs", "iou IS NULL OR (iou >= 0.0 AND iou <= 1.0)")
    op.create_check_constraint("ck_validation_runs_f1", "validation_runs", "f1_score IS NULL OR (f1_score >= 0.0 AND f1_score <= 1.0)")
    op.create_check_constraint("ck_validation_runs_precision", "validation_runs", "precision IS NULL OR (precision >= 0.0 AND precision <= 1.0)")
    op.create_check_constraint("ck_validation_runs_recall", "validation_runs", "recall IS NULL OR (recall >= 0.0 AND recall <= 1.0)")
    op.create_check_constraint("ck_vulnerability_level", "vulnerability_assessments", "susceptibility_level IN ('low','moderate','high')")

    op.create_check_constraint("ck_satellite_downloads_size_nonneg", "satellite_downloads", "file_size_bytes IS NULL OR file_size_bytes >= 0")
    op.create_check_constraint("ck_satellite_downloads_progress", "satellite_downloads", "progress_pct >= 0 AND progress_pct <= 100")
    op.create_check_constraint(
        "ck_satellite_downloads_status",
        "satellite_downloads",
        "status IN ('discovered','pending','downloading','downloaded','preprocessing','processed','failed')",
    )

    op.create_check_constraint("ck_conn_total_stl_nonneg", "connectivity_results", "total_settlements >= 0")
    op.create_check_constraint("ck_conn_iso_stl_nonneg", "connectivity_results", "isolated_settlements >= 0")
    op.create_check_constraint("ck_rescue_teams_capacity_nonneg", "rescue_teams", "capacity IS NULL OR capacity >= 0")
    op.create_check_constraint(
        "ck_rescue_teams_status",
        "rescue_teams",
        "status IN ('available','deployed','en_route','returning','offline','unavailable')",
    )
    op.create_check_constraint("ck_rescue_missions_priority", "rescue_missions", "priority_level IN ('critical','high','moderate','low')")
    op.create_check_constraint(
        "ck_rescue_missions_status",
        "rescue_missions",
        "status IN ('planned','dispatched','active','rerouted','completed','cancelled')",
    )
    op.create_check_constraint("ck_rescue_routes_dist_nonneg", "rescue_routes", "distance_km IS NULL OR distance_km >= 0.0")
    op.create_check_constraint("ck_rescue_routes_time_nonneg", "rescue_routes", "estimated_time_min IS NULL OR estimated_time_min >= 0.0")
    op.create_check_constraint("ck_priority_assessments_rank_pos", "priority_assessments", "rank >= 1")
    op.create_check_constraint("ck_resource_available_nonneg", "resource_inventories", "available_quantity >= 0")
    op.create_check_constraint("ck_resource_allocated_nonneg", "resource_inventories", "allocated_quantity >= 0")
    op.create_check_constraint("ck_resource_allocated_le_available", "resource_inventories", "allocated_quantity <= available_quantity")
    op.create_check_constraint("ck_provider_sync_fetched_nonneg", "provider_sync_statuses", "records_fetched >= 0")
    op.create_check_constraint("ck_provider_sync_inserted_nonneg", "provider_sync_statuses", "records_inserted >= 0")
    op.create_check_constraint("ck_sitrep_status", "situation_reports", "report_status IN ('DRAFT','REVIEWED','SNAPSHOT')")

    # Composite, partial & GIN indexes
    op.create_index(
        "ix_disaster_incidents_active",
        "disaster_incidents",
        ["updated_at"],
        postgresql_where=sa.text("status NOT IN ('archived','resolved','closed')"),
    )
    op.create_index("ix_disaster_incidents_demo_mode_status", "disaster_incidents", ["is_demo", "mode", "status"])
    op.create_index("ix_disaster_incidents_state_district", "disaster_incidents", ["state", "district"])
    op.create_index("ix_disaster_incidents_hazard_severity", "disaster_incidents", ["hazard_type", "severity"])
    op.create_index(
        "uq_places_query_provider_ext",
        "places",
        ["normalized_query", "provider", "external_id"],
        unique=True,
        postgresql_where=sa.text("external_id IS NOT NULL"),
    )
    op.create_index("ix_audit_logs_incident_created", "audit_logs", ["incident_id", "created_at"])
    op.create_index(
        "ix_app_notifications_unread",
        "app_notifications",
        ["incident_id", "created_at"],
        postgresql_where=sa.text("is_read = false"),
    )
    op.create_index("ix_satellite_scenes_inc_acq", "satellite_scenes", ["incident_id", "acquisition_time"])
    op.create_index("ix_satellite_scenes_meta_gin", "satellite_scenes", ["metadata_json"], postgresql_using="gin")
    op.create_index("ix_processing_jobs_inc_type_created", "processing_jobs", ["incident_id", "job_type", "created_at"])
    op.create_index(
        "ix_processing_jobs_active",
        "processing_jobs",
        ["status"],
        postgresql_where=sa.text("status IN ('queued','running','processing')"),
    )
    op.create_index("ix_flood_results_inc_ts", "flood_results", ["incident_id", "processing_timestamp"])
    op.create_index(
        "ix_flood_polygons_non_validation",
        "flood_polygons",
        ["incident_id"],
        postgresql_where=sa.text("data_role <> 'validation_reference'"),
    )
    op.create_index("ix_infra_inc_type_exp", "infrastructure_assets", ["incident_id", "asset_type", "exposure_status"])
    op.create_index("ix_infra_inc_type_op", "infrastructure_assets", ["incident_id", "asset_type", "operational_status"])
    op.create_index(
        "uq_infra_incident_osm_type",
        "infrastructure_assets",
        ["incident_id", "osm_id", "asset_type"],
        unique=True,
        postgresql_where=sa.text("osm_id IS NOT NULL"),
    )
    op.create_index("ix_settlements_inc_iso_exp", "settlements", ["incident_id", "isolation_status", "exposure_status"])
    op.create_index(
        "uq_settlement_incident_osm",
        "settlements",
        ["incident_id", "osm_id"],
        unique=True,
        postgresql_where=sa.text("osm_id IS NOT NULL"),
    )
    op.create_index("ix_population_exposures_inc_ts", "population_exposures", ["incident_id", "processing_timestamp"])
    op.create_index("ix_road_segments_inc_op_flood", "road_segments", ["incident_id", "operational_status", "flood_exposed"])
    op.create_index(
        "uq_road_incident_osm",
        "road_segments",
        ["incident_id", "osm_id"],
        unique=True,
        postgresql_where=sa.text("osm_id IS NOT NULL"),
    )
    op.create_index("ix_vulnerability_inc_level", "vulnerability_assessments", ["incident_id", "susceptibility_level"])
    op.create_index("ix_satellite_downloads_inc_status", "satellite_downloads", ["incident_id", "status"])
    op.create_index("ix_connectivity_results_inc_computed", "connectivity_results", ["incident_id", "computed_at"])
    op.create_index("ix_rescue_teams_inc_status", "rescue_teams", ["incident_id", "status"])
    op.create_index("ix_rescue_missions_inc_status_pri", "rescue_missions", ["incident_id", "status", "priority_level"])
    op.create_index("ix_rescue_routes_inc_msn_kind", "rescue_routes", ["incident_id", "mission_id", "route_kind"])
    op.create_index("ix_priority_assessments_inc_rank", "priority_assessments", ["incident_id", "rank"])
    op.create_index("ix_field_reports_inc_created", "field_reports", ["incident_id", "created_at"])
    op.create_index("ix_news_items_hazard_retrieved", "news_items", ["hazard_category", "retrieved_at"])
    op.create_index("ix_official_alerts_hazard_retrieved", "official_alerts", ["hazard_category", "retrieved_at"])
    op.create_index("ix_knowledge_chunks_search_vector", "knowledge_chunks", ["search_vector"], postgresql_using="gin")
    op.create_index("ix_situation_reports_inc_gen", "situation_reports", ["incident_id", "generated_at"])
    op.create_index("ix_copilot_conversations_owner_updated", "copilot_conversations", ["owner_key", "updated_at"])
    op.create_index("ix_copilot_messages_conv_created", "copilot_messages", ["conversation_id", "created_at"])
    op.create_index(
        "ix_copilot_proposals_pending",
        "copilot_action_proposals",
        ["owner_key", "incident_id", "created_at"],
        postgresql_where=sa.text("status = 'pending_approval'"),
    )


def downgrade() -> None:
    # Drop new indexes
    op.drop_index("ix_copilot_proposals_pending", table_name="copilot_action_proposals")
    op.drop_index("ix_copilot_messages_conv_created", table_name="copilot_messages")
    op.drop_index("ix_copilot_conversations_owner_updated", table_name="copilot_conversations")
    op.drop_index("ix_situation_reports_inc_gen", table_name="situation_reports")
    op.drop_index("ix_knowledge_chunks_search_vector", table_name="knowledge_chunks")
    op.drop_index("ix_official_alerts_hazard_retrieved", table_name="official_alerts")
    op.drop_index("ix_news_items_hazard_retrieved", table_name="news_items")
    op.drop_index("ix_field_reports_inc_created", table_name="field_reports")
    op.drop_index("ix_priority_assessments_inc_rank", table_name="priority_assessments")
    op.drop_index("ix_rescue_routes_inc_msn_kind", table_name="rescue_routes")
    op.drop_index("ix_rescue_missions_inc_status_pri", table_name="rescue_missions")
    op.drop_index("ix_rescue_teams_inc_status", table_name="rescue_teams")
    op.drop_index("ix_connectivity_results_inc_computed", table_name="connectivity_results")
    op.drop_index("ix_satellite_downloads_inc_status", table_name="satellite_downloads")
    op.drop_index("ix_vulnerability_inc_level", table_name="vulnerability_assessments")
    op.drop_index("uq_road_incident_osm", table_name="road_segments")
    op.drop_index("ix_road_segments_inc_op_flood", table_name="road_segments")
    op.drop_index("ix_population_exposures_inc_ts", table_name="population_exposures")
    op.drop_index("uq_settlement_incident_osm", table_name="settlements")
    op.drop_index("ix_settlements_inc_iso_exp", table_name="settlements")
    op.drop_index("uq_infra_incident_osm_type", table_name="infrastructure_assets")
    op.drop_index("ix_infra_inc_type_op", table_name="infrastructure_assets")
    op.drop_index("ix_infra_inc_type_exp", table_name="infrastructure_assets")
    op.drop_index("ix_flood_polygons_non_validation", table_name="flood_polygons")
    op.drop_index("ix_flood_results_inc_ts", table_name="flood_results")
    op.drop_index("ix_processing_jobs_active", table_name="processing_jobs")
    op.drop_index("ix_processing_jobs_inc_type_created", table_name="processing_jobs")
    op.drop_index("ix_satellite_scenes_meta_gin", table_name="satellite_scenes")
    op.drop_index("ix_satellite_scenes_inc_acq", table_name="satellite_scenes")
    op.drop_index("ix_app_notifications_unread", table_name="app_notifications")
    op.drop_index("ix_audit_logs_incident_created", table_name="audit_logs")
    op.drop_index("uq_places_query_provider_ext", table_name="places")
    op.drop_index("ix_disaster_incidents_hazard_severity", table_name="disaster_incidents")
    op.drop_index("ix_disaster_incidents_state_district", table_name="disaster_incidents")
    op.drop_index("ix_disaster_incidents_demo_mode_status", table_name="disaster_incidents")
    op.drop_index("ix_disaster_incidents_active", table_name="disaster_incidents")

    # Drop check & unique constraints
    for tbl, cname in [
        ("situation_reports", "ck_sitrep_status"),
        ("provider_sync_statuses", "ck_provider_sync_inserted_nonneg"),
        ("provider_sync_statuses", "ck_provider_sync_fetched_nonneg"),
        ("resource_inventories", "ck_resource_allocated_le_available"),
        ("resource_inventories", "ck_resource_allocated_nonneg"),
        ("resource_inventories", "ck_resource_available_nonneg"),
        ("priority_assessments", "ck_priority_assessments_rank_pos"),
        ("rescue_routes", "ck_rescue_routes_time_nonneg"),
        ("rescue_routes", "ck_rescue_routes_dist_nonneg"),
        ("rescue_missions", "ck_rescue_missions_status"),
        ("rescue_missions", "ck_rescue_missions_priority"),
        ("rescue_teams", "ck_rescue_teams_status"),
        ("rescue_teams", "ck_rescue_teams_capacity_nonneg"),
        ("connectivity_results", "ck_conn_iso_stl_nonneg"),
        ("connectivity_results", "ck_conn_total_stl_nonneg"),
        ("satellite_downloads", "ck_satellite_downloads_status"),
        ("satellite_downloads", "ck_satellite_downloads_progress"),
        ("satellite_downloads", "ck_satellite_downloads_size_nonneg"),
        ("vulnerability_assessments", "ck_vulnerability_level"),
        ("validation_runs", "ck_validation_runs_recall"),
        ("validation_runs", "ck_validation_runs_precision"),
        ("validation_runs", "ck_validation_runs_f1"),
        ("validation_runs", "ck_validation_runs_iou"),
        ("validation_runs", "ck_validation_runs_data_role"),
        ("road_segments", "ck_road_segments_speed_pos"),
        ("road_segments", "ck_road_segments_length_nonneg"),
        ("population_exposures", "ck_pop_exp_high_nonneg"),
        ("population_exposures", "ck_pop_exp_low_nonneg"),
        ("population_exposures", "ck_pop_exp_total_nonneg"),
        ("settlements", "ck_settlements_pop_nonneg"),
        ("infrastructure_assets", "ck_infra_confidence"),
        ("flood_polygons", "ck_flood_polygons_no_validation_ref"),
        ("flood_polygons", "ck_flood_polygons_confidence"),
        ("flood_polygons", "ck_flood_polygons_area_nonneg"),
        ("flood_results", "ck_flood_results_no_validation_ref"),
        ("flood_results", "ck_flood_results_confidence"),
        ("flood_results", "ck_flood_results_area_nonneg"),
        ("processing_jobs", "ck_processing_jobs_progress"),
        ("satellite_scenes", "ck_satellite_scenes_size_mb"),
        ("satellite_scenes", "ck_satellite_scenes_cloud_pct"),
        ("satellite_scenes", "ck_satellite_scenes_role"),
        ("app_notifications", "ck_app_notifications_severity"),
        ("places", "ck_places_lon_bounds"),
        ("places", "ck_places_lat_bounds"),
        ("incident_sources", "ck_incident_sources_verification_status"),
        ("disaster_incidents", "ck_incidents_date_window"),
        ("disaster_incidents", "ck_incidents_version"),
        ("disaster_incidents", "ck_incidents_confidence"),
        ("disaster_incidents", "ck_incidents_severity"),
        ("disaster_incidents", "ck_incidents_analysis_status"),
        ("disaster_incidents", "ck_incidents_data_role"),
        ("disaster_incidents", "ck_incidents_mode"),
    ]:
        op.drop_constraint(cname, tbl, type_="check")

    op.drop_constraint("uq_knowledge_chunk_doc_idx", "knowledge_chunks", type_="unique")
    op.drop_constraint("uq_resource_inc_type_loc", "resource_inventories", type_="unique")
    op.drop_constraint("uq_satellite_scene_inc_prov", "satellite_scenes", type_="unique")

    # Drop added FKs & helper indexes
    op.drop_index("ix_field_reports_team_id", table_name="field_reports")
    op.drop_index("ix_rescue_missions_assigned_team_id", table_name="rescue_missions")
    op.drop_index("ix_rescue_missions_target_settlement_id", table_name="rescue_missions")
    op.drop_index("ix_validation_runs_flood_result_id", table_name="validation_runs")
    op.drop_index("ix_flood_results_job_id", table_name="flood_results")

    for tbl, fkname in [
        ("copilot_conversations", "fk_copilot_conv_active_stl"),
        ("official_alerts", "fk_official_alerts_incident_id"),
        ("news_items", "fk_news_items_incident_id"),
        ("field_reports", "fk_field_reports_team_id"),
        ("priority_assessments", "fk_priority_assessments_settlement"),
        ("rescue_routes", "fk_rescue_routes_mission_id"),
        ("rescue_missions", "fk_rescue_missions_assigned_team"),
        ("rescue_missions", "fk_rescue_missions_target_stl"),
        ("vulnerability_assessments", "fk_vulnerability_incident_id"),
        ("validation_runs", "fk_validation_runs_flood_result_id"),
        ("flood_results", "fk_flood_results_job_id"),
        ("app_notifications", "fk_app_notifications_incident_id"),
        ("audit_logs", "fk_audit_logs_incident_id"),
    ]:
        op.drop_constraint(fkname, tbl, type_="foreignkey")

    # Revert JSONB -> JSON & BIGINT -> INTEGER
    _alter_to_json("copilot_action_proposals", ["resources_involved", "warnings", "payload_json", "execution_result_json"], {"payload_json": False})
    _alter_to_json("copilot_messages", ["tool_calls_json", "metadata_json"])
    _alter_to_json("copilot_conversations", ["context_json"], {"context_json": False})
    _alter_to_json("situation_reports", ["content_json"], {"content_json": False})
    _alter_to_json("knowledge_chunks", ["metadata_json"])
    _alter_to_json("official_alerts", ["raw_payload"])
    _alter_to_json("field_reports", ["attachments"])
    _alter_to_json("priority_assessments", ["factor_breakdown", "weights_used"], {"factor_breakdown": False, "weights_used": False})
    _alter_to_json("connectivity_results", ["details"])
    _alter_to_json("infrastructure_assets", ["attributes"])
    _alter_to_json("flood_results", ["provenance"])
    _alter_to_json("processing_jobs", ["parameters", "result_summary"])
    _alter_to_json("satellite_downloads", ["metadata_json"])
    _alter_to_json("satellite_scenes", ["metadata_json"])
    _alter_to_json("app_notifications", ["metadata_json"])
    _alter_to_json("audit_logs", ["details"])
    _alter_to_json("places", ["bbox"])
    _alter_to_json("incident_sources", ["raw_metadata"])
    _alter_to_json("disaster_incidents", ["place_names", "data_availability", "provenance"])

    op.alter_column("satellite_downloads", "file_size_bytes", existing_type=sa.BigInteger(), type_=sa.Integer(), existing_nullable=True)

    # Drop added columns
    op.drop_index("ix_copilot_conversations_user_id", table_name="copilot_conversations")
    op.drop_constraint("fk_copilot_conv_user_id", "copilot_conversations", type_="foreignkey")
    op.drop_column("copilot_conversations", "user_id")

    op.drop_index("ix_situation_reports_reviewed_by_user_id", table_name="situation_reports")
    op.drop_constraint("fk_sitrep_reviewed_by_user", "situation_reports", type_="foreignkey")
    op.drop_column("situation_reports", "reviewed_by_user_id")

    op.drop_column("knowledge_chunks", "search_vector")
    op.drop_column("knowledge_documents", "updated_at")
    op.drop_column("provider_sync_statuses", "updated_at")
    op.drop_column("resource_inventories", "created_at")

    op.drop_index("ix_rescue_teams_organization_id", table_name="rescue_teams")
    op.drop_constraint("fk_rescue_teams_org", "rescue_teams", type_="foreignkey")
    op.drop_column("rescue_teams", "created_at")
    op.drop_column("rescue_teams", "organization_id")

    op.drop_index("ix_vulnerability_assessments_admin_region_id", table_name="vulnerability_assessments")
    op.drop_constraint("fk_vuln_admin_region", "vulnerability_assessments", type_="foreignkey")
    op.drop_column("vulnerability_assessments", "admin_region_id")

    op.drop_column("road_segments", "updated_at")
    op.drop_column("settlements", "updated_at")
    op.drop_column("infrastructure_assets", "updated_at")
    op.drop_column("satellite_scenes", "updated_at")

    op.drop_index("ix_app_notifications_target_user_id", table_name="app_notifications")
    op.drop_constraint("fk_app_notifications_target_user", "app_notifications", type_="foreignkey")
    op.drop_column("app_notifications", "read_at")
    op.drop_column("app_notifications", "target_user_id")

    op.drop_index("ix_audit_logs_user_id", table_name="audit_logs")
    op.drop_constraint("fk_audit_logs_user_id", "audit_logs", type_="foreignkey")
    op.drop_column("audit_logs", "user_id")

    op.drop_index("ix_saved_incidents_user_id", table_name="saved_incidents")
    op.drop_constraint("fk_saved_incidents_user_id", "saved_incidents", type_="foreignkey")
    op.drop_column("saved_incidents", "user_id")

    op.drop_index("ix_disaster_incidents_admin_region_id", table_name="disaster_incidents")
    op.drop_constraint("fk_disaster_incidents_admin_region", "disaster_incidents", type_="foreignkey")
    op.drop_column("disaster_incidents", "admin_region_id")

    # Drop 11 new tables in reverse dependency order
    op.drop_table("notification_deliveries")
    op.drop_table("evacuation_requests")
    op.drop_table("resource_allocations")
    op.drop_table("shelter_statuses")
    op.drop_table("weather_forecasts")
    op.drop_table("hydro_weather_observations")
    op.drop_table("monitoring_stations")
    op.drop_table("admin_regions")
    op.drop_table("user_sessions")
    op.drop_table("users")
    op.drop_table("organizations")
