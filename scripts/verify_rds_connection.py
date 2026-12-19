"""
Non-destructive AWS IAM Policy, Backend Config, Alembic, and RDS Health Verifier.

Usage:
    python scripts/verify_rds_connection.py                  # Offline IAM JSON + backend/Alembic checks
    python scripts/verify_rds_connection.py --check-db       # Also test live RDS connection & FastAPI /api/health/db
    python scripts/verify_rds_connection.py --check-aws      # Also check live AWS RDS + CloudWatch visibility via boto3
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Dict, List

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

REQUIRED_RDS_ACTIONS = {"rds:Describe*", "rds:ListTagsForResource"}
REQUIRED_CW_ACTIONS = {
    "cloudwatch:GetMetricData",
    "cloudwatch:GetMetricStatistics",
    "cloudwatch:ListMetrics",
    "cloudwatch:DescribeAlarms",
    "cloudwatch:DescribeAlarmsForMetric",
}
REQUIRED_LOGS_ACTIONS = {
    "logs:DescribeLogGroups",
    "logs:DescribeLogStreams",
    "logs:FilterLogEvents",
    "logs:GetLogEvents",
}
FORBIDDEN_PREFIXES = (
    "rds:Modify",
    "rds:Delete",
    "rds:Create",
    "rds:Reboot",
    "rds:Restore",
    "rds:Start",
    "rds:Stop",
    "ec2:Authorize",
    "ec2:Revoke",
    "ec2:Modify",
    "ec2:Create",
    "ec2:Delete",
    "iam:",
    "secretsmanager:",
)


def validate_iam_policy_file(policy_path: Path | None = None) -> Dict[str, Any]:
    path = policy_path or (REPO_ROOT / "infrastructure" / "aws" / "iam" / "relief360-rds-readonly-policy.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    statements = data.get("Statement", [])
    actions: List[str] = []
    for stmt in statements:
        if stmt.get("Effect") != "Allow":
            raise ValueError(f"Unexpected statement Effect in {path}: {stmt.get('Effect')}")
        act = stmt.get("Action", [])
        if isinstance(act, str):
            actions.append(act)
        else:
            actions.extend(str(a) for a in act)

    action_set = set(actions)
    missing = sorted((REQUIRED_RDS_ACTIONS | REQUIRED_CW_ACTIONS | REQUIRED_LOGS_ACTIONS) - action_set)
    forbidden = sorted(a for a in action_set if a.startswith(FORBIDDEN_PREFIXES) or a == "*")
    if missing:
        raise ValueError(f"IAM policy missing required read-only actions: {missing}")
    if forbidden:
        raise ValueError(f"IAM policy contains forbidden privileged actions: {forbidden}")

    return {
        "policy_path": str(path.relative_to(REPO_ROOT)),
        "valid_json": True,
        "action_count": len(action_set),
        "missing_required_actions": [],
        "forbidden_actions": [],
    }


def validate_backend_and_alembic_config() -> Dict[str, Any]:
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    from app.core.config import get_settings
    from app.core.database import build_engine_connect_args, describe_database_target, resolve_database_url

    cfg = get_settings()
    resolved = resolve_database_url(cfg)
    target_info = describe_database_target(resolved)
    connect_args = build_engine_connect_args(cfg, resolved)

    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    heads = ScriptDirectory.from_config(alembic_cfg).get_heads()

    return {
        "db_primary_target": cfg.db_primary_target,
        "target_backend": target_info["target_backend"],
        "database_host": target_info["database_host"],
        "database_name": target_info["database_name"],
        "sslmode": connect_args.get("sslmode"),
        "sslrootcert_configured": bool(connect_args.get("sslrootcert")),
        "alembic_heads": heads,
    }


def check_live_database_and_health() -> Dict[str, Any]:
    from fastapi.testclient import TestClient
    from app.core.database import check_database_status
    from app.main import app

    db_status = check_database_status()
    with TestClient(app) as client:
        resp = client.get("/api/health/db")
        body = resp.json()
    return {
        "direct_probe": db_status,
        "health_db_http_status": resp.status_code,
        "health_db_status": body.get("status"),
    }


def check_live_aws_visibility(region: str, db_identifier: str) -> Dict[str, Any]:
    import boto3

    rds = boto3.client("rds", region_name=region)
    cw = boto3.client("cloudwatch", region_name=region)
    logs = boto3.client("logs", region_name=region)

    dbs = rds.describe_db_instances(DBInstanceIdentifier=db_identifier).get("DBInstances", [])
    db_info = dbs[0] if dbs else {}
    metrics = cw.list_metrics(
        Namespace="AWS/RDS",
        Dimensions=[{"Name": "DBInstanceIdentifier", "Value": db_identifier}],
    ).get("Metrics", [])
    log_groups = logs.describe_log_groups(
        logGroupNamePrefix=f"/aws/rds/instance/{db_identifier}"
    ).get("logGroups", [])

    return {
        "rds_visible": bool(db_info),
        "rds_status": db_info.get("DBInstanceStatus"),
        "rds_engine_version": db_info.get("EngineVersion"),
        "cloudwatch_metric_count": len(metrics),
        "cloudwatch_log_groups": [lg.get("logGroupName") for lg in log_groups],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify RELIEF360 RDS team-access config and connectivity.")
    parser.add_argument("--check-db", action="store_true", help="Run live SQLAlchemy & /api/health/db check.")
    parser.add_argument("--check-aws", action="store_true", help="Check live AWS RDS & CloudWatch visibility.")
    parser.add_argument("--region", default="ap-south-1")
    parser.add_argument("--db-id", default="resqx-db")
    args = parser.parse_args()

    report: Dict[str, Any] = {
        "iam_policy": validate_iam_policy_file(),
        "backend_config": validate_backend_and_alembic_config(),
    }
    if args.check_db:
        report["live_database"] = check_live_database_and_health()
    if args.check_aws:
        report["aws_visibility"] = check_live_aws_visibility(args.region, args.db_id)

    print(json.dumps(report, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

