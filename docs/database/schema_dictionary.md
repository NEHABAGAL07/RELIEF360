# RESQ-X (RELIEF360) — Schema Dictionary, Constraints & Index Specification

This dictionary documents every table, column, constraint, foreign key cascade rule, and index in the target PostgreSQL 16 + PostGIS 3.4 database architecture, along with migration notes relative to existing migrations `0001`–`0004`.

---

## Domain A — Identity, RBAC, Audit & Notifications

### 1. `organizations` *(New)*
| Column | Type | Nullable | Default / Constraint | Notes |
|---|---|---|---|---|
| `id` | `UUID` | NO | `PK, gen_random_uuid()` | Agency identifier |
| `name` | `VARCHAR(255)` | NO | — | Full agency name |
| `short_code` | `VARCHAR(32)` | NO | `UNIQUE` | e.g., `NDMA`, `NDRF`, `ASDMA` |
| `org_type` | `VARCHAR(32)` | NO | `CHECK (org_type IN ('ndma','sdma','ndrf','sdrf','ngo','local_gov','research','other'))` | Agency category |
| `contact_email` | `VARCHAR(255)` | YES | — | Official agency contact |
| `is_active` | `BOOLEAN` | NO | `true` | Active status |
| `created_at` | `TIMESTAMPTZ` | NO | `now()` | UTC creation time |
| `updated_at` | `TIMESTAMPTZ` | NO | `now()` | UTC last update |

### 2. `users` *(New)*
| Column | Type | Nullable | Default / Constraint | Notes |
|---|---|---|---|---|
| `id` | `UUID` | NO | `PK, gen_random_uuid()` | User ID |
| `email` | `VARCHAR(255)` | NO | `UNIQUE` | Normalized lowercase login email |
| `username` | `VARCHAR(64)` | NO | `UNIQUE` | Operator handle |
| `full_name` | `VARCHAR(255)` | NO | — | Display name |
| `password_hash` | `TEXT` | NO | — | Argon2id / bcrypt hash (never plaintext) |
| `role` | `VARCHAR(32)` | NO | `CHECK (role IN ('admin','operator','field_team','viewer'))` | RBAC role |
| `organization_id` | `UUID` | YES | `FK -> organizations(id) ON DELETE SET NULL` | Affiliated agency |
| `is_active` | `BOOLEAN` | NO | `true` | Account enabled flag |
| `last_login_at` | `TIMESTAMPTZ` | YES | — | Last authenticated timestamp |
| `created_at` | `TIMESTAMPTZ` | NO | `now()` | UTC |
| `updated_at` | `TIMESTAMPTZ` | NO | `now()` | UTC |
- **Indexes:** `ix_users_organization_id (organization_id)`, `ix_users_role (role) WHERE is_active = true`.

### 3. `user_sessions` *(New)*
| Column | Type | Nullable | Default / Constraint | Notes |
|---|---|---|---|---|
| `id` | `UUID` | NO | `PK, gen_random_uuid()` | Session ID |
| `user_id` | `UUID` | NO | `FK -> users(id) ON DELETE CASCADE` | Owner |
| `token_hash` | `VARCHAR(128)` | NO | `UNIQUE` | SHA-256 of session/API token |
| `expires_at` | `TIMESTAMPTZ` | NO | — | UTC expiry |
| `revoked_at` | `TIMESTAMPTZ` | YES | — | Explicit revocation timestamp |
| `ip_address` | `VARCHAR(64)` | YES | — | Client IP |
| `user_agent` | `VARCHAR(512)` | YES | — | Client metadata |
| `created_at` | `TIMESTAMPTZ` | NO | `now()` | UTC |
- **Indexes:** `ix_user_sessions_user_id (user_id)`, `ix_user_sessions_active (expires_at) WHERE revoked_at IS NULL`.

### 4. `audit_logs` *(Hardened)*
| Column | Type | Nullable | Default / Constraint | Notes |
|---|---|---|---|---|
| `id` | `VARCHAR(64)` | NO | `PK` | `aud_...` |
| `incident_id` | `VARCHAR(64)` | YES | `FK -> disaster_incidents(id) ON DELETE SET NULL` | Preserves audit even if incident removed |
| `user_id` | `UUID` | YES | `FK -> users(id) ON DELETE SET NULL` | Authenticated actor if present |
| `actor_role` | `VARCHAR(64)` | NO | `'operator'` | Role label |
| `action` | `VARCHAR(128)` | NO | — | Action identifier |
| `entity_type` | `VARCHAR(64)` | NO | — | Target model name |
| `entity_id` | `VARCHAR(64)` | YES | — | Target record ID |
| `details` | `JSONB` | YES | — | Upgraded from `JSON` |
| `created_at` | `TIMESTAMPTZ` | NO | `now()` | UTC |
- **Indexes:** `ix_audit_logs_incident_created (incident_id, created_at DESC)`, `ix_audit_logs_action (action)`, `ix_audit_logs_created_at (created_at DESC)`.

### 5. `app_notifications` *(Hardened)*
| Column | Type | Nullable | Default / Constraint | Notes |
|---|---|---|---|---|
| `id` | `VARCHAR(64)` | NO | `PK` | `ntf_...` |
| `incident_id` | `VARCHAR(64)` | YES | `FK -> disaster_incidents(id) ON DELETE CASCADE` | Added FK |
| `target_user_id` | `UUID` | YES | `FK -> users(id) ON DELETE CASCADE` | Optional user target |
| `target_role` | `VARCHAR(64)` | NO | `'operator'` | Role target |
| `severity` | `VARCHAR(32)` | NO | `CHECK (severity IN ('info','warning','high','critical'))` | Notification level |
| `title` | `VARCHAR(255)` | NO | — | Short heading |
| `message` | `TEXT` | NO | — | Body |
| `is_read` | `BOOLEAN` | NO | `false` | Read status |
| `read_at` | `TIMESTAMPTZ` | YES | — | UTC read timestamp |
| `metadata_json` | `JSONB` | YES | — | Upgraded from `JSON` |
| `created_at` | `TIMESTAMPTZ` | NO | `now()` | UTC |
- **Indexes:** `ix_app_notifications_unread (incident_id, created_at DESC) WHERE is_read = false`, `ix_app_notifications_created_at (created_at DESC)`.

### 6. `notification_deliveries` *(New)*
| Column | Type | Nullable | Default / Constraint | Notes |
|---|---|---|---|---|
| `id` | `UUID` | NO | `PK, gen_random_uuid()` | Delivery record ID |
| `notification_id` | `VARCHAR(64)` | NO | `FK -> app_notifications(id) ON DELETE CASCADE` | Notification |
| `user_id` | `UUID` | YES | `FK -> users(id) ON DELETE SET NULL` | Recipient |
| `channel` | `VARCHAR(32)` | NO | `CHECK (channel IN ('in_app','websocket','email','sms','webhook'))` | Delivery channel |
| `delivery_status` | `VARCHAR(32)` | NO | `CHECK (delivery_status IN ('pending','sent','delivered','failed'))` | Status |
| `acknowledged_at` | `TIMESTAMPTZ` | YES | — | Operator ack timestamp |
| `error_message` | `TEXT` | YES | — | Failure detail if any |
| `created_at` | `TIMESTAMPTZ` | NO | `now()` | UTC |
- **Indexes:** `ix_notification_deliveries_notif (notification_id)`, `ix_notification_deliveries_user (user_id, created_at DESC)`.

---

## Domain B — Geographic Intelligence

### 7. `admin_regions` *(New)*
| Column | Type | Nullable | Default / Constraint | Notes |
|---|---|---|---|---|
| `id` | `UUID` | NO | `PK, gen_random_uuid()` | Region ID |
| `parent_id` | `UUID` | YES | `FK -> admin_regions(id) ON DELETE SET NULL` | Hierarchy link |
| `country_code` | `VARCHAR(8)` | NO | `'IN'` | ISO-3166 alpha-2 |
| `region_level` | `VARCHAR(32)` | NO | `CHECK (region_level IN ('country','state','district','subdistrict','region'))` | Admin tier |
| `name` | `VARCHAR(255)` | NO | — | Official region name |
| `lgd_code` | `VARCHAR(64)` | YES | — | India Local Government Directory code |
| `centroid_geom` | `GEOMETRY(POINT, 4326)` | YES | — | Centroid |
| `boundary_geom` | `GEOMETRY(MULTIPOLYGON, 4326)` | YES | — | Polygon boundary |
| `created_at` | `TIMESTAMPTZ` | NO | `now()` | UTC |
| `updated_at` | `TIMESTAMPTZ` | NO | `now()` | UTC |
- **Constraints & Indexes:** `UNIQUE (country_code, region_level, name, parent_id)`, `GiST (centroid_geom)`, `GiST (boundary_geom)`, `B-tree (region_level, name)`.

### 8. `places` *(Hardened)*
| Column | Type | Nullable | Default / Constraint | Notes |
|---|---|---|---|---|
| `id` | `VARCHAR(64)` | NO | `PK` | `plc_...` |
| `normalized_query` | `VARCHAR(255)` | NO | — | Normalized search text |
| `display_name` | `VARCHAR(512)` | NO | — | Full geocoder display string |
| `name` | `VARCHAR(255)` | NO | — | Place name |
| `feature_type` | `VARCHAR(64)` | NO | `'place'` | OSM type |
| `country`, `state`, `district` | `VARCHAR(128)` | YES | — | Hierarchy text |
| `lat`, `lon` | `DOUBLE PRECISION` | NO | `CHECK (lat BETWEEN -90 AND 90 AND lon BETWEEN -180 AND 180)` | Coordinates |
| `bbox` | `JSONB` | YES | — | `[minx, miny, maxx, maxy]` |
| `centroid_geom` | `GEOMETRY(POINT, 4326)` | YES | — | Point |
| `boundary_geom` | `GEOMETRY(MULTIPOLYGON, 4326)` | YES | — | Optional polygon |
| `provider` | `VARCHAR(64)` | NO | `'nominatim'` | Geocoder |
| `external_id` | `VARCHAR(128)` | YES | — | Upstream place_id |
| `attribution` | `VARCHAR(255)` | NO | `'OpenStreetMap Nominatim'` | Attribution |
| `cached_at` | `TIMESTAMPTZ` | NO | `now()` | Cache timestamp |
- **Constraints & Indexes:** Partial unique `uq_places_query_provider_ext ON (normalized_query, provider, external_id) WHERE external_id IS NOT NULL`, `ix_places_query_provider (normalized_query, provider)`, `GiST (centroid_geom)`, `GiST (boundary_geom)`.

---

## Domain C — Disaster & Incident Management

### 9. `disaster_incidents` *(Hardened)*
| Column | Type | Nullable | Default / Constraint | Notes |
|---|---|---|---|---|
| `id` | `VARCHAR(64)` | NO | `PK` | `inc_...` |
| `name` | `VARCHAR(255)` | NO | — | Incident title |
| `hazard_type` | `VARCHAR(64)` | NO | — | `flood`, `cyclone`, `landslide`, `earthquake`, `wildfire`, etc. |
| `mode` | `VARCHAR(32)` | NO | `'active'`, `CHECK (mode IN ('active','historical','demo'))` | Lifecycle mode |
| `status` | `VARCHAR(64)` | NO | `'monitoring'` | `monitoring`, `active`, `responding`, `resolved`, `closed`, `archived` |
| `start_date`, `end_date` | `TIMESTAMPTZ` | YES | — | Event window (`CHECK (end_date IS NULL OR start_date IS NULL OR end_date >= start_date)`) |
| `date_precision` | `VARCHAR(32)` | NO | `'day'` | `hour`, `day`, `month` |
| `date_notes` | `TEXT` | YES | — | Provenance notes |
| `admin_region_id` | `UUID` | YES | `FK -> admin_regions(id) ON DELETE SET NULL` | Normalized region link |
| `country`, `state`, `district` | `VARCHAR(128)` | YES/NO | `country='India'` | Display names |
| `place_names` | `JSONB` | YES | — | Array of localities |
| `centroid_geom` | `GEOMETRY(POINT, 4326)` | YES | — | Point |
| `affected_area_geom` | `GEOMETRY(MULTIPOLYGON, 4326)` | YES | — | Extent polygon |
| `description` | `TEXT` | YES | — | Narrative |
| `severity` | `VARCHAR(64)` | YES | `CHECK (severity IS NULL OR severity IN ('low','moderate','high','critical'))` | Severity |
| `severity_evidence` | `TEXT` | YES | — | Evidence note |
| `is_demo` | `BOOLEAN` | NO | `false` | Synthetic flag |
| `data_role` | `VARCHAR(32)` | NO | `'official_reported'`, `CHECK (data_role IN ('official_reported','satellite_observed','model_estimate','validation_reference','field_confirmed','demo'))` | Epistemic role |
| `analysis_status` | `VARCHAR(32)` | NO | `'not_started'`, `CHECK (analysis_status IN ('not_started','processing','completed','failed','unavailable'))` | Pipeline state |
| `data_availability` | `JSONB` | YES | — | Status flags |
| `confidence` | `DOUBLE PRECISION` | YES | `CHECK (confidence IS NULL OR (confidence >= 0 AND confidence <= 1))` | 0–1 score |
| `limitations` | `TEXT` | YES | — | Disclaimers |
| `provenance` | `JSONB` | YES | — | Origin metadata |
| `version` | `INTEGER` | NO | `1`, `CHECK (version >= 1)` | Optimistic version |
| `created_at`, `updated_at` | `TIMESTAMPTZ` | NO | `now()` | UTC |
- **Indexes:** Partial active index `ix_disaster_incidents_active ON (updated_at DESC) WHERE status NOT IN ('archived','resolved','closed')`, composite `(is_demo, mode, status)`, `(state, district)`, `(hazard_type, severity)`, `GiST (centroid_geom)`, `GiST (affected_area_geom)`.

### 10. `incident_sources`
- Existing columns kept; `raw_metadata` upgraded to `JSONB`; `official_verification_status` constrained to `VerificationStatus` values.
- `FK (incident_id) -> disaster_incidents(id) ON DELETE CASCADE`; `UNIQUE (incident_id, source_organization, external_ref)`.

### 11. `areas_of_interest`
- Existing columns kept; `FK (incident_id) -> disaster_incidents(id) ON DELETE CASCADE`; `GiST (geom)`.

### 12. `saved_incidents` *(Hardened)*
- Retains `user_key VARCHAR(128)` for backward compatibility + adds nullable `user_id UUID FK -> users(id) ON DELETE CASCADE`.
- `FK (incident_id) -> disaster_incidents(id) ON DELETE CASCADE`; `UNIQUE (user_key, incident_id)`.

---

## Domain D — Satellite & Remote Sensing

### 13. `satellite_scenes` *(Hardened)*
- `FK (incident_id) -> disaster_incidents(id) ON DELETE CASCADE`.
- Upgrades `metadata_json` to `JSONB` with `GIN (metadata_json)` index (supports `@>` queries from `satellite_download.py`).
- Adds `UNIQUE (incident_id, provider, scene_id)` and `updated_at TIMESTAMPTZ`.
- Indexes: `GiST (bbox_geom)`, `(incident_id, acquisition_time DESC)`.

### 14. `satellite_downloads` *(Hardened)*
- `FK (incident_id) -> disaster_incidents(id) ON DELETE CASCADE`.
- `FK (scene_id) -> satellite_scenes(id) ON DELETE SET NULL`.
- Fixes `file_size_bytes`: `INTEGER` → **`BIGINT`**.
- Upgrades `metadata_json` → `JSONB`.
- Adds `CHECK (progress_pct BETWEEN 0 AND 100)` and `CHECK (status IN ('discovered','pending','downloading','downloaded','preprocessing','processed','failed'))`.

### 15. `processing_jobs` *(Hardened)*
- `FK (incident_id) -> disaster_incidents(id) ON DELETE CASCADE`.
- Upgrades `parameters` & `result_summary` → `JSONB`.
- Adds `CHECK (progress_pct BETWEEN 0 AND 100)` and composite index `(incident_id, job_type, created_at DESC)`.

---

## Domain E — Flood Monitoring & Validation

### 16. `flood_results` *(Hardened)*
- `FK (incident_id) -> disaster_incidents(id) ON DELETE CASCADE`.
- Adds `FK (job_id) -> processing_jobs(id) ON DELETE SET NULL`.
- Upgrades `provenance` → `JSONB`.
- Adds `CHECK (total_area_km2 IS NULL OR total_area_km2 >= 0)` and composite index `(incident_id, processing_timestamp DESC)`.

### 17. `flood_polygons` *(Hardened)*
- `FK (flood_result_id) -> flood_results(id) ON DELETE CASCADE`.
- `FK (incident_id) -> disaster_incidents(id) ON DELETE CASCADE`.
- Adds `CHECK (area_km2 >= 0)` and partial index `(incident_id) WHERE data_role <> 'validation_reference'`.
- `GiST (geom)` (`MULTIPOLYGON`, SRID 4326).

### 18. `validation_runs` *(Hardened)*
- `FK (incident_id) -> disaster_incidents(id) ON DELETE CASCADE`.
- Adds `FK (flood_result_id) -> flood_results(id) ON DELETE SET NULL`.
- Adds `CHECK (data_role = 'validation_reference')` (structural isolation guard!) and `CHECK` bounds `0.0–1.0` for `iou`, `f1_score`, `precision`, `recall`.

---

## Domain F — Weather & Hydrological Telemetry *(New, backing CWC/IMD feeds)*

### 19. `monitoring_stations`
| Column | Type | Nullable | Default / Constraint | Notes |
|---|---|---|---|---|
| `id` | `UUID` | NO | `PK, gen_random_uuid()` | Station ID |
| `station_code` | `VARCHAR(64)` | NO | `UNIQUE` | Official CWC/IMD code |
| `name` | `VARCHAR(255)` | NO | — | Station name |
| `station_type` | `VARCHAR(32)` | NO | `CHECK (station_type IN ('river_gauge','weather_station','rain_gauge','aws'))` | Sensor class |
| `source_agency` | `VARCHAR(64)` | NO | — | `CWC`, `IMD`, `SDMA` |
| `river_basin` | `VARCHAR(128)` | YES | — | For river gauges |
| `admin_region_id` | `UUID` | YES | `FK -> admin_regions(id) ON DELETE SET NULL` | Region |
| `geom` | `GEOMETRY(POINT, 4326)` | NO | — | Station location |
| `warning_level_m` | `DOUBLE PRECISION` | YES | — | River warning threshold |
| `danger_level_m` | `DOUBLE PRECISION` | YES | — | River danger threshold |
| `is_active` | `BOOLEAN` | NO | `true` | Active flag |
| `created_at`, `updated_at` | `TIMESTAMPTZ` | NO | `now()` | UTC |
- **Indexes:** `GiST (geom)`, `(station_type, is_active)`.

### 20. `hydro_weather_observations`
| Column | Type | Nullable | Default / Constraint | Notes |
|---|---|---|---|---|
| `id` | `UUID` | NO | `PK, gen_random_uuid()` | Observation ID |
| `station_id` | `UUID` | NO | `FK -> monitoring_stations(id) ON DELETE CASCADE` | Station |
| `incident_id` | `VARCHAR(64)` | YES | `FK -> disaster_incidents(id) ON DELETE SET NULL` | Associated incident |
| `observed_at` | `TIMESTAMPTZ` | NO | — | Observation UTC timestamp |
| `water_level_m` | `DOUBLE PRECISION` | YES | — | River gauge level |
| `discharge_cumecs` | `DOUBLE PRECISION` | YES | — | Discharge rate |
| `rainfall_mm_24h` | `DOUBLE PRECISION` | YES | `CHECK (rainfall_mm_24h IS NULL OR rainfall_mm_24h >= 0)` | 24h precipitation |
| `temperature_c` | `DOUBLE PRECISION` | YES | — | Air temperature |
| `wind_speed_kmh` | `DOUBLE PRECISION` | YES | `CHECK (wind_speed_kmh IS NULL OR wind_speed_kmh >= 0)` | Wind speed |
| `humidity_pct` | `DOUBLE PRECISION` | YES | `CHECK (humidity_pct IS NULL OR (humidity_pct >= 0 AND humidity_pct <= 100))` | Relative humidity |
| `alert_status` | `VARCHAR(32)` | NO | `'normal'`, `CHECK (alert_status IN ('normal','above_warning','above_danger','extreme'))` | Threshold state |
| `raw_payload` | `JSONB` | YES | — | Source payload |
| `created_at` | `TIMESTAMPTZ` | NO | `now()` | UTC |
- **Constraints & Indexes:** `UNIQUE (station_id, observed_at)`, `(station_id, observed_at DESC)`, `(incident_id, observed_at DESC)`.

### 21. `weather_forecasts`
| Column | Type | Nullable | Default / Constraint | Notes |
|---|---|---|---|---|
| `id` | `UUID` | NO | `PK, gen_random_uuid()` | Forecast ID |
| `admin_region_id` | `UUID` | YES | `FK -> admin_regions(id) ON DELETE SET NULL` | Target region |
| `incident_id` | `VARCHAR(64)` | YES | `FK -> disaster_incidents(id) ON DELETE SET NULL` | Related incident |
| `issuer` | `VARCHAR(128)` | NO | — | e.g., `IMD` |
| `forecast_for_start`, `forecast_for_end` | `TIMESTAMPTZ` | NO | `CHECK (forecast_for_end >= forecast_for_start)` | Valid window |
| `rainfall_mm_expected` | `DOUBLE PRECISION` | YES | — | Forecast rainfall |
| `wind_speed_max_kmh` | `DOUBLE PRECISION` | YES | — | Max wind |
| `severity` | `VARCHAR(32)` | NO | `CHECK (severity IN ('low','moderate','high','critical'))` | Warning severity |
| `summary` | `TEXT` | NO | — | Forecast text |
| `geom` | `GEOMETRY(GEOMETRY, 4326)` | YES | — | Forecast footprint |
| `raw_payload` | `JSONB` | YES | — | Source JSON |
| `issued_at`, `created_at` | `TIMESTAMPTZ` | NO | `now()` | UTC |
- **Indexes:** `GiST (geom)`, `(forecast_for_start, forecast_for_end)`.

---

## Domain G — Infrastructure, Settlements, Exposure & Preparedness

### 22. `infrastructure_assets` *(Hardened)*
- `FK (incident_id) -> disaster_incidents(id) ON DELETE CASCADE`; `attributes` upgraded to `JSONB`; adds `updated_at TIMESTAMPTZ`.
- Partial unique `uq_infra_incident_osm_type ON (incident_id, osm_id, asset_type) WHERE osm_id IS NOT NULL` (eliminates duplicate OSM ingest rows, noting bridges create both road & bridge point with same `osm_id` but distinct `asset_type`).
- Indexes: `GiST (geom)`, composite `(incident_id, asset_type, exposure_status)`, `(incident_id, asset_type, operational_status)`.

### 23. `shelter_statuses` *(New — replaces JSON attribute parsing)*
| Column | Type | Nullable | Default / Constraint | Notes |
|---|---|---|---|---|
| `id` | `UUID` | NO | `PK, gen_random_uuid()` | Status ID |
| `asset_id` | `VARCHAR(64)` | NO | `UNIQUE, FK -> infrastructure_assets(id) ON DELETE CASCADE` | 1:1 with shelter asset |
| `incident_id` | `VARCHAR(64)` | NO | `FK -> disaster_incidents(id) ON DELETE CASCADE` | Incident scope |
| `total_capacity` | `INTEGER` | YES | `CHECK (total_capacity IS NULL OR total_capacity >= 0)` | Max beds/persons |
| `current_occupancy` | `INTEGER` | YES | `CHECK (current_occupancy IS NULL OR current_occupancy >= 0)` | Current evacuees |
| `medical_aid_available` | `BOOLEAN` | NO | `false` | First-aid status |
| `water_supply_status` | `VARCHAR(32)` | NO | `'unknown'` | `available | limited | unavailable | unknown` |
| `power_backup` | `BOOLEAN` | NO | `false` | Generator/solar |
| `updated_by` | `VARCHAR(128)` | YES | — | Operator/field reporter |
| `updated_at` | `TIMESTAMPTZ` | NO | `now()` | UTC |
- **Constraint:** `CHECK (total_capacity IS NULL OR current_occupancy IS NULL OR current_occupancy <= total_capacity)`.

### 24. `settlements` *(Hardened)*
- `FK (incident_id) -> disaster_incidents(id) ON DELETE CASCADE`; adds `updated_at TIMESTAMPTZ`; `GiST (geom)`, `GiST (boundary_geom)`; composite `(incident_id, isolation_status, exposure_status)`.

### 25. `road_segments` *(Hardened)*
- `FK (incident_id) -> disaster_incidents(id) ON DELETE CASCADE`; adds `CHECK (length_m IS NULL OR length_m >= 0)`, `updated_at TIMESTAMPTZ`; `GiST (geom)`; composite `(incident_id, operational_status)`, `(incident_id, flood_exposed)`.

### 26. `population_exposures` *(Hardened)*
- `FK (incident_id) -> disaster_incidents(id) ON DELETE CASCADE`; composite `(incident_id, processing_timestamp DESC)`.

### 27. `vulnerability_assessments` *(Hardened)*
- Adds `FK (incident_id) -> disaster_incidents(id) ON DELETE SET NULL` and `FK (admin_region_id) -> admin_regions(id) ON DELETE SET NULL`. `GiST (geom)`.

---

## Domain H — Rescue Operations & Relief Logistics

### 28. `connectivity_results` *(Hardened)*
- `FK (incident_id) -> disaster_incidents(id) ON DELETE CASCADE`; `details` → `JSONB`; composite `(incident_id, computed_at DESC)`.

### 29. `rescue_teams` *(Hardened)*
- `FK (incident_id) -> disaster_incidents(id) ON DELETE CASCADE`; adds `organization_id UUID FK -> organizations(id) ON DELETE SET NULL` and `created_at TIMESTAMPTZ`.
- `CHECK (capacity IS NULL OR capacity >= 0)`; `CHECK (status IN ('available','deployed','en_route','returning','offline','unavailable'))`.
- `GiST (current_geom)`, composite `(incident_id, status)`.

### 30. `rescue_missions` *(Hardened)*
- `FK (incident_id) -> disaster_incidents(id) ON DELETE CASCADE`.
- Adds `FK (target_settlement_id) -> settlements(id) ON DELETE SET NULL` and `FK (assigned_team_id) -> rescue_teams(id) ON DELETE SET NULL`.
- Composite index `(incident_id, status, priority_level)`.

### 31. `rescue_routes` *(Hardened)*
- `FK (incident_id) -> disaster_incidents(id) ON DELETE CASCADE`.
- Adds `FK (mission_id) -> rescue_missions(id) ON DELETE SET NULL`.
- `GiST (geom)`, composite `(incident_id, mission_id, route_kind)`.

### 32. `priority_assessments` *(Hardened)*
- `FK (incident_id) -> disaster_incidents(id) ON DELETE CASCADE`.
- Adds `FK (settlement_id) -> settlements(id) ON DELETE CASCADE`.
- Upgrades `factor_breakdown`, `weights_used` → `JSONB`.
- Adds `CHECK (rank >= 1)`, composite `(incident_id, rank)`.

### 33. `resource_inventories` *(Hardened)*
- `FK (incident_id) -> disaster_incidents(id) ON DELETE CASCADE`.
- Adds `UNIQUE (incident_id, resource_type, location_name)`.
- Adds `CHECK (available_quantity >= 0 AND allocated_quantity >= 0 AND allocated_quantity <= available_quantity)`.

### 34. `resource_allocations` *(New Ledger)*
| Column | Type | Nullable | Default / Constraint | Notes |
|---|---|---|---|---|
| `id` | `UUID` | NO | `PK, gen_random_uuid()` | Allocation record ID |
| `resource_id` | `VARCHAR(64)` | NO | `FK -> resource_inventories(id) ON DELETE CASCADE` | Source stock |
| `incident_id` | `VARCHAR(64)` | NO | `FK -> disaster_incidents(id) ON DELETE CASCADE` | Incident |
| `mission_id` | `VARCHAR(64)` | YES | `FK -> rescue_missions(id) ON DELETE SET NULL` | Associated mission |
| `target_settlement_id` | `VARCHAR(64)` | YES | `FK -> settlements(id) ON DELETE SET NULL` | Destination settlement |
| `quantity` | `INTEGER` | NO | `CHECK (quantity > 0)` | Allocated units |
| `status` | `VARCHAR(32)` | NO | `'reserved'`, `CHECK (status IN ('reserved','dispatched','delivered','returned','cancelled'))` | Lifecycle |
| `notes` | `TEXT` | YES | — | Commander notes |
| `allocated_by` | `VARCHAR(128)` | NO | — | Actor |
| `allocated_at`, `updated_at` | `TIMESTAMPTZ` | NO | `now()` | UTC |
- **Indexes:** `(incident_id, allocated_at DESC)`, `(resource_id, status)`.

### 35. `field_reports` *(Hardened)*
- `FK (incident_id) -> disaster_incidents(id) ON DELETE CASCADE`.
- Adds `FK (team_id) -> rescue_teams(id) ON DELETE SET NULL`.
- Upgrades `attachments` → `JSONB`.
- `GiST (geom)`, composite `(incident_id, created_at DESC)`.

---

## Domain I — Affected Population & Evacuation

### 36. `evacuation_requests` *(New, Privacy-Protected)*
| Column | Type | Nullable | Default / Constraint | Notes |
|---|---|---|---|---|
| `id` | `UUID` | NO | `PK, gen_random_uuid()` | Request ID |
| `incident_id` | `VARCHAR(64)` | NO | `FK -> disaster_incidents(id) ON DELETE CASCADE` | Incident |
| `settlement_id` | `VARCHAR(64)` | YES | `FK -> settlements(id) ON DELETE SET NULL` | Origin settlement |
| `shelter_asset_id` | `VARCHAR(64)` | YES | `FK -> infrastructure_assets(id) ON DELETE SET NULL` | Assigned shelter |
| `mission_id` | `VARCHAR(64)` | YES | `FK -> rescue_missions(id) ON DELETE SET NULL` | Assigned rescue mission |
| `headcount` | `INTEGER` | NO | `CHECK (headcount > 0)` | People needing evacuation |
| `vulnerable_count` | `INTEGER` | NO | `0`, `CHECK (vulnerable_count >= 0 AND vulnerable_count <= headcount)` | Elderly/children/medical |
| `vulnerability_tags` | `JSONB` | YES | — | Aggregate needs (`["medical","infant"]`) — no PII |
| `masked_contact` | `VARCHAR(64)` | YES | — | Masked phone (`+91-XXXXXX1234`) |
| `contact_hash` | `VARCHAR(128)` | YES | — | SHA-256 hash for dedup without storing raw PII |
| `priority_level` | `VARCHAR(32)` | NO | `'high'`, `CHECK (priority_level IN ('critical','high','moderate','low'))` | Triage level |
| `status` | `VARCHAR(32)` | NO | `'requested'`, `CHECK (status IN ('requested','triaged','assigned','evacuated','cancelled'))` | Lifecycle |
| `geom` | `GEOMETRY(POINT, 4326)` | YES | — | Pickup location |
| `is_demo` | `BOOLEAN` | NO | `false` | Demo isolation |
| `created_at`, `updated_at` | `TIMESTAMPTZ` | NO | `now()` | UTC |
- **Indexes:** `GiST (geom)`, `(incident_id, status, priority_level)`.

---

## Domain J — Disaster Watch, Reports & Copilot 2.0

### 37. `provider_sync_statuses`
- Unchanged primary structure (`provider_name` PK); add `updated_at TIMESTAMPTZ`.

### 38. `official_alerts` *(Hardened)*
- Adds `FK (incident_id) -> disaster_incidents(id) ON DELETE SET NULL`.
- Upgrades `raw_payload` → `JSONB`.
- `UNIQUE (dedup_hash)`, `GiST (geom)`, `(hazard_category, retrieved_at DESC)`.

### 39. `news_items` *(Hardened)*
- Adds `FK (incident_id) -> disaster_incidents(id) ON DELETE SET NULL`.
- `UNIQUE (dedup_hash)`, `(hazard_category, retrieved_at DESC)`.

### 40. `situation_reports` *(Hardened)*
- `FK (incident_id) -> disaster_incidents(id) ON DELETE CASCADE`.
- Upgrades `content_json` → `JSONB`; composite `(incident_id, generated_at DESC)`.

### 41. `knowledge_documents` & 42. `knowledge_chunks` *(Hardened)*
- `knowledge_chunks.document_id` → `FK -> knowledge_documents(id) ON DELETE CASCADE`.
- `knowledge_chunks.metadata_json` → `JSONB`.
- Adds generated `search_vector TSVECTOR` column (`to_tsvector('english', content)`) + `GIN (search_vector)` index so RAG search runs inside PostgreSQL instead of loading all chunks into Python.

### 43. `copilot_conversations` *(Hardened & Exported)*
- Adds `user_id UUID FK -> users(id) ON DELETE SET NULL` (retaining `owner_key` for backward compatibility).
- `FK (incident_id) -> disaster_incidents(id) ON DELETE SET NULL`.
- Adds `FK (active_settlement_id) -> settlements(id) ON DELETE SET NULL`.
- `context_json` → `JSONB`; composite `(owner_key, updated_at DESC)`.

### 44. `copilot_messages` *(Hardened & Exported)*
- `FK (conversation_id) -> copilot_conversations(id) ON DELETE CASCADE`.
- `tool_calls_json`, `metadata_json` → `JSONB`; composite `(conversation_id, created_at ASC)`.

### 45. `copilot_action_proposals` *(Hardened & Exported)*
- `FK (conversation_id) -> copilot_conversations(id) ON DELETE SET NULL`.
- `FK (incident_id) -> disaster_incidents(id) ON DELETE CASCADE`.
- `resources_involved`, `warnings`, `payload_json`, `execution_result_json` → `JSONB`.
- Partial index `ix_copilot_proposals_pending ON (owner_key, incident_id, created_at DESC) WHERE status = 'pending_approval'`.
