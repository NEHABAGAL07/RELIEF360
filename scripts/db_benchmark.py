"""
RESQ-X PostgreSQL 16 + PostGIS Query Plan & Connection Pool Benchmark Harness.

Run against a live migrated + seeded PostgreSQL 16 + PostGIS instance:
    python scripts/db_benchmark.py --concurrency 8 --iterations 20

Collects EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) index-scan verification and real
latency percentiles (p50/p95) without fabricating results when disconnected.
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

from sqlalchemy import text  # noqa: E402

from app.core.database import SessionLocal, check_database_status, engine  # noqa: E402
from app.services import command_center_service, copilot_service, incident_service  # noqa: E402

EXPLAIN_QUERIES: Dict[str, str] = {
    "active_incidents_partial_idx": """
        SELECT id, name, severity, updated_at
        FROM disaster_incidents
        WHERE status NOT IN ('archived', 'resolved', 'closed')
        ORDER BY updated_at DESC
        LIMIT 20
    """,
    "postgis_bbox_incidents_gist": """
        SELECT id, name
        FROM disaster_incidents
        WHERE ST_Intersects(centroid_geom, ST_MakeEnvelope(91.5, 25.8, 93.0, 26.8, 4326))
    """,
    "postgis_nearby_shelters_knn": """
        SELECT id, name, ST_Distance(geom::geography, ST_SetSRID(ST_MakePoint(92.125, 26.205), 4326)::geography) AS dist_m
        FROM infrastructure_assets
        WHERE incident_id = 'inc_demo_assam_2024'
          AND asset_type = 'shelter'
          AND ST_DWithin(geom::geography, ST_SetSRID(ST_MakePoint(92.125, 26.205), 4326)::geography, 50000)
        ORDER BY geom <-> ST_SetSRID(ST_MakePoint(92.125, 26.205), 4326)
        LIMIT 10
    """,
    "copilot_fts_gin": """
        SELECT kc.id, kd.title, ts_rank_cd(kc.search_vector, websearch_to_tsquery('english', 'marooned rescue flood')) AS rank
        FROM knowledge_chunks kc
        JOIN knowledge_documents kd ON kc.document_id = kd.id
        WHERE kc.search_vector @@ websearch_to_tsquery('english', 'marooned rescue flood')
        ORDER BY rank DESC
        LIMIT 3
    """,
}


def _extract_plan_nodes(plan_node: Dict[str, Any], out: List[str]) -> None:
    node_type = plan_node.get("Node Type", "Unknown")
    idx_name = plan_node.get("Index Name")
    rel_name = plan_node.get("Relation Name")
    label = f"{node_type}({idx_name or rel_name or ''})".strip("()")
    out.append(label)
    for child in plan_node.get("Plans", []) or []:
        _extract_plan_nodes(child, out)


def run_explain_suite() -> Dict[str, Any]:
    results: Dict[str, Any] = {}
    with engine.connect() as conn:
        for name, sql in EXPLAIN_QUERIES.items():
            plan_json = conn.execute(text(f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {sql}")).scalar()
            top = plan_json[0] if isinstance(plan_json, list) else json.loads(plan_json)[0]
            nodes: List[str] = []
            _extract_plan_nodes(top["Plan"], nodes)
            results[name] = {
                "execution_time_ms": round(float(top.get("Execution Time", 0.0)), 3),
                "planning_time_ms": round(float(top.get("Planning Time", 0.0)), 3),
                "plan_nodes": nodes,
            }
    return results


def _single_worker_read(use_cache: bool) -> float:
    t0 = time.perf_counter()
    with SessionLocal() as db:
        incident_service.list_incidents(db, page=1, page_size=20)
        command_center_service.get_national_overview(db, use_cache=use_cache)
        copilot_service.search_knowledge_chunks(db, "marooned rescue boat", top_k=3)
    return (time.perf_counter() - t0) * 1000.0


def run_pool_benchmark(concurrency: int, iterations: int, use_cache: bool) -> Dict[str, Any]:
    latencies: List[float] = []
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = [pool.submit(_single_worker_read, use_cache) for _ in range(iterations)]
        for fut in futures:
            latencies.append(fut.result())
    latencies.sort()
    p50 = latencies[len(latencies) // 2]
    p95 = latencies[min(len(latencies) - 1, int(len(latencies) * 0.95))]
    return {
        "iterations": iterations,
        "concurrency": concurrency,
        "use_cache": use_cache,
        "p50_ms": round(p50, 2),
        "p95_ms": round(p95, 2),
        "max_ms": round(max(latencies), 2),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="RESQ-X PostgreSQL + PostGIS Benchmark")
    parser.add_argument("--concurrency", type=int, default=8)
    parser.add_argument("--iterations", type=int, default=24)
    args = parser.parse_args()

    status = check_database_status()
    if not (status.get("connected") and status.get("postgis") and status.get("schema_ready")):
        print("Database/PostGIS not ready for live benchmark:", json.dumps(status, indent=2))
        return 1

    explain_out = run_explain_suite()
    uncached = run_pool_benchmark(args.concurrency, args.iterations, use_cache=False)
    cached = run_pool_benchmark(args.concurrency, args.iterations, use_cache=True)
    print(json.dumps({"explain": explain_out, "uncached_pool": uncached, "cached_pool": cached}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
