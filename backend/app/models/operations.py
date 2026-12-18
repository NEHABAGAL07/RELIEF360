import uuid
from datetime import datetime
from typing import Optional
from geoalchemy2 import Geometry
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import TSVECTOR, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.incident import JSONB_TYPE, new_id, utcnow

TSVECTOR_TYPE = TSVECTOR().with_variant(Text(), "sqlite")


class ConnectivityResult(Base):
    __tablename__ = "connectivity_results"
    __table_args__ = (
        CheckConstraint("total_settlements >= 0", name="ck_conn_total_stl_nonneg"),
        CheckConstraint("isolated_settlements >= 0", name="ck_conn_iso_stl_nonneg"),
        Index("ix_connectivity_results_inc_computed", "incident_id", "computed_at"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("conn"))
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    total_settlements: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    isolated_settlements: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reachable_hospitals: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reachable_shelters: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    graph_version: Mapped[str] = mapped_column(String(64), nullable=False, default="graph-v1")
    algorithm_version: Mapped[str] = mapped_column(String(64), nullable=False, default="nx-dijkstra-v1")
    details: Mapped[Optional[dict]] = mapped_column(JSONB_TYPE, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class RescueTeam(Base):
    __tablename__ = "rescue_teams"
    __table_args__ = (
        CheckConstraint("capacity IS NULL OR capacity >= 0", name="ck_rescue_teams_capacity_nonneg"),
        CheckConstraint(
            "status IN ('available','deployed','en_route','returning','offline','unavailable')",
            name="ck_rescue_teams_status",
        ),
        Index("ix_rescue_teams_inc_status", "incident_id", "status"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("team"))
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    organization_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    team_type: Mapped[str] = mapped_column(String(64), nullable=False, default="NDRF/SDRF")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="available")
    capacity: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    current_geom: Mapped[Optional[object]] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326, spatial_index=True), nullable=True
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class RescueMission(Base):
    __tablename__ = "rescue_missions"
    __table_args__ = (
        CheckConstraint(
            "priority_level IN ('critical','high','moderate','low')",
            name="ck_rescue_missions_priority",
        ),
        CheckConstraint(
            "status IN ('planned','dispatched','active','rerouted','completed','cancelled')",
            name="ck_rescue_missions_status",
        ),
        Index("ix_rescue_missions_inc_status_pri", "incident_id", "status", "priority_level"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("msn"))
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    target_settlement_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("settlements.id", ondelete="SET NULL"), nullable=True, index=True
    )
    assigned_team_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("rescue_teams.id", ondelete="SET NULL"), nullable=True, index=True
    )
    priority_level: Mapped[str] = mapped_column(String(32), nullable=False, default="high")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="planned")
    route_status: Mapped[str] = mapped_column(String(32), nullable=False, default="available")  # available | rerouted | no_route_available
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class RescueRoute(Base):
    __tablename__ = "rescue_routes"
    __table_args__ = (
        CheckConstraint("distance_km IS NULL OR distance_km >= 0.0", name="ck_rescue_routes_dist_nonneg"),
        CheckConstraint("estimated_time_min IS NULL OR estimated_time_min >= 0.0", name="ck_rescue_routes_time_nonneg"),
        Index("ix_rescue_routes_inc_msn_kind", "incident_id", "mission_id", "route_kind"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("rte"))
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    mission_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("rescue_missions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    origin_name: Mapped[str] = mapped_column(String(255), nullable=False)
    destination_name: Mapped[str] = mapped_column(String(255), nullable=False)
    route_kind: Mapped[str] = mapped_column(String(32), nullable=False, default="primary")  # primary | alternate
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="feasible")  # feasible | blocked | no_route_available
    geom: Mapped[Optional[object]] = mapped_column(
        Geometry(geometry_type="LINESTRING", srid=4326, spatial_index=True), nullable=True
    )
    distance_km: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    estimated_time_min: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    assumptions: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    algorithm_version: Mapped[str] = mapped_column(String(64), nullable=False, default="nx-dijkstra-v1")
    graph_version: Mapped[str] = mapped_column(String(64), nullable=False, default="graph-v1")
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class PriorityAssessment(Base):
    __tablename__ = "priority_assessments"
    __table_args__ = (
        CheckConstraint("rank >= 1", name="ck_priority_assessments_rank_pos"),
        Index("ix_priority_assessments_inc_rank", "incident_id", "rank"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("pri"))
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    settlement_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("settlements.id", ondelete="CASCADE"), nullable=False, index=True
    )
    settlement_name: Mapped[str] = mapped_column(String(255), nullable=False)
    total_score: Mapped[float] = mapped_column(Float, nullable=False)
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    factor_breakdown: Mapped[dict] = mapped_column(JSONB_TYPE, nullable=False)
    weights_used: Mapped[dict] = mapped_column(JSONB_TYPE, nullable=False)
    pipeline_version: Mapped[str] = mapped_column(String(64), nullable=False, default="priority-v1")
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class ResourceInventory(Base):
    __tablename__ = "resource_inventories"
    __table_args__ = (
        UniqueConstraint("incident_id", "resource_type", "location_name", name="uq_resource_inc_type_loc"),
        CheckConstraint("available_quantity >= 0", name="ck_resource_available_nonneg"),
        CheckConstraint("allocated_quantity >= 0", name="ck_resource_allocated_nonneg"),
        CheckConstraint("allocated_quantity <= available_quantity", name="ck_resource_allocated_le_available"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("res"))
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False)  # boats | medical_kits | food_packs | helicopters | ambulances
    unit: Mapped[str] = mapped_column(String(32), nullable=False, default="units")
    available_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    allocated_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    location_name: Mapped[str] = mapped_column(String(255), nullable=False)
    is_decision_support: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    requires_human_review: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class ResourceAllocation(Base):
    """Normalized allocation ledger backing atomic inventory deductions and distribution tracking."""

    __tablename__ = "resource_allocations"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_resource_allocations_qty_pos"),
        CheckConstraint(
            "status IN ('reserved','dispatched','delivered','returned','cancelled')",
            name="ck_resource_allocations_status",
        ),
        Index("ix_resource_allocations_inc_time", "incident_id", "allocated_at"),
        Index("ix_resource_allocations_res_status", "resource_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    resource_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("resource_inventories.id", ondelete="CASCADE"), nullable=False
    )
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False
    )
    mission_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("rescue_missions.id", ondelete="SET NULL"), nullable=True
    )
    target_settlement_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("settlements.id", ondelete="SET NULL"), nullable=True
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="reserved")
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    allocated_by: Mapped[str] = mapped_column(String(128), nullable=False, default="operator")
    allocated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class FieldReport(Base):
    __tablename__ = "field_reports"
    __table_args__ = (
        Index("ix_field_reports_inc_created", "incident_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("frp"))
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    team_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("rescue_teams.id", ondelete="SET NULL"), nullable=True, index=True
    )
    reporter_name: Mapped[str] = mapped_column(String(128), nullable=False)
    report_type: Mapped[str] = mapped_column(String(64), nullable=False)  # road_blocked | bridge_destroyed | building_damage | rescue_needed | shelter_status
    target_feature_type: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    target_feature_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    operational_status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    geom: Mapped[Optional[object]] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326, spatial_index=True), nullable=True
    )
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    attachments: Mapped[Optional[list]] = mapped_column(JSONB_TYPE, nullable=True)
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="field_confirmed")
    data_role: Mapped[str] = mapped_column(String(32), nullable=False, default="field_confirmed")
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)


class EvacuationRequest(Base):
    """Privacy-preserving affected-population assistance & evacuation request record."""

    __tablename__ = "evacuation_requests"
    __table_args__ = (
        CheckConstraint("headcount > 0", name="ck_evac_headcount_pos"),
        CheckConstraint(
            "vulnerable_count >= 0 AND vulnerable_count <= headcount",
            name="ck_evac_vulnerable_bounds",
        ),
        CheckConstraint(
            "priority_level IN ('critical','high','moderate','low')",
            name="ck_evac_priority",
        ),
        CheckConstraint(
            "status IN ('requested','triaged','assigned','evacuated','cancelled')",
            name="ck_evac_status",
        ),
        Index("ix_evacuation_requests_inc_status_pri", "incident_id", "status", "priority_level"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False
    )
    settlement_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("settlements.id", ondelete="SET NULL"), nullable=True
    )
    shelter_asset_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("infrastructure_assets.id", ondelete="SET NULL"), nullable=True
    )
    mission_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("rescue_missions.id", ondelete="SET NULL"), nullable=True
    )
    headcount: Mapped[int] = mapped_column(Integer, nullable=False)
    vulnerable_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    vulnerability_tags: Mapped[Optional[list]] = mapped_column(JSONB_TYPE, nullable=True)
    masked_contact: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    contact_hash: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    priority_level: Mapped[str] = mapped_column(String(32), nullable=False, default="high")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="requested")
    geom: Mapped[Optional[object]] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326, spatial_index=True), nullable=True
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class NewsItem(Base):
    __tablename__ = "news_items"
    __table_args__ = (
        Index("ix_news_items_hazard_retrieved", "hazard_category", "retrieved_at"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("news"))
    incident_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    headline: Mapped[str] = mapped_column(String(512), nullable=False)
    hazard_category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    location_text: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    publisher: Mapped[str] = mapped_column(String(255), nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    classification: Mapped[str] = mapped_column(String(32), nullable=False, default="media_report")
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="unverified")
    dedup_hash: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class OfficialAlert(Base):
    __tablename__ = "official_alerts"
    __table_args__ = (
        Index("ix_official_alerts_hazard_retrieved", "hazard_category", "retrieved_at"),
        Index("ix_official_alerts_issued_at", "issued_at"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("alt"))
    incident_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    headline: Mapped[str] = mapped_column(String(512), nullable=False)
    hazard_category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    severity: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    region_text: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    issuer: Mapped[str] = mapped_column(String(255), nullable=False)
    source_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    issued_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="official_verified")
    dedup_hash: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    external_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    geom: Mapped[Optional[object]] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326, spatial_index=True), nullable=True
    )
    raw_payload: Mapped[Optional[dict]] = mapped_column(JSONB_TYPE, nullable=True)


class ProviderSyncStatus(Base):
    __tablename__ = "provider_sync_statuses"
    __table_args__ = (
        CheckConstraint("records_fetched >= 0", name="ck_provider_sync_fetched_nonneg"),
        CheckConstraint("records_inserted >= 0", name="ck_provider_sync_inserted_nonneg"),
    )

    provider_name: Mapped[str] = mapped_column(String(64), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(128), nullable=False)
    feed_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="not_configured")
    last_attempt_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_success_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    records_fetched: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    records_inserted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class KnowledgeDocument(Base):
    __tablename__ = "knowledge_documents"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("kdoc"))
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source_organization: Mapped[str] = mapped_column(String(255), nullable=False)
    source_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    published_year: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"
    __table_args__ = (
        UniqueConstraint("document_id", "chunk_index", name="uq_knowledge_chunk_doc_idx"),
        Index("ix_knowledge_chunks_search_vector", "search_vector", postgresql_using="gin"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("kchk"))
    document_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("knowledge_documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSONB_TYPE, nullable=True)
    search_vector: Mapped[Optional[str]] = mapped_column(
        TSVECTOR_TYPE,
        Computed("to_tsvector('english', content)", persisted=True),
        nullable=True,
    )


class SituationReport(Base):
    __tablename__ = "situation_reports"
    __table_args__ = (
        CheckConstraint("report_status IN ('DRAFT','REVIEWED','SNAPSHOT')", name="ck_sitrep_status"),
        Index("ix_situation_reports_inc_gen", "incident_id", "generated_at"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("rpt"))
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    report_status: Mapped[str] = mapped_column(String(32), nullable=False, default="DRAFT")  # DRAFT | REVIEWED
    report_kind: Mapped[str] = mapped_column(String(32), nullable=False, default="operational")  # operational | historical_reconstruction | demo
    incident_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    content_json: Mapped[dict] = mapped_column(JSONB_TYPE, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    reviewed_by: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    reviewed_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class CopilotConversation(Base):
    __tablename__ = "copilot_conversations"
    __table_args__ = (
        Index("ix_copilot_conversations_owner_updated", "owner_key", "updated_at"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("conv"))
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    owner_key: Mapped[str] = mapped_column(String(128), nullable=False, default="operator", index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False, default="Operational Session")
    incident_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    active_settlement_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("settlements.id", ondelete="SET NULL"), nullable=True
    )
    context_json: Mapped[dict] = mapped_column(JSONB_TYPE, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class CopilotMessage(Base):
    __tablename__ = "copilot_messages"
    __table_args__ = (
        Index("ix_copilot_messages_conv_created", "conversation_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("cmsg"))
    conversation_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("copilot_conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(32), nullable=False)  # user | assistant
    content: Mapped[str] = mapped_column(Text, nullable=False)
    tool_calls_json: Mapped[Optional[list]] = mapped_column(JSONB_TYPE, nullable=True)
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSONB_TYPE, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)


class CopilotActionProposal(Base):
    __tablename__ = "copilot_action_proposals"
    __table_args__ = (
        Index(
            "ix_copilot_proposals_pending",
            "owner_key",
            "incident_id",
            "created_at",
            postgresql_where=text("status = 'pending_approval'"),
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("act"))
    conversation_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("copilot_conversations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    owner_key: Mapped[str] = mapped_column(String(128), nullable=False, default="operator", index=True)
    risk_tier: Mapped[str] = mapped_column(String(32), nullable=False, default="critical")  # read_only | low_risk | critical
    action_type: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    target_location: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    resources_involved: Mapped[Optional[list]] = mapped_column(JSONB_TYPE, nullable=True)
    expected_impact: Mapped[str] = mapped_column(Text, nullable=False)
    warnings: Mapped[Optional[list]] = mapped_column(JSONB_TYPE, nullable=True)
    payload_json: Mapped[dict] = mapped_column(JSONB_TYPE, nullable=False, default=dict)
    requires_approval: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending_approval", index=True)
    execution_result_json: Mapped[Optional[dict]] = mapped_column(JSONB_TYPE, nullable=True)
    decided_by: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
