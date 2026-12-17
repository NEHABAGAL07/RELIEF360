# RESQ-X (RELIEF360) — Indexing, Caching & Query Optimization Guide

This document describes the indexing strategy, PostGIS spatial pushdown optimizations, dashboard read-model architecture, transaction boundaries, and benchmarking workflow implemented across Phases 3–11 on branch `feature/database-architecture`.

---

## 1. Indexing Architecture

All indexes are defined declaratively in [backend/app/models/](../../backend/app/models/__init__.py) and synchronized via [0005_production_schema_hardening.py](../../backend/alembic/versions/0005_production_schema_hardening.py).

### 1.1 Spatial Indexes (`GiST`, SRID 4326)
- Spatial columns use WGS84 (`SRID 4326`) `GEOMETRY` with GeoAlchemy2 `spatial_index=True` (`GiST` indexes):
  - `disaster_incidents` (`idx_disaster_incidents_centroid_geom`, `idx_disaster_incidents_affected_area_geom`)
  - `admin_regions` (`idx_admin_regions_centroid_geom`, `idx_admin_regions_boundary_geom`)
  - `flood_polygons`, `infrastructure_assets`, `road_segments`, `settlements`, `vulnerability_assessments`, `satellite_scenes`
  - `monitoring_stations`, `weather_forecasts`, `evacuation_requests`, `rescue_teams`, `rescue_routes`, `field_reports`
- Proximity searches cast to WGS84 spheroidal `GEOGRAPHY` (`ST_DWithin` + `ST_Distance`) and order using the GiST KNN operator `<->` (`spatial_queries.knn_distance_order`) in [spatial_queries.py](../../backend/app/services/spatial_queries.py).

### 1.2 Partial & Filtered Indexes
- `ix_disaster_incidents_active`: `ON disaster_incidents (updated_at) WHERE status NOT IN ('archived','resolved','closed')` — keeps active incident feeds fast as historical archives grow.
- `ix_processing_jobs_active`: `ON processing_jobs (status) WHERE status IN ('queued','running','processing')` — avoids scanning finished jobs when checking active SAR/preprocessing workers.
- `ix_flood_polygons_non_validation`: `ON flood_polygons (incident_id) WHERE data_role <> 'validation_reference'` — directly enforces validation isolation on index scans.
- `ix_app_notifications_unread`: `ON app_notifications (incident_id, created_at) WHERE is_read = false`.
- `ix_copilot_proposals_pending`: `ON copilot_action_proposals (owner_key, incident_id, created_at) WHERE status = 'pending_approval'`.
- `ix_users_active_role` & `ix_user_sessions_active`: filter active users (`is_active = true`) and unrevoked sessions (`revoked_at IS NULL`).
- Partial unique OSM deduplication indexes (`uq_infra_incident_osm_type`, `uq_settlement_incident_osm`, `uq_road_incident_osm`, `uq_places_query_provider_ext`) where external IDs are non-null.

### 1.3 Composite Operational Indexes
- `ix_disaster_incidents_demo_mode_status`, `ix_disaster_incidents_state_district`, `ix_disaster_incidents_hazard_severity`
- `ix_infra_inc_type_exp`, `ix_infra_inc_type_op`, `ix_settlements_inc_iso_exp`, `ix_road_segments_inc_op_flood`
- `ix_rescue_missions_inc_status_pri`, `ix_rescue_routes_inc_msn_kind`, `ix_priority_assessments_inc_rank`, `ix_evacuation_requests_inc_status_pri`
- `ix_hydro_obs_station_time`, `ix_hydro_obs_incident_time`, `ix_weather_forecasts_window`
- `ix_resource_allocations_inc_time`, `ix_resource_allocations_res_status`

### 1.4 Full-Text Search & JSONB Indexes (`GIN`)
- `knowledge_chunks.search_vector`: PostgreSQL `TSVECTOR GENERATED ALWAYS AS (to_tsvector('english', coalesce(content, ''))) STORED` with `GIN` index `ix_knowledge_chunks_search_vector` replacing unused `pgvector` similarity searches (`CopilotRepository.search_knowledge_chunks` uses `websearch_to_tsquery` + `ts_rank_cd`).
- `satellite_scenes.metadata_json`: converted from `JSON` to `JSONB` with `GIN` index `ix_satellite_scenes_meta_gin` and queried via key extraction (`metadata_json['download_id'].astext`).

---

## 2. Query & N+1 Optimizations Implemented

| Component | Before (Audit Finding) | After (Implemented Optimization) | Location |
| :--- | :--- | :--- | :--- |
| **Flood Exposure Intersections** | Loaded all flood polygons, buildings, roads, and settlements into Python `shapely` loops | Set-based PostGIS `UPDATE ... CASE WHEN EXISTS (ST_Intersects(...))` via `intersects_flood_exists`; skips flood union entirely when `POPULATION_DATASET_PROVIDER=none` | [geospatial_repo.py](../../backend/app/repositories/geospatial_repo.py), [flood_analysis_service.py](../../backend/app/services/flood_analysis_service.py) |
| **Incident Summary Stats** | Full-table ORM loads of assets, roads, settlements into Python just to count breakdowns | Single conditional SQL `COUNT(CASE ...)` aggregation per table | [incident_service.py](../../backend/app/services/incident_service.py), [geospatial_repo.py](../../backend/app/repositories/geospatial_repo.py) |
| **Field Report Rerouting** | Mid-workflow commits inside `recompute_connectivity` / `compute_and_save_route`, N+1 `RoadSegment` loads per mission, degree-space bridge distance loop | Single `transactional(db)` boundary with `auto_commit=False`, preloaded `roads=roads`, PostGIS `ST_DWithin` bridge matching | [field_report_service.py](../../backend/app/services/field_report_service.py), [connectivity_service.py](../../backend/app/services/connectivity_service.py), [route_service.py](../../backend/app/services/route_service.py) |
| **Resource Allocation** | Non-atomic read-modify-write stock check in Python | Atomic SQL `UPDATE ... WHERE (available_quantity - allocated_quantity) >= qty RETURNING` + `ResourceAllocation` ledger record | [operations_repo.py](../../backend/app/repositories/operations_repo.py), [resource_service.py](../../backend/app/services/resource_service.py) |
| **Disaster Watch Sync** | Per-alert `_match_incident_id` loop (N+1) + full-table `OfficialAlert.dedup_hash` scan | Single lightweight projection `list_non_demo_match_candidates()` + batch `dedup_hash.in_(...)` | [watch_service.py](../../backend/app/services/watch_service.py), [incident_repo.py](../../backend/app/repositories/incident_repo.py) |
| **Command Center Dashboard** | Full ORM hydration on every poll/WS tick; unsimplified geometry payloads | PostgreSQL `DISTINCT ON`, `GROUP BY`, `ST_AsGeoJSON(ST_SimplifyPreserveTopology(...))`, and thread-safe TTL cache with write-path invalidation | [dashboard_repo.py](../../backend/app/repositories/dashboard_repo.py), [cache_service.py](../../backend/app/services/cache_service.py), [command_center_service.py](../../backend/app/services/command_center_service.py) |

---

## 3. Caching Design Decision

- Redis is intentionally **not** added for single-instance modular-monolith deployments.
- Frequently read Command Center aggregations (`overview`, `map-layers`, `intelligence`) use [cache_service.py](../../backend/app/services/cache_service.py) (`TTLCache`, 15–20s TTL, max 256 entries, defensive `deepcopy` isolation), gated on real PostgreSQL sessions (`is_postgresql_session(db)`), with immediate prefix invalidation (`invalidate_dashboard_cache()`) on operational mutations instead of materialized views (eliminating refresh staleness during active disasters).

---

## 4. Benchmarking & `EXPLAIN ANALYZE` Verification

Execute the live PostgreSQL 16 + PostGIS benchmark harness after running migrations and seeds:

```powershell
python scripts/db_benchmark.py --concurrency 8 --iterations 24
```

The harness captures `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` index-scan plans for active partial indexes, GiST bounding-box/KNN spatial queries, and GIN full-text queries, alongside concurrent session-pool `p50` / `p95` read latencies.

> **Current Verification Note:** All 22 automated unit, schema, AST-parity, migration-graph, spatial SQL builder, cache, seed-idempotency, and security tests pass offline; live container execution of `alembic upgrade head`, `seed_runner.py`, and `db_benchmark.py` against `postgis/postgis:16-3.4` remains to be run on a host with Docker Desktop / PostGIS installed.
