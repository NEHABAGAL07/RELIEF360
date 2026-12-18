from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, joinedload, load_only

from app.models.geospatial import InfrastructureAsset, PopulationExposure, RoadSegment, Settlement, VulnerabilityAssessment
from app.models.incident import DisasterIncident, new_id
from app.models.operations import FieldReport, NewsItem, OfficialAlert, PriorityAssessment
from app.repositories import DashboardRepository, is_postgresql_session
from app.services.cache_service import dashboard_cache, invalidate_dashboard_cache
from app.services.geometry_utils import geom_to_bbox, geom_to_centroid_lonlat

DEFAULT_WEIGHTS = {
    "flood_exposure": 0.35,
    "road_isolation": 0.35,
    "facility_deficit": 0.15,
    "field_urgency": 0.15,
}


def compute_priority_scores(
    db: Session,
    incident_id: str,
    weights: Optional[Dict[str, float]] = None,
) -> List[Dict[str, Any]]:
    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        raise ValueError("Incident not found.")

    w = dict(DEFAULT_WEIGHTS)
    if weights:
        for k, v in weights.items():
            if v < 0:
                raise ValueError(f"Priority weight '{k}' cannot be negative.")
        w.update(weights)
    total_w = sum(w.values())
    if total_w <= 0:
        raise ValueError("Priority weights must sum to a positive value.")
    w = {k: round(v / total_w, 4) for k, v in w.items()}

    settlements = db.execute(select(Settlement).where(Settlement.incident_id == incident_id)).scalars().all()
    reports = db.execute(select(FieldReport).where(FieldReport.incident_id == incident_id)).scalars().all()

    scored: List[Dict[str, Any]] = []
    now = datetime.now(timezone.utc)

    for stl in settlements:
        exp_raw = 100.0 if stl.exposure_status == "potentially_exposed" else 20.0
        iso_raw = 100.0 if stl.isolation_status == "isolated" else 15.0
        fac_raw = 75.0 if stl.settlement_type in ("village", "hamlet") else 35.0
        stl_name_lower = (stl.name or "").lower()
        urgency_hits = sum(
            1 for r in reports if stl_name_lower and stl_name_lower in (r.summary or "").lower()
        )
        fld_raw = min(100.0, 25.0 + urgency_hits * 35.0) if urgency_hits > 0 else 15.0

        breakdown = {
            "flood_exposure": round(exp_raw * w["flood_exposure"], 2),
            "road_isolation": round(iso_raw * w["road_isolation"], 2),
            "facility_deficit": round(fac_raw * w["facility_deficit"], 2),
            "field_urgency": round(fld_raw * w["field_urgency"], 2),
        }
        total_score = round(sum(breakdown.values()), 2)
        stl.priority_score = total_score
        scored.append({
            "settlement_id": stl.id,
            "settlement_name": stl.name,
            "total_score": total_score,
            "factor_breakdown": breakdown,
            "weights_used": w,
        })

    scored.sort(key=lambda x: x["total_score"], reverse=True)

    # Replace previous assessment snapshot
    old = db.execute(
        select(PriorityAssessment).where(PriorityAssessment.incident_id == incident_id)
    ).scalars().all()
    for o in old:
        db.delete(o)
    db.flush()

    out = []
    for idx, item in enumerate(scored, start=1):
        pa = PriorityAssessment(
            id=new_id("pri"),
            incident_id=incident_id,
            settlement_id=item["settlement_id"],
            settlement_name=item["settlement_name"],
            total_score=item["total_score"],
            rank=idx,
            factor_breakdown=item["factor_breakdown"],
            weights_used=item["weights_used"],
            is_demo=inc.is_demo,
            computed_at=now,
        )
        db.add(pa)
        out.append({**item, "rank": idx, "is_demo": inc.is_demo})

    db.commit()
    invalidate_dashboard_cache()
    return out


def list_priority_assessments(db: Session, incident_id: str) -> List[Dict[str, Any]]:
    rows = db.execute(
        select(PriorityAssessment)
        .where(PriorityAssessment.incident_id == incident_id)
        .order_by(PriorityAssessment.rank)
    ).scalars().all()
    return [
        {
            "id": r.id,
            "settlement_id": r.settlement_id,
            "settlement_name": r.settlement_name,
            "total_score": r.total_score,
            "rank": r.rank,
            "factor_breakdown": r.factor_breakdown,
            "weights_used": r.weights_used,
            "is_demo": r.is_demo,
            "computed_at": r.computed_at.isoformat(),
        }
        for r in rows
    ]


_SEVERITY_WEIGHTS = {
    "critical": 90.0,
    "high": 74.0,
    "moderate": 52.0,
    "low": 30.0,
}


def _to_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _format_location(state: Optional[str], district: Optional[str], country: Optional[str] = "India") -> str:
    parts = [p for p in (district, state, country) if p]
    return ", ".join(parts) if parts else "India"


def _incident_epistemic_class(inc: DisasterIncident) -> str:
    statuses = {s.official_verification_status for s in (inc.sources or [])}
    if "official_verified" in statuses or "field_confirmed" in statuses or inc.data_role == "field_confirmed":
        return "verified_observation"
    if inc.data_role == "model_estimate":
        return "model_prediction"
    if inc.data_role == "official_reported" and inc.sources:
        return "rule_based_recommendation"
    return "unverified_report"


def compute_national_intelligence(
    db: Session,
    include_demo: bool = True,
    incident_id: Optional[str] = None,
    use_cache: bool = True,
) -> Dict[str, Any]:
    """
    Deterministic multi-signal national disaster intelligence aggregator.
    Reuses PriorityAssessment scores, settlement isolation, blocked infrastructure,
    terrain susceptibility, official alerts, and unverified media signals while
    strictly separating epistemic classes. Uses PostgreSQL GROUP BY / DISTINCT ON
    aggregations and bounded TTL caching when backed by PostgreSQL.
    """
    pg_mode = is_postgresql_session(db)
    cache_key = f"dashboard:intelligence:{int(include_demo)}:{incident_id or '*'}"
    return dashboard_cache.get_or_compute(
        cache_key,
        ttl_seconds=15.0,
        use_cache=bool(use_cache and pg_mode),
        compute_fn=lambda: _compute_national_intelligence_uncached(
            db, include_demo=include_demo, incident_id=incident_id, pg_mode=pg_mode
        ),
    )


def _compute_national_intelligence_uncached(
    db: Session,
    include_demo: bool = True,
    incident_id: Optional[str] = None,
    pg_mode: bool = False,
) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    inc_stmt = (
        select(DisasterIncident)
        .options(joinedload(DisasterIncident.sources))
        .where(DisasterIncident.status.notin_(["archived", "resolved", "closed"]))
    )
    demo_incident_ids: List[str] = []
    if not include_demo:
        inc_stmt = inc_stmt.where(DisasterIncident.is_demo.is_(False))
        demo_incident_ids = list(
            db.execute(select(DisasterIncident.id).where(DisasterIncident.is_demo.is_(True))).scalars().all()
        )
    if incident_id:
        inc_stmt = inc_stmt.where(DisasterIncident.id == incident_id)

    incidents = db.execute(inc_stmt.order_by(desc(DisasterIncident.updated_at))).unique().scalars().all()
    inc_by_id = {inc.id: inc for inc in incidents}
    target_ids = list(inc_by_id.keys())

    items: List[Dict[str, Any]] = []

    # 1. PriorityAssessment-backed settlement hotspots (deterministic priority_service scoring)
    if target_ids:
        pri_rows = db.execute(
            select(PriorityAssessment)
            .where(PriorityAssessment.incident_id.in_(target_ids))
            .order_by(desc(PriorityAssessment.total_score))
            .limit(12)
        ).scalars().all()
        stl_rows = db.execute(
            select(Settlement).where(Settlement.incident_id.in_(target_ids))
        ).scalars().all()
        stl_by_id = {s.id: s for s in stl_rows}

        for pa in pri_rows:
            inc = inc_by_id.get(pa.incident_id)
            if not inc:
                continue
            stl = stl_by_id.get(pa.settlement_id)
            coords = geom_to_centroid_lonlat(stl.geom) if stl else geom_to_centroid_lonlat(inc.centroid_geom)
            iso = stl.isolation_status if (stl and stl.isolation_status) else "unknown"
            exp = stl.exposure_status if (stl and stl.exposure_status) else "unknown"
            sev = "critical" if pa.total_score >= 85 else "high" if pa.total_score >= 65 else "moderate"
            items.append({
                "id": f"intel_pri_{pa.id}",
                "category": "critical_district" if iso == "isolated" else "highest_priority",
                "title": f"Priority #{pa.rank}: {pa.settlement_name or 'Settlement'}",
                "location": _format_location(inc.state, inc.district, inc.country),
                "state": inc.state,
                "district": inc.district,
                "incident_id": inc.id,
                "coordinates": coords,
                "bbox": geom_to_bbox(inc.affected_area_geom),
                "disaster_type": inc.hazard_type or "unknown",
                "severity": sev,
                "risk_score": round(pa.total_score, 1),
                "reason": (
                    f"Deterministic priority score {pa.total_score}/100 "
                    f"(exposure: {exp.replace('_', ' ')}, access: {iso.replace('_', ' ')})."
                ),
                "data_source": f"RESQ-X Priority Engine ({pa.pipeline_version or 'v1'})",
                "last_updated": _to_utc(pa.computed_at) or now,
                "suggested_action": (
                    "Dispatch boat/air-supported rescue & reopen corridor"
                    if iso == "isolated"
                    else "Stage relief supplies and monitor corridor access"
                ),
                "epistemic_class": "rule_based_recommendation",
                "is_demo": pa.is_demo or inc.is_demo,
            })

    # 2. Incident-level deterministic risk, newly reported, and escalating severity
    roads_by_inc: Dict[str, int] = {}
    bridges_by_inc: Dict[str, int] = {}
    reports_by_inc: Dict[str, int] = {}
    pop_by_inc: Dict[str, PopulationExposure] = {}

    if target_ids:
        if pg_mode:
            dash_repo = DashboardRepository(db)
            blockers = dash_repo.get_incident_blocker_counts(target_ids)
            for inc_id, b in blockers.items():
                roads_by_inc[inc_id] = b["blocked_roads"]
                bridges_by_inc[inc_id] = b["blocked_bridges"]
                reports_by_inc[inc_id] = b["field_reports"]
            for pop in dash_repo.get_latest_population_per_incident(target_ids):
                pop_by_inc[pop.incident_id] = pop
        else:
            for rd in db.execute(select(RoadSegment).where(RoadSegment.incident_id.in_(target_ids))).scalars().all():
                if rd.operational_status in ("blocked", "destroyed"):
                    roads_by_inc[rd.incident_id] = roads_by_inc.get(rd.incident_id, 0) + 1
            for ast in db.execute(
                select(InfrastructureAsset).where(
                    InfrastructureAsset.incident_id.in_(target_ids),
                    InfrastructureAsset.asset_type == "bridge",
                    InfrastructureAsset.operational_status.in_(["blocked", "destroyed"]),
                )
            ).scalars().all():
                bridges_by_inc[ast.incident_id] = bridges_by_inc.get(ast.incident_id, 0) + 1
            for fr in db.execute(select(FieldReport).where(FieldReport.incident_id.in_(target_ids))).scalars().all():
                reports_by_inc[fr.incident_id] = reports_by_inc.get(fr.incident_id, 0) + 1
            for pop in db.execute(
                select(PopulationExposure)
                .where(PopulationExposure.incident_id.in_(target_ids))
                .order_by(desc(PopulationExposure.processing_timestamp))
            ).scalars().all():
                if pop.incident_id not in pop_by_inc:
                    pop_by_inc[pop.incident_id] = pop

    for inc in incidents:
        sev_key = (inc.severity or "moderate").lower()
        base = _SEVERITY_WEIGHTS.get(sev_key, 45.0)
        blocked_count = roads_by_inc.get(inc.id, 0) + bridges_by_inc.get(inc.id, 0)
        report_count = reports_by_inc.get(inc.id, 0)
        score = min(100.0, round(base + min(10.0, blocked_count * 4.0 + report_count * 3.0), 1))
        coords = geom_to_centroid_lonlat(inc.centroid_geom)
        bbox = geom_to_bbox(inc.affected_area_geom)
        primary_src = inc.sources[0].source_organization if inc.sources else "RESQ-X Incident Registry"

        created_utc = _to_utc(inc.created_at)
        hazard_label = inc.hazard_type or "disaster"
        status_label = inc.status or "active"
        analysis_label = (inc.analysis_status or "not_started").replace("_", " ")
        is_recent = created_utc is not None and (now - created_utc).total_seconds() <= 72 * 3600
        if blocked_count > 0 and report_count > 0:
            category = "escalating_severity"
            reason = (
                f"{sev_key.title()} {hazard_label} with {blocked_count} blocked road/bridge segment(s) "
                f"and {report_count} confirmed field report(s)."
            )
            action = "Review rerouted rescue corridors and verify field damage status."
        elif is_recent or (inc.analysis_status or "not_started") == "not_started":
            category = "newly_reported"
            reason = f"Active {hazard_label} incident ({status_label}); hazard analysis status: {analysis_label}."
            action = "Trigger satellite scene discovery and pre-event OSM ingestion."
        else:
            category = "highest_priority"
            reason = inc.severity_evidence or f"Active {sev_key} {hazard_label} incident requiring continuous monitoring."
            action = "Maintain active telemetry watch and verify shelter readiness."

        items.append({
            "id": f"intel_inc_{inc.id}",
            "category": category,
            "title": inc.name or "Unnamed Incident",
            "location": _format_location(inc.state, inc.district, inc.country),
            "state": inc.state,
            "district": inc.district,
            "incident_id": inc.id,
            "coordinates": coords,
            "bbox": bbox,
            "disaster_type": hazard_label,
            "severity": sev_key,
            "risk_score": score,
            "reason": reason,
            "data_source": primary_src,
            "last_updated": _to_utc(inc.updated_at) or now,
            "suggested_action": action,
            "epistemic_class": _incident_epistemic_class(inc),
            "is_demo": bool(inc.is_demo),
        })

        pop = pop_by_inc.get(inc.id)
        if pop and pop.status == "completed" and pop.total_exposed is not None:
            items.append({
                "id": f"intel_pop_{pop.id}",
                "category": "population_exposure",
                "title": f"Population Exposure — {inc.district or inc.state or inc.name}",
                "location": _format_location(inc.state, inc.district, inc.country),
                "state": inc.state,
                "district": inc.district,
                "incident_id": inc.id,
                "coordinates": coords,
                "bbox": bbox,
                "disaster_type": hazard_label,
                "severity": "critical" if pop.total_exposed >= 10000 else "high",
                "risk_score": None,
                "reason": (
                    f"{pop.total_exposed:,} people estimated within mapped hazard extent "
                    f"(band: {pop.uncertainty_low or 'N/A'}–{pop.uncertainty_high or 'N/A'})."
                ),
                "data_source": pop.dataset_name or pop.source_data or "Gridded Population Dataset",
                "last_updated": _to_utc(pop.processing_timestamp) or now,
                "suggested_action": "Pre-position medical kits and verify shelter capacity.",
                "epistemic_class": "model_prediction",
                "is_demo": bool(pop.is_demo or inc.is_demo),
            })

    # 3. High-risk pre-disaster terrain susceptibility zones
    vuln_stmt = select(VulnerabilityAssessment).where(VulnerabilityAssessment.susceptibility_level == "high")
    if not include_demo:
        vuln_stmt = vuln_stmt.where(VulnerabilityAssessment.is_demo.is_(False))
    if incident_id:
        vuln_stmt = vuln_stmt.where(VulnerabilityAssessment.incident_id == incident_id)
    for vuln in db.execute(vuln_stmt.limit(6)).scalars().all():
        inc = inc_by_id.get(vuln.incident_id) if vuln.incident_id else None
        items.append({
            "id": f"intel_vuln_{vuln.id}",
            "category": "high_risk_area",
            "title": vuln.region_name,
            "location": _format_location(inc.state if inc else None, inc.district if inc else None),
            "state": inc.state if inc else None,
            "district": inc.district if inc else None,
            "incident_id": vuln.incident_id,
            "coordinates": geom_to_centroid_lonlat(vuln.geom),
            "bbox": geom_to_bbox(vuln.geom),
            "disaster_type": inc.hazard_type if inc else "flood",
            "severity": "high",
            "risk_score": 72.0,
            "reason": (
                f"High terrain susceptibility (elev: {vuln.mean_elevation_m or 'N/A'} m, "
                f"slope: {vuln.mean_slope_deg or 'N/A'}°). {vuln.limitations}"
            ),
            "data_source": vuln.source_data,
            "last_updated": _to_utc(vuln.created_at) or now,
            "suggested_action": "Use for pre-positioning and preparedness zoning only (not a forecast).",
            "epistemic_class": "model_prediction",
            "is_demo": vuln.is_demo,
        })

    # 4. Official alerts (verified observation) vs News items (unverified report)
    alert_stmt = select(OfficialAlert).order_by(desc(OfficialAlert.retrieved_at)).limit(8)
    if incident_id:
        alert_stmt = alert_stmt.where(OfficialAlert.incident_id == incident_id)
    elif demo_incident_ids:
        alert_stmt = alert_stmt.where(
            (OfficialAlert.incident_id.is_(None)) | (OfficialAlert.incident_id.notin_(demo_incident_ids))
        )
    for alt in db.execute(alert_stmt).scalars().all():
        inc = inc_by_id.get(alt.incident_id) if alt.incident_id else None
        items.append({
            "id": f"intel_alt_{alt.id}",
            "category": "attention_required",
            "title": alt.headline or "Official Disaster Alert",
            "location": alt.region_text or _format_location(inc.state if inc else None, inc.district if inc else None),
            "state": inc.state if inc else None,
            "district": inc.district if inc else None,
            "incident_id": alt.incident_id,
            "coordinates": geom_to_centroid_lonlat(inc.centroid_geom) if inc else None,
            "bbox": geom_to_bbox(inc.affected_area_geom) if inc else None,
            "disaster_type": alt.hazard_category or "unknown",
            "severity": (alt.severity or "high").lower(),
            "risk_score": _SEVERITY_WEIGHTS.get((alt.severity or "high").lower(), 70.0),
            "reason": f"Official hazard bulletin issued by {alt.issuer or 'Official Provider'}.",
            "data_source": alt.issuer or "Official Provider",
            "last_updated": _to_utc(alt.issued_at or alt.retrieved_at) or now,
            "suggested_action": "Correlate bulletin corridor with active rescue operations.",
            "epistemic_class": "verified_observation",
            "is_demo": False,
        })

    news_stmt = select(NewsItem).order_by(desc(NewsItem.retrieved_at)).limit(5)
    if incident_id:
        news_stmt = news_stmt.where(NewsItem.incident_id == incident_id)
    elif demo_incident_ids:
        news_stmt = news_stmt.where(
            (NewsItem.incident_id.is_(None)) | (NewsItem.incident_id.notin_(demo_incident_ids))
        )
    for nw in db.execute(news_stmt).scalars().all():
        inc = inc_by_id.get(nw.incident_id) if nw.incident_id else None
        items.append({
            "id": f"intel_news_{nw.id}",
            "category": "attention_required",
            "title": nw.headline or "Media Bulletin",
            "location": nw.location_text or "India",
            "state": inc.state if inc else None,
            "district": inc.district if inc else None,
            "incident_id": nw.incident_id,
            "coordinates": geom_to_centroid_lonlat(inc.centroid_geom) if inc else None,
            "bbox": geom_to_bbox(inc.affected_area_geom) if inc else None,
            "disaster_type": nw.hazard_category or "unknown",
            "severity": "moderate",
            "risk_score": None,
            "reason": nw.summary or "Unverified media report requiring official or field corroboration.",
            "data_source": nw.publisher or "News Wire",
            "last_updated": _to_utc(nw.published_at or nw.retrieved_at) or now,
            "suggested_action": "Cross-check against NDMA SACHET / IMD / field team report before dispatch.",
            "epistemic_class": "unverified_report",
            "is_demo": False,
        })

    items.sort(
        key=lambda x: (
            x["risk_score"] if x["risk_score"] is not None else -1.0,
            _to_utc(x["last_updated"]).timestamp() if _to_utc(x.get("last_updated")) else 0.0,
        ),
        reverse=True,
    )

    epistemic_counts = {
        "verified_observation": 0,
        "model_prediction": 0,
        "rule_based_recommendation": 0,
        "unverified_report": 0,
    }
    for it in items:
        ec = it["epistemic_class"]
        if ec in epistemic_counts:
            epistemic_counts[ec] += 1

    return {
        "generated_at": now,
        "methodology": (
            "Deterministic multi-factor risk prioritization (priority_service.py weights: "
            "flood_exposure=0.35, road_isolation=0.35, facility_deficit=0.15, field_urgency=0.15) "
            "combined with database provenance classification."
        ),
        "total_items": len(items),
        "epistemic_counts": epistemic_counts,
        "items": items,
    }
