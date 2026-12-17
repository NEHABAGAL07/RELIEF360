"""Phase 8 verification suite: API router fixes, health readiness, and endpoint integration."""

from __future__ import annotations

import ast
import importlib.util
from pathlib import Path
from types import ModuleType

BACKEND_ROOT = Path(__file__).resolve().parents[1]
API_DIR = BACKEND_ROOT / "app" / "api"
PROVIDERS_DIR = BACKEND_ROOT / "app" / "providers"


def _parse_ast(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def _decorator_routes(path: Path) -> list[tuple[str, str, str]]:
    """Return list of (http_method, route_path, handler_name) for an API router module."""
    tree = _parse_ast(path)
    routes: list[tuple[str, str, str]] = []
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for dec in node.decorator_list:
            if (
                isinstance(dec, ast.Call)
                and isinstance(dec.func, ast.Attribute)
                and isinstance(dec.func.value, ast.Name)
                and dec.func.value.id == "router"
                and dec.args
                and isinstance(dec.args[0], ast.Constant)
                and isinstance(dec.args[0].value, str)
            ):
                routes.append((dec.func.attr.upper(), dec.args[0].value, node.name))
    return routes


def test_incidents_router_has_no_duplicate_delete_and_nearby_precedes_param():
    routes = _decorator_routes(API_DIR / "incidents.py")
    delete_routes = [r for r in routes if r[0] == "DELETE" and r[1] == "/{incident_id}"]
    assert len(delete_routes) == 1, f"Expected single DELETE /{{incident_id}}, got {delete_routes}"

    paths_in_order = [(m, p) for m, p, _ in routes]
    nearby_idx = paths_in_order.index(("GET", "/nearby"))
    detail_idx = paths_in_order.index(("GET", "/{incident_id}"))
    assert nearby_idx < detail_idx, "/nearby must be registered before /{incident_id}"


def test_satellite_api_and_provider_bugs_fixed():
    sat_src = (API_DIR / "satellite.py").read_text(encoding="utf-8")
    assert "_validate_iso_dates" not in sat_src
    assert "_validate_date_range(payload.start_date, payload.end_date)" in sat_src

    dl_api_src = (API_DIR / "satellite_download.py").read_text(encoding="utf-8")
    assert "existing_job.completed_at" not in dl_api_src
    assert ".contains(" not in dl_api_src
    assert "db.query(" not in dl_api_src
    assert 'SatelliteScene.metadata_json["download_id"].astext' in dl_api_src

    # Verify SatelliteDownloadProvider._get_product_download_url produces clean $value URL
    import sys

    tmp_dir = BACKEND_ROOT / ".tmp_test_dl"
    if "app.providers.satellite_download" in sys.modules:
        SatelliteDownloadProvider = sys.modules["app.providers.satellite_download"].SatelliteDownloadProvider
        prov = SatelliteDownloadProvider(download_dir=str(tmp_dir))
        url = prov._get_product_download_url("PROD-123")
        assert url.endswith("/Products(PROD-123)/$value")
        assert "\\" not in url
        if tmp_dir.exists() and not any(tmp_dir.iterdir()):
            tmp_dir.rmdir()
        return

    # Load provider directly without triggering heavy package imports when run with --noconftest
    spec = importlib.util.spec_from_file_location(
        "relief360_sat_dl_provider", str(PROVIDERS_DIR / "satellite_download.py")
    )
    assert spec is not None and spec.loader is not None

    stubs: dict[str, ModuleType] = {}
    for mod_name in ("app.core.config", "app.providers.cdse_auth"):
        if mod_name not in sys.modules:
            stub = ModuleType(mod_name)
            stubs[mod_name] = stub
            sys.modules[mod_name] = stub
    if "app.core.config" in stubs:
        class _DummySettings:
            cdse_odata_url = "https://catalogue.dataspace.copernicus.eu/odata/v1"

        stubs["app.core.config"].get_settings = lambda: _DummySettings()
    if "app.providers.cdse_auth" in stubs:
        stubs["app.providers.cdse_auth"].get_cdse_auth = lambda: None
        stubs["app.providers.cdse_auth"].CDSEToken = object

    try:
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        prov = mod.SatelliteDownloadProvider(download_dir=str(tmp_dir))
        url = prov._get_product_download_url("PROD-123")
        assert url == "https://catalogue.dataspace.copernicus.eu/odata/v1/Products(PROD-123)/$value"
        assert "\\" not in url
    finally:
        for k in stubs:
            sys.modules.pop(k, None)
        if tmp_dir.exists() and not any(tmp_dir.iterdir()):
            tmp_dir.rmdir()


def test_new_phase8_endpoints_and_health_db_registered():
    health_routes = {(m, p) for m, p, _ in _decorator_routes(API_DIR / "health.py")}
    assert ("GET", "/api/health") in health_routes
    assert ("GET", "/api/health/db") in health_routes

    ops_routes = {(m, p) for m, p, _ in _decorator_routes(API_DIR / "operations.py")}
    for expected in (
        ("GET", "/resources/allocations"),
        ("GET", "/shelters"),
        ("GET", "/shelters/nearby"),
        ("PUT", "/shelters/{asset_id}/status"),
        ("GET", "/evacuations"),
        ("POST", "/evacuations"),
    ):
        assert expected in ops_routes

    tel_routes = {(m, p) for m, p, _ in _decorator_routes(API_DIR / "telemetry.py")}
    for expected in (
        ("GET", "/stations/nearby"),
        ("POST", "/stations"),
        ("POST", "/stations/{station_id}/observations"),
        ("GET", "/regions/lookup"),
    ):
        assert expected in tel_routes

    main_src = (BACKEND_ROOT / "app" / "main.py").read_text(encoding="utf-8")
    assert "app.include_router(telemetry.router)" in main_src
    assert "sqlalchemy_exception_handler" in main_src
