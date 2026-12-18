"""
RESQ-X Amazon RDS PostgreSQL 16 + PostGIS Live Verification & Performance Harness.

Run against an active migrated + seeded RDS PostgreSQL instance:
    python scripts/aws_rds_verify.py --concurrency 8 --iterations 16

Validates:
- Connection & SSL/TLS encryption status (pg_stat_ssl)
- PostgreSQL 16 & PostGIS / pgcrypto extensions
- Expected 45 domain tables & Alembic revision head
- SRID 4326 spatial queries, distance calculations, & GiST index EXPLAIN ANALYZE
- Disposable transaction CRUD rollback check (never mutates real disaster data)
- Concurrent connection pool latency (p50 / p95)
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import time
from typing import Any, Dict, List

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import inspect, text  # noqa: E402

from app.core.database import Base, SessionLocal, check_database_status, engine  # noqa: E402
import app.models  # noqa: E402, F401
from app.services import command_center_service  # noqa: E402


def verify_infrastructure_and_schema() -> Dict[str, Any]:
    db_status = check_database_status()
    report: Dict[str, Any] = {"health_probe": db_status}
    if not db_status.get("connected"):
        raise RuntimeError(f"Database unreachable: {db_status.get('error')}")

    with engine.connect() as conn:
        pg_ver = conn.execute(text("SHOW server_version")).scalar()
        ssl_info = conn.execute(
            text("SELECT ssl, version, cipher FROM pg_stat_ssl WHERE pid = pg_backend_pid()")
        ).mappings().first()
        exts = {
            row[0]: row[1]
            for row in conn.execute(text("SELECT extname, extversion FROM pg_extension ORDER BY extname"))
        }
        postgis_full = conn.execute(text("SELECT PostGIS_Full_Version()")).scalar() if "postgis" in exts else None
        alembic_rev = conn.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).scalar()

    inspector = inspect(engine)
    db_tables = set(inspector.get_table_names(schema="public"))
    expected_tables = set(Base.metadata.tables.keys())
    missing_tables = sorted(expected_tables - db_tables)

    report.update(
        {
            "postgres_version": str(pg_ver),
            "ssl": dict(ssl_info) if ssl_info else None,
            "extensions": exts,
            "postgis_full_version": str(postgis_full) if postgis_full else None,
            "alembic_revision": str(alembic_rev),
            "expected_table_count": len(expected_tables),
            "missing_tables": missing_tables,
        }
    )
    return report


def verify_disposable_crud_and_postgis() -> Dict[str, Any]:
    """Run an isolated CRUD + spatial intersection check inside a rolled-back transaction."""
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            test_id = "inc_rds_verify_disposable"
            conn.execute(
                text(
                    """
                    INSERT INTO disaster_incidents (
                        id, name, hazard_type, mode, status, country,
                        centroid_geom, is_demo, data_role, analysis_status, version,
                        created_at, updated_at
                    ) VALUES (
                        :id, 'RDS Verification Disposable', 'flood', 'active', 'monitoring', 'India',
                        ST_SetSRID(ST_MakePoint(92.125, 26.205), 4326),
                        true, 'demo', 'not_started', 1, NOW(), NOW()
                    )
                    """
                ),
                {"id": test_id},
            )
            row = conn.execute(
                text(
                    """
                    SELECT
                        id,
                        ST_SRID(centroid_geom) AS srid,
                        ST_Intersects(centroid_geom, ST_MakeEnvelope(91.5, 25.8, 93.0, 26.8, 4326)) AS in_bbox,
                        ROUND(ST_Distance(centroid_geom::geography, ST_SetSRID(ST_MakePoint(92.2, 26.25), 4326)::geography)::numeric, 2) AS dist_m
                    FROM disaster_incidents
                    WHERE id = :id
                    """
                ),
                {"id": test_id},
            ).mappings().first()

            conn.execute(
                text("UPDATE disaster_incidents SET status = 'archived' WHERE id = :id"),
                {"id": test_id},
            )
            updated_status = conn.execute(
                text("SELECT status FROM disaster_incidents WHERE id = :id"),
                {"id": test_id},
            ).scalar()
            conn.execute(text("DELETE FROM disaster_incidents WHERE id = :id"), {"id": test_id})
            return {
                "crud_and_postgis_ok": bool(row and row["srid"] == 4326 and row["in_bbox"] and updated_status == "archived"),
                "srid": int(row["srid"]) if row else None,
                "in_bbox": bool(row["in_bbox"]) if row else False,
                "distance_meters": float(row["dist_m"]) if row else None,
            }
        finally:
            tx.rollback()


def verify_explain_and_pool(concurrency: int, iterations: int) -> Dict[str, Any]:
    with engine.connect() as conn:
        plan_json = conn.execute(
            text(
                """
                EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)
                SELECT id, name
                FROM disaster_incidents
                WHERE ST_Intersects(centroid_geom, ST_MakeEnvelope(91.5, 25.8, 93.0, 26.8, 4326))
                """
            )
        ).scalar()
        top = plan_json[0] if isinstance(plan_json, list) else json.loads(plan_json)[0]

    def _run_one(_: int) -> float:
        t0 = time.perf_counter()
        with SessionLocal() as db:
            command_center_service.get_national_overview(db)
        return (time.perf_counter() - t0) * 1000.0

    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        latencies: List[float] = sorted(pool.map(_run_one, range(iterations)))

    n = len(latencies)
    return {
        "spatial_explain_execution_ms": round(float(top.get("Execution Time", 0.0)), 3),
        "spatial_plan_node": top.get("Plan", {}).get("Node Type"),
        "pool_concurrency": concurrency,
        "pool_iterations": n,
        "p50_ms": round(latencies[int(0.50 * (n - 1))], 2) if n else None,
        "p95_ms": round(latencies[int(0.95 * (n - 1))], 2) if n else None,
        "pool_status": engine.pool.status(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify RESQ-X AWS RDS PostgreSQL + PostGIS deployment.")
    parser.add_argument("--concurrency", type=int, default=8)
    parser.add_argument("--iterations", type=int, default=16)
    args = parser.parse_args()

    out = {
        "infrastructure_and_schema": verify_infrastructure_and_schema(),
        "crud_and_postgis": verify_disposable_crud_and_postgis(),
        "explain_and_pool": verify_explain_and_pool(args.concurrency, args.iterations),
    }
    print(json.dumps(out, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

