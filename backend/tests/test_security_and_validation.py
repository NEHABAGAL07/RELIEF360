"""Phase 11 security, PII masking/hashing, credential redaction, and validation tests."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
from types import ModuleType
from unittest.mock import MagicMock

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]


def _load_privacy_module():
    stubs: dict[str, ModuleType] = {}

    class _DummySettings:
        secret_key = "test-hmac-secret-key-for-phase-11"

    for mod_name in ("app.core.config", "app.models.identity", "app.models.incident", "app.models.operations", "app.repositories"):
        if mod_name not in sys.modules:
            stub = ModuleType(mod_name)
            stubs[mod_name] = stub
            sys.modules[mod_name] = stub

    sys.modules["app.core.config"].get_settings = lambda: _DummySettings()
    sys.modules["app.models.identity"].UserSession = MagicMock()
    sys.modules["app.models.incident"].AppNotification = MagicMock()
    sys.modules["app.models.operations"].EvacuationRequest = MagicMock()
    sys.modules["app.repositories"].transactional = MagicMock()

    try:
        spec = importlib.util.spec_from_file_location(
            "relief360_privacy_service", str(BACKEND_ROOT / "app" / "services" / "privacy_service.py")
        )
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        for k in stubs:
            sys.modules.pop(k, None)


def test_pii_masking_and_hmac_hashing():
    priv = _load_privacy_module()

    assert priv.mask_contact("+91 98765 43210") == "+91-XXXX-XX3210"
    assert priv.mask_contact("9876543210") == "XXXX-XX3210"
    assert priv.mask_contact("citizen.name@example.org") == "c***@example.org"
    assert priv.mask_contact("   ") is None
    assert priv.mask_contact(None) is None

    h1 = priv.hash_contact("+91 98765 43210", secret_key="k1")
    h2 = priv.hash_contact("+919876543210", secret_key="k1")
    h_diff = priv.hash_contact("+919876543210", secret_key="k2")
    assert h1 == h2
    assert h1 != h_diff
    assert "9876543210" not in h1
    assert len(h1) == 64


def test_security_token_comparison_and_production_config_guard():
    sec_src = (BACKEND_ROOT / "app" / "core" / "security.py").read_text(encoding="utf-8")
    assert "hmac.compare_digest" in sec_src
    assert "_token_matches" in sec_src

    cfg_src = (BACKEND_ROOT / "app" / "core" / "config.py").read_text(encoding="utf-8")
    assert "def validate_production_security" in cfg_src

    # Verify sanitize_db_error redacts credentials without leaking passwords
    if "app.core.database" in sys.modules:
        db_mod = sys.modules["app.core.database"]
        redacted = db_mod.sanitize_db_error(
            "OperationalError: postgresql+psycopg2://relief360:SuperSecretPwd123@db.internal:5432/relief360"
        )
        assert "SuperSecretPwd123" not in redacted
        assert "relief360:***@" in redacted
        return

    stubs: dict[str, ModuleType] = {}
    if "app.core.config" not in sys.modules:
        stub = ModuleType("app.core.config")

        class _Cfg:
            normalized_database_url = "postgresql+psycopg2://u:p@localhost:5432/db"
            db_connect_timeout = 5
            db_statement_timeout_ms = 30000
            db_pool_size = 5
            db_max_overflow = 10
            db_pool_timeout = 30
            db_pool_recycle = 1800
            db_echo = False

        stub.get_settings = lambda: _Cfg()
        stubs["app.core.config"] = stub
        sys.modules["app.core.config"] = stub

    try:
        spec = importlib.util.spec_from_file_location(
            "relief360_db_core", str(BACKEND_ROOT / "app" / "core" / "database.py")
        )
        assert spec is not None and spec.loader is not None
        db_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(db_mod)

        redacted = db_mod.sanitize_db_error(
            "OperationalError: postgresql+psycopg2://relief360:SuperSecretPwd123@db.internal:5432/relief360"
        )
        assert "SuperSecretPwd123" not in redacted
        assert "relief360:***@" in redacted
    finally:
        for k in stubs:
            sys.modules.pop(k, None)


def test_evacuation_service_enforces_contact_masking_and_hashing():
    res_src = (BACKEND_ROOT / "app" / "services" / "resource_service.py").read_text(encoding="utf-8")
    assert "mask_contact(masked_contact)" in res_src
    assert "hash_contact(masked_contact)" in res_src
    assert "contact_hash=safe_hash" in res_src


def test_backup_restore_and_benchmark_scripts_present_and_valid():
    repo_root = BACKEND_ROOT.parent
    backup_sh = repo_root / "scripts" / "db_backup.sh"
    restore_sh = repo_root / "scripts" / "db_restore.sh"
    bench_py = repo_root / "scripts" / "db_benchmark.py"

    assert backup_sh.exists()
    assert restore_sh.exists()
    assert bench_py.exists()

    b_text = backup_sh.read_text(encoding="utf-8")
    assert "pg_dump" in b_text
    assert "relief360_dev_password" not in b_text

    r_text = restore_sh.read_text(encoding="utf-8")
    assert "pg_restore" in r_text
    assert "PostGIS_Version()" in r_text
