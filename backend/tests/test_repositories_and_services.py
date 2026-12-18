"""Phase 7 verification suite: repository architecture, transactions, and service integration."""

from __future__ import annotations

import ast
import importlib.util
from pathlib import Path
from unittest.mock import MagicMock

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPO_DIR = BACKEND_ROOT / "app" / "repositories"
SERVICE_DIR = BACKEND_ROOT / "app" / "services"


def _load_base_repo_module():
    spec = importlib.util.spec_from_file_location(
        "relief360_repo_base", str(REPO_DIR / "base.py")
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _parse_ast(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def _class_methods(tree: ast.Module, class_name: str) -> set[str]:
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            return {n.name for n in node.body if isinstance(n, ast.FunctionDef)}
    return set()


def test_transactional_context_manager_commit_rollback_and_savepoint():
    base_mod = _load_base_repo_module()

    # 1. Successful standalone commit
    db = MagicMock()
    db.in_transaction.return_value = False
    db.get_bind.return_value = None
    with base_mod.transactional(db):
        db.add("row")
    db.commit.assert_called_once()
    db.rollback.assert_not_called()

    # 2. Exception triggers rollback and preserves exception propagation
    db_err = MagicMock()
    db_err.in_transaction.return_value = False
    db_err.get_bind.return_value = None
    with pytest.raises(RuntimeError, match="boom"):
        with base_mod.transactional(db_err):
            raise RuntimeError("postgresql://user:secret@localhost/db boom")
    db_err.rollback.assert_called_once()
    db_err.commit.assert_not_called()

    # 3. auto_commit=False skips outer commit/rollback so parent Unit of Work owns it
    db_nested = MagicMock()
    with base_mod.transactional(db_nested, auto_commit=False):
        db_nested.flush()
    db_nested.commit.assert_not_called()
    db_nested.rollback.assert_not_called()

    # 4. Active PostgreSQL transaction uses savepoint (begin_nested)
    db_pg = MagicMock()
    pg_bind = MagicMock()
    pg_bind.dialect.name = "postgresql"
    db_pg.get_bind.return_value = pg_bind
    db_pg.in_transaction.return_value = True
    with base_mod.transactional(db_pg):
        db_pg.flush()
    db_pg.begin_nested.assert_called_once()
    db_pg.commit.assert_called_once()


def test_repository_layer_completeness_and_postgis_usage():
    expected_repos = {
        "identity_repo.py": (
            "IdentityRepository",
            {"upsert_organization", "create_user", "get_user_by_email", "create_session", "get_active_session", "record_delivery"},
        ),
        "geography_repo.py": (
            "GeographyRepository",
            {"upsert_region", "list_regions", "find_regions_containing_point", "find_regions_in_bbox"},
        ),
        "telemetry_repo.py": (
            "TelemetryRepository",
            {"upsert_station", "find_stations_within_radius", "record_observation", "record_forecast", "list_active_forecasts"},
        ),
        "incident_repo.py": (
            "IncidentRepository",
            {"get_with_sources", "list_filtered", "find_within_radius", "list_non_demo_match_candidates", "record_audit", "add_notification"},
        ),
        "geospatial_repo.py": (
            "GeospatialRepository",
            {
                "get_asset_summary_counts",
                "get_road_summary_counts",
                "get_settlement_summary_counts",
                "update_flood_exposure_in_postgis",
                "find_nearby_assets",
                "find_nearby_shelters_with_status",
                "find_bridge_roads_near_asset",
                "list_existing_osm_ids",
            },
        ),
        "operations_repo.py": (
            "OperationsRepository",
            {
                "list_resources",
                "allocate_resource_atomic",
                "list_resource_allocations",
                "upsert_shelter_status",
                "create_evacuation_request",
                "get_existing_alert_hashes",
            },
        ),
        "copilot_repo.py": (
            "CopilotRepository",
            {"search_knowledge_chunks", "list_conversations_by_owner", "get_conversation_with_history"},
        ),
    }

    for filename, (cls_name, required_methods) in expected_repos.items():
        fpath = REPO_DIR / filename
        assert fpath.exists(), f"Missing repository file: {filename}"
        methods = _class_methods(_parse_ast(fpath), cls_name)
        missing = required_methods - methods
        assert not missing, f"{cls_name} missing methods: {sorted(missing)}"

    # Verify PostGIS expression helpers are used in spatial repositories
    geo_src = (REPO_DIR / "geospatial_repo.py").read_text(encoding="utf-8")
    for tok in ("intersects_flood_exists", "within_distance_m", "knn_distance_order", "geography_distance_m"):
        assert tok in geo_src

    copilot_src = (REPO_DIR / "copilot_repo.py").read_text(encoding="utf-8")
    assert "websearch_to_tsquery" in copilot_src
    assert "ts_rank_cd" in copilot_src

    ops_src = (REPO_DIR / "operations_repo.py").read_text(encoding="utf-8")
    assert "available_quantity - ResourceInventory.allocated_quantity" in ops_src
    assert "ResourceAllocation" in ops_src


def test_refactored_services_enforce_atomic_and_set_based_patterns():
    # 1. incident_service uses GeospatialRepository aggregations instead of Python full-table scans
    inc_src = (SERVICE_DIR / "incident_service.py").read_text(encoding="utf-8")
    assert "get_asset_summary_counts" in inc_src
    assert "get_road_summary_counts" in inc_src
    assert "get_settlement_summary_counts" in inc_src

    # 2. flood_analysis_service pushes exposure intersections down to PostGIS
    flood_src = (SERVICE_DIR / "flood_analysis_service.py").read_text(encoding="utf-8")
    assert "update_flood_exposure_in_postgis" in flood_src
    assert "is_postgresql_session" in flood_src
    assert "auto_commit=False" in flood_src

    # 3. field_report_service keeps the 7-step workflow inside a single atomic transaction
    fr_src = (SERVICE_DIR / "field_report_service.py").read_text(encoding="utf-8")
    assert "with transactional(db):" in fr_src
    assert "find_bridge_roads_near_asset" in fr_src
    assert "auto_commit=False" in fr_src
    assert "roads=roads" in fr_src

    # 4. resource_service exposes atomic allocation & new Phase 5/6 operational methods
    res_src = (SERVICE_DIR / "resource_service.py").read_text(encoding="utf-8")
    for sym in (
        "allocate_resource_atomic",
        "list_resource_allocations",
        "upsert_shelter_status",
        "list_shelter_statuses",
        "create_evacuation_request",
        "list_evacuation_requests",
    ):
        assert sym in res_src

    # 5. watch_service eliminates N+1 & full-table dedup hash loads
    watch_src = (SERVICE_DIR / "watch_service.py").read_text(encoding="utf-8")
    assert "get_existing_alert_hashes" in watch_src
    assert "list_non_demo_match_candidates" in watch_src

    # 6. telemetry_service exists for stations, observations, and region lookups
    tel_src = (SERVICE_DIR / "telemetry_service.py").read_text(encoding="utf-8")
    for sym in (
        "register_monitoring_station",
        "record_station_observation",
        "list_nearby_stations",
        "lookup_admin_regions_for_point",
    ):
        assert sym in tel_src
