"""Phase 9 verification suite: TTL cache correctness, dashboard SQL read paths, and WS bounding."""

from __future__ import annotations

import ast
import importlib.util
from pathlib import Path
import time

BACKEND_ROOT = Path(__file__).resolve().parents[1]
SERVICE_DIR = BACKEND_ROOT / "app" / "services"
REPO_DIR = BACKEND_ROOT / "app" / "repositories"
API_DIR = BACKEND_ROOT / "app" / "api"


def _load_cache_module():
    spec = importlib.util.spec_from_file_location(
        "relief360_cache_service", str(SERVICE_DIR / "cache_service.py")
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_ttl_cache_hits_misses_eviction_isolation_and_invalidation():
    mod = _load_cache_module()
    cache = mod.TTLCache(max_entries=16)

    calls = 0

    def _compute():
        nonlocal calls
        calls += 1
        return {"kpis": [{"value": calls}]}

    # First call computes, second hits cache
    res1 = cache.get_or_compute("dashboard:overview:1:*", ttl_seconds=5.0, compute_fn=_compute)
    res2 = cache.get_or_compute("dashboard:overview:1:*", ttl_seconds=5.0, compute_fn=_compute)
    assert calls == 1
    assert res1 == {"kpis": [{"value": 1}]}
    assert res2 == {"kpis": [{"value": 1}]}

    # Defensive copy: caller mutation must not corrupt cached object
    res2["kpis"][0]["value"] = 999
    res3 = cache.get("dashboard:overview:1:*")
    assert res3 == {"kpis": [{"value": 1}]}

    # Bypass when use_cache=False
    res4 = cache.get_or_compute(
        "dashboard:overview:1:*", ttl_seconds=5.0, compute_fn=_compute, use_cache=False
    )
    assert calls == 2
    assert res4 == {"kpis": [{"value": 2}]}

    # Prefix invalidation clears dashboard entries only
    cache.set("other:static:regions", {"count": 10}, ttl_seconds=60.0)
    removed = cache.invalidate_prefix("dashboard:")
    assert removed == 1
    assert cache.get("dashboard:overview:1:*") is None
    assert cache.get("other:static:regions") == {"count": 10}

    # Bounded eviction (minimum enforced size is 16)
    for i in range(25):
        cache.set(f"k:{i}", i, ttl_seconds=60.0)
    stats = cache.stats()
    assert stats["entries"] <= 16
    assert stats["hits"] >= 2
    assert stats["misses"] >= 1


def test_ttl_cache_expiration():
    mod = _load_cache_module()
    cache = mod.TTLCache(max_entries=16)
    cache.set("short", {"v": 42}, ttl_seconds=0.5)
    assert cache.get("short") == {"v": 42}
    # Force expiry deterministically without slow sleep by moving timestamp back
    with cache._lock:
        _, val = cache._entries["short"]
        cache._entries["short"] = (time.monotonic() - 1.0, val)
    assert cache.get("short") is None


def test_dashboard_repository_uses_sql_aggregations_and_postgis_simplification():
    dash_src = (REPO_DIR / "dashboard_repo.py").read_text(encoding="utf-8")
    tree = ast.parse(dash_src)
    methods = set()
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == "DashboardRepository":
            methods = {n.name for n in node.body if isinstance(n, ast.FunctionDef)}
    for expected in (
        "get_latest_population_per_incident",
        "get_incident_blocker_counts",
        "get_facility_overview_counts",
        "get_team_overview_counts",
        "get_map_flood_features_simplified",
        "get_telemetry_alert_summary",
    ):
        assert expected in methods

    assert ".distinct(" in dash_src
    assert ".group_by(" in dash_src
    assert "geojson_expr(" in dash_src
    assert "simplify_tolerance=" in dash_src


def test_dashboard_services_cache_and_invalidation_wiring():
    cc_src = (SERVICE_DIR / "command_center_service.py").read_text(encoding="utf-8")
    assert "dashboard_cache.get_or_compute" in cc_src
    assert "is_postgresql_session(db)" in cc_src
    assert "get_map_flood_features_simplified" in cc_src
    assert "get_team_overview_counts" in cc_src
    assert "get_facility_overview_counts" in cc_src

    pri_src = (SERVICE_DIR / "priority_service.py").read_text(encoding="utf-8")
    assert "get_incident_blocker_counts" in pri_src
    assert "dashboard_cache.get_or_compute" in pri_src
    assert "invalidate_dashboard_cache()" in pri_src

    for fname in (
        "incident_service.py",
        "flood_analysis_service.py",
        "field_report_service.py",
        "mission_service.py",
        "watch_service.py",
    ):
        src = (SERVICE_DIR / fname).read_text(encoding="utf-8")
        assert "invalidate_dashboard_cache()" in src, f"{fname} missing dashboard cache invalidation"

    ws_src = (API_DIR / "command_center.py").read_text(encoding="utf-8")
    assert "deque(maxlen=2000)" in ws_src
