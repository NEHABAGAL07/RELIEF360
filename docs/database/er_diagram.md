# RESQ-X (RELIEF360) — Entity-Relationship (ER) Diagrams

This document presents the complete relational and geospatial entity-relationship architecture for **RESQ-X**. For clarity, an integrated overview diagram is followed by focused domain ER diagrams.

---

## 1. Integrated Platform Overview ER Diagram

```mermaid
erDiagram
    ORGANIZATIONS ||--o{ USERS : "employs"
    USERS ||--o{ USER_SESSIONS : "authenticates"
    USERS ||--o{ SAVED_INCIDENTS : "bookmarks"
    USERS ||--o{ AUDIT_LOGS : "performs"
    USERS ||--o{ COPILOT_CONVERSATIONS : "owns"
    USERS ||--o{ NOTIFICATION_DELIVERIES : "receives"

    ADMIN_REGIONS ||--o{ ADMIN_REGIONS : "parent_of"
    ADMIN_REGIONS ||--o{ DISASTER_INCIDENTS : "contains"
    ADMIN_REGIONS ||--o{ WEATHER_FORECASTS : "forecasts"

    DISASTER_INCIDENTS ||--o{ INCIDENT_SOURCES : "verified_by"
    DISASTER_INCIDENTS ||--o{ AREAS_OF_INTEREST : "scoped_by"
    DISASTER_INCIDENTS ||--o{ SAVED_INCIDENTS : "saved_in"
    DISASTER_INCIDENTS ||--o{ SATELLITE_SCENES : "observed_by"
    DISASTER_INCIDENTS ||--o{ SATELLITE_DOWNLOADS : "downloads"
    DISASTER_INCIDENTS ||--o{ PROCESSING_JOBS : "executes"
    DISASTER_INCIDENTS ||--o{ FLOOD_RESULTS : "produces"
    DISASTER_INCIDENTS ||--o{ VALIDATION_RUNS : "validated_by"
    DISASTER_INCIDENTS ||--o{ INFRASTRUCTURE_ASSETS : "contains"
    DISASTER_INCIDENTS ||--o{ SETTLEMENTS : "impacts"
    DISASTER_INCIDENTS ||--o{ ROAD_SEGMENTS : "tracks"
    DISASTER_INCIDENTS ||--o{ POPULATION_EXPOSURES : "estimates"
    DISASTER_INCIDENTS ||--o{ VULNERABILITY_ASSESSMENTS : "assesses"
    DISASTER_INCIDENTS ||--o{ CONNECTIVITY_RESULTS : "evaluates"
    DISASTER_INCIDENTS ||--o{ RESCUE_TEAMS : "deploys"
    DISASTER_INCIDENTS ||--o{ RESCUE_MISSIONS : "coordinates"
    DISASTER_INCIDENTS ||--o{ RESCUE_ROUTES : "paths"
    DISASTER_INCIDENTS ||--o{ PRIORITY_ASSESSMENTS : "ranks"
    DISASTER_INCIDENTS ||--o{ RESOURCE_INVENTORIES : "stages"
    DISASTER_INCIDENTS ||--o{ RESOURCE_ALLOCATIONS : "distributes"
    DISASTER_INCIDENTS ||--o{ FIELD_REPORTS : "receives"
    DISASTER_INCIDENTS ||--o{ EVACUATION_REQUESTS : "triages"
    DISASTER_INCIDENTS ||--o{ OFFICIAL_ALERTS : "correlates"
    DISASTER_INCIDENTS ||--o{ NEWS_ITEMS : "mentions"
    DISASTER_INCIDENTS ||--o{ SITUATION_REPORTS : "summarizes"
    DISASTER_INCIDENTS ||--o{ APP_NOTIFICATIONS : "emits"
    DISASTER_INCIDENTS ||--o{ COPILOT_CONVERSATIONS : "contextualizes"
    DISASTER_INCIDENTS ||--o{ COPILOT_ACTION_PROPOSALS : "targets"
```

---

## 2. Core Incident, Geospatial, Satellite & Flood Intelligence

```mermaid
erDiagram
    DISASTER_INCIDENTS {
        varchar id PK
        varchar name
        varchar hazard_type
        varchar mode
        varchar status
        uuid admin_region_id FK
        geometry centroid_geom "POINT 4326"
        geometry affected_area_geom "MULTIPOLYGON 4326"
        boolean is_demo
        varchar data_role
        varchar analysis_status
        jsonb data_availability
        timestamptz created_at
        timestamptz updated_at
    }

    INCIDENT_SOURCES {
        varchar id PK
        varchar incident_id FK
        varchar source_organization
        varchar external_ref
        varchar official_verification_status
    }

    AREAS_OF_INTEREST {
        varchar id PK
        varchar incident_id FK
        varchar name
        geometry geom "MULTIPOLYGON 4326"
        boolean is_demo
    }

    SATELLITE_SCENES {
        varchar id PK
        varchar incident_id FK
        varchar provider
        varchar scene_id
        varchar sensor
        varchar role
        geometry bbox_geom "POLYGON 4326"
        varchar download_status
        jsonb metadata_json
    }

    SATELLITE_DOWNLOADS {
        varchar id PK
        varchar incident_id FK
        varchar scene_id FK
        varchar product_id
        varchar status
        bigint file_size_bytes
        int progress_pct
    }

    PROCESSING_JOBS {
        varchar id PK
        varchar incident_id FK
        varchar job_type
        varchar status
        int progress_pct
        jsonb parameters
        jsonb result_summary
    }

    FLOOD_RESULTS {
        varchar id PK
        varchar incident_id FK
        varchar job_id FK
        varchar source_data
        float total_area_km2
        float confidence
        varchar data_role
        jsonb provenance
    }

    FLOOD_POLYGONS {
        varchar id PK
        varchar flood_result_id FK
        varchar incident_id FK
        geometry geom "MULTIPOLYGON 4326"
        float area_km2
        varchar severity_class
        varchar data_role
    }

    VALIDATION_RUNS {
        varchar id PK
        varchar incident_id FK
        varchar flood_result_id FK
        varchar reference_product_name
        varchar data_role "validation_reference"
        float iou
        float f1_score
    }

    DISASTER_INCIDENTS ||--o{ INCIDENT_SOURCES : "has"
    DISASTER_INCIDENTS ||--o{ AREAS_OF_INTEREST : "defines"
    DISASTER_INCIDENTS ||--o{ SATELLITE_SCENES : "has"
    SATELLITE_SCENES ||--o{ SATELLITE_DOWNLOADS : "downloaded_as"
    DISASTER_INCIDENTS ||--o{ PROCESSING_JOBS : "runs"
    PROCESSING_JOBS ||--o{ FLOOD_RESULTS : "outputs"
    FLOOD_RESULTS ||--o{ FLOOD_POLYGONS : "contains"
    FLOOD_RESULTS ||--o{ VALIDATION_RUNS : "benchmarked_by"
```

---

## 3. Infrastructure, Rescue Operations, Relief & Population

```mermaid
erDiagram
    INFRASTRUCTURE_ASSETS {
        varchar id PK
        varchar incident_id FK
        varchar asset_type
        varchar name
        varchar osm_id
        geometry geom "GEOMETRY 4326"
        varchar exposure_status
        varchar field_damage_status
        varchar operational_status
        jsonb attributes
    }

    SHELTER_STATUSES {
        uuid id PK
        varchar asset_id FK "UNIQUE"
        varchar incident_id FK
        int total_capacity
        int current_occupancy
        varchar water_supply_status
        boolean medical_aid_available
    }

    SETTLEMENTS {
        varchar id PK
        varchar incident_id FK
        varchar name
        geometry geom "POINT 4326"
        varchar exposure_status
        varchar isolation_status
        float priority_score
    }

    ROAD_SEGMENTS {
        varchar id PK
        varchar incident_id FK
        varchar highway_type
        geometry geom "LINESTRING 4326"
        boolean flood_exposed
        varchar operational_status
    }

    RESCUE_TEAMS {
        varchar id PK
        varchar incident_id FK
        uuid organization_id FK
        varchar name
        varchar status
        int capacity
        geometry current_geom "POINT 4326"
    }

    RESCUE_MISSIONS {
        varchar id PK
        varchar incident_id FK
        varchar target_settlement_id FK
        varchar assigned_team_id FK
        varchar priority_level
        varchar status
        varchar route_status
    }

    RESCUE_ROUTES {
        varchar id PK
        varchar incident_id FK
        varchar mission_id FK
        varchar route_kind
        varchar status
        geometry geom "LINESTRING 4326"
        float distance_km
    }

    PRIORITY_ASSESSMENTS {
        varchar id PK
        varchar incident_id FK
        varchar settlement_id FK
        float total_score
        int rank
        jsonb factor_breakdown
    }

    RESOURCE_INVENTORIES {
        varchar id PK
        varchar incident_id FK
        varchar resource_type
        int available_quantity
        int allocated_quantity
        varchar location_name
    }

    RESOURCE_ALLOCATIONS {
        uuid id PK
        varchar resource_id FK
        varchar incident_id FK
        varchar mission_id FK
        varchar target_settlement_id FK
        int quantity
        varchar status
    }

    FIELD_REPORTS {
        varchar id PK
        varchar incident_id FK
        varchar team_id FK
        varchar report_type
        varchar target_feature_id
        geometry geom "POINT 4326"
        varchar verification_status
    }

    EVACUATION_REQUESTS {
        uuid id PK
        varchar incident_id FK
        varchar settlement_id FK
        varchar shelter_asset_id FK
        varchar mission_id FK
        int headcount
        int vulnerable_count
        varchar status
        geometry geom "POINT 4326"
    }

    INFRASTRUCTURE_ASSETS ||--o| SHELTER_STATUSES : "tracks_capacity"
    SETTLEMENTS ||--o{ PRIORITY_ASSESSMENTS : "scored_in"
    SETTLEMENTS ||--o{ RESCUE_MISSIONS : "targeted_by"
    RESCUE_TEAMS ||--o{ RESCUE_MISSIONS : "assigned_to"
    RESCUE_TEAMS ||--o{ FIELD_REPORTS : "submits"
    RESCUE_MISSIONS ||--o{ RESCUE_ROUTES : "routed_via"
    RESOURCE_INVENTORIES ||--o{ RESOURCE_ALLOCATIONS : "allocated_via"
    RESCUE_MISSIONS ||--o{ RESOURCE_ALLOCATIONS : "consumes"
    SETTLEMENTS ||--o{ RESOURCE_ALLOCATIONS : "receives"
    SETTLEMENTS ||--o{ EVACUATION_REQUESTS : "requests"
    INFRASTRUCTURE_ASSETS ||--o{ EVACUATION_REQUESTS : "shelters"
    RESCUE_MISSIONS ||--o{ EVACUATION_REQUESTS : "evacuates"
```

---

## 4. Weather/Hydrology, Disaster Watch, Notifications & Copilot 2.0

```mermaid
erDiagram
    MONITORING_STATIONS {
        uuid id PK
        varchar station_code "UNIQUE"
        varchar name
        varchar station_type
        varchar source_agency
        geometry geom "POINT 4326"
        float danger_level_m
    }

    HYDRO_WEATHER_OBSERVATIONS {
        uuid id PK
        uuid station_id FK
        varchar incident_id FK
        timestamptz observed_at
        float water_level_m
        float rainfall_mm_24h
        varchar alert_status
    }

    WEATHER_FORECASTS {
        uuid id PK
        uuid admin_region_id FK
        varchar incident_id FK
        varchar issuer
        timestamptz forecast_for_start
        timestamptz forecast_for_end
        float rainfall_mm_expected
        varchar severity
    }

    OFFICIAL_ALERTS {
        varchar id PK
        varchar incident_id FK
        varchar headline
        varchar hazard_category
        varchar severity
        varchar issuer
        varchar dedup_hash "UNIQUE"
        geometry geom "POINT 4326"
    }

    APP_NOTIFICATIONS {
        varchar id PK
        varchar incident_id FK
        uuid target_user_id FK
        varchar target_role
        varchar severity
        boolean is_read
    }

    NOTIFICATION_DELIVERIES {
        uuid id PK
        varchar notification_id FK
        uuid user_id FK
        varchar channel
        varchar delivery_status
        timestamptz acknowledged_at
    }

    KNOWLEDGE_DOCUMENTS {
        varchar id PK
        varchar title
        varchar category
        varchar source_organization
    }

    KNOWLEDGE_CHUNKS {
        varchar id PK
        varchar document_id FK
        int chunk_index
        text content
        tsvector search_vector "GIN"
    }

    COPILOT_CONVERSATIONS {
        varchar id PK
        uuid user_id FK
        varchar owner_key
        varchar incident_id FK
        varchar active_settlement_id FK
    }

    COPILOT_MESSAGES {
        varchar id PK
        varchar conversation_id FK
        varchar role
        text content
        jsonb tool_calls_json
    }

    COPILOT_ACTION_PROPOSALS {
        varchar id PK
        varchar conversation_id FK
        varchar incident_id FK
        varchar action_type
        varchar status
        jsonb payload_json
    }

    MONITORING_STATIONS ||--o{ HYDRO_WEATHER_OBSERVATIONS : "records"
    APP_NOTIFICATIONS ||--o{ NOTIFICATION_DELIVERIES : "delivered_via"
    KNOWLEDGE_DOCUMENTS ||--o{ KNOWLEDGE_CHUNKS : "split_into"
    COPILOT_CONVERSATIONS ||--o{ COPILOT_MESSAGES : "contains"
    COPILOT_CONVERSATIONS ||--o{ COPILOT_ACTION_PROPOSALS : "proposes"
```
