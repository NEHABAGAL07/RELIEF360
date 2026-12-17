"""Initial RELIEF360 PostGIS schema

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-17 00:00:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
import geoalchemy2


revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")

    op.create_table(
        "disaster_incidents",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("hazard_type", sa.String(64), nullable=False),
        sa.Column("mode", sa.String(32), nullable=False, server_default="active"),
        sa.Column("status", sa.String(64), nullable=False, server_default="monitoring"),
        sa.Column("start_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("end_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("date_precision", sa.String(32), nullable=False, server_default="day"),
        sa.Column("date_notes", sa.Text(), nullable=True),
        sa.Column("country", sa.String(128), nullable=False, server_default="India"),
        sa.Column("state", sa.String(128), nullable=True),
        sa.Column("district", sa.String(128), nullable=True),
        sa.Column("place_names", sa.JSON(), nullable=True),
        sa.Column("centroid_geom", geoalchemy2.Geometry("POINT", srid=4326, spatial_index=False), nullable=True),
        sa.Column("affected_area_geom", geoalchemy2.Geometry("MULTIPOLYGON", srid=4326, spatial_index=False), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("severity", sa.String(64), nullable=True),
        sa.Column("severity_evidence", sa.Text(), nullable=True),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("data_role", sa.String(32), nullable=False, server_default="official_reported"),
        sa.Column("analysis_status", sa.String(32), nullable=False, server_default="not_started"),
        sa.Column("data_availability", sa.JSON(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("limitations", sa.Text(), nullable=True),
        sa.Column("provenance", sa.JSON(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_disaster_incidents_name", "disaster_incidents", ["name"])
    op.create_index("ix_disaster_incidents_hazard_type", "disaster_incidents", ["hazard_type"])
    op.create_index("ix_disaster_incidents_mode", "disaster_incidents", ["mode"])
    op.create_index("ix_disaster_incidents_status", "disaster_incidents", ["status"])
    op.create_index("ix_disaster_incidents_start_date", "disaster_incidents", ["start_date"])
    op.create_index("ix_disaster_incidents_country", "disaster_incidents", ["country"])
    op.create_index("ix_disaster_incidents_state", "disaster_incidents", ["state"])
    op.create_index("ix_disaster_incidents_district", "disaster_incidents", ["district"])
    op.create_index("ix_disaster_incidents_is_demo", "disaster_incidents", ["is_demo"])
    op.create_index("idx_disaster_incidents_centroid_geom", "disaster_incidents", ["centroid_geom"], postgresql_using="gist")
    op.create_index("idx_disaster_incidents_affected_area_geom", "disaster_incidents", ["affected_area_geom"], postgresql_using="gist")

    op.create_table(
        "incident_sources",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("incident_id", sa.String(64), sa.ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_organization", sa.String(255), nullable=False),
        sa.Column("external_ref", sa.String(255), nullable=False, server_default=""),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("source_publication_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("retrieval_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("official_verification_status", sa.String(32), nullable=False, server_default="unverified"),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("raw_metadata", sa.JSON(), nullable=True),
        sa.UniqueConstraint("incident_id", "source_organization", "external_ref", name="uq_incident_source_ref"),
    )
    op.create_index("ix_incident_sources_incident_id", "incident_sources", ["incident_id"])

    op.create_table(
        "areas_of_interest",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("incident_id", sa.String(64), sa.ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("geom", geoalchemy2.Geometry("MULTIPOLYGON", srid=4326, spatial_index=False), nullable=False),
        sa.Column("source_data", sa.String(128), nullable=False, server_default="operator_drawn"),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_areas_of_interest_incident_id", "areas_of_interest", ["incident_id"])
    op.create_index("idx_areas_of_interest_geom", "areas_of_interest", ["geom"], postgresql_using="gist")

    op.create_table(
        "places",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("normalized_query", sa.String(255), nullable=False),
        sa.Column("display_name", sa.String(512), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("feature_type", sa.String(64), nullable=False, server_default="place"),
        sa.Column("country", sa.String(128), nullable=True),
        sa.Column("state", sa.String(128), nullable=True),
        sa.Column("district", sa.String(128), nullable=True),
        sa.Column("lat", sa.Float(), nullable=False),
        sa.Column("lon", sa.Float(), nullable=False),
        sa.Column("bbox", sa.JSON(), nullable=True),
        sa.Column("centroid_geom", geoalchemy2.Geometry("POINT", srid=4326, spatial_index=False), nullable=True),
        sa.Column("boundary_geom", geoalchemy2.Geometry("MULTIPOLYGON", srid=4326, spatial_index=False), nullable=True),
        sa.Column("provider", sa.String(64), nullable=False, server_default="nominatim"),
        sa.Column("external_id", sa.String(128), nullable=True),
        sa.Column("attribution", sa.String(255), nullable=False, server_default="OpenStreetMap Nominatim"),
        sa.Column("cached_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_places_normalized_query", "places", ["normalized_query"])
    op.create_index("ix_places_query_provider", "places", ["normalized_query", "provider"])
    op.create_index("idx_places_centroid_geom", "places", ["centroid_geom"], postgresql_using="gist")
    op.create_index("idx_places_boundary_geom", "places", ["boundary_geom"], postgresql_using="gist")

    op.create_table(
        "saved_incidents",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("user_key", sa.String(128), nullable=False, server_default="default_operator"),
        sa.Column("incident_id", sa.String(64), sa.ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_key", "incident_id", name="uq_saved_incident_user"),
    )
    op.create_index("ix_saved_incidents_user_key", "saved_incidents", ["user_key"])
    op.create_index("ix_saved_incidents_incident_id", "saved_incidents", ["incident_id"])

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("incident_id", sa.String(64), nullable=True),
        sa.Column("actor_role", sa.String(64), nullable=False, server_default="operator"),
        sa.Column("action", sa.String(128), nullable=False),
        sa.Column("entity_type", sa.String(64), nullable=False),
        sa.Column("entity_id", sa.String(64), nullable=True),
        sa.Column("details", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_logs_incident_id", "audit_logs", ["incident_id"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])

    op.create_table(
        "app_notifications",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("incident_id", sa.String(64), nullable=True),
        sa.Column("target_role", sa.String(64), nullable=False, server_default="operator"),
        sa.Column("severity", sa.String(32), nullable=False, server_default="info"),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_app_notifications_incident_id", "app_notifications", ["incident_id"])
    op.create_index("ix_app_notifications_created_at", "app_notifications", ["created_at"])

    op.create_table(
        "satellite_scenes",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("incident_id", sa.String(64), sa.ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.String(64), nullable=False, server_default="cdse"),
        sa.Column("scene_id", sa.String(255), nullable=False),
        sa.Column("sensor", sa.String(64), nullable=False),
        sa.Column("role", sa.String(32), nullable=False, server_default="post_event"),
        sa.Column("acquisition_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("relative_orbit", sa.Integer(), nullable=True),
        sa.Column("polarization", sa.String(64), nullable=True),
        sa.Column("cloud_cover_pct", sa.Float(), nullable=True),
        sa.Column("bbox_geom", geoalchemy2.Geometry("POLYGON", srid=4326, spatial_index=False), nullable=True),
        sa.Column("asset_url", sa.Text(), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("data_role", sa.String(32), nullable=False, server_default="satellite_observed"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_satellite_scenes_incident_id", "satellite_scenes", ["incident_id"])
    op.create_index("ix_satellite_scenes_scene_id", "satellite_scenes", ["scene_id"])
    op.create_index("idx_satellite_scenes_bbox_geom", "satellite_scenes", ["bbox_geom"], postgresql_using="gist")

    op.create_table(
        "processing_jobs",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("incident_id", sa.String(64), sa.ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_type", sa.String(64), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="queued"),
        sa.Column("progress_pct", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("stage", sa.String(128), nullable=False, server_default="queued"),
        sa.Column("parameters", sa.JSON(), nullable=True),
        sa.Column("result_summary", sa.JSON(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("pipeline_version", sa.String(64), nullable=False, server_default="0.1.0"),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_processing_jobs_incident_id", "processing_jobs", ["incident_id"])
    op.create_index("ix_processing_jobs_status", "processing_jobs", ["status"])

    op.create_table(
        "flood_results",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("incident_id", sa.String(64), sa.ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_id", sa.String(64), nullable=True),
        sa.Column("source_data", sa.String(255), nullable=False),
        sa.Column("processing_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="completed"),
        sa.Column("pipeline_version", sa.String(64), nullable=False, server_default="flood-seg-v0.1"),
        sa.Column("total_area_km2", sa.Float(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("methodology", sa.Text(), nullable=True),
        sa.Column("limitations", sa.Text(), nullable=True),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("data_role", sa.String(32), nullable=False, server_default="model_estimate"),
    )
    op.create_index("ix_flood_results_incident_id", "flood_results", ["incident_id"])

    op.create_table(
        "flood_polygons",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("flood_result_id", sa.String(64), sa.ForeignKey("flood_results.id", ondelete="CASCADE"), nullable=False),
        sa.Column("incident_id", sa.String(64), sa.ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("geom", geoalchemy2.Geometry("MULTIPOLYGON", srid=4326, spatial_index=False), nullable=False),
        sa.Column("area_km2", sa.Float(), nullable=False),
        sa.Column("severity_class", sa.String(32), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("source_data", sa.String(255), nullable=False),
        sa.Column("processing_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("pipeline_version", sa.String(64), nullable=False, server_default="flood-seg-v0.1"),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("data_role", sa.String(32), nullable=False, server_default="model_estimate"),
    )
    op.create_index("ix_flood_polygons_flood_result_id", "flood_polygons", ["flood_result_id"])
    op.create_index("ix_flood_polygons_incident_id", "flood_polygons", ["incident_id"])
    op.create_index("idx_flood_polygons_geom", "flood_polygons", ["geom"], postgresql_using="gist")

    op.create_table(
        "infrastructure_assets",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("incident_id", sa.String(64), sa.ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("asset_type", sa.String(64), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("osm_id", sa.String(64), nullable=True),
        sa.Column("geom", geoalchemy2.Geometry("GEOMETRY", srid=4326, spatial_index=False), nullable=False),
        sa.Column("exposure_status", sa.String(32), nullable=False, server_default="not_analyzed"),
        sa.Column("field_damage_status", sa.String(32), nullable=False, server_default="unconfirmed"),
        sa.Column("operational_status", sa.String(32), nullable=False, server_default="unknown"),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("source_data", sa.String(255), nullable=False, server_default="OpenStreetMap (ODbL)"),
        sa.Column("attributes", sa.JSON(), nullable=True),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_infrastructure_assets_incident_id", "infrastructure_assets", ["incident_id"])
    op.create_index("ix_infrastructure_assets_asset_type", "infrastructure_assets", ["asset_type"])
    op.create_index("ix_infrastructure_assets_osm_id", "infrastructure_assets", ["osm_id"])
    op.create_index("idx_infrastructure_assets_geom", "infrastructure_assets", ["geom"], postgresql_using="gist")

    op.create_table(
        "settlements",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("incident_id", sa.String(64), sa.ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("settlement_type", sa.String(64), nullable=False, server_default="village"),
        sa.Column("osm_id", sa.String(64), nullable=True),
        sa.Column("geom", geoalchemy2.Geometry("POINT", srid=4326, spatial_index=False), nullable=False),
        sa.Column("boundary_geom", geoalchemy2.Geometry("MULTIPOLYGON", srid=4326, spatial_index=False), nullable=True),
        sa.Column("exposure_status", sa.String(32), nullable=False, server_default="not_analyzed"),
        sa.Column("isolation_status", sa.String(32), nullable=False, server_default="not_analyzed"),
        sa.Column("population_estimate", sa.Integer(), nullable=True),
        sa.Column("population_methodology", sa.String(255), nullable=True),
        sa.Column("priority_score", sa.Float(), nullable=True),
        sa.Column("source_data", sa.String(255), nullable=False, server_default="OpenStreetMap (ODbL)"),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_index("ix_settlements_incident_id", "settlements", ["incident_id"])
    op.create_index("ix_settlements_name", "settlements", ["name"])
    op.create_index("idx_settlements_geom", "settlements", ["geom"], postgresql_using="gist")
    op.create_index("idx_settlements_boundary_geom", "settlements", ["boundary_geom"], postgresql_using="gist")

    op.create_table(
        "population_exposures",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("incident_id", sa.String(64), sa.ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="unavailable"),
        sa.Column("total_exposed", sa.Integer(), nullable=True),
        sa.Column("uncertainty_low", sa.Integer(), nullable=True),
        sa.Column("uncertainty_high", sa.Integer(), nullable=True),
        sa.Column("dataset_name", sa.String(255), nullable=True),
        sa.Column("dataset_license", sa.String(255), nullable=True),
        sa.Column("methodology", sa.Text(), nullable=True),
        sa.Column("uncertainty_notes", sa.Text(), nullable=True),
        sa.Column("source_data", sa.String(255), nullable=False, server_default="Unavailable"),
        sa.Column("pipeline_version", sa.String(64), nullable=False, server_default="pop-exp-v0.1"),
        sa.Column("processing_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("data_role", sa.String(32), nullable=False, server_default="model_estimate"),
    )
    op.create_index("ix_population_exposures_incident_id", "population_exposures", ["incident_id"])

    op.create_table(
        "road_segments",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("incident_id", sa.String(64), sa.ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("osm_id", sa.String(64), nullable=True),
        sa.Column("name", sa.String(255), nullable=True),
        sa.Column("highway_type", sa.String(64), nullable=False, server_default="unclassified"),
        sa.Column("geom", geoalchemy2.Geometry("LINESTRING", srid=4326, spatial_index=False), nullable=False),
        sa.Column("u_node", sa.String(64), nullable=True),
        sa.Column("v_node", sa.String(64), nullable=True),
        sa.Column("length_m", sa.Float(), nullable=True),
        sa.Column("max_speed_kmh", sa.Float(), nullable=True),
        sa.Column("is_bridge", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("flood_exposed", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("operational_status", sa.String(32), nullable=False, server_default="open"),
        sa.Column("source_data", sa.String(255), nullable=False, server_default="OpenStreetMap (ODbL)"),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_index("ix_road_segments_incident_id", "road_segments", ["incident_id"])
    op.create_index("ix_road_segments_osm_id", "road_segments", ["osm_id"])
    op.create_index("ix_road_segments_u_node", "road_segments", ["u_node"])
    op.create_index("ix_road_segments_v_node", "road_segments", ["v_node"])
    op.create_index("idx_road_segments_geom", "road_segments", ["geom"], postgresql_using="gist")

    op.create_table(
        "validation_runs",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("incident_id", sa.String(64), sa.ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("flood_result_id", sa.String(64), nullable=True),
        sa.Column("reference_product_name", sa.String(255), nullable=False),
        sa.Column("reference_source_url", sa.Text(), nullable=True),
        sa.Column("data_role", sa.String(32), nullable=False, server_default="validation_reference"),
        sa.Column("iou", sa.Float(), nullable=True),
        sa.Column("f1_score", sa.Float(), nullable=True),
        sa.Column("precision", sa.Float(), nullable=True),
        sa.Column("recall", sa.Float(), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("pipeline_version", sa.String(64), nullable=False, server_default="val-v0.1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_validation_runs_incident_id", "validation_runs", ["incident_id"])

    op.create_table(
        "vulnerability_assessments",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("region_name", sa.String(255), nullable=False),
        sa.Column("incident_id", sa.String(64), nullable=True),
        sa.Column("geom", geoalchemy2.Geometry("MULTIPOLYGON", srid=4326, spatial_index=False), nullable=False),
        sa.Column("susceptibility_level", sa.String(32), nullable=False),
        sa.Column("mean_elevation_m", sa.Float(), nullable=True),
        sa.Column("mean_slope_deg", sa.Float(), nullable=True),
        sa.Column("drainage_proximity_m", sa.Float(), nullable=True),
        sa.Column("methodology", sa.Text(), nullable=False),
        sa.Column("limitations", sa.Text(), nullable=False),
        sa.Column("source_data", sa.String(255), nullable=False),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("data_role", sa.String(32), nullable=False, server_default="model_estimate"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_vulnerability_assessments_region_name", "vulnerability_assessments", ["region_name"])
    op.create_index("ix_vulnerability_assessments_incident_id", "vulnerability_assessments", ["incident_id"])
    op.create_index("idx_vulnerability_assessments_geom", "vulnerability_assessments", ["geom"], postgresql_using="gist")

    op.create_table(
        "connectivity_results",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("incident_id", sa.String(64), sa.ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("total_settlements", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("isolated_settlements", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("reachable_hospitals", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("reachable_shelters", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("graph_version", sa.String(64), nullable=False, server_default="graph-v1"),
        sa.Column("algorithm_version", sa.String(64), nullable=False, server_default="nx-dijkstra-v1"),
        sa.Column("details", sa.JSON(), nullable=True),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_connectivity_results_incident_id", "connectivity_results", ["incident_id"])

    op.create_table(
        "rescue_teams",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("incident_id", sa.String(64), sa.ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("team_type", sa.String(64), nullable=False, server_default="NDRF/SDRF"),
        sa.Column("status", sa.String(32), nullable=False, server_default="available"),
        sa.Column("capacity", sa.Integer(), nullable=True),
        sa.Column("current_geom", geoalchemy2.Geometry("POINT", srid=4326, spatial_index=False), nullable=True),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_rescue_teams_incident_id", "rescue_teams", ["incident_id"])
    op.create_index("idx_rescue_teams_current_geom", "rescue_teams", ["current_geom"], postgresql_using="gist")

    op.create_table(
        "rescue_missions",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("incident_id", sa.String(64), sa.ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("target_settlement_id", sa.String(64), nullable=True),
        sa.Column("assigned_team_id", sa.String(64), nullable=True),
        sa.Column("priority_level", sa.String(32), nullable=False, server_default="high"),
        sa.Column("status", sa.String(32), nullable=False, server_default="planned"),
        sa.Column("route_status", sa.String(32), nullable=False, server_default="available"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_rescue_missions_incident_id", "rescue_missions", ["incident_id"])

    op.create_table(
        "rescue_routes",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("incident_id", sa.String(64), sa.ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("mission_id", sa.String(64), nullable=True),
        sa.Column("origin_name", sa.String(255), nullable=False),
        sa.Column("destination_name", sa.String(255), nullable=False),
        sa.Column("route_kind", sa.String(32), nullable=False, server_default="primary"),
        sa.Column("status", sa.String(32), nullable=False, server_default="feasible"),
        sa.Column("geom", geoalchemy2.Geometry("LINESTRING", srid=4326, spatial_index=False), nullable=True),
        sa.Column("distance_km", sa.Float(), nullable=True),
        sa.Column("estimated_time_min", sa.Float(), nullable=True),
        sa.Column("assumptions", sa.Text(), nullable=True),
        sa.Column("algorithm_version", sa.String(64), nullable=False, server_default="nx-dijkstra-v1"),
        sa.Column("graph_version", sa.String(64), nullable=False, server_default="graph-v1"),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_rescue_routes_incident_id", "rescue_routes", ["incident_id"])
    op.create_index("ix_rescue_routes_mission_id", "rescue_routes", ["mission_id"])
    op.create_index("idx_rescue_routes_geom", "rescue_routes", ["geom"], postgresql_using="gist")

    op.create_table(
        "priority_assessments",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("incident_id", sa.String(64), sa.ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("settlement_id", sa.String(64), nullable=False),
        sa.Column("settlement_name", sa.String(255), nullable=False),
        sa.Column("total_score", sa.Float(), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("factor_breakdown", sa.JSON(), nullable=False),
        sa.Column("weights_used", sa.JSON(), nullable=False),
        sa.Column("pipeline_version", sa.String(64), nullable=False, server_default="priority-v1"),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_priority_assessments_incident_id", "priority_assessments", ["incident_id"])
    op.create_index("ix_priority_assessments_settlement_id", "priority_assessments", ["settlement_id"])

    op.create_table(
        "resource_inventories",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("incident_id", sa.String(64), sa.ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("resource_type", sa.String(64), nullable=False),
        sa.Column("unit", sa.String(32), nullable=False, server_default="units"),
        sa.Column("available_quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("allocated_quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("location_name", sa.String(255), nullable=False),
        sa.Column("is_decision_support", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("requires_human_review", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_resource_inventories_incident_id", "resource_inventories", ["incident_id"])

    op.create_table(
        "field_reports",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("incident_id", sa.String(64), sa.ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("team_id", sa.String(64), nullable=True),
        sa.Column("reporter_name", sa.String(128), nullable=False),
        sa.Column("report_type", sa.String(64), nullable=False),
        sa.Column("target_feature_type", sa.String(64), nullable=True),
        sa.Column("target_feature_id", sa.String(64), nullable=True),
        sa.Column("operational_status", sa.String(32), nullable=True),
        sa.Column("geom", geoalchemy2.Geometry("POINT", srid=4326, spatial_index=False), nullable=True),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("verification_status", sa.String(32), nullable=False, server_default="field_confirmed"),
        sa.Column("data_role", sa.String(32), nullable=False, server_default="field_confirmed"),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_field_reports_incident_id", "field_reports", ["incident_id"])
    op.create_index("ix_field_reports_created_at", "field_reports", ["created_at"])
    op.create_index("idx_field_reports_geom", "field_reports", ["geom"], postgresql_using="gist")

    op.create_table(
        "news_items",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("incident_id", sa.String(64), nullable=True),
        sa.Column("headline", sa.String(512), nullable=False),
        sa.Column("hazard_category", sa.String(64), nullable=False),
        sa.Column("location_text", sa.String(255), nullable=True),
        sa.Column("publisher", sa.String(255), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("classification", sa.String(32), nullable=False, server_default="media_report"),
        sa.Column("verification_status", sa.String(32), nullable=False, server_default="unverified"),
        sa.Column("dedup_hash", sa.String(128), nullable=False, unique=True),
        sa.Column("summary", sa.Text(), nullable=True),
    )
    op.create_index("ix_news_items_incident_id", "news_items", ["incident_id"])
    op.create_index("ix_news_items_hazard_category", "news_items", ["hazard_category"])

    op.create_table(
        "official_alerts",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("incident_id", sa.String(64), nullable=True),
        sa.Column("headline", sa.String(512), nullable=False),
        sa.Column("hazard_category", sa.String(64), nullable=False),
        sa.Column("severity", sa.String(64), nullable=True),
        sa.Column("region_text", sa.String(255), nullable=True),
        sa.Column("issuer", sa.String(255), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("verification_status", sa.String(32), nullable=False, server_default="official_verified"),
        sa.Column("dedup_hash", sa.String(128), nullable=False, unique=True),
        sa.Column("raw_payload", sa.JSON(), nullable=True),
    )
    op.create_index("ix_official_alerts_incident_id", "official_alerts", ["incident_id"])
    op.create_index("ix_official_alerts_hazard_category", "official_alerts", ["hazard_category"])

    op.create_table(
        "knowledge_documents",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("category", sa.String(64), nullable=False),
        sa.Column("source_organization", sa.String(255), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("language", sa.String(16), nullable=False, server_default="en"),
        sa.Column("published_year", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_knowledge_documents_category", "knowledge_documents", ["category"])

    op.create_table(
        "knowledge_chunks",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("document_id", sa.String(64), sa.ForeignKey("knowledge_documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
    )
    op.create_index("ix_knowledge_chunks_document_id", "knowledge_chunks", ["document_id"])

    op.create_table(
        "situation_reports",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("incident_id", sa.String(64), sa.ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("report_status", sa.String(32), nullable=False, server_default="DRAFT"),
        sa.Column("report_kind", sa.String(32), nullable=False, server_default="operational"),
        sa.Column("incident_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("content_json", sa.JSON(), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_by", sa.String(128), nullable=True),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_index("ix_situation_reports_incident_id", "situation_reports", ["incident_id"])


def downgrade() -> None:
    tables = [
        "situation_reports",
        "knowledge_chunks",
        "knowledge_documents",
        "official_alerts",
        "news_items",
        "field_reports",
        "resource_inventories",
        "priority_assessments",
        "rescue_routes",
        "rescue_missions",
        "rescue_teams",
        "connectivity_results",
        "vulnerability_assessments",
        "validation_runs",
        "road_segments",
        "population_exposures",
        "settlements",
        "infrastructure_assets",
        "flood_polygons",
        "flood_results",
        "processing_jobs",
        "satellite_scenes",
        "app_notifications",
        "audit_logs",
        "saved_incidents",
        "places",
        "areas_of_interest",
        "incident_sources",
        "disaster_incidents",
    ]
    for tbl in tables:
        op.drop_table(tbl)
