from datetime import datetime, timezone
from typing import Any, Dict, Optional
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.geospatial import InfrastructureAsset, SatelliteScene
from app.models.incident import AuditLog
from app.models.operations import FieldReport, OfficialAlert, RescueMission
from app.services.command_center.common import format_location, load_scoped_incidents, to_utc
from app.services.geometry_utils import geom_to_centroid_lonlat


def get_activity_feed(
    db: Session,
    include_demo: bool = True,
    incident_id: Optional[str] = None,
    limit: int = 50,
) -> Dict[str, Any]:
    """Build real deduplicated activity timeline strictly from PostgreSQL records."""
    now = datetime.now(timezone.utc)
    incidents = load_scoped_incidents(db, include_demo=include_demo, incident_id=incident_id, active_only=False)
    inc_by_id = {i.id: i for i in incidents}
    target_ids = list(inc_by_id.keys())

    events_by_id: Dict[str, Dict[str, Any]] = {}

    def _add_event(ev: Dict[str, Any]) -> None:
        if ev["id"] not in events_by_id:
            events_by_id[ev["id"]] = ev

    for inc in incidents:
        loc = format_location(inc.state, inc.district, inc.place_names, inc.country)
        coords = geom_to_centroid_lonlat(inc.centroid_geom)
        src = inc.sources[0].source_organization if inc.sources else "RESQ-X Registry"
        ver = (
            inc.sources[0].official_verification_status
            if inc.sources
            else ("demo" if inc.is_demo else "unverified")
        )
        is_resolved = (inc.status or "").lower() in ("resolved", "closed", "archived")
        _add_event({
            "id": f"inc_evt_{inc.id}_{inc.version}",
            "activity_type": "incident_resolved" if is_resolved else "disaster_reported",
            "description": (
                f"Incident resolved/archived: {inc.name}"
                if is_resolved
                else f"Disaster reported ({inc.hazard_type}): {inc.name}"
            ),
            "timestamp": to_utc(inc.updated_at if is_resolved else (inc.start_date or inc.created_at)) or now,
            "location": loc,
            "category": inc.hazard_type,
            "severity": (inc.severity or "moderate").lower(),
            "source": src,
            "verification_status": ver,
            "incident_id": inc.id,
            "coordinates": coords,
            "is_demo": inc.is_demo,
        })

    # Official alerts
    alt_stmt = select(OfficialAlert).order_by(desc(OfficialAlert.retrieved_at)).limit(25)
    if incident_id:
        alt_stmt = alt_stmt.where(OfficialAlert.incident_id == incident_id)
    for alt in db.execute(alt_stmt).scalars().all():
        inc = inc_by_id.get(alt.incident_id) if alt.incident_id else None
        _add_event({
            "id": f"alt_evt_{alt.id}",
            "activity_type": "alert_created",
            "description": alt.headline,
            "timestamp": to_utc(alt.issued_at or alt.retrieved_at) or now,
            "location": alt.region_text or (format_location(inc.state, inc.district) if inc else "India"),
            "category": alt.hazard_category,
            "severity": (alt.severity or "high").lower(),
            "source": alt.issuer,
            "verification_status": alt.verification_status,
            "incident_id": alt.incident_id,
            "coordinates": geom_to_centroid_lonlat(inc.centroid_geom) if inc else None,
            "is_demo": False,
        })

    if target_ids or not incident_id:
        # Field reports
        fr_stmt = select(FieldReport).order_by(desc(FieldReport.created_at)).limit(25)
        if target_ids:
            fr_stmt = fr_stmt.where(FieldReport.incident_id.in_(target_ids))
        if not include_demo:
            fr_stmt = fr_stmt.where(FieldReport.is_demo.is_(False))
        for fr in db.execute(fr_stmt).scalars().all():
            inc = inc_by_id.get(fr.incident_id)
            _add_event({
                "id": f"frp_evt_{fr.id}",
                "activity_type": "field_report_received",
                "description": f"{fr.reporter_name}: {fr.summary}",
                "timestamp": to_utc(fr.created_at) or now,
                "location": format_location(inc.state, inc.district) if inc else "Field Site",
                "category": fr.report_type,
                "severity": "critical" if fr.operational_status in ("blocked", "destroyed") else "high",
                "source": fr.reporter_name,
                "verification_status": fr.verification_status,
                "incident_id": fr.incident_id,
                "coordinates": geom_to_centroid_lonlat(fr.geom) or (geom_to_centroid_lonlat(inc.centroid_geom) if inc else None),
                "is_demo": fr.is_demo,
            })

        # Rescue missions
        msn_stmt = select(RescueMission).order_by(desc(RescueMission.updated_at)).limit(25)
        if target_ids:
            msn_stmt = msn_stmt.where(RescueMission.incident_id.in_(target_ids))
        if not include_demo:
            msn_stmt = msn_stmt.where(RescueMission.is_demo.is_(False))
        for msn in db.execute(msn_stmt).scalars().all():
            inc = inc_by_id.get(msn.incident_id)
            is_done = (msn.status or "").lower() == "completed"
            _add_event({
                "id": f"msn_evt_{msn.id}_{msn.status}",
                "activity_type": "rescue_completed" if is_done else "rescue_started",
                "description": (
                    f"Rescue operation completed: {msn.title}"
                    if is_done
                    else f"Rescue operation ({msn.status}): {msn.title}"
                ),
                "timestamp": to_utc(msn.updated_at or msn.created_at) or now,
                "location": format_location(inc.state, inc.district) if inc else "Operations Sector",
                "category": "rescue_operations",
                "severity": (msn.priority_level or "high").lower(),
                "source": "RESQ-X Rescue Operations",
                "verification_status": "demo" if msn.is_demo else "official_verified",
                "incident_id": msn.incident_id,
                "coordinates": geom_to_centroid_lonlat(inc.centroid_geom) if inc else None,
                "is_demo": msn.is_demo,
            })

        # Satellite scenes
        scn_stmt = select(SatelliteScene).order_by(desc(SatelliteScene.acquisition_time)).limit(20)
        if target_ids:
            scn_stmt = scn_stmt.where(SatelliteScene.incident_id.in_(target_ids))
        if not include_demo:
            scn_stmt = scn_stmt.where(SatelliteScene.is_demo.is_(False))
        for scn in db.execute(scn_stmt).scalars().all():
            inc = inc_by_id.get(scn.incident_id)
            _add_event({
                "id": f"scn_evt_{scn.id}",
                "activity_type": "satellite_updated",
                "description": f"{scn.sensor} ({(scn.role or 'pass').replace('_', ' ')}) scene recorded: {scn.scene_id}",
                "timestamp": to_utc(scn.acquisition_time or scn.created_at) or now,
                "location": format_location(inc.state, inc.district) if inc else "India AOI",
                "category": "satellite",
                "severity": "info",
                "source": scn.provider,
                "verification_status": "demo" if scn.is_demo else "satellite_observed",
                "incident_id": scn.incident_id,
                "coordinates": geom_to_centroid_lonlat(inc.centroid_geom) if inc else None,
                "is_demo": scn.is_demo,
            })

        # Active shelters
        shl_stmt = (
            select(InfrastructureAsset)
            .where(
                InfrastructureAsset.asset_type == "shelter",
                InfrastructureAsset.operational_status == "open",
            )
            .order_by(desc(InfrastructureAsset.created_at))
            .limit(15)
        )
        if target_ids:
            shl_stmt = shl_stmt.where(InfrastructureAsset.incident_id.in_(target_ids))
        if not include_demo:
            shl_stmt = shl_stmt.where(InfrastructureAsset.is_demo.is_(False))
        for shl in db.execute(shl_stmt).scalars().all():
            inc = inc_by_id.get(shl.incident_id)
            _add_event({
                "id": f"shl_evt_{shl.id}",
                "activity_type": "shelter_activated",
                "description": f"Relief shelter operational: {shl.name}",
                "timestamp": to_utc(shl.created_at) or now,
                "location": format_location(inc.state, inc.district) if inc else "Relief Sector",
                "category": "shelter",
                "severity": "info",
                "source": shl.source_data,
                "verification_status": "demo" if shl.is_demo else "field_confirmed",
                "incident_id": shl.incident_id,
                "coordinates": geom_to_centroid_lonlat(shl.geom),
                "is_demo": shl.is_demo,
            })

        # Audit logs (severity changes, reroutes, updates)
        aud_stmt = select(AuditLog).order_by(desc(AuditLog.created_at)).limit(25)
        if target_ids:
            aud_stmt = aud_stmt.where(AuditLog.incident_id.in_(target_ids))
        for aud in db.execute(aud_stmt).scalars().all():
            inc = inc_by_id.get(aud.incident_id) if aud.incident_id else None
            if not include_demo and inc and inc.is_demo:
                continue
            act_lower = aud.action.lower()
            if "severity" in act_lower:
                atype = "severity_changed"
            elif "resolved" in act_lower:
                atype = "incident_resolved"
            elif "mission" in act_lower:
                atype = "rescue_started"
            elif "field_report" in act_lower:
                atype = "field_report_received"
            elif "incident_created" in act_lower:
                atype = "disaster_reported"
            else:
                atype = "alert_created" if "alert" in act_lower else "severity_changed"
            _add_event({
                "id": f"aud_evt_{aud.id}",
                "activity_type": atype,
                "description": f"{aud.action.replace('_', ' ').title()} ({aud.entity_type})",
                "timestamp": to_utc(aud.created_at) or now,
                "location": format_location(inc.state, inc.district) if inc else "RESQ-X Platform",
                "category": aud.entity_type,
                "severity": "moderate",
                "source": f"AuditLog ({aud.actor_role})",
                "verification_status": "demo" if (inc and inc.is_demo) else "official_verified",
                "incident_id": aud.incident_id,
                "coordinates": geom_to_centroid_lonlat(inc.centroid_geom) if inc else None,
                "is_demo": inc.is_demo if inc else False,
            })

    events = sorted(events_by_id.values(), key=lambda e: e["timestamp"], reverse=True)[:limit]
    return {
        "generated_at": now,
        "total": len(events),
        "events": events,
    }
