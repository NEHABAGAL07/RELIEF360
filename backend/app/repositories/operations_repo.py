"""Operations, logistics, atomic inventory, shelters, evacuation, and watch-feed repository."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence

from sqlalchemy import asc, desc, select, update
from sqlalchemy.orm import Session

from app.models.geospatial import InfrastructureAsset
from app.models.incident import new_id
from app.models.operations import (
    ConnectivityResult,
    EvacuationRequest,
    FieldReport,
    NewsItem,
    OfficialAlert,
    PriorityAssessment,
    ProviderSyncStatus,
    RescueMission,
    RescueRoute,
    RescueTeam,
    ResourceAllocation,
    ResourceInventory,
    ShelterStatus,
    SituationReport,
)
from app.repositories.base import BaseRepository, is_postgresql_session


class OperationsRepository(BaseRepository[RescueMission]):
    """Data access layer for rescue operations, resources, shelters, evacuations, and alerts."""

    model = RescueMission

    def __init__(self, db: Session) -> None:
        super().__init__(db)

    # --- Resource Inventory & Atomic Allocations ---
    def list_resources(self, incident_id: str) -> List[ResourceInventory]:
        stmt = (
            select(ResourceInventory)
            .where(ResourceInventory.incident_id == incident_id)
            .order_by(asc(ResourceInventory.resource_type), asc(ResourceInventory.id))
        )
        return list(self.db.execute(stmt).scalars().all())

    def find_resource_by_key(
        self, incident_id: str, resource_type: str, location_name: str
    ) -> Optional[ResourceInventory]:
        stmt = select(ResourceInventory).where(
            ResourceInventory.incident_id == incident_id,
            ResourceInventory.resource_type == resource_type,
            ResourceInventory.location_name == location_name,
        )
        return self.db.execute(stmt).scalars().first()

    def allocate_resource_atomic(
        self,
        *,
        incident_id: str,
        resource_id: str,
        quantity: int,
        allocated_by: str,
        target_settlement_id: Optional[str] = None,
        mission_id: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> tuple[ResourceInventory, ResourceAllocation]:
        """
        Atomically reserve ``quantity`` units of a ResourceInventory item and insert
        an accompanying ResourceAllocation ledger record.

        On PostgreSQL, issues an atomic conditional ``UPDATE ... WHERE (available - allocated) >= qty``
        with ``RETURNING`` so concurrent operators can never over-allocate stock.
        """
        if quantity <= 0:
            raise ValueError("Allocation quantity must be positive.")

        now = datetime.now(timezone.utc)
        rec: Optional[ResourceInventory] = None

        if is_postgresql_session(self.db):
            # First confirm existence in this incident for crisp error distinction
            exists_rec = self.db.get(ResourceInventory, resource_id)
            if not exists_rec or exists_rec.incident_id != incident_id:
                raise ValueError("Resource inventory record not found.")

            upd = (
                update(ResourceInventory)
                .where(
                    ResourceInventory.id == resource_id,
                    ResourceInventory.incident_id == incident_id,
                    (ResourceInventory.available_quantity - ResourceInventory.allocated_quantity) >= quantity,
                )
                .values(
                    allocated_quantity=ResourceInventory.allocated_quantity + quantity,
                    updated_at=now,
                )
                .returning(ResourceInventory)
            )
            rec = self.db.execute(upd).scalars().first()
            if rec is None:
                self.db.refresh(exists_rec)
                rem = max(0, exists_rec.available_quantity - exists_rec.allocated_quantity)
                raise ValueError(
                    f"Insufficient unallocated inventory ({rem} {exists_rec.unit} remaining)."
                )
        else:
            rec = self.db.get(ResourceInventory, resource_id)
            if not rec or rec.incident_id != incident_id:
                raise ValueError("Resource inventory record not found.")
            rem = max(0, rec.available_quantity - rec.allocated_quantity)
            if quantity > rem:
                raise ValueError(f"Insufficient unallocated inventory ({rem} {rec.unit} remaining).")
            rec.allocated_quantity += quantity
            rec.updated_at = now

        alloc = ResourceAllocation(
            id=new_id("ral"),
            resource_id=rec.id,
            incident_id=incident_id,
            target_settlement_id=target_settlement_id,
            mission_id=mission_id,
            quantity=quantity,
            allocated_by=allocated_by,
            status="allocated",
            notes=notes,
            allocated_at=now,
        )
        self.db.add(alloc)
        return rec, alloc

    def list_resource_allocations(
        self, incident_id: str, status: Optional[str] = None, limit: int = 100
    ) -> List[ResourceAllocation]:
        stmt = (
            select(ResourceAllocation)
            .where(ResourceAllocation.incident_id == incident_id)
            .order_by(desc(ResourceAllocation.allocated_at))
            .limit(limit)
        )
        if status:
            stmt = stmt.where(ResourceAllocation.status == status)
        return list(self.db.execute(stmt).scalars().all())

    # --- Shelters ---
    def upsert_shelter_status(
        self,
        *,
        incident_id: str,
        asset_id: str,
        capacity: Optional[int] = None,
        current_occupancy: int = 0,
        status: str = "open",
        water_available: Optional[bool] = None,
        medical_aid_available: Optional[bool] = None,
        power_backup: Optional[bool] = None,
        updated_by: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> ShelterStatus:
        asset = self.db.get(InfrastructureAsset, asset_id)
        if not asset or asset.incident_id != incident_id:
            raise ValueError("Shelter infrastructure asset not found for this incident.")

        now = datetime.now(timezone.utc)
        existing = self.db.execute(
            select(ShelterStatus).where(ShelterStatus.asset_id == asset_id)
        ).scalars().first()
        if existing:
            if capacity is not None:
                existing.capacity = capacity
            existing.current_occupancy = current_occupancy
            existing.status = status
            if water_available is not None:
                existing.water_available = water_available
            if medical_aid_available is not None:
                existing.medical_aid_available = medical_aid_available
            if power_backup is not None:
                existing.power_backup = power_backup
            existing.updated_by = updated_by
            existing.notes = notes
            existing.updated_at = now
            return existing

        ss = ShelterStatus(
            id=new_id("shl"),
            asset_id=asset_id,
            incident_id=incident_id,
            capacity=capacity,
            current_occupancy=current_occupancy,
            status=status,
            water_available=water_available,
            medical_aid_available=medical_aid_available,
            power_backup=power_backup,
            updated_by=updated_by,
            notes=notes,
            updated_at=now,
        )
        self.db.add(ss)
        return ss

    def list_shelter_statuses(self, incident_id: str) -> List[ShelterStatus]:
        stmt = (
            select(ShelterStatus)
            .where(ShelterStatus.incident_id == incident_id)
            .order_by(desc(ShelterStatus.updated_at))
        )
        return list(self.db.execute(stmt).scalars().all())

    # --- Evacuation Requests ---
    def create_evacuation_request(
        self,
        *,
        incident_id: str,
        people_count: int = 1,
        vulnerable_count: int = 0,
        medical_urgency: str = "medium",
        settlement_id: Optional[str] = None,
        requester_name: Optional[str] = None,
        contact_info: Optional[str] = None,
        geom: Any = None,
        notes: Optional[str] = None,
        is_demo: bool = False,
    ) -> EvacuationRequest:
        req = EvacuationRequest(
            id=new_id("evc"),
            incident_id=incident_id,
            settlement_id=settlement_id,
            requester_name=requester_name,
            contact_info=contact_info,
            people_count=people_count,
            vulnerable_count=vulnerable_count,
            medical_urgency=medical_urgency,
            status="pending",
            geom=geom,
            notes=notes,
            is_demo=is_demo,
        )
        self.db.add(req)
        return req

    def list_evacuation_requests(
        self, incident_id: str, status: Optional[str] = None, limit: int = 100
    ) -> List[EvacuationRequest]:
        stmt = (
            select(EvacuationRequest)
            .where(EvacuationRequest.incident_id == incident_id)
            .order_by(desc(EvacuationRequest.created_at))
            .limit(limit)
        )
        if status:
            stmt = stmt.where(EvacuationRequest.status == status)
        return list(self.db.execute(stmt).scalars().all())

    # --- Alerts, Sync & News ---
    def get_existing_alert_hashes(self, candidate_hashes: Sequence[str]) -> set[str]:
        """Batch-check only candidate dedup hashes instead of loading the entire OfficialAlert table."""
        if not candidate_hashes:
            return set()
        rows = self.db.execute(
            select(OfficialAlert.dedup_hash).where(OfficialAlert.dedup_hash.in_(list(candidate_hashes)))
        ).all()
        return {r[0] for r in rows}

    def list_official_alerts(
        self,
        *,
        hazard: Optional[str] = None,
        severity: Optional[str] = None,
        incident_id: Optional[str] = None,
        limit: int = 50,
    ) -> List[OfficialAlert]:
        stmt = select(OfficialAlert).order_by(
            desc(OfficialAlert.issued_at), desc(OfficialAlert.retrieved_at)
        )
        if hazard:
            stmt = stmt.where(OfficialAlert.hazard_category == hazard)
        if severity:
            stmt = stmt.where(OfficialAlert.severity == severity)
        if incident_id:
            stmt = stmt.where(OfficialAlert.incident_id == incident_id)
        return list(self.db.execute(stmt.limit(limit)).scalars().all())

    def list_news_items(
        self,
        *,
        hazard: Optional[str] = None,
        incident_id: Optional[str] = None,
        limit: int = 50,
    ) -> List[NewsItem]:
        stmt = select(NewsItem).order_by(desc(NewsItem.published_at), desc(NewsItem.retrieved_at))
        if hazard:
            stmt = stmt.where(NewsItem.hazard_category == hazard)
        if incident_id:
            stmt = stmt.where(NewsItem.incident_id == incident_id)
        return list(self.db.execute(stmt.limit(limit)).scalars().all())

    # --- Teams, Missions, Routes, Reports & Connectivity ---
    def list_teams(self, incident_id: str) -> List[RescueTeam]:
        return list(
            self.db.execute(select(RescueTeam).where(RescueTeam.incident_id == incident_id))
            .scalars()
            .all()
        )

    def list_missions(self, incident_id: str) -> List[RescueMission]:
        return list(
            self.db.execute(
                select(RescueMission)
                .where(RescueMission.incident_id == incident_id)
                .order_by(desc(RescueMission.updated_at))
            )
            .scalars()
            .all()
        )

    def list_routes(self, incident_id: str) -> List[RescueRoute]:
        return list(
            self.db.execute(
                select(RescueRoute)
                .where(RescueRoute.incident_id == incident_id)
                .order_by(desc(RescueRoute.created_at))
            )
            .scalars()
            .all()
        )

    def list_field_reports(self, incident_id: str, limit: int = 100) -> List[FieldReport]:
        return list(
            self.db.execute(
                select(FieldReport)
                .where(FieldReport.incident_id == incident_id)
                .order_by(desc(FieldReport.created_at))
                .limit(limit)
            )
            .scalars()
            .all()
        )

    def list_situation_reports(self, incident_id: str) -> List[SituationReport]:
        return list(
            self.db.execute(
                select(SituationReport)
                .where(SituationReport.incident_id == incident_id)
                .order_by(desc(SituationReport.generated_at))
            )
            .scalars()
            .all()
        )

    def get_latest_connectivity(self, incident_id: str) -> Optional[ConnectivityResult]:
        return self.db.execute(
            select(ConnectivityResult)
            .where(ConnectivityResult.incident_id == incident_id)
            .order_by(desc(ConnectivityResult.computed_at))
            .limit(1)
        ).scalars().first()
