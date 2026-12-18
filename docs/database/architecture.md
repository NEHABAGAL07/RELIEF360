# RESQ-X (RELIEF360) — Production Database Architecture Specification

**Status:** Phase 2 Design Specification  
**Branch:** `feature/database-architecture`  
**Target Stack:** PostgreSQL 16 + PostGIS 3.4 + SQLAlchemy 2.0 + GeoAlchemy2 + Alembic

---

## 1. Executive Summary & Architectural Goals

RESQ-X (RELIEF360) is an India-first disaster intelligence, SAR flood mapping, geospatial impact assessment, and rescue coordination platform. This architecture upgrades the existing 34-table prototype schema into a normalized, referentially sound, PostGIS-first production database design while maintaining 100% backward compatibility with existing API contracts, demo-data separation (`is_demo`, `data_role`), and validation isolation (`validation_reference`).

### Core Architectural Principles
1. **PostgreSQL 16 + PostGIS 3.4 as Single Authoritative Store:** All geospatial intersections, bounding-box filters, distance calculations, simplification, and KPI aggregations run inside PostgreSQL/PostGIS rather than loading full tables into Python memory.
2. **Strict Provenance & Epistemic Isolation:**
   - Synthetic scenarios carry `is_demo = true` and `data_role = 'demo'`.
   - Reference delineation products (e.g., Copernicus EMS `EMSR927`) remain isolated in `validation_runs` with `data_role = 'validation_reference'` and are never mixed into `flood_polygons` inference layers.
   - Satellite exposure (`exposure_status`) never overwrites confirmed ground truth (`field_damage_status`).
3. **Referential Integrity First:** Every cross-table reference is backed by explicit `FOREIGN KEY`, `UNIQUE`, `CHECK`, and `NOT NULL` constraints with well-defined `ON DELETE` rules (`CASCADE`, `SET NULL`, or `RESTRICT`).
4. **Honest Metrics / No Derived Bloat:** Derived statistics are computed via indexed SQL aggregates or optional materialized views (`mv_incident_dashboard_stats`) rather than duplicating mutable summary columns across tables.
5. **Minimal Necessary Stack:**
   - **PostgreSQL 16 + PostGIS 3.4:** Primary relational + geospatial engine.
   - **SQLAlchemy 2.0 + Alembic:** ORM, Core SQL expressions, and version-controlled schema migrations.
   - **`pgvector` Evaluation:** Currently **unused** in the codebase (`knowledge_chunks` uses Python token overlap). Replaced by native PostgreSQL full-text search (`tsvector` + `GIN` index) in `knowledge_chunks`, eliminating the broken `postgresql-16-pgvector` APT build dependency. `pgvector` can be enabled later only if semantic embedding search is explicitly implemented.
   - **Redis Evaluation:** Not required for single-instance deployment. In-process `RealtimeHub` and PostgreSQL `places` cache suffice until horizontal multi-worker WebSocket fan-out is required.

---

## 2. Database Domains Overview

| # | Domain | Core Purpose | Tables |
|---|---|---|---|
| **A** | **Users, Orgs & Access Control** | Multi-agency RBAC, revocable sessions, immutable audit trail, notification delivery | `organizations`, `users`, `user_sessions`, `audit_logs`, `app_notifications`, `notification_deliveries` |
| **B** | **Geographic Intelligence** | India administrative boundaries & rate-limit-safe geocoding cache | `admin_regions`, `places` |
| **C** | **Disaster & Incident Management** | Incident registry, multi-source provenance, AOIs, operator bookmarks | `disaster_incidents`, `incident_sources`, `areas_of_interest`, `saved_incidents` |
| **D** | **Satellite & Remote Sensing** | CDSE product discovery metadata, large-file download state, SNAP/SAR jobs | `satellite_scenes`, `satellite_downloads`, `processing_jobs` |
| **E** | **Flood Monitoring & Validation** | Flood analysis runs, extent polygons, isolated validation metrics | `flood_results`, `flood_polygons`, `validation_runs` |
| **F** | **Weather & Hydrological Telemetry** | River gauges (CWC), weather stations (IMD), observations, forecasts | `monitoring_stations`, `hydro_weather_observations`, `weather_forecasts` |
| **G** | **Infrastructure, Exposure & Preparedness** | OSM assets, roads, settlements, shelter capacity, population & DEM susceptibility | `infrastructure_assets`, `shelter_statuses`, `settlements`, `road_segments`, `population_exposures`, `vulnerability_assessments` |
| **H** | **Rescue & Relief Operations** | Connectivity graphs, routes, priority rankings, teams, missions, inventory & allocations, field reports | `connectivity_results`, `rescue_teams`, `rescue_missions`, `rescue_routes`, `priority_assessments`, `resource_inventories`, `resource_allocations`, `field_reports` |
| **I** | **Affected Population & Evacuation** | Privacy-preserving assistance/evacuation tracking | `evacuation_requests` |
| **J** | **Disaster Watch, Reports & Copilot** | External feeds, SITREPs, SOP knowledge base, Copilot 2.0 memory & approvals | `provider_sync_statuses`, `official_alerts`, `news_items`, `situation_reports`, `knowledge_documents`, `knowledge_chunks`, `copilot_conversations`, `copilot_messages`, `copilot_action_proposals` |

---

## 3. Identifier, Timestamp & Type Standards

### 3.1 Primary Key Strategy
- **Existing Domain Tables (34 tables):** Retain `VARCHAR(64)` prefixed identifiers (`inc_...`, `scn_...`, `stl_...`, `msn_...`) generated server-side to preserve compatibility with existing URLs, `demo_seed.py` (`inc_demo_assam_2024`), and frontend state.
- **New Normalized Identity, Telemetry & Ledger Tables:** Use native PostgreSQL `UUID` (`DEFAULT gen_random_uuid()` via `pgcrypto` or PostgreSQL 16 built-in `gen_random_uuid()`) for `organizations`, `users`, `user_sessions`, `admin_regions`, `monitoring_stations`, `hydro_weather_observations`, `weather_forecasts`, `shelter_statuses`, `resource_allocations`, `evacuation_requests`, and `notification_deliveries`.
- **Upgraded Existing Column Types:**
  - `satellite_downloads.file_size_bytes`: `INTEGER` → **`BIGINT`** (supports >2.14 GB Sentinel-1 GRD archives).
  - All semi-structured metadata/payload columns (`place_names`, `data_availability`, `provenance`, `metadata_json`, `attributes`, `details`, `content_json`, `factor_breakdown`, `weights_used`, `attachments`, `raw_payload`, `tool_calls_json`, `payload_json`, `execution_result_json`): `JSON` → **`JSONB`**, enabling `@>` containment queries (fixing `satellite_download.py`) and `GIN` indexing.

### 3.2 Timestamp Standard
- All timestamp columns use `TIMESTAMPTZ` (`DateTime(timezone=True)`), stored exclusively in **UTC**.
- Timezone conversion (e.g., `Asia/Kolkata` IST) occurs strictly at the presentation/API-formatting layer.
- Operational mutable tables enforce both `created_at TIMESTAMPTZ NOT NULL DEFAULT now()` and `updated_at TIMESTAMPTZ NOT NULL DEFAULT now()`.

### 3.3 Domain Enums & Check Constraints
Instead of unconstrained free-text strings, PostgreSQL `CHECK` constraints enforce canonical values matching `app/models/enums.py` and API validators:
- `disaster_incidents.mode IN ('active', 'historical', 'demo')`
- `disaster_incidents.data_role IN ('official_reported', 'satellite_observed', 'model_estimate', 'validation_reference', 'field_confirmed', 'demo')`
- `disaster_incidents.analysis_status IN ('not_started', 'processing', 'completed', 'failed', 'unavailable')`
- `resource_inventories`: `available_quantity >= 0 AND allocated_quantity >= 0 AND allocated_quantity <= available_quantity`
- `processing_jobs.progress_pct BETWEEN 0 AND 100`, `satellite_downloads.progress_pct BETWEEN 0 AND 100`
- `flood_polygons.area_km2 >= 0`
- `confidence IS NULL OR (confidence >= 0.0 AND confidence <= 1.0)`

---

## 4. PostGIS & Geospatial Engineering Design

### 4.1 Coordinate Reference System (CRS)
- **Storage SRID:** All spatial columns store WGS84 geographic coordinates (`SRID 4326`), matching GeoJSON (RFC 7946), CDSE OData WKT footprints, Nominatim, and MapLibre GL JS.
- **Metric Calculations (Area, Length, Proximity):**
  - Never compute area or meter distances in raw degree units (`SRID 4326` planar).
  - Use PostGIS `::geography` casts (`ST_Area(geom::geography) / 1e6`, `ST_Length(geom::geography)`, `ST_DWithin(a::geography, b::geography, radius_m)`, `ST_Distance(a::geography, b::geography)`) or appropriate projected metric SRIDs (e.g., `EPSG:32643`–`32646` UTM zones for India / `EPSG:3857` where consistent with validation runs).

### 4.2 Geometry Types per Entity
| Table | Spatial Column(s) | Geometry Type | SRID | Index |
|---|---|---|---|---|
| `admin_regions` | `centroid_geom`, `boundary_geom` | `POINT`, `MULTIPOLYGON` | 4326 | `GiST` |
| `places` | `centroid_geom`, `boundary_geom` | `POINT`, `MULTIPOLYGON` | 4326 | `GiST` |
| `disaster_incidents` | `centroid_geom`, `affected_area_geom` | `POINT`, `MULTIPOLYGON` | 4326 | `GiST` |
| `areas_of_interest` | `geom` | `MULTIPOLYGON` | 4326 | `GiST` |
| `satellite_scenes` | `bbox_geom` | `POLYGON` | 4326 | `GiST` |
| `flood_polygons` | `geom` | `MULTIPOLYGON` | 4326 | `GiST` |
| `infrastructure_assets` | `geom` | `GEOMETRY` | 4326 | `GiST` |
| `settlements` | `geom`, `boundary_geom` | `POINT`, `MULTIPOLYGON` | 4326 | `GiST` |
| `road_segments` | `geom` | `LINESTRING` | 4326 | `GiST` |
| `vulnerability_assessments` | `geom` | `MULTIPOLYGON` | 4326 | `GiST` |
| `monitoring_stations` | `geom` | `POINT` | 4326 | `GiST` |
| `weather_forecasts` | `geom` | `GEOMETRY` | 4326 | `GiST` |
| `rescue_teams` | `current_geom` | `POINT` | 4326 | `GiST` |
| `rescue_routes` | `geom` | `LINESTRING` | 4326 | `GiST` |
| `field_reports` | `geom` | `POINT` | 4326 | `GiST` |
| `official_alerts` | `geom` | `POINT` | 4326 | `GiST` |
| `evacuation_requests` | `geom` | `POINT` | 4326 | `GiST` |

### 4.3 Core PostGIS Query Patterns (Replacing Python Loops)
1. **Flood Exposure Intersection (`flood_analysis_service`):**
   - Bulk `UPDATE infrastructure_assets` / `road_segments` / `settlements` using `EXISTS (SELECT 1 FROM flood_polygons fp WHERE fp.incident_id = :inc AND fp.data_role <> 'validation_reference' AND ST_Intersects(fp.geom, target.geom))` so PostgreSQL uses the `GiST` spatial index instead of loading all geometries into Shapely.
2. **Nearby Shelter Proximity Search:**
   - `ST_DWithin(a.geom::geography, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography, :radius_m)` ordered by `a.geom <-> ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)` (KNN operator using GiST) combined with `shelter_statuses` availability.
3. **Administrative Containment & Incident Auto-Tagging:**
   - `ST_Contains(ar.boundary_geom, inc.centroid_geom)` on `admin_regions` (`region_level = 'district'`) to resolve state/district consistently.
4. **Map Layer Simplification & Serialization:**
   - `ST_AsGeoJSON(ST_SimplifyPreserveTopology(geom, :tol))` directly in SQL for `GET /api/incidents/{id}/layers/{layer}` and `/api/command-center/map-layers`.

---

## 5. Performance, Indexing & Concurrency Strategy

1. **Targeted Index Classes:**
   - **GiST:** All 20 geometry columns listed above.
   - **Composite B-Tree:** High-frequency scoped queries (`(incident_id, asset_type, exposure_status)`, `(incident_id, operational_status)`, `(incident_id, status)`, `(incident_id, created_at DESC)`, `(owner_key, updated_at DESC)`).
   - **Partial Indexes:** Small hot subsets:
     - Active incidents: `ON disaster_incidents (updated_at DESC) WHERE status NOT IN ('archived', 'resolved', 'closed')`
     - Unread notifications: `ON app_notifications (incident_id, created_at DESC) WHERE is_read = false`
     - Pending Copilot approvals: `ON copilot_action_proposals (owner_key, incident_id, created_at DESC) WHERE status = 'pending_approval'`
     - Non-validation flood polygons: `ON flood_polygons (incident_id) WHERE data_role <> 'validation_reference'`
   - **GIN Indexes:** `knowledge_chunks` `search_vector` (`TSVECTOR`) for SOP search; `satellite_scenes.metadata_json` (`JSONB`) for download-ID lookups.
2. **Atomic Transactions & Row Locking:**
   - `resource_service.allocate_resource`: Execute conditional `UPDATE resource_inventories SET allocated_quantity = allocated_quantity + :qty WHERE id = :id AND incident_id = :inc AND (available_quantity - allocated_quantity) >= :qty RETURNING ...` + insert `resource_allocations` + `audit_logs` in a single transaction, eliminating double-allocation race conditions.
   - `field_report_service.submit_field_report_and_reroute`: Remove intermediate `db.commit()` calls inside nested helpers (`recompute_connectivity`, `compute_and_save_route`) by accepting `commit: bool = True` and committing once at the service boundary.
3. **Dashboard Real-Time Read Paths:**
   - Replace full-table ORM fetches with SQL `COUNT(*) FILTER (WHERE ...)` and `SUM(...)` aggregations.
   - Add incremental `since` cursor filtering to the Command Center WebSocket activity feed (`UNION ALL` over indexed timestamp columns) instead of scanning 7 tables every 10 seconds.
4. **Connection Pooling & Async Safety:**
   - Parameterized pool settings (`pool_size`, `max_overflow`, `pool_timeout`, `pool_recycle`, `statement_timeout`).
   - Offload blocking DB work in `async def` FastAPI routes/background tasks via `starlette.concurrency.run_in_threadpool` (or dedicated thread executor) so the event loop never stalls.

---

## 6. Security, Privacy & Data Retention Policy

### 6.1 Least-Privilege Database Roles
- `relief360_migrator`: DDL owner used exclusively by Alembic migrations (`alembic upgrade head`).
- `relief360_app`: DML-only role (`SELECT, INSERT, UPDATE, DELETE`, sequence/UUID usage) with no `DROP`/`ALTER`/`CREATE` privileges in production.
- `relief360_readonly`: Read-only role for analytics/reporting exports.

### 6.2 Authentication, Passwords & Secret Hygiene
- Passwords in `users.password_hash` must use **Argon2id** (or **bcrypt**) via `passlib`/`argon2-cffi`; plaintext passwords are never stored or logged.
- `user_sessions.token_hash` stores `SHA-256` digests of bearer tokens (never raw tokens).
- Database URLs and credentials come strictly from `.env` / environment variables; `alembic.ini` and logs redact credentials via `sanitize_db_error()`.

### 6.3 Sensitive Personal Information (Evacuation & Field Reports)
- `evacuation_requests` stores aggregate `headcount`, `vulnerable_count`, `vulnerability_tags`, and `contact_hash` / `masked_contact` rather than unmasked PII (phone numbers, Aadhaar/IDs).
- `users.email` and personal details are excluded from public unauthenticated endpoints and WebSocket broadcasts.

### 6.4 Retention, Archival & Backup Policy
| Data Category | Policy |
|---|---|
| `disaster_incidents`, `flood_results`, `flood_polygons`, `validation_runs`, `situation_reports`, `audit_logs` | **Permanent operational retention** (use `status = 'archived'` rather than hard `DELETE`). |
| `resource_allocations`, `rescue_missions`, `field_reports` | **Permanent operational retention** for post-disaster audit & PDNA. |
| `places` (Nominatim cache) | Refresh/evict entries older than **90 days** (`cached_at < now() - interval '90 days'`). |
| `news_items` & read `app_notifications` | Archive or purge after **180 days** (unless linked to an active incident). |
| `user_sessions` (expired/revoked) | Purge **30 days** after `expires_at` or `revoked_at`. |
| `hydro_weather_observations` | Partition or roll up/archive raw high-frequency readings older than **365 days**. |
| **Backups** | Automated daily `pg_dump -Fc` logical backups + continuous WAL archiving in production; tested `pg_restore` drill before releases. |
