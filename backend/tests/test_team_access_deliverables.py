"""Non-destructive tests for RELIEF360 shared AWS RDS team-access deliverables."""

from __future__ import annotations

from pathlib import Path
import re
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from verify_postgres_permissions import (  # noqa: E402
    EXPECTED_MATRIX,
    evaluate_privilege_matrix,
    validate_sql_scripts_hygiene,
)
from verify_rds_connection import validate_iam_policy_file  # noqa: E402


def test_iam_readonly_policy_is_valid_and_least_privilege():
    res = validate_iam_policy_file()
    assert res["valid_json"] is True
    assert res["missing_required_actions"] == []
    assert res["forbidden_actions"] == []


def test_postgresql_role_scripts_follow_security_rules():
    res = validate_sql_scripts_hygiene()
    assert res["hygiene_ok"] is True
    assert len(res["files_checked"]) == 8

    pg_dir = REPO_ROOT / "infrastructure" / "postgresql"
    assign_sql = (pg_dir / "04_assign_developer_roles.sql").read_text(encoding="utf-8")
    perms_sql = (pg_dir / "05_existing_table_permissions.sql").read_text(encoding="utf-8")
    future_sql = (pg_dir / "06_future_table_permissions.sql").read_text(encoding="utf-8")
    rollback_sql = (pg_dir / "08_rollback_team_access.sql").read_text(encoding="utf-8")
    assert "resqx_admin" in perms_sql
    assert "FOR ROLE resqx_admin IN SCHEMA public" in future_sql
    assert "REVOKE ALL ON DATABASE resqx FROM PUBLIC" in perms_sql
    assert "GRANT relief360_readwrite TO resqx_dev1" in assign_sql
    assert "GRANT relief360_readonly TO resqx_dev2, resqx_dev3, resqx_dev4, resqx_dev5" in assign_sql
    assert "DROP ROLE" in rollback_sql


def test_permission_matrix_evaluator_detects_mismatches():
    assert evaluate_privilege_matrix(EXPECTED_MATRIX) == []
    bad = {
        **EXPECTED_MATRIX,
        "resqx_dev2": {"SELECT": True, "INSERT": True, "UPDATE": False, "DELETE": False},
    }
    issues = evaluate_privilege_matrix(bad)
    assert any("resqx_dev2: INSERT" in item for item in issues)


def test_network_doc_and_backend_env_example_have_no_open_cidr_or_real_secrets():
    net_doc = (REPO_ROOT / "infrastructure" / "aws" / "rds" / "NETWORK_SECURITY.md").read_text(encoding="utf-8")
    assert "/32" in net_doc
    assert "NEVER authorize `0.0.0.0/0`" in net_doc

    backend_env_ex = (REPO_ROOT / "backend" / ".env.example").read_text(encoding="utf-8")
    for required_var in ("DATABASE_URL=", "DB_HOST=", "DB_PORT=5432", "DB_NAME=", "DB_USER=", "DB_PASSWORD=", "DB_SSLMODE=require"):
        assert required_var in backend_env_ex
    assert not re.search(r"resqx_admin:[^@<\n]*[A-Za-z0-9]{12,}@", backend_env_ex)


def test_phase3_rds_network_deliverables_are_complete_and_safe():
    rds_dir = REPO_ROOT / "infrastructure" / "aws" / "rds"
    required_docs = (
        "NETWORK_AUDIT.md",
        "NETWORK_ARCHITECTURE.md",
        "SECURITY_GROUP_SETUP.md",
        "VPN_SETUP.md",
        "SSL_CONFIGURATION.md",
        "TEAM_CONNECTIVITY_GUIDE.md",
    )
    for doc_name in required_docs:
        doc_path = rds_dir / doc_name
        assert doc_path.exists(), f"Missing Phase 3 document: {doc_name}"
        content = doc_path.read_text(encoding="utf-8")
        assert content.strip()
        assert "sg-095a9a57b7cbebb79" in content or doc_name in ("VPN_SETUP.md", "SSL_CONFIGURATION.md")
        assert not re.search(r"CidrIp[\"']?\s*[:=]\s*[\"']0\.0\.0\.0/0[\"']", content)

    ssl_doc = (rds_dir / "SSL_CONFIGURATION.md").read_text(encoding="utf-8")
    assert "verify-full" in ssl_doc
    assert "global-bundle.pem" in ssl_doc

    inspect_ps1 = (rds_dir / "inspect_network.ps1").read_text(encoding="utf-8")
    verify_ps1 = (rds_dir / "verify_connectivity.ps1").read_text(encoding="utf-8")
    for forbidden_cmd in ("authorize-security-group-ingress", "revoke-security-group-ingress", "modify-db-instance", "delete-"):
        assert forbidden_cmd not in inspect_ps1
        assert forbidden_cmd not in verify_ps1
    assert "Test-NetConnection" in verify_ps1
    assert "pg_stat_ssl" in verify_ps1

    tf_main = (rds_dir / "terraform" / "main.tf").read_text(encoding="utf-8")
    tf_vars = (rds_dir / "terraform" / "variables.tf").read_text(encoding="utf-8")
    assert "aws_vpc_security_group_ingress_rule" in tf_main
    assert "/32" in tf_vars
    assert 'cidr_ipv4 != "0.0.0.0/32"' in tf_vars


