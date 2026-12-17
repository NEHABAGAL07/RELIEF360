"""Phase 10 verification suite: seed idempotency, schema column alignment, and demo/real isolation."""

from __future__ import annotations

import ast
from pathlib import Path
from unittest.mock import MagicMock, patch

BACKEND_ROOT = Path(__file__).resolve().parents[1]
MODELS_DIR = BACKEND_ROOT / "app" / "models"
SEEDS_DIR = BACKEND_ROOT / "app" / "seeds"


def _mapped_columns_by_model() -> dict[str, set[str]]:
    """Parse ORM Mapped columns from AST without importing models on incompatible Python versions."""
    cols: dict[str, set[str]] = {}
    for pyfile in MODELS_DIR.glob("*.py"):
        if pyfile.name == "__init__.py":
            continue
        tree = ast.parse(pyfile.read_text(encoding="utf-8"))
        for node in tree.body:
            if not isinstance(node, ast.ClassDef):
                continue
            fields: set[str] = set()
            for item in node.body:
                if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                    fields.add(item.target.id)
            if fields:
                cols[node.name] = fields
    return cols


def test_seed_modules_align_strictly_with_model_columns():
    model_cols = _mapped_columns_by_model()
    ref_tree = ast.parse((SEEDS_DIR / "reference_seed.py").read_text(encoding="utf-8"))

    # Every direct ModelClass(...) instantiation in reference_seed.py must pass valid column names
    for node in ast.walk(ref_tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            cls_name = node.func.id
            if cls_name in model_cols:
                passed = {kw.arg for kw in node.keywords if kw.arg is not None}
                invalid = passed - model_cols[cls_name]
                assert not invalid, f"{cls_name} called with invalid kwargs in seed: {sorted(invalid)}"


def test_seed_scripts_guard_plaintext_passwords_and_demo_isolation():
    ref_src = (SEEDS_DIR / "reference_seed.py").read_text(encoding="utf-8")
    # Passwords must be hashed/disabled, never stored plaintext
    assert "sha256-disabled:" in ref_src
    assert "[DEMO]" in ref_src
    assert '"is_demo": True' in ref_src or "is_demo=True" in ref_src

    runner_src = (SEEDS_DIR / "seed_runner.py").read_text(encoding="utf-8")
    for fn_name in (
        "seed_default_knowledge_base",
        "seed_reference_geography_and_orgs",
        "seed_historical_reference_records",
        "seed_demo_incident",
        "seed_demo_extended_entities",
    ):
        assert fn_name in runner_src

    main_src = (BACKEND_ROOT / "app" / "main.py").read_text(encoding="utf-8")
    assert "seed_all(" in main_src


def test_seed_all_orchestrator_repeatable_execution(monkeypatch):
    import importlib.util
    import sys
    from types import ModuleType

    # Execute seed_all directly with mocked step functions to verify idempotent orchestration
    stubs: dict[str, ModuleType] = {}
    mock_modules = {
        "app.core.database": {"SessionLocal": MagicMock()},
        "app.seeds.demo_seed": {"seed_demo_incident": MagicMock(side_effect=[True, False])},
        "app.seeds.reference_seed": {
            "seed_reference_geography_and_orgs": MagicMock(return_value={"regions": {}, "organizations": {}}),
            "seed_demo_extended_entities": MagicMock(side_effect=[{"stations": 2}, {"stations": 0}]),
        },
        "app.services.archive_service": {"seed_historical_reference_records": MagicMock(side_effect=[4, 0])},
        "app.services.cache_service": {"invalidate_dashboard_cache": MagicMock()},
        "app.services.copilot_service": {"seed_default_knowledge_base": MagicMock(side_effect=[2, 0])},
    }
    for name, attrs in mock_modules.items():
        if name not in sys.modules:
            mod = ModuleType(name)
            for k, v in attrs.items():
                setattr(mod, k, v)
            stubs[name] = mod
            sys.modules[name] = mod

    try:
        spec = importlib.util.spec_from_file_location("relief360_seed_runner", str(SEEDS_DIR / "seed_runner.py"))
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        # Ensure deterministic mocks even when conftest.py pre-loaded real app modules
        monkeypatch.setattr(mod, "seed_default_knowledge_base", MagicMock(side_effect=[2, 0]))
        monkeypatch.setattr(mod, "seed_reference_geography_and_orgs", MagicMock(return_value={"regions": {}, "organizations": {}}))
        monkeypatch.setattr(mod, "seed_historical_reference_records", MagicMock(side_effect=[4, 0]))
        monkeypatch.setattr(mod, "seed_demo_incident", MagicMock(side_effect=[True, False]))
        monkeypatch.setattr(mod, "seed_demo_extended_entities", MagicMock(side_effect=[{"stations": 2}, {"stations": 0}]))
        monkeypatch.setattr(mod, "invalidate_dashboard_cache", MagicMock())

        db = MagicMock()
        first = mod.seed_all(db, include_demo=True)
        second = mod.seed_all(db, include_demo=True)

        assert first["knowledge_docs_added"] == 2
        assert first["historical_incidents_added"] == 4
        assert first["demo_incident_created"] is True
        assert first["demo_extended"] == {"stations": 2}

        assert second["knowledge_docs_added"] == 0
        assert second["historical_incidents_added"] == 0
        assert second["demo_incident_created"] is False
        assert second["demo_extended"] == {"stations": 0}
    finally:
        for k in stubs:
            sys.modules.pop(k, None)
