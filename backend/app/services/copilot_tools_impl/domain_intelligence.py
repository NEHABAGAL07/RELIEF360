import hashlib
import re
from typing import Any, Dict, List, Optional
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.geospatial import InfrastructureAsset, RoadSegment, Settlement
from app.models.incident import AuditLog, DisasterIncident
from app.services import (
    field_report_service,
    flood_analysis_service,
    mission_service,
    preparedness_service,
    priority_service,
    resource_service,
    route_service,
    watch_service,
)
from app.services.copilot_tools_impl.common import now_iso


def analyze_predictive_risk(db: Session, incident_id: str) -> Dict[str, Any]:
    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        return {"status": "unavailable", "items": [], "limitations": ["Incident not found."]}

    flood_prog = flood_analysis_service.get_flood_progression(db, incident_id) or {}
    steps = flood_prog.get("progression", [])
    vulns = preparedness_service.list_vulnerability_assessments(db, incident_id=incident_id)
    stls = db.execute(select(Settlement).where(Settlement.incident_id == incident_id)).scalars().all()
    roads = db.execute(select(RoadSegment).where(RoadSegment.incident_id == incident_id)).scalars().all()
    alerts = watch_service.list_official_alerts(db, incident_id=incident_id, limit=5)

    flood_growing = False
    if len(steps) >= 2 and steps[-1].get("total_area_km2") is not None and steps[-2].get("total_area_km2") is not None:
        flood_growing = float(steps[-1]["total_area_km2"]) > float(steps[-2]["total_area_km2"])

    high_vuln_count = sum(1 for v in vulns if v.get("susceptibility_level") == "high")
    blocked_cnt = sum(1 for r in roads if r.operational_status in ("blocked", "destroyed"))

    settlement_risks = []
    for s in stls:
        factors = []
        score = 15.0
        if s.exposure_status == "potentially_exposed":
            score += 30.0
            factors.append("inside mapped flood polygon")
        if s.isolation_status == "isolated":
            score += 30.0
            factors.append("cut off from road/hospital network")
        if flood_growing:
            score += 12.0
            factors.append("expanding flood extent across observations")
        if high_vuln_count > 0:
            score += 8.0
            factors.append("low-lying/high terrain susceptibility zone nearby")
        if alerts:
            score += 5.0
            factors.append(f"{len(alerts)} active official bulletin(s)")
        cls = "critical" if score >= 75 else "high" if score >= 50 else "moderate" if score >= 30 else "low"
        settlement_risks.append({
            "settlement_id": s.id,
            "settlement_name": s.name,
            "risk_classification": cls,
            "risk_score": round(min(100.0, score), 1),
            "contributing_factors": factors or ["baseline monitoring"],
            "confidence": "medium" if steps else "low",
        })
    settlement_risks.sort(key=lambda x: x["risk_score"], reverse=True)

    limitations = [
        "Rule-based geospatial indicator only — not a hydrological forecast model.",
        "Live IMD rainfall gauge and CWC river-level telemetry are not connected unless configured in .env.",
    ]
    if not vulns:
        limitations.append("DEM terrain susceptibility zones not computed (DEM_RASTER_PATH unset).")

    return {
        "status": "ok" if settlement_risks else "insufficient_data",
        "is_demo": inc.is_demo,
        "flood_observations": len(steps),
        "flood_expanding": flood_growing,
        "blocked_road_segments": blocked_cnt,
        "settlement_risks": settlement_risks[:10],
        "limitations": limitations,
    }


def build_rescue_plan(db: Session, incident_id: str, settlement_id: Optional[str] = None) -> Dict[str, Any]:
    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        return {"status": "unavailable", "plans": []}

    pris = priority_service.list_priority_assessments(db, incident_id)
    if not pris:
        stls = db.execute(select(Settlement).where(Settlement.incident_id == incident_id)).scalars().all()
        if stls:
            pris = priority_service.compute_priority_scores(db, incident_id)

    routes = route_service.list_routes(db, incident_id)
    recs = resource_service.recommend_allocations(db, incident_id)
    rec_by_stl = {r["settlement_id"]: r for r in recs.get("recommendations", [])}
    missions = mission_service.list_missions(db, incident_id)
    teams = mission_service.list_teams(db, incident_id)
    avail_teams = [t for t in teams if t["status"] in ("available", "en_route")]

    targets = [p for p in pris if (not settlement_id or p["settlement_id"] == settlement_id)][:5]
    plans = []
    for p in targets:
        sid = p["settlement_id"]
        sname = p["settlement_name"]
        rec = rec_by_stl.get(sid, {})
        stl_routes = [r for r in routes if sname.lower() in (r.get("destination_name") or "").lower()]
        primary = next((r for r in stl_routes if r["route_kind"] == "primary"), None)
        alt = next((r for r in stl_routes if r["route_kind"] == "alternate"), None)
        best_route = next((r for r in (primary, alt) if r and r["status"] == "feasible"), None)

        constraints = []
        if not best_route:
            constraints.append("No verified passable road corridor — boat or airlift support required.")
        elif best_route.get("flood_exposed_segments"):
            constraints.append("Route traverses flood-exposed passable segments; verify clearance before heavy vehicle dispatch.")
        if not avail_teams:
            constraints.append("All registered rescue teams currently deployed or unavailable.")
        if recs.get("shortages"):
            constraints.append("Resource stock shortages detected in incident inventory.")

        existing_missions = [m["title"] for m in missions if m.get("target_settlement_id") == sid]
        plans.append({
            "settlement_id": sid,
            "target_settlement": sname,
            "priority_rank": p["rank"],
            "priority_score": p["total_score"],
            "reason_for_prioritization": f"Factor breakdown: {p.get('factor_breakdown', {})}",
            "suggested_resources": rec.get("suggested_resources", []),
            "suggested_team": avail_teams[0] if avail_teams else None,
            "available_route": best_route["route_kind"] if best_route else "no_route_available",
            "route_distance_km": best_route["distance_km"] if best_route else None,
            "estimated_travel_time_min": best_route["estimated_time_min"] if best_route else None,
            "operational_constraints": constraints,
            "existing_missions": existing_missions,
            "sources": ["PriorityAssessment", "RescueRoute", "ResourceInventory", "RescueTeam"],
        })

    return {"status": "ok" if plans else "unavailable", "plans": plans, "is_demo": inc.is_demo}


def parse_and_validate_field_report(
    db: Session,
    incident_id: str,
    raw_text: str,
    reporter_name: Optional[str] = None,
    lat: Optional[float] = None,
    lon: Optional[float] = None,
    attachments: Optional[List[Dict[str, Any]]] = None,
    submit: bool = False,
    actor_role: str = "field_team",
) -> Dict[str, Any]:
    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        raise ValueError("Incident not found.")

    tl = raw_text.lower()
    if "bridge" in tl and any(w in tl for w in ("block", "collaps", "destroy", "wash", "submerg")):
        report_type = "bridge_blocked"
        target_type = "bridge"
        op_status = "destroyed" if any(w in tl for w in ("collaps", "destroy", "wash")) else "blocked"
    elif "road" in tl and any(w in tl for w in ("block", "cut", "submerg", "inaccess", "flood")):
        report_type = "road_blocked"
        target_type = "road"
        op_status = "blocked"
    elif any(w in tl for w in ("maroon", "strand", "trapped", "rescue", "evacuat")):
        report_type = "rescue_needed"
        target_type = None
        op_status = None
    elif any(w in tl for w in ("depth", "water level", "feet", "meter", "metre")):
        report_type = "flood_observation"
        target_type = None
        op_status = None
    elif any(w in tl for w in ("boat", "ration", "water", "medical", "kit", "need")):
        report_type = "resource_request"
        target_type = None
        op_status = None
    else:
        report_type = "building_damage" if "damage" in tl else "general_observation"
        target_type = "building" if "damage" in tl else None
        op_status = None

    coord_match = re.search(r"(-?\d{1,2}\.\d{3,})\s*,\s*(-?\d{1,3}\.\d{3,})", raw_text)
    if lat is None and lon is None and coord_match:
        c1, c2 = float(coord_match.group(1)), float(coord_match.group(2))
        if -90 <= c1 <= 90 and -180 <= c2 <= 180:
            lat, lon = c1, c2

    missing_fields: List[str] = []
    if lat is None or lon is None:
        missing_fields.append("GPS coordinates (lat/lon)")
    if not reporter_name:
        missing_fields.append("reporter_name")

    existing = field_report_service.list_field_reports(db, incident_id)
    sig = re.sub(r"\W+", " ", tl).strip()
    duplicates = [
        r["id"] for r in existing[:20] if sig and sig in re.sub(r"\W+", " ", (r.get("summary") or "").lower())
    ]

    conflicts: List[str] = []
    if target_type == "bridge" and op_status in ("blocked", "destroyed"):
        open_bridges = db.execute(
            select(InfrastructureAsset).where(
                InfrastructureAsset.incident_id == incident_id,
                InfrastructureAsset.asset_type == "bridge",
                InfrastructureAsset.operational_status == "open",
            )
        ).scalars().all()
        for br in open_bridges:
            if br.name and br.name.lower() in tl:
                conflicts.append(
                    f"Conflicts with existing status of bridge '{br.name}' currently marked 'open'."
                )

    result: Dict[str, Any] = {
        "structured_report": {
            "incident_id": incident_id,
            "reporter_name": reporter_name or "Field Reporter (Unspecified)",
            "report_type": report_type,
            "target_feature_type": target_type,
            "operational_status": op_status,
            "lat": lat,
            "lon": lon,
            "summary": raw_text.strip(),
            "attachments": attachments or [],
            "verification_status": "unverified",
        },
        "missing_fields": missing_fields,
        "potential_duplicates": duplicates,
        "conflicts_detected": conflicts,
        "submitted": False,
    }

    if submit:
        submitted = field_report_service.submit_field_report_and_reroute(
            db=db,
            incident_id=incident_id,
            reporter_name=reporter_name or "Copilot Field Intake",
            report_type=report_type,
            summary=raw_text.strip(),
            target_feature_type=target_type,
            operational_status=op_status,
            lat=lat,
            lon=lon,
            attachments=attachments,
            actor_role=actor_role,
        )
        result["submitted"] = True
        result["submission_result"] = submitted
    return result


def get_monitoring_digest(db: Session, incident_id: Optional[str] = None) -> Dict[str, Any]:
    alerts_out: List[Dict[str, Any]] = []
    seen_keys: set[str] = set()

    def _push(key: str, what: str, location: str, why: str, source: str, ts: Optional[str], action: str, severity: str) -> None:
        h = hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]
        if h in seen_keys:
            return
        seen_keys.add(h)
        alerts_out.append({
            "id": f"mon_{h}",
            "what_changed": what,
            "location": location,
            "why_it_matters": why,
            "source": source,
            "timestamp": ts or now_iso(),
            "recommended_next_action": action,
            "severity": severity,
        })

    for a in watch_service.list_official_alerts(db, incident_id=incident_id, limit=6):
        _push(
            f"alert:{a['id']}",
            f"Official bulletin: {a['headline']}",
            a.get("region_text") or "India",
            "Authoritative hazard notification from monitoring feed.",
            a["issuer"],
            a.get("issued_at") or a.get("retrieved_at"),
            "Cross-check impacted settlements and review shelter readiness.",
            (a.get("severity") or "high").lower(),
        )

    if incident_id:
        inc = db.get(DisasterIncident, incident_id)
        if inc:
            loc_label = ", ".join(p for p in (inc.district, inc.state) if p) or inc.name
            missions = mission_service.list_missions(db, incident_id)
            for m in missions:
                if m.get("route_status") in ("rerouted", "no_route_available"):
                    _push(
                        f"msn:{m['id']}:{m['route_status']}",
                        f"Mission route {m['route_status'].replace('_', ' ')}: {m['title']}",
                        loc_label,
                        "Active rescue dispatch path affected by blocked roads/bridges.",
                        "RESQ-X Routing & Field Reports",
                        m.get("updated_at"),
                        "Review alternate corridor or switch to watercraft/air support.",
                        "critical" if m["route_status"] == "no_route_available" else "high",
                    )
            stls = db.execute(select(Settlement).where(Settlement.incident_id == incident_id)).scalars().all()
            iso_cnt = sum(1 for s in stls if s.isolation_status == "isolated")
            if iso_cnt > 0:
                _push(
                    f"iso:{incident_id}:{iso_cnt}",
                    f"{iso_cnt} settlement(s) currently isolated",
                    loc_label,
                    "Communities cut off from hospital/shelter road network.",
                    "NetworkX Connectivity Engine",
                    None,
                    "Prioritize boat/air rescue plan for top-ranked isolated settlements.",
                    "critical",
                )
            for res in resource_service.list_resources(db, incident_id):
                if res["remaining_quantity"] <= 0:
                    _push(
                        f"res:{res['id']}",
                        f"Resource exhausted: {res['resource_type']}",
                        res["location_name"],
                        "Zero unallocated units remaining in staging inventory.",
                        "ResourceInventory",
                        None,
                        "Replenish stock or reallocate from neighboring depot.",
                        "high",
                    )
            auds = db.execute(
                select(AuditLog)
                .where(AuditLog.incident_id == incident_id)
                .order_by(desc(AuditLog.created_at))
                .limit(5)
            ).scalars().all()
            for a in auds:
                if a.action == "incident_updated" and isinstance(a.details, dict) and a.details.get("new_severity") != a.details.get("old_severity"):
                    _push(
                        f"sev:{a.id}",
                        f"Incident severity updated to {a.details.get('new_severity')}",
                        loc_label,
                        "Operational escalation requires updated resource and alert review.",
                        "Incident AuditLog",
                        a.created_at.isoformat(),
                        "Re-run rescue priority assessment and verify standby teams.",
                        "high",
                    )

    return {
        "generated_at": now_iso(),
        "total_events": len(alerts_out),
        "events": alerts_out,
        "provider_statuses": watch_service.list_provider_statuses(db),
    }
