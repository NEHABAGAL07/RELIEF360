from datetime import datetime
from typing import Optional
from geoalchemy2 import Geometry
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.incident import new_id, utcnow


class ConnectivityResult(Base):
    __tablename__ = "connectivity_results"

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
    details: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class RescueTeam(Base):
    __tablename__ = "rescue_teams"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("team"))
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    team_type: Mapped[str] = mapped_column(String(64), nullable=False, default="NDRF/SDRF")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="available")
    capacity: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    current_geom: Mapped[Optional[object]] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326, spatial_index=True), nullable=True
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class RescueMission(Base):
    __tablename__ = "rescue_missions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("msn"))
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    target_settlement_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    assigned_team_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    priority_level: Mapped[str] = mapped_column(String(32), nullable=False, default="high")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="planned")
    route_status: Mapped[str] = mapped_column(String(32), nullable=False, default="available")  # available | rerouted | no_route_available
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class RescueRoute(Base):
    __tablename__ = "rescue_routes"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("rte"))
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    mission_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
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

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("pri"))
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    settlement_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    settlement_name: Mapped[str] = mapped_column(String(255), nullable=False)
    total_score: Mapped[float] = mapped_column(Float, nullable=False)
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    factor_breakdown: Mapped[dict] = mapped_column(JSON, nullable=False)
    weights_used: Mapped[dict] = mapped_column(JSON, nullable=False)
    pipeline_version: Mapped[str] = mapped_column(String(64), nullable=False, default="priority-v1")
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class ResourceInventory(Base):
    __tablename__ = "resource_inventories"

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
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class FieldReport(Base):
    __tablename__ = "field_reports"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("frp"))
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    team_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    reporter_name: Mapped[str] = mapped_column(String(128), nullable=False)
    report_type: Mapped[str] = mapped_column(String(64), nullable=False)  # road_blocked | bridge_destroyed | building_damage | rescue_needed | shelter_status
    target_feature_type: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    target_feature_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    operational_status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    geom: Mapped[Optional[object]] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326, spatial_index=True), nullable=True
    )
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    attachments: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="field_confirmed")
    data_role: Mapped[str] = mapped_column(String(32), nullable=False, default="field_confirmed")
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)


class NewsItem(Base):
    __tablename__ = "news_items"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("news"))
    incident_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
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

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("alt"))
    incident_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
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
    raw_payload: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)


class ProviderSyncStatus(Base):
    __tablename__ = "provider_sync_statuses"

    provider_name: Mapped[str] = mapped_column(String(64), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(128), nullable=False)
    feed_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="not_configured")
    last_attempt_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_success_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    records_fetched: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    records_inserted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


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


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("kchk"))
    document_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("knowledge_documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)


class SituationReport(Base):
    __tablename__ = "situation_reports"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("rpt"))
    incident_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    report_status: Mapped[str] = mapped_column(String(32), nullable=False, default="DRAFT")  # DRAFT | REVIEWED
    report_kind: Mapped[str] = mapped_column(String(32), nullable=False, default="operational")  # operational | historical_reconstruction | demo
    incident_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    content_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    reviewed_by: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class CopilotConversation(Base):
    __tablename__ = "copilot_conversations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("conv"))
    owner_key: Mapped[str] = mapped_column(String(128), nullable=False, default="operator", index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False, default="Operational Session")
    incident_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("disaster_incidents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    active_settlement_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    context_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class CopilotMessage(Base):
    __tablename__ = "copilot_messages"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("cmsg"))
    conversation_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("copilot_conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(32), nullable=False)  # user | assistant
    content: Mapped[str] = mapped_column(Text, nullable=False)
    tool_calls_json: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)


class CopilotActionProposal(Base):
    __tablename__ = "copilot_action_proposals"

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
    resources_involved: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    expected_impact: Mapped[str] = mapped_column(Text, nullable=False)
    warnings: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    payload_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    requires_approval: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending_approval", index=True)
    execution_result_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    decided_by: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
