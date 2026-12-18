import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
import httpx
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, joinedload, load_only

from app.core.config import get_settings
from app.models.geospatial import (
    FloodPolygon,
    FloodResult,
    InfrastructureAsset,
    PopulationExposure,
    RoadSegment,
    SatelliteScene,
    Settlement,
    VulnerabilityAssessment,
)
from app.models.incident import (
    AppNotification,
    AuditLog,
    DisasterIncident,
    Place,
    new_id,
)
from app.models.operations import (
    FieldReport,
    NewsItem,
    OfficialAlert,
    RescueMission,
    RescueTeam,
    ResourceInventory,
    SituationReport,
)
from app.services import priority_service, resource_service
from app.repositories import DashboardRepository, is_postgresql_session
from app.services.cache_service import dashboard_cache
from app.services.geometry_utils import geom_to_bbox, geom_to_centroid_lonlat, geom_to_geojson
from app.services.incident_service import record_audit

logger = logging.getLogger("relief360.command_center")

_ACTIVE_INCIDENT_EXCLUSIONS = ("archived", "resolved", "closed")


def _to_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _format_location(
    state: Optional[str],
    district: Optional[str],
    place_names: Optional[List[str]] = None,
    country: Optional[str] = "India",
) -> str:
    parts: List[str] = []
    if district:
        parts.append(district)
    elif place_names:
        parts.append(str(place_names[0]))
    if state and state not in parts:
        parts.append(state)
    if country and country not in parts and not parts:
        parts.append(country)
    return ", ".join(parts) if parts else "India"


def _compute_24h_trend(timestamps: List[Optional[datetime]], now: datetime) -> Tuple[str, str]:
    """Compare last 24h vs previous 24h only when historical baseline records exist."""
    valid = [t for t in (_to_utc(ts) for ts in timestamps) if t is not None]
    if not valid:
        return "No prior baseline", "unavailable"
    cutoff_24h = now - timedelta(hours=24)
    cutoff_48h = now - timedelta(hours=48)
    recent = sum(1 for t in valid if t >= cutoff_24h)
    prev = sum(1 for t in valid if cutoff_48h <= t < cutoff_24h)
    if prev == 0 and recent == 0:
        return "No prior 24h baseline", "unavailable"
    if prev == 0:
        return f"+{recent} in last 24h", "up"
    delta = recent - prev
    if delta > 0:
        return f"+{delta} vs prior 24h", "up"
    if delta < 0:
        return f"{delta} vs prior 24h", "down"
    return "Unchanged vs prior 24h", "neutral"


def _highest_severity(severities: List[Optional[str]]) -> str:
    rank = {"critical": 4, "high": 3, "moderate": 2, "low": 1}
    best = "normal"
    best_score = 0
    for s in severities:
        if not s:
            continue
        key = s.lower()
        sc = rank.get(key, 0)
        if sc > best_score:
            best_score = sc
            best = key
    return best


def _load_scoped_incidents(
    db: Session,
    include_demo: bool = True,
    incident_id: Optional[str] = None,
    active_only: bool = True,
) -> List[DisasterIncident]:
    stmt = select(DisasterIncident).options(joinedload(DisasterIncident.sources))
    if active_only:
        stmt = stmt.where(DisasterIncident.status.notin_(_ACTIVE_INCIDENT_EXCLUSIONS))
    if not include_demo:
        stmt = stmt.where(DisasterIncident.is_demo.is_(False))
    if incident_id:
        stmt = stmt.where(DisasterIncident.id == incident_id)
    return db.execute(stmt.order_by(desc(DisasterIncident.updated_at))).unique().scalars().all()


def get_national_overview(
    db: Session,
    include_demo: bool = True,
    incident_id: Optional[str] = None,
    use_cache: bool = True,
) -> Dict[str, Any]:
    pg_mode = is_postgresql_session(db)
    cache_key = f"dashboard:overview:{int(include_demo)}:{incident_id or '*'}"
    return dashboard_cache.get_or_compute(
        cache_key,
        ttl_seconds=15.0,
        use_cache=bool(use_cache and pg_mode),
        compute_fn=lambda: _get_national_overview_uncached(
            db, include_demo=include_demo, incident_id=incident_id, pg_mode=pg_mode
        ),
    )


def _format_bucket_trend(recent: int, prev: int) -> Tuple[str, str]:
    if prev == 0 and recent == 0:
        return "No prior 24h baseline", "unavailable"
    if prev == 0:
        return f"+{recent} in last 24h", "up"
    delta = recent - prev
    if delta > 0:
        return f"+{delta} vs prior 24h", "up"
    if delta < 0:
        return f"{delta} vs prior 24h", "down"
    return "Unchanged vs prior 24h", "neutral"


def _get_national_overview_uncached(
    db: Session,
    include_demo: bool = True,
    incident_id: Optional[str] = None,
    pg_mode: bool = False,
) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    all_inc_stmt = select(DisasterIncident)
    if not include_demo:
        all_inc_stmt = all_inc_stmt.where(DisasterIncident.is_demo.is_(False))
    if incident_id:
        all_inc_stmt = all_inc_stmt.where(DisasterIncident.id == incident_id)
    all_incidents = db.execute(all_inc_stmt).scalars().all()

    active_incidents = [
        inc for inc in all_incidents if (inc.status or "").lower() not in _ACTIVE_INCIDENT_EXCLUSIONS
    ]
    active_ids = [inc.id for inc in active_incidents]
    has_demo = any(inc.is_demo for inc in active_incidents)
    demo_only = bool(active_incidents) and all(inc.is_demo for inc in active_incidents)

    hazard_counts: Dict[str, int] = {}
    severity_breakdown = {"critical": 0, "high": 0, "moderate": 0, "low": 0, "unknown": 0}
    for inc in active_incidents:
        h = (inc.hazard_type or "unknown").lower()
        hazard_counts[h] = hazard_counts.get(h, 0) + 1
        sev = (inc.severity or "unknown").lower()
        if sev in severity_breakdown:
            severity_breakdown[sev] += 1
        else:
            severity_breakdown["unknown"] += 1

    # Population exposure (latest record per active incident via DISTINCT ON on PostgreSQL)
    pop_total: Optional[int] = None
    pop_completed_count = 0
    pop_timestamps: List[Optional[datetime]] = []
    pop_is_demo = False
    dash_repo = DashboardRepository(db) if pg_mode else None
    if active_ids:
        if dash_repo is not None:
            for row in dash_repo.get_latest_population_per_incident(active_ids):
                pop_timestamps.append(row.processing_timestamp)
                if row.status == "completed" and row.total_exposed is not None:
                    pop_total = (pop_total or 0) + int(row.total_exposed)
                    pop_completed_count += 1
                    if row.is_demo:
                        pop_is_demo = True
        else:
            pop_rows = db.execute(
                select(PopulationExposure)
                .where(PopulationExposure.incident_id.in_(active_ids))
                .order_by(desc(PopulationExposure.processing_timestamp))
            ).scalars().all()
            seen_inc = set()
            for row in pop_rows:
                if row.incident_id in seen_inc:
                    continue
                seen_inc.add(row.incident_id)
                pop_timestamps.append(row.processing_timestamp)
                if row.status == "completed" and row.total_exposed is not None:
                    pop_total = (pop_total or 0) + int(row.total_exposed)
                    pop_completed_count += 1
                    if row.is_demo:
                        pop_is_demo = True

    # Alerts (official alerts + critical notifications + critical active incidents)
    demo_ids: List[str] = []
    if not include_demo and not incident_id:
        demo_ids = list(
            db.execute(select(DisasterIncident.id).where(DisasterIncident.is_demo.is_(True))).scalars().all()
        )

    alert_stmt = select(OfficialAlert).order_by(desc(OfficialAlert.retrieved_at))
    if incident_id:
        alert_stmt = alert_stmt.where(OfficialAlert.incident_id == incident_id)
    elif demo_ids:
        alert_stmt = alert_stmt.where(
            (OfficialAlert.incident_id.is_(None)) | (OfficialAlert.incident_id.notin_(demo_ids))
        )
    official_alerts = db.execute(alert_stmt).scalars().all()

    notif_stmt = select(AppNotification).where(AppNotification.severity.in_(["critical", "high"]))
    if incident_id:
        notif_stmt = notif_stmt.where(AppNotification.incident_id == incident_id)
    elif demo_ids:
        notif_stmt = notif_stmt.where(
            (AppNotification.incident_id.is_(None)) | (AppNotification.incident_id.notin_(demo_ids))
        )
    crit_notifs = db.execute(notif_stmt).scalars().all()
    crit_incidents = [i for i in active_incidents if (i.severity or "").lower() in ("critical", "high")]
    critical_alert_count = (
        sum(1 for a in official_alerts if (a.severity or "high").lower() in ("critical", "high"))
        + len(crit_notifs)
        + len(crit_incidents)
    )

    # Rescue teams & Hospitals/Shelters (SQL conditional aggregations on PostgreSQL)
    if dash_repo is not None:
        team_stats = dash_repo.get_team_overview_counts(
            active_ids=active_ids, incident_id=incident_id, include_demo=include_demo, now=now
        )
        fac_stats = dash_repo.get_facility_overview_counts(
            active_ids=active_ids, incident_id=incident_id, include_demo=include_demo
        )
        team_total = team_stats["total"]
        active_team_cnt = team_stats["active"]
        deployed_team_cnt = team_stats["deployed"]
        avail_team_cnt = team_stats["available"]
        team_has_demo = team_stats["has_demo"]
        team_last_upd = _to_utc(team_stats["last_updated"]) or now
        team_trend, team_dir = _format_bucket_trend(team_stats["recent_24h"], team_stats["prev_24h"])

        hosp_total = fac_stats["hospital"]["total"]
        hosp_op = fac_stats["hospital"]["operational"]
        hosp_open = fac_stats["hospital"]["confirmed_open"]
        hosp_has_demo = fac_stats["hospital"]["has_demo"]
        hosp_last_upd = _to_utc(fac_stats["hospital"]["last_updated"]) or now

        shl_total = fac_stats["shelter"]["total"]
        shl_active = fac_stats["shelter"]["operational"]
        shl_has_demo = fac_stats["shelter"]["has_demo"]
        shl_last_upd = _to_utc(fac_stats["shelter"]["last_updated"]) or now
    else:
        team_stmt = select(RescueTeam)
        if active_ids:
            team_stmt = team_stmt.where(RescueTeam.incident_id.in_(active_ids))
        elif incident_id:
            team_stmt = team_stmt.where(RescueTeam.incident_id == incident_id)
        if not include_demo:
            team_stmt = team_stmt.where(RescueTeam.is_demo.is_(False))
        teams = db.execute(team_stmt).scalars().all() if (active_ids or not incident_id) else []
        active_teams = [t for t in teams if t.status in ("available", "deployed", "active")]
        deployed_teams = [t for t in teams if t.status == "deployed"]
        team_total = len(teams)
        active_team_cnt = len(active_teams)
        deployed_team_cnt = len(deployed_teams)
        avail_team_cnt = sum(1 for t in teams if t.status == "available")
        team_has_demo = any(t.is_demo for t in teams)
        team_last_upd = max((_to_utc(t.updated_at) for t in teams), default=now)
        team_trend, team_dir = _compute_24h_trend([t.updated_at for t in teams], now)

        asset_stmt = select(InfrastructureAsset).where(InfrastructureAsset.asset_type.in_(["hospital", "shelter"]))
        if active_ids:
            asset_stmt = asset_stmt.where(InfrastructureAsset.incident_id.in_(active_ids))
        elif incident_id:
            asset_stmt = asset_stmt.where(InfrastructureAsset.incident_id == incident_id)
        if not include_demo:
            asset_stmt = asset_stmt.where(InfrastructureAsset.is_demo.is_(False))
        fac_rows = db.execute(asset_stmt).scalars().all() if (active_ids or not incident_id) else []
        hospitals = [f for f in fac_rows if f.asset_type == "hospital"]
        shelters = [f for f in fac_rows if f.asset_type == "shelter"]
        operational_hospitals = [h for h in hospitals if h.operational_status not in ("blocked", "destroyed")]
        active_shelters = [s for s in shelters if s.operational_status not in ("blocked", "destroyed")]
        hosp_total = len(hospitals)
        hosp_op = len(operational_hospitals)
        hosp_open = sum(1 for h in hospitals if h.operational_status == "open")
        hosp_has_demo = any(h.is_demo for h in hospitals)
        hosp_last_upd = max((_to_utc(h.created_at) for h in hospitals), default=now)

        shl_total = len(shelters)
        shl_active = len(active_shelters)
        shl_has_demo = any(s.is_demo for s in shelters)
        shl_last_upd = max((_to_utc(s.created_at) for s in shelters), default=now)

    # Latest satellite observation (honest timestamp + demo marking)
    scene_stmt = select(SatelliteScene).order_by(desc(SatelliteScene.acquisition_time))
    if not include_demo:
        scene_stmt = scene_stmt.where(SatelliteScene.is_demo.is_(False))
    if incident_id:
        scene_stmt = scene_stmt.where(SatelliteScene.incident_id == incident_id)
    latest_scene = db.execute(scene_stmt.limit(1)).scalars().first()
    if latest_scene:
        obs_summary = {
            "available": True,
            "last_observation_time": _to_utc(latest_scene.acquisition_time or latest_scene.created_at),
            "sensor": latest_scene.sensor,
            "provider": latest_scene.provider,
            "scene_id": latest_scene.scene_id,
            "is_demo": latest_scene.is_demo,
            "notice": (
                "DEMO sample satellite scene metadata (not live acquisition)."
                if latest_scene.is_demo
                else f"Latest recorded {latest_scene.sensor} observation ({latest_scene.provider})."
            ),
        }
    else:
        obs_summary = {
            "available": False,
            "last_observation_time": None,
            "sensor": None,
            "provider": get_settings().satellite_provider,
            "scene_id": None,
            "is_demo": False,
            "notice": "No satellite scenes ingested for active scope. Use CDSE discovery on Disaster Mapping.",
        }

    dis_trend, dis_dir = _compute_24h_trend([i.created_at for i in active_incidents], now)
    alt_trend, alt_dir = _compute_24h_trend(
        [a.issued_at or a.retrieved_at for a in official_alerts] + [n.created_at for n in crit_notifs],
        now,
    )

    kpis = [
        {
            "id": "active_disasters",
            "label": "Active Disasters",
            "value": len(active_incidents),
            "display_value": str(len(active_incidents)),
            "unit": "incidents",
            "description": (
                ", ".join(f"{cnt} {hz}" for hz, cnt in sorted(hazard_counts.items()))
                if hazard_counts
                else "No active incidents recorded in database"
            ),
            "trend": dis_trend,
            "trend_direction": dis_dir,
            "severity": _highest_severity([i.severity for i in active_incidents]),
            "status": "available",
            "is_demo": demo_only or has_demo,
            "detail_route": "/explore",
            "breakdown": {"by_hazard": hazard_counts, "demo_count": sum(1 for i in active_incidents if i.is_demo)},
            "last_updated": max((_to_utc(i.updated_at) for i in active_incidents), default=now),
        },
        {
            "id": "people_affected",
            "label": "People Affected",
            "value": pop_total,
            "display_value": f"{pop_total:,}" if pop_total is not None else "N/A",
            "unit": "people" if pop_total is not None else None,
            "description": (
                f"Gridded raster exposure across {pop_completed_count} analyzed incident(s)"
                if pop_total is not None
                else "Unavailable — requires permitted WorldPop/GPW population raster"
            ),
            "trend": "Raster model estimate" if pop_total is not None else "Dataset unavailable",
            "trend_direction": "neutral" if pop_total is not None else "unavailable",
            "severity": "critical" if (pop_total or 0) >= 10000 else "high" if (pop_total or 0) > 0 else "unavailable",
            "status": "available" if pop_total is not None else "unavailable",
            "is_demo": pop_is_demo or demo_only,
            "detail_route": "/impact",
            "breakdown": {"analyzed_incidents": pop_completed_count},
            "last_updated": max((_to_utc(ts) for ts in pop_timestamps if ts), default=now),
        },
        {
            "id": "critical_alerts",
            "label": "Critical Alerts",
            "value": critical_alert_count,
            "display_value": str(critical_alert_count),
            "unit": "alerts",
            "description": (
                f"{len(official_alerts)} official bulletin(s), {len(crit_notifs)} ops alert(s), "
                f"{len(crit_incidents)} high/critical incident(s)"
            ),
            "trend": alt_trend,
            "trend_direction": alt_dir,
            "severity": "critical" if critical_alert_count > 0 else "normal",
            "status": "available",
            "is_demo": demo_only and len(official_alerts) == 0,
            "detail_route": "/watch",
            "breakdown": {
                "official_alerts": len(official_alerts),
                "ops_notifications": len(crit_notifs),
                "high_critical_incidents": len(crit_incidents),
            },
            "last_updated": max(
                [_to_utc(a.retrieved_at) for a in official_alerts if a.retrieved_at]
                + [_to_utc(n.created_at) for n in crit_notifs if n.created_at],
                default=now,
            ),
        },
        {
            "id": "active_rescue_teams",
            "label": "Active Rescue Teams",
            "value": active_team_cnt if team_total else None,
            "display_value": str(active_team_cnt) if team_total else "N/A",
            "unit": "teams" if team_total else None,
            "description": (
                f"{deployed_team_cnt} deployed · {active_team_cnt - deployed_team_cnt} standby "
                f"(of {team_total} registered)"
                if team_total
                else "No rescue teams registered for current scope"
            ),
            "trend": team_trend,
            "trend_direction": team_dir,
            "severity": "normal" if active_team_cnt else "unavailable",
            "status": "available" if team_total else "unavailable",
            "is_demo": team_has_demo,
            "detail_route": "/rescue",
            "breakdown": {
                "total": team_total,
                "deployed": deployed_team_cnt,
                "available": avail_team_cnt,
            },
            "last_updated": team_last_upd,
        },
        {
            "id": "operational_hospitals",
            "label": "Operational Hospitals",
            "value": hosp_op if hosp_total else None,
            "display_value": str(hosp_op) if hosp_total else "N/A",
            "unit": "hospitals" if hosp_total else None,
            "description": (
                f"{hosp_open} confirmed open · "
                f"{hosp_total - hosp_op} unavailable (of {hosp_total})"
                if hosp_total
                else "No hospital records loaded (run OSM ingest on Impact page)"
            ),
            "trend": f"{hosp_total} mapped" if hosp_total else "No baseline",
            "trend_direction": "neutral" if hosp_total else "unavailable",
            "severity": (
                "high"
                if hosp_total and hosp_op < hosp_total
                else "normal"
                if hosp_total
                else "unavailable"
            ),
            "status": "available" if hosp_total else "unavailable",
            "is_demo": hosp_has_demo,
            "detail_route": "/impact",
            "breakdown": {
                "total": hosp_total,
                "operational": hosp_op,
                "unavailable": hosp_total - hosp_op,
            },
            "last_updated": hosp_last_upd,
        },
        {
            "id": "active_relief_shelters",
            "label": "Active Relief Shelters",
            "value": shl_active if shl_total else None,
            "display_value": str(shl_active) if shl_total else "N/A",
            "unit": "shelters" if shl_total else None,
            "description": (
                f"{shl_active} active of {shl_total} mapped shelter facilities"
                if shl_total
                else "No relief shelter records loaded in database"
            ),
            "trend": f"{shl_total} mapped" if shl_total else "No baseline",
            "trend_direction": "neutral" if shl_total else "unavailable",
            "severity": "normal" if shl_active else "unavailable",
            "status": "available" if shl_total else "unavailable",
            "is_demo": shl_has_demo,
            "detail_route": "/rescue",
            "breakdown": {
                "total": shl_total,
                "active": shl_active,
                "unavailable": shl_total - shl_active,
            },
            "last_updated": shl_last_upd,
        },
    ]

    return {
        "last_updated": now,
        "data_scope": {
            "total_incidents": len(all_incidents),
            "active_count": len(active_incidents),
            "demo_count": sum(1 for i in active_incidents if i.is_demo),
            "historical_count": sum(1 for i in all_incidents if i.mode == "historical"),
            "has_demo_data": has_demo,
            "include_demo": include_demo,
        },
        "kpis": kpis,
        "severity_breakdown": severity_breakdown,
        "last_satellite_observation": obs_summary,
    }


def get_national_map_layers(
    db: Session,
    include_demo: bool = True,
    hazard: Optional[str] = None,
    severity: Optional[str] = None,
    state: Optional[str] = None,
    q: Optional[str] = None,
    use_cache: bool = True,
) -> Dict[str, Any]:
    """
    Build unified GeoJSON FeatureCollections for the National Live Disaster Map.
    Uses bounded TTL caching and PostGIS server-side ST_AsGeoJSON simplification on PostgreSQL.
    """
    pg_mode = is_postgresql_session(db)
    cache_key = (
        f"dashboard:map:{int(include_demo)}:{hazard or '*'}:{severity or '*'}:{state or '*'}:{q or '*'}"
    )
    return dashboard_cache.get_or_compute(
        cache_key,
        ttl_seconds=20.0,
        use_cache=bool(use_cache and pg_mode),
        compute_fn=lambda: _get_national_map_layers_uncached(
            db, include_demo=include_demo, hazard=hazard, severity=severity, state=state, q=q, pg_mode=pg_mode
        ),
    )


def _get_national_map_layers_uncached(
    db: Session,
    include_demo: bool = True,
    hazard: Optional[str] = None,
    severity: Optional[str] = None,
    state: Optional[str] = None,
    q: Optional[str] = None,
    pg_mode: bool = False,
) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    incidents = _load_scoped_incidents(db, include_demo=include_demo, active_only=False)

    filtered: List[DisasterIncident] = []
    q_norm = q.strip().lower() if q else ""
    state_norm = state.strip().lower() if state else ""
    for inc in incidents:
        if hazard and inc.hazard_type.lower() != hazard.lower():
            continue
        if severity and (inc.severity or "").lower() != severity.lower():
            continue
        if state_norm and state_norm not in (inc.state or "").lower():
            continue
        if q_norm:
            haystack = " ".join([
                inc.name or "",
                inc.state or "",
                inc.district or "",
                " ".join(inc.place_names or []),
            ]).lower()
            if q_norm not in haystack:
                continue
        filtered.append(inc)

    inc_ids = [i.id for i in filtered]

    # Preload related operations, flood areas, and population per incident in batch queries
    missions_by_inc: Dict[str, List[RescueMission]] = {}
    teams_by_inc: Dict[str, List[RescueTeam]] = {}
    flood_by_inc: Dict[str, FloodResult] = {}
    pop_by_inc: Dict[str, PopulationExposure] = {}

    if inc_ids:
        for m in db.execute(select(RescueMission).where(RescueMission.incident_id.in_(inc_ids))).scalars().all():
            missions_by_inc.setdefault(m.incident_id, []).append(m)
        for t in db.execute(select(RescueTeam).where(RescueTeam.incident_id.in_(inc_ids))).scalars().all():
            teams_by_inc.setdefault(t.incident_id, []).append(t)
        for fr in db.execute(
            select(FloodResult)
            .where(FloodResult.incident_id.in_(inc_ids))
            .order_by(desc(FloodResult.processing_timestamp))
        ).scalars().all():
            if fr.incident_id not in flood_by_inc:
                flood_by_inc[fr.incident_id] = fr
        for pop in db.execute(
            select(PopulationExposure)
            .where(PopulationExposure.incident_id.in_(inc_ids))
            .order_by(desc(PopulationExposure.processing_timestamp))
        ).scalars().all():
            if pop.incident_id not in pop_by_inc:
                pop_by_inc[pop.incident_id] = pop

    disaster_features: List[Dict[str, Any]] = []
    cyclone_features: List[Dict[str, Any]] = []
    earthquake_features: List[Dict[str, Any]] = []
    landslide_features: List[Dict[str, Any]] = []
    fire_features: List[Dict[str, Any]] = []
    area_features: List[Dict[str, Any]] = []

    for inc in filtered:
        coords = geom_to_centroid_lonlat(inc.centroid_geom)
        if coords is None and inc.affected_area_geom is not None:
            coords = geom_to_centroid_lonlat(inc.affected_area_geom)
        if coords is None:
            continue

        pop = pop_by_inc.get(inc.id)
        fres = flood_by_inc.get(inc.id)
        inc_missions = missions_by_inc.get(inc.id, [])
        inc_teams = teams_by_inc.get(inc.id, [])
        src_org = inc.sources[0].source_organization if inc.sources else "RESQ-X Registry"
        ver_status = inc.sources[0].official_verification_status if inc.sources else ("demo" if inc.is_demo else "unverified")

        feat = {
            "type": "Feature",
            "id": inc.id,
            "geometry": {"type": "Point", "coordinates": coords},
            "properties": {
                "id": inc.id,
                "feature_type": "incident",
                "name": inc.name,
                "hazard_type": inc.hazard_type,
                "severity": (inc.severity or "unknown").lower(),
                "status": inc.status,
                "mode": inc.mode,
                "state": inc.state,
                "district": inc.district,
                "location": _format_location(inc.state, inc.district, inc.place_names, inc.country),
                "reported_at": (_to_utc(inc.start_date or inc.created_at) or now).isoformat(),
                "updated_at": (_to_utc(inc.updated_at) or now).isoformat(),
                "source_data": src_org,
                "verification_status": ver_status,
                "affected_population": pop.total_exposed if pop and pop.status == "completed" else None,
                "population_status": pop.status if pop else "unavailable",
                "coordinates": coords,
                "bbox": geom_to_bbox(inc.affected_area_geom),
                "flood_area_km2": fres.total_area_km2 if fres else None,
                "active_missions_count": sum(1 for m in inc_missions if m.status != "completed"),
                "rescue_teams_count": len(inc_teams),
                "missions_summary": [
                    {"id": m.id, "title": m.title, "status": m.status, "priority": m.priority_level}
                    for m in inc_missions[:4]
                ],
                "is_demo": inc.is_demo,
                "data_role": inc.data_role,
            },
        }
        disaster_features.append(feat)
        hz = (inc.hazard_type or "unknown").lower()
        if hz == "cyclone":
            cyclone_features.append(feat)
        elif hz == "earthquake":
            earthquake_features.append(feat)
        elif hz == "landslide":
            landslide_features.append(feat)
        elif hz in ("wildfire", "fire"):
            fire_features.append(feat)

        if inc.affected_area_geom is not None:
            gj = geom_to_geojson(inc.affected_area_geom)
            if gj:
                area_features.append({
                    "type": "Feature",
                    "id": f"area_{inc.id}",
                    "geometry": gj,
                    "properties": {
                        "id": inc.id,
                        "feature_type": "incident_boundary",
                        "name": inc.name,
                        "hazard_type": inc.hazard_type,
                        "severity": (inc.severity or "unknown").lower(),
                        "is_demo": inc.is_demo,
                    },
                })

    # Flood Risk: FloodPolygon (server-side PostGIS ST_SimplifyPreserveTopology on PostgreSQL) + VulnerabilityAssessment
    flood_features: List[Dict[str, Any]] = []
    if inc_ids:
        if pg_mode:
            flood_features.extend(
                DashboardRepository(db).get_map_flood_features_simplified(inc_ids)
            )
        else:
            for fp in db.execute(
                select(FloodPolygon).where(
                    FloodPolygon.incident_id.in_(inc_ids),
                    FloodPolygon.data_role != "validation_reference",
                )
            ).scalars().all():
                gj = geom_to_geojson(fp.geom)
                if gj:
                    flood_features.append({
                        "type": "Feature",
                        "id": fp.id,
                        "geometry": gj,
                        "properties": {
                            "id": fp.id,
                            "incident_id": fp.incident_id,
                            "feature_type": "flood_polygon",
                            "name": f"Flood Extent ({fp.severity_class or 'mapped'})",
                            "severity_class": fp.severity_class,
                            "area_km2": fp.area_km2,
                            "source_data": fp.source_data,
                            "is_demo": fp.is_demo,
                            "data_role": fp.data_role,
                        },
                    })

    vuln_stmt = select(VulnerabilityAssessment)
    if not include_demo:
        vuln_stmt = vuln_stmt.where(VulnerabilityAssessment.is_demo.is_(False))
    for v in db.execute(vuln_stmt).scalars().all():
        gj = geom_to_geojson(v.geom)
        if gj:
            flood_features.append({
                "type": "Feature",
                "id": v.id,
                "geometry": gj,
                "properties": {
                    "id": v.id,
                    "incident_id": v.incident_id,
                    "feature_type": "vulnerability_zone",
                    "name": v.region_name,
                    "severity_class": v.susceptibility_level,
                    "source_data": v.source_data,
                    "is_demo": v.is_demo,
                    "data_role": v.data_role,
                },
            })

    # Rescue teams, hospitals, shelters, population exposure
    rescue_features: List[Dict[str, Any]] = []
    hospital_features: List[Dict[str, Any]] = []
    shelter_features: List[Dict[str, Any]] = []
    pop_features: List[Dict[str, Any]] = []

    if inc_ids:
        for team in db.execute(select(RescueTeam).where(RescueTeam.incident_id.in_(inc_ids))).scalars().all():
            gj = geom_to_geojson(team.current_geom)
            if gj:
                rescue_features.append({
                    "type": "Feature",
                    "id": team.id,
                    "geometry": gj,
                    "properties": {
                        "id": team.id,
                        "incident_id": team.incident_id,
                        "feature_type": "rescue_team",
                        "name": team.name,
                        "team_type": team.team_type,
                        "status": team.status,
                        "capacity": team.capacity,
                        "updated_at": (_to_utc(team.updated_at) or now).isoformat(),
                        "is_demo": team.is_demo,
                    },
                })

        for ast in db.execute(
            select(InfrastructureAsset).where(
                InfrastructureAsset.incident_id.in_(inc_ids),
                InfrastructureAsset.asset_type.in_(["hospital", "shelter"]),
            )
        ).scalars().all():
            gj = geom_to_geojson(ast.geom)
            if not gj:
                continue
            feat = {
                "type": "Feature",
                "id": ast.id,
                "geometry": gj,
                "properties": {
                    "id": ast.id,
                    "incident_id": ast.incident_id,
                    "feature_type": ast.asset_type,
                    "name": ast.name,
                    "operational_status": ast.operational_status,
                    "exposure_status": ast.exposure_status,
                    "source_data": ast.source_data,
                    "attributes": ast.attributes or {},
                    "is_demo": ast.is_demo,
                },
            }
            if ast.asset_type == "hospital":
                hospital_features.append(feat)
            else:
                shelter_features.append(feat)

        for stl in db.execute(select(Settlement).where(Settlement.incident_id.in_(inc_ids))).scalars().all():
            if stl.exposure_status != "potentially_exposed" and stl.population_estimate is None:
                continue
            gj = geom_to_geojson(stl.geom)
            if gj:
                pop_features.append({
                    "type": "Feature",
                    "id": f"pop_stl_{stl.id}",
                    "geometry": gj,
                    "properties": {
                        "id": stl.id,
                        "incident_id": stl.incident_id,
                        "feature_type": "settlement",
                        "name": stl.name,
                        "exposure_status": stl.exposure_status,
                        "isolation_status": stl.isolation_status,
                        "population_estimate": stl.population_estimate,
                        "is_demo": stl.is_demo,
                    },
                })

    # Real Admin / Place boundaries from PostGIS (never fabricated!)
    boundary_features = list(area_features)
    for plc in db.execute(select(Place).where(Place.boundary_geom.is_not(None)).limit(100)).scalars().all():
        gj = geom_to_geojson(plc.boundary_geom)
        if gj:
            boundary_features.append({
                "type": "Feature",
                "id": plc.id,
                "geometry": gj,
                "properties": {
                    "id": plc.id,
                    "feature_type": "admin_boundary",
                    "name": plc.name,
                    "state": plc.state,
                    "district": plc.district,
                    "source_data": plc.attribution,
                    "is_demo": False,
                },
            })

    # Satellite footprints & latest observation
    sat_features: List[Dict[str, Any]] = []
    latest_scene: Optional[SatelliteScene] = None
    scene_stmt = select(SatelliteScene).order_by(desc(SatelliteScene.acquisition_time))
    if not include_demo:
        scene_stmt = scene_stmt.where(SatelliteScene.is_demo.is_(False))
    for scn in db.execute(scene_stmt.limit(20)).scalars().all():
        if latest_scene is None:
            latest_scene = scn
        gj = geom_to_geojson(scn.bbox_geom)
        if gj:
            sat_features.append({
                "type": "Feature",
                "id": scn.id,
                "geometry": gj,
                "properties": {
                    "id": scn.id,
                    "incident_id": scn.incident_id,
                    "feature_type": "satellite_scene",
                    "name": f"{scn.sensor} ({scn.role})",
                    "acquisition_time": (_to_utc(scn.acquisition_time) or scn.created_at).isoformat(),
                    "provider": scn.provider,
                    "is_demo": scn.is_demo,
                },
            })

    def _fc(layer_id: str, feats: List[Dict[str, Any]], attr: str) -> Dict[str, Any]:
        return {
            "type": "FeatureCollection",
            "layer": layer_id,
            "status": "available" if feats else "empty",
            "source_attribution": attr,
            "features": feats,
        }

    return {
        "generated_at": now,
        "default_center": [78.9629, 22.5937],
        "default_zoom": 4.3,
        "boundaries_available": len(boundary_features) > 0,
        "boundaries_notice": (
            f"{len(boundary_features)} PostGIS incident/place boundary polygon(s) loaded."
            if boundary_features
            else "No state/district boundary polygons loaded in PostGIS yet."
        ),
        "observation_summary": {
            "available": latest_scene is not None,
            "last_observation_time": (
                _to_utc(latest_scene.acquisition_time or latest_scene.created_at) if latest_scene else None
            ),
            "sensor": latest_scene.sensor if latest_scene else None,
            "provider": latest_scene.provider if latest_scene else get_settings().satellite_provider,
            "is_demo": latest_scene.is_demo if latest_scene else False,
            "notice": (
                "DEMO sample satellite observation (not live feed)."
                if latest_scene and latest_scene.is_demo
                else f"Latest recorded {latest_scene.sensor} scene."
                if latest_scene
                else "No satellite observations recorded yet."
            ),
        },
        "layers": {
            "active_disasters": _fc("active_disasters", disaster_features, "RESQ-X Incident Registry"),
            "flood_risk": _fc("flood_risk", flood_features, "RESQ-X Flood & Terrain Susceptibility"),
            "cyclone_alerts": _fc("cyclone_alerts", cyclone_features, "RESQ-X Cyclone Monitor"),
            "earthquake_activity": _fc("earthquake_activity", earthquake_features, "USGS / Official Seismic Feed"),
            "landslide_risk": _fc("landslide_risk", landslide_features, "RESQ-X Landslide Registry"),
            "fire_incidents": _fc("fire_incidents", fire_features, "RESQ-X Wildfire Registry"),
            "rescue_locations": _fc("rescue_locations", rescue_features, "RESQ-X Operations"),
            "relief_shelters": _fc("relief_shelters", shelter_features, "OpenStreetMap / Operations"),
            "hospitals": _fc("hospitals", hospital_features, "OpenStreetMap / Operations"),
            "population_exposure": _fc("population_exposure", pop_features, "Settlement Exposure & WorldPop/GPW"),
            "admin_boundaries": _fc("admin_boundaries", boundary_features, "PostGIS Incident & Place Boundaries"),
            "satellite_footprints": _fc("satellite_footprints", sat_features, "CDSE / Satellite Catalogue"),
        },
    }


def get_activity_feed(
    db: Session,
    include_demo: bool = True,
    incident_id: Optional[str] = None,
    limit: int = 50,
) -> Dict[str, Any]:
    """Build real deduplicated activity timeline strictly from PostgreSQL records."""
    now = datetime.now(timezone.utc)
    incidents = _load_scoped_incidents(db, include_demo=include_demo, incident_id=incident_id, active_only=False)
    inc_by_id = {i.id: i for i in incidents}
    target_ids = list(inc_by_id.keys())

    events_by_id: Dict[str, Dict[str, Any]] = {}

    def _add_event(ev: Dict[str, Any]) -> None:
        if ev["id"] not in events_by_id:
            events_by_id[ev["id"]] = ev

    for inc in incidents:
        loc = _format_location(inc.state, inc.district, inc.place_names, inc.country)
        coords = geom_to_centroid_lonlat(inc.centroid_geom)
        src = inc.sources[0].source_organization if inc.sources else "RESQ-X Registry"
        ver = inc.sources[0].official_verification_status if inc.sources else ("demo" if inc.is_demo else "unverified")
        is_resolved = (inc.status or "").lower() in ("resolved", "closed", "archived")
        _add_event({
            "id": f"inc_evt_{inc.id}_{inc.version}",
            "activity_type": "incident_resolved" if is_resolved else "disaster_reported",
            "description": (
                f"Incident resolved/archived: {inc.name}"
                if is_resolved
                else f"Disaster reported ({inc.hazard_type}): {inc.name}"
            ),
            "timestamp": _to_utc(inc.updated_at if is_resolved else (inc.start_date or inc.created_at)) or now,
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
            "timestamp": _to_utc(alt.issued_at or alt.retrieved_at) or now,
            "location": alt.region_text or (_format_location(inc.state, inc.district) if inc else "India"),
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
                "timestamp": _to_utc(fr.created_at) or now,
                "location": _format_location(inc.state, inc.district) if inc else "Field Site",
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
                "timestamp": _to_utc(msn.updated_at or msn.created_at) or now,
                "location": _format_location(inc.state, inc.district) if inc else "Operations Sector",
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
                "timestamp": _to_utc(scn.acquisition_time or scn.created_at) or now,
                "location": _format_location(inc.state, inc.district) if inc else "India AOI",
                "category": "satellite",
                "severity": "info",
                "source": scn.provider,
                "verification_status": "demo" if scn.is_demo else "satellite_observed",
                "incident_id": scn.incident_id,
                "coordinates": geom_to_centroid_lonlat(inc.centroid_geom) if inc else None,
                "is_demo": scn.is_demo,
            })

        # Active shelters
        shl_stmt = select(InfrastructureAsset).where(
            InfrastructureAsset.asset_type == "shelter",
            InfrastructureAsset.operational_status == "open",
        ).order_by(desc(InfrastructureAsset.created_at)).limit(15)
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
                "timestamp": _to_utc(shl.created_at) or now,
                "location": _format_location(inc.state, inc.district) if inc else "Relief Sector",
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
                "timestamp": _to_utc(aud.created_at) or now,
                "location": _format_location(inc.state, inc.district) if inc else "RESQ-X Platform",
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


def _extract_numeric_attr(attrs: Optional[dict], keys: Tuple[str, ...]) -> Optional[int]:
    if not attrs:
        return None
    for k in keys:
        val = attrs.get(k)
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            return int(val)
        if isinstance(val, str) and val.isdigit():
            return int(val)
    return None


def get_operations_status(
    db: Session,
    include_demo: bool = True,
    incident_id: Optional[str] = None,
) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    active_incidents = _load_scoped_incidents(db, include_demo=include_demo, incident_id=incident_id, active_only=True)
    target_ids = [i.id for i in active_incidents]

    team_stmt = select(RescueTeam)
    asset_stmt = select(InfrastructureAsset).where(InfrastructureAsset.asset_type.in_(["hospital", "shelter"]))
    res_stmt = select(ResourceInventory)
    msn_stmt = select(RescueMission)
    fr_stmt = select(FieldReport).where(FieldReport.report_type == "rescue_needed")

    if target_ids:
        team_stmt = team_stmt.where(RescueTeam.incident_id.in_(target_ids))
        asset_stmt = asset_stmt.where(InfrastructureAsset.incident_id.in_(target_ids))
        res_stmt = res_stmt.where(ResourceInventory.incident_id.in_(target_ids))
        msn_stmt = msn_stmt.where(RescueMission.incident_id.in_(target_ids))
        fr_stmt = fr_stmt.where(FieldReport.incident_id.in_(target_ids))
    elif incident_id:
        # Requested incident doesn't exist or is archived -> filter to that id (returns empty cleanly)
        team_stmt = team_stmt.where(RescueTeam.incident_id == incident_id)
        asset_stmt = asset_stmt.where(InfrastructureAsset.incident_id == incident_id)
        res_stmt = res_stmt.where(ResourceInventory.incident_id == incident_id)
        msn_stmt = msn_stmt.where(RescueMission.incident_id == incident_id)
        fr_stmt = fr_stmt.where(FieldReport.incident_id == incident_id)

    if not include_demo:
        team_stmt = team_stmt.where(RescueTeam.is_demo.is_(False))
        asset_stmt = asset_stmt.where(InfrastructureAsset.is_demo.is_(False))
        res_stmt = res_stmt.where(ResourceInventory.is_demo.is_(False))
        msn_stmt = msn_stmt.where(RescueMission.is_demo.is_(False))
        fr_stmt = fr_stmt.where(FieldReport.is_demo.is_(False))

    teams = db.execute(team_stmt).scalars().all()
    facilities = db.execute(asset_stmt).scalars().all()
    resources = db.execute(res_stmt).scalars().all()
    missions = db.execute(msn_stmt).scalars().all()
    rescue_reports = db.execute(fr_stmt).scalars().all()

    has_demo = (
        any(t.is_demo for t in teams)
        or any(f.is_demo for f in facilities)
        or any(r.is_demo for r in resources)
        or any(m.is_demo for m in missions)
    )

    # Rescue teams
    team_snapshots = [
        {
            "id": t.id,
            "incident_id": t.incident_id,
            "name": t.name,
            "team_type": t.team_type,
            "status": t.status,
            "capacity": t.capacity,
            "last_reported_coords": geom_to_centroid_lonlat(t.current_geom),
            "last_reported_at": _to_utc(t.updated_at),
            "gps_mode": "last_reported_snapshot",
            "is_demo": t.is_demo,
        }
        for t in teams
    ]
    rescue_teams_out = {
        "total_registered": len(teams),
        "available": sum(1 for t in teams if t.status == "available"),
        "deployed": sum(1 for t in teams if t.status in ("deployed", "active")),
        "unavailable": sum(1 for t in teams if t.status in ("unavailable", "offline", "stand_down")),
        "gps_notice": "Live telemetry disabled; displaying last reported database coordinates & timestamps.",
        "teams": team_snapshots,
    }

    # Hospitals
    hospitals = [f for f in facilities if f.asset_type == "hospital"]
    hosp_caps = [_extract_numeric_attr(h.attributes, ("capacity", "beds", "total_beds")) for h in hospitals]
    hosp_cap_vals = [c for c in hosp_caps if c is not None]
    hospitals_out = {
        "total": len(hospitals),
        "operational": sum(1 for h in hospitals if h.operational_status not in ("blocked", "destroyed")),
        "reported_unavailable": sum(1 for h in hospitals if h.operational_status in ("blocked", "destroyed")),
        "capacity_total": sum(hosp_cap_vals) if hosp_cap_vals else None,
        "capacity_status": "available" if hosp_cap_vals else "unavailable",
        "items": [
            {
                "id": h.id,
                "name": h.name,
                "operational_status": h.operational_status,
                "capacity": _extract_numeric_attr(h.attributes, ("capacity", "beds", "total_beds")),
                "is_demo": h.is_demo,
            }
            for h in hospitals
        ],
    }

    # Relief shelters
    shelters = [f for f in facilities if f.asset_type == "shelter"]
    shl_caps = [_extract_numeric_attr(s.attributes, ("capacity", "max_capacity")) for s in shelters]
    shl_occ = [_extract_numeric_attr(s.attributes, ("occupancy", "current_occupancy")) for s in shelters]
    cap_vals = [c for c in shl_caps if c is not None]
    occ_vals = [o for o in shl_occ if o is not None]
    total_cap = sum(cap_vals) if cap_vals else None
    total_occ = sum(occ_vals) if occ_vals else None
    avail_cap = max(0, total_cap - total_occ) if (total_cap is not None and total_occ is not None) else None
    shelters_out = {
        "total": len(shelters),
        "active_shelters": sum(1 for s in shelters if s.operational_status not in ("blocked", "destroyed")),
        "total_capacity": total_cap,
        "occupancy": total_occ,
        "available_capacity": avail_cap,
        "capacity_status": "available" if total_cap is not None else "unavailable",
        "items": [
            {
                "id": s.id,
                "name": s.name,
                "operational_status": s.operational_status,
                "capacity": _extract_numeric_attr(s.attributes, ("capacity", "max_capacity")),
                "occupancy": _extract_numeric_attr(s.attributes, ("occupancy", "current_occupancy")),
                "is_demo": s.is_demo,
            }
            for s in shelters
        ],
    }

    # Resources bucketed for required dashboard categories
    def _empty_bucket() -> Dict[str, Any]:
        return {"available": 0, "allocated": 0, "remaining": 0, "items_count": 0}

    buckets = {
        "rescue_boats": _empty_bucket(),
        "ambulances": _empty_bucket(),
        "emergency_vehicles": _empty_bucket(),
        "medical_supplies": _empty_bucket(),
        "food_and_water": _empty_bucket(),
    }
    raw_items: List[Dict[str, Any]] = []
    for r in resources:
        rem = max(0, r.available_quantity - r.allocated_quantity)
        raw_items.append({
            "id": r.id,
            "incident_id": r.incident_id,
            "resource_type": r.resource_type,
            "unit": r.unit,
            "available_quantity": r.available_quantity,
            "allocated_quantity": r.allocated_quantity,
            "remaining_quantity": rem,
            "location_name": r.location_name,
            "requires_human_review": r.requires_human_review,
            "is_demo": r.is_demo,
        })
        rt = r.resource_type.lower()
        target_bucket = None
        if "boat" in rt:
            target_bucket = "rescue_boats"
        elif "ambulance" in rt:
            target_bucket = "ambulances"
        elif any(k in rt for k in ("vehicle", "truck", "helicopter", "transport")):
            target_bucket = "emergency_vehicles"
        elif any(k in rt for k in ("medical", "med", "kit", "oxygen", "first_aid")):
            target_bucket = "medical_supplies"
        elif any(k in rt for k in ("food", "water", "ration", "relief_pack")):
            target_bucket = "food_and_water"

        if target_bucket:
            b = buckets[target_bucket]
            b["available"] += r.available_quantity
            b["allocated"] += r.allocated_quantity
            b["remaining"] += rem
            b["items_count"] += 1

    resources_out = {
        "total_records": len(resources),
        "requires_human_review": True,
        "categories": buckets,
        "items": raw_items,
    }

    # Rescue requests (from RescueMissions + FieldReports requesting rescue)
    pending_missions = [m for m in missions if m.status == "planned"]
    assigned_missions = [m for m in missions if m.status in ("dispatched", "active", "rerouted")]
    completed_missions = [m for m in missions if m.status == "completed"]
    high_pri_missions = [
        m for m in missions if m.priority_level in ("high", "critical") and m.status != "completed"
    ]
    rescue_requests_out = {
        "total": len(missions) + len(rescue_reports),
        "pending": len(pending_missions) + len(rescue_reports),
        "high_priority": len(high_pri_missions) + len(rescue_reports),
        "assigned": len(assigned_missions),
        "completed": len(completed_missions),
        "field_rescue_reports": len(rescue_reports),
    }

    return {
        "generated_at": now,
        "has_demo_data": has_demo,
        "rescue_teams": rescue_teams_out,
        "hospitals": hospitals_out,
        "relief_shelters": shelters_out,
        "resources": resources_out,
        "rescue_requests": rescue_requests_out,
    }


async def _optional_llm_narrative(context_payload: Dict[str, Any]) -> Tuple[Optional[str], Optional[str]]:
    """
    If LLM_PROVIDER (openai | gemini | anthropic | ollama) is configured, synthesize an
    executive narrative strictly grounded in verified backend data. Otherwise returns (None, None).
    """
    settings = get_settings()
    provider = (settings.llm_provider or "none").strip().lower()
    if provider == "none":
        return None, None
    if provider in ("openai", "gemini", "anthropic") and not settings.llm_api_key:
        return None, None

    prompt = (
        "Summarize the following verified RESQ-X India disaster operations JSON in 3 concise, factual "
        "sentences. Do NOT invent any counts, populations, or forecasts not explicitly present. "
        "Clearly label DEMO data if present.\n\n"
        + json.dumps(context_payload, default=str)[:5000]
    )
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            if provider == "openai":
                base_url = (settings.llm_base_url or "https://api.openai.com/v1").rstrip("/")
                model = settings.llm_model or "gpt-4o-mini"
                resp = await client.post(
                    f"{base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {settings.llm_api_key}"},
                    json={
                        "model": model,
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.1,
                        "max_tokens": 260,
                    },
                )
                if resp.status_code == 200:
                    text = resp.json()["choices"][0]["message"]["content"].strip()
                    if text:
                        return text, f"llm_openai:{model}"

            elif provider == "gemini":
                base_url = (settings.llm_base_url or "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
                model = settings.llm_model or "gemini-2.0-flash"
                resp = await client.post(
                    f"{base_url}/models/{model}:generateContent",
                    params={"key": settings.llm_api_key},
                    json={
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {"temperature": 0.1, "maxOutputTokens": 260},
                    },
                )
                if resp.status_code == 200:
                    candidates = resp.json().get("candidates") or []
                    parts = (candidates[0].get("content") or {}).get("parts") or [] if candidates else []
                    text = "".join(str(p.get("text", "")) for p in parts).strip()
                    if text:
                        return text, f"llm_gemini:{model}"

            elif provider == "anthropic":
                base_url = (settings.llm_base_url or "https://api.anthropic.com/v1").rstrip("/")
                model = settings.llm_model or "claude-3-5-haiku-latest"
                resp = await client.post(
                    f"{base_url}/messages",
                    headers={
                        "x-api-key": settings.llm_api_key,
                        "anthropic-version": "2023-06-01",
                    },
                    json={
                        "model": model,
                        "max_tokens": 260,
                        "temperature": 0.1,
                        "messages": [{"role": "user", "content": prompt}],
                    },
                )
                if resp.status_code == 200:
                    content = resp.json().get("content") or []
                    text = "".join(str(c.get("text", "")) for c in content if c.get("type") == "text").strip()
                    if text:
                        return text, f"llm_anthropic:{model}"

            elif provider == "ollama":
                base_url = (settings.llm_base_url or "http://localhost:11434").rstrip("/")
                model = settings.llm_model or "llama3.1"
                resp = await client.post(
                    f"{base_url}/api/generate",
                    json={"model": model, "prompt": prompt, "stream": False},
                )
                if resp.status_code == 200:
                    text = str(resp.json().get("response", "")).strip()
                    if text:
                        return text, f"llm_ollama:{model}"
    except Exception as exc:
        logger.warning("Optional LLM situation narrative failed; falling back to deterministic synthesis: %s", exc)
    return None, None


async def build_or_get_situation_report(
    db: Session,
    incident_id: Optional[str] = None,
    include_demo: bool = True,
    persist: bool = False,
    actor_role: str = "operator",
) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    if incident_id:
        scoped_target = db.execute(
            select(DisasterIncident).where(DisasterIncident.id == incident_id)
        ).scalars().first()
        if not scoped_target:
            raise ValueError("Incident not found.")

    overview = get_national_overview(db, include_demo=include_demo, incident_id=incident_id)
    intel = priority_service.compute_national_intelligence(db, include_demo=include_demo, incident_id=incident_id)
    ops = get_operations_status(db, include_demo=include_demo, incident_id=incident_id)
    incidents = _load_scoped_incidents(db, include_demo=include_demo, incident_id=incident_id, active_only=True)

    # Check latest persisted report when not explicitly generating a fresh one
    if not persist:
        rpt_stmt = select(SituationReport).order_by(desc(SituationReport.generated_at))
        if incident_id:
            rpt_stmt = rpt_stmt.where(SituationReport.incident_id == incident_id)
        elif not include_demo:
            rpt_stmt = rpt_stmt.where(SituationReport.is_demo.is_(False))
        existing = db.execute(rpt_stmt.limit(1)).scalars().first()
        if existing and isinstance(existing.content_json, dict) and existing.content_json.get("sections"):
            content = existing.content_json
            return {
                "id": existing.id,
                "incident_id": existing.incident_id,
                "title": existing.title,
                "report_status": existing.report_status,
                "report_kind": existing.report_kind,
                "generated_at": _to_utc(existing.generated_at) or now,
                "reviewed_by": existing.reviewed_by,
                "generation_mode": content.get("generation_mode", "deterministic_verified"),
                "is_demo": existing.is_demo,
                "narrative_summary": content.get("narrative_summary", ""),
                "sections": content["sections"],
                "epistemic_summary": content.get("epistemic_summary", intel["epistemic_counts"]),
                "limitations": content.get("limitations", []),
            }

    inc_ids = [i.id for i in incidents]
    alert_stmt = select(OfficialAlert).order_by(desc(OfficialAlert.retrieved_at))
    news_stmt = select(NewsItem).options(load_only(NewsItem.id))
    if incident_id:
        alert_stmt = alert_stmt.where(OfficialAlert.incident_id == incident_id)
        news_stmt = news_stmt.where(NewsItem.incident_id == incident_id)
    alerts = db.execute(alert_stmt.limit(10)).scalars().all()
    news_count = len(db.execute(news_stmt).scalars().all())
    field_reports_count = (
        len(
            db.execute(
                select(FieldReport)
                .options(load_only(FieldReport.id))
                .where(FieldReport.incident_id.in_(inc_ids))
            )
            .scalars()
            .all()
        )
        if inc_ids
        else 0
    )
    isolated_settlements = (
        db.execute(
            select(Settlement)
            .options(load_only(Settlement.id, Settlement.name, Settlement.isolation_status))
            .where(
                Settlement.incident_id.in_(inc_ids),
                Settlement.isolation_status == "isolated",
            )
        )
        .scalars()
        .all()
        if inc_ids
        else []
    )
    blocked_roads_count = (
        len(
            db.execute(
                select(RoadSegment)
                .options(load_only(RoadSegment.id))
                .where(
                    RoadSegment.incident_id.in_(inc_ids),
                    RoadSegment.operational_status.in_(["blocked", "destroyed"]),
                )
            )
            .scalars()
            .all()
        )
        if inc_ids
        else 0
    )

    pop_kpi = next((k for k in overview["kpis"] if k["id"] == "people_affected"), None)
    has_demo = overview["data_scope"]["has_demo_data"]

    # Deterministic resource gaps analysis
    gaps: List[str] = []
    if isolated_settlements and ops["resources"]["categories"]["rescue_boats"]["remaining"] <= 0:
        gaps.append(
            f"{len(isolated_settlements)} isolated settlement(s) require water/air access with 0 remaining boats."
        )
    elif isolated_settlements:
        gaps.append(
            f"{len(isolated_settlements)} isolated settlement(s) ({', '.join(s.name for s in isolated_settlements[:3])}) "
            f"cut off by blocked road/bridge access; {ops['resources']['categories']['rescue_boats']['remaining']} boat unit(s) free."
        )
    if ops["rescue_requests"]["pending"] > ops["rescue_teams"]["available"]:
        gaps.append(
            f"Pending rescue requests ({ops['rescue_requests']['pending']}) exceed available standby teams "
            f"({ops['rescue_teams']['available']})."
        )
    if ops["hospitals"]["reported_unavailable"] > 0:
        gaps.append(f"{ops['hospitals']['reported_unavailable']} hospital(s) reported unavailable or blocked.")
    if ops["relief_shelters"]["capacity_status"] == "unavailable" and ops["relief_shelters"]["total"] > 0:
        gaps.append("Relief shelter bed capacity/occupancy telemetry is not recorded in facility attributes.")
    if pop_kpi and pop_kpi["status"] == "unavailable":
        gaps.append("Gridded population exposure dataset (WorldPop/GPW) is not configured; population headcount is Unavailable.")
    if not gaps:
        gaps.append("No critical resource deficits detected across currently recorded inventory.")

    # Priority recommendations
    rec_alloc = resource_service.recommend_allocations(db, incidents[0].id) if incidents else {"recommendations": []}
    top_risks = intel["items"][:5]

    sections = {
        "overall_situation": {
            "active_disasters": len(incidents),
            "severity_breakdown": overview["severity_breakdown"],
            "has_demo_data": has_demo,
            "isolated_settlements": len(isolated_settlements),
            "blocked_roads": blocked_roads_count,
            "field_confirmations": field_reports_count,
        },
        "active_incidents": [
            {
                "id": inc.id,
                "name": inc.name,
                "hazard_type": inc.hazard_type,
                "severity": inc.severity or "unknown",
                "status": inc.status,
                "location": _format_location(inc.state, inc.district, inc.place_names),
                "is_demo": inc.is_demo,
                "data_role": inc.data_role,
            }
            for inc in incidents
        ],
        "highest_risk_locations": [
            {
                "title": it["title"],
                "location": it["location"],
                "risk_score": it["risk_score"],
                "severity": it["severity"],
                "epistemic_class": it["epistemic_class"],
                "is_demo": it["is_demo"],
            }
            for it in top_risks
        ],
        "affected_population": {
            "status": pop_kpi["status"] if pop_kpi else "unavailable",
            "total_exposed": pop_kpi["value"] if pop_kpi else None,
            "display_value": pop_kpi["display_value"] if pop_kpi else "N/A",
            "note": pop_kpi["description"] if pop_kpi else "Unavailable",
        },
        "critical_alerts": [
            {
                "id": a.id,
                "headline": a.headline,
                "severity": a.severity or "high",
                "issuer": a.issuer,
                "verification_status": a.verification_status,
            }
            for a in alerts[:5]
        ],
        "rescue_operations": {
            "teams_total": ops["rescue_teams"]["total_registered"],
            "teams_deployed": ops["rescue_teams"]["deployed"],
            "teams_available": ops["rescue_teams"]["available"],
            "missions_pending": ops["rescue_requests"]["pending"],
            "missions_assigned": ops["rescue_requests"]["assigned"],
            "missions_completed": ops["rescue_requests"]["completed"],
        },
        "operational_resource_gaps": gaps,
        "recommended_priorities": [
            {
                "title": it["title"],
                "location": it["location"],
                "suggested_action": it["suggested_action"],
                "epistemic_class": it["epistemic_class"],
            }
            for it in top_risks[:4]
        ]
        + [
            {
                "title": f"Resource Allocation — {r['settlement_name']}",
                "location": r["settlement_name"],
                "suggested_action": ", ".join(r["suggested_resources"]),
                "epistemic_class": "rule_based_recommendation",
            }
            for r in rec_alloc.get("recommendations", [])[:2]
        ],
    }

    pop_str = (
        f"{pop_kpi['display_value']} people estimated exposed"
        if pop_kpi and pop_kpi["status"] == "available"
        else "Population exposure is currently Unavailable (no permitted gridded raster configured)"
    )
    demo_prefix = "[INCLUDES DEMO DATA] " if has_demo else ""
    deterministic_narrative = (
        f"{demo_prefix}RESQ-X is tracking {len(incidents)} active disaster incident(s) "
        f"with {len(isolated_settlements)} isolated settlement(s) and {blocked_roads_count} blocked road segment(s). "
        f"{pop_str}. "
        f"Emergency operations report {ops['rescue_teams']['deployed']}/{ops['rescue_teams']['total_registered']} "
        f"rescue teams deployed, {ops['rescue_requests']['pending']} pending rescue request(s), and "
        f"{len(alerts)} official alert(s) ({news_count} unverified media item(s) excluded from operational totals)."
    )

    llm_text, llm_mode = await _optional_llm_narrative({
        "overview": sections["overall_situation"],
        "affected_population": sections["affected_population"],
        "rescue_operations": sections["rescue_operations"],
        "resource_gaps": gaps,
    })
    narrative = llm_text or deterministic_narrative
    gen_mode = llm_mode or "deterministic_verified"

    limitations = [
        "Strictly derived from backend database records; unverified media items are never counted as confirmed impacts.",
        "Satellite flood/exposure classifications represent potential exposure and require field confirmation.",
    ]
    if has_demo:
        limitations.insert(0, "DEMO DATA PRESENT: Metrics include synthetic demonstration records flagged with DEMO badges.")
    if gen_mode == "deterministic_verified":
        limitations.append("Generated via deterministic verified synthesis (LLM_PROVIDER=none or API key unset).")

    epistemic_summary = {
        **intel["epistemic_counts"],
        "demo_records": sum(1 for i in incidents if i.is_demo),
    }

    title = (
        f"National Disaster Situation Report ({now.strftime('%d %b %Y %H:%M UTC')})"
        if not incident_id
        else f"Incident Situation Report — {incidents[0].name if incidents else incident_id}"
    )

    if persist and incidents:
        target_inc = incidents[0]
        rpt = SituationReport(
            id=new_id("rpt"),
            incident_id=target_inc.id,
            title=title[:250],
            report_status="DRAFT",
            report_kind="demo" if target_inc.is_demo else "operational",
            incident_version=target_inc.version,
            content_json={
                "narrative_summary": narrative,
                "generation_mode": gen_mode,
                "sections": sections,
                "epistemic_summary": epistemic_summary,
                "limitations": limitations,
            },
            generated_at=now,
            is_demo=has_demo,
        )
        db.add(rpt)
        record_audit(
            db,
            action="situation_report_generated",
            entity_type="SituationReport",
            entity_id=rpt.id,
            incident_id=target_inc.id,
            actor_role=actor_role,
            details={"generation_mode": gen_mode, "is_demo": rpt.is_demo},
        )
        db.commit()
        db.refresh(rpt)
        return {
            "id": rpt.id,
            "incident_id": rpt.incident_id,
            "title": rpt.title,
            "report_status": rpt.report_status,
            "report_kind": rpt.report_kind,
            "generated_at": _to_utc(rpt.generated_at) or now,
            "reviewed_by": rpt.reviewed_by,
            "generation_mode": gen_mode,
            "is_demo": rpt.is_demo,
            "narrative_summary": narrative,
            "sections": sections,
            "epistemic_summary": epistemic_summary,
            "limitations": limitations,
        }

    return {
        "id": None,
        "incident_id": incident_id,
        "title": title,
        "report_status": "SNAPSHOT",
        "report_kind": "demo" if has_demo else "operational",
        "generated_at": now,
        "reviewed_by": None,
        "generation_mode": gen_mode,
        "is_demo": has_demo,
        "narrative_summary": narrative,
        "sections": sections,
        "epistemic_summary": epistemic_summary,
        "limitations": limitations,
    }


def mark_situation_report_reviewed(
    db: Session,
    report_id: str,
    reviewed_by: str,
    actor_role: str = "operator",
) -> Optional[Dict[str, Any]]:
    rpt = db.get(SituationReport, report_id)
    if not rpt:
        return None
    rpt.report_status = "REVIEWED"
    rpt.reviewed_by = reviewed_by.strip()
    record_audit(
        db,
        action="situation_report_reviewed",
        entity_type="SituationReport",
        entity_id=rpt.id,
        incident_id=rpt.incident_id,
        actor_role=actor_role,
        details={"reviewed_by": rpt.reviewed_by},
    )
    db.commit()
    db.refresh(rpt)
    content = rpt.content_json or {}
    return {
        "id": rpt.id,
        "incident_id": rpt.incident_id,
        "title": rpt.title,
        "report_status": rpt.report_status,
        "report_kind": rpt.report_kind,
        "generated_at": _to_utc(rpt.generated_at) or datetime.now(timezone.utc),
        "reviewed_by": rpt.reviewed_by,
        "generation_mode": content.get("generation_mode", "deterministic_verified"),
        "is_demo": rpt.is_demo,
        "narrative_summary": content.get("narrative_summary", ""),
        "sections": content.get("sections", {}),
        "epistemic_summary": content.get("epistemic_summary", {}),
        "limitations": content.get("limitations", []),
    }
