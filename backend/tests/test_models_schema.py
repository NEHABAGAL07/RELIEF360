import os
import sys
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

import app.models  # noqa: E402,F401
from app.core.database import Base  # noqa: E402


EXPECTED_TABLES = {
    "organizations",
    "users",
    "user_sessions",
    "notification_deliveries",
    "audit_logs",
    "app_notifications",
    "admin_regions",
    "places",
    "disaster_incidents",
    "incident_sources",
    "areas_of_interest",
    "saved_incidents",
    "satellite_scenes",
    "satellite_downloads",
    "processing_jobs",
    "flood_results",
    "flood_polygons",
    "validation_runs",
    "infrastructure_assets",
    "shelter_statuses",
    "settlements",
    "population_exposures",
    "road_segments",
    "vulnerability_assessments",
    "monitoring_stations",
    "hydro_weather_observations",
    "weather_forecasts",
    "provider_sync_statuses",
    "official_alerts",
    "news_items",
    "connectivity_results",
    "rescue_teams",
    "rescue_missions",
    "rescue_routes",
    "priority_assessments",
    "resource_inventories",
    "resource_allocations",
    "field_reports",
    "evacuation_requests",
    "situation_reports",
    "knowledge_documents",
    "knowledge_chunks",
    "copilot_conversations",
    "copilot_messages",
    "copilot_action_proposals",
}


def test_all_45_tables_registered_in_metadata():
    registered = set(Base.metadata.tables.keys())
    missing = EXPECTED_TABLES - registered
    assert not missing, f"Missing tables in Base.metadata: {missing}"
    assert len(EXPECTED_TABLES) == 45


def test_key_constraints_types_and_fks():
    tables = Base.metadata.tables

    # BigInteger for >2GB satellite downloads
    sdl_size_type = str(tables["satellite_downloads"].c.file_size_bytes.type.compile(postgresql.dialect()))
    assert sdl_size_type.upper() == "BIGINT"

    # JSONB instead of plain JSON
    assert isinstance(tables["satellite_scenes"].c.metadata_json.type.dialect_impl(postgresql.dialect()), postgresql.JSONB)
    assert isinstance(tables["disaster_incidents"].c.data_availability.type.dialect_impl(postgresql.dialect()), postgresql.JSONB)

    # Critical Foreign Keys added in Phase 5
    assert any(fk.column.table.name == "processing_jobs" for fk in tables["flood_results"].foreign_keys)
    assert any(fk.column.table.name == "flood_results" for fk in tables["validation_runs"].foreign_keys)
    assert any(fk.column.table.name == "settlements" for fk in tables["rescue_missions"].foreign_keys)
    assert any(fk.column.table.name == "rescue_teams" for fk in tables["rescue_missions"].foreign_keys)
    assert any(fk.column.table.name == "rescue_missions" for fk in tables["rescue_routes"].foreign_keys)
    assert any(fk.column.table.name == "settlements" for fk in tables["priority_assessments"].foreign_keys)
    assert any(fk.column.table.name == "resource_inventories" for fk in tables["resource_allocations"].foreign_keys)

    # Validation isolation CHECK constraint
    fp_ddl = str(CreateTable(tables["flood_polygons"]).compile(dialect=postgresql.dialect()))
    assert "validation_reference" in fp_ddl
    vr_ddl = str(CreateTable(tables["validation_runs"]).compile(dialect=postgresql.dialect()))
    assert "validation_reference" in vr_ddl

    # KnowledgeChunk generated tsvector column
    kc_ddl = str(CreateTable(tables["knowledge_chunks"]).compile(dialect=postgresql.dialect()))
    assert "TSVECTOR" in kc_ddl.upper()
    assert "to_tsvector" in kc_ddl.lower()
