"""
Non-destructive PostgreSQL Role & Permission Matrix Verifier for RELIEF360 (RESQ-X).

Verifies expected matrix without altering production tables or leaving test data:
    resqx_dev1 -> SELECT=YES, INSERT=YES, UPDATE=YES, DELETE=YES (relief360_readwrite)
    resqx_dev2..5 -> SELECT=YES, INSERT=NO,  UPDATE=NO,  DELETE=NO  (relief360_readonly)

Usage:
    python scripts/verify_postgres_permissions.py                 # Validates SQL files + offline matrix logic
    python scripts/verify_postgres_permissions.py --live-audit    # Audits live pg_roles / grants via backend engine
    python scripts/verify_postgres_permissions.py --live-login    # Tests real logins using RESQX_DEV1_PASSWORD..DEV5 env vars (rollback-only)
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import sys
from typing import Any, Dict, List

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

EXPECTED_MATRIX: Dict[str, Dict[str, bool]] = {
    "resqx_dev1": {"SELECT": True, "INSERT": True, "UPDATE": True, "DELETE": True},
    "resqx_dev2": {"SELECT": True, "INSERT": False, "UPDATE": False, "DELETE": False},
    "resqx_dev3": {"SELECT": True, "INSERT": False, "UPDATE": False, "DELETE": False},
    "resqx_dev4": {"SELECT": True, "INSERT": False, "UPDATE": False, "DELETE": False},
    "resqx_dev5": {"SELECT": True, "INSERT": False, "UPDATE": False, "DELETE": False},
}

EXPECTED_SQL_FILES = [
    "01_inspect_database.sql",
    "02_create_group_roles.sql",
    "03_create_developer_users.sql",
    "04_assign_developer_roles.sql",
    "05_existing_table_permissions.sql",
    "06_future_table_permissions.sql",
    "07_verify_permissions.sql",
    "08_rollback_team_access.sql",
]


def validate_sql_scripts_hygiene() -> Dict[str, Any]:
    pg_dir = REPO_ROOT / "infrastructure" / "postgresql"
    checked: List[str] = []
    for fname in EXPECTED_SQL_FILES:
        fpath = pg_dir / fname
        if not fpath.is_file():
            raise FileNotFoundError(f"Missing required PostgreSQL script: {fpath}")
        txt = fpath.read_text(encoding="utf-8")
        if re.search(r"WITH\s+PASSWORD\s+'[^']+'", txt, flags=re.IGNORECASE):
            raise ValueError(f"Hardcoded password literal detected in {fname}")
        if fname != "07_verify_permissions.sql" and re.search(r"ALTER\s+TABLE\s+.*\s+OWNER\s+TO", txt, flags=re.IGNORECASE):
            raise ValueError(f"Forbidden table ownership transfer found in {fname}")
        if re.search(r"(?<![A-Z_])(?<!NO)SUPERUSER\b|(?<![A-Z_])(?<!NO)CREATEDB\b|(?<![A-Z_])(?<!NO)CREATEROLE\b", txt, flags=re.IGNORECASE):
            raise ValueError(f"Privileged role flag detected in {fname}")
        checked.append(fname)
    return {"sql_dir": str(pg_dir.relative_to(REPO_ROOT)), "files_checked": checked, "hygiene_ok": True}


def evaluate_privilege_matrix(observed: Dict[str, Dict[str, bool]]) -> List[str]:
    """Compare observed per-user table privileges against EXPECTED_MATRIX."""
    mismatches: List[str] = []
    for dev, expected in EXPECTED_MATRIX.items():
        actual = observed.get(dev)
        if not actual:
            mismatches.append(f"{dev}: role missing or not audited")
            continue
        for priv, exp_val in expected.items():
            if bool(actual.get(priv)) != exp_val:
                mismatches.append(f"{dev}: {priv} expected {exp_val}, got {actual.get(priv)}")
    return mismatches


def run_live_privilege_audit() -> Dict[str, Any]:
    from sqlalchemy import text
    from app.core.database import engine

    with engine.connect() as conn:
        roles = [
            dict(r)
            for r in conn.execute(
                text(
                    """
                    SELECT rolname, rolcanlogin, rolsuper, rolcreatedb, rolcreaterole, rolreplication, rolbypassrls
                    FROM pg_roles
                    WHERE rolname IN (
                        'resqx_admin', 'relief360_readonly', 'relief360_readwrite',
                        'resqx_dev1', 'resqx_dev2', 'resqx_dev3', 'resqx_dev4', 'resqx_dev5'
                    )
                    ORDER BY rolname
                    """
                )
            ).mappings()
        ]
        public_leaks = [
            dict(r)
            for r in conn.execute(
                text(
                    """
                    SELECT table_name, privilege_type
                    FROM information_schema.table_privileges
                    WHERE table_schema = 'public'
                      AND grantee = 'PUBLIC'
                      AND table_name NOT IN (
                          'spatial_ref_sys', 'geography_columns', 'geometry_columns',
                          'raster_columns', 'raster_overviews'
                      )
                    """
                )
            ).mappings()
        ]
        matrix_rows = conn.execute(
            text(
                """
                SELECT
                    u AS account,
                    has_database_privilege(u, 'resqx', 'CONNECT') AS can_connect,
                    has_schema_privilege(u, 'public', 'USAGE') AS schema_usage,
                    has_table_privilege(u, 'public.disaster_incidents', 'SELECT') AS "SELECT",
                    has_table_privilege(u, 'public.disaster_incidents', 'INSERT') AS "INSERT",
                    has_table_privilege(u, 'public.disaster_incidents', 'UPDATE') AS "UPDATE",
                    has_table_privilege(u, 'public.disaster_incidents', 'DELETE') AS "DELETE"
                FROM unnest(ARRAY['resqx_dev1', 'resqx_dev2', 'resqx_dev3', 'resqx_dev4', 'resqx_dev5']) AS u
                WHERE EXISTS (SELECT 1 FROM pg_roles WHERE rolname = u)
                ORDER BY u
                """
            )
        ).mappings()
        observed = {r["account"]: dict(r) for r in matrix_rows}
        default_acls = [
            dict(r)
            for r in conn.execute(
                text(
                    """
                    SELECT pg_get_userbyid(defaclrole) AS creator_role, defaclobjtype, defaclacl::text AS acl
                    FROM pg_default_acl
                    WHERE pg_get_userbyid(defaclrole) IN ('resqx_admin', 'resqx_dev1')
                    """
                )
            ).mappings()
        ]

    return {
        "roles": roles,
        "public_table_leaks": public_leaks,
        "observed_matrix": observed,
        "matrix_mismatches": evaluate_privilege_matrix(observed),
        "default_acls": default_acls,
    }


def run_live_developer_login_checks() -> Dict[str, Any]:
    """
    Test live logins + rollback-only DML permission checks using RESQX_DEV1_PASSWORD..RESQX_DEV5_PASSWORD
    environment variables (never hardcoded or printed).
    """
    from sqlalchemy import create_engine, text
    from app.core.config import get_settings
    from app.core.database import build_engine_connect_args, resolve_database_url

    cfg = get_settings()
    base_url = resolve_database_url(cfg)
    from sqlalchemy.engine import make_url

    parsed = make_url(base_url)
    results: Dict[str, Any] = {}

    for dev in EXPECTED_MATRIX:
        env_key = f"{dev.upper()}_PASSWORD"
        pwd = os.getenv(env_key, "")
        if not pwd:
            results[dev] = {"skipped": True, "reason": f"{env_key} not set"}
            continue
        dev_url = parsed.set(username=dev, password=pwd)
        eng = create_engine(dev_url, connect_args=build_engine_connect_args(cfg, str(dev_url)), future=True)
        try:
            with eng.connect() as conn:
                sel_ok = bool(conn.execute(text("SELECT COUNT(*) >= 0 FROM public.disaster_incidents")).scalar())
                tx = conn.begin()
                try:
                    conn.execute(
                        text(
                            "INSERT INTO public.disaster_incidents (id, name, hazard_type, mode, status, country, is_demo, data_role, analysis_status, version, created_at, updated_at) "
                            "VALUES ('inc_perm_probe', 'Perm Probe', 'flood', 'active', 'monitoring', 'India', true, 'demo', 'not_started', 1, NOW(), NOW())"
                        )
                    )
                    ins_ok = True
                except Exception:
                    ins_ok = False
                finally:
                    tx.rollback()
                results[dev] = {"login_ok": True, "SELECT": sel_ok, "INSERT": ins_ok}
        finally:
            eng.dispose()
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify RELIEF360 PostgreSQL RBAC matrix.")
    parser.add_argument("--live-audit", action="store_true", help="Inspect live pg_roles, PUBLIC grants, and privilege matrix.")
    parser.add_argument("--live-login", action="store_true", help="Test live logins via RESQX_DEV*_PASSWORD env vars (rollback-only).")
    args = parser.parse_args()

    out: Dict[str, Any] = {"sql_scripts": validate_sql_scripts_hygiene()}
    if args.live_audit:
        out["live_audit"] = run_live_privilege_audit()
    if args.live_login:
        out["live_logins"] = run_live_developer_login_checks()

    print(json.dumps(out, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

