from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.geospatial import InfrastructureAsset, PopulationExposure, SatelliteScene
from app.models.incident import AppNotification, DisasterIncident
from app.models.operations import OfficialAlert, RescueTeam
from app.repositories import DashboardRepository
from app.services.command_center.common import (
    ACTIVE_INCIDENT_EXCLUSIONS,
    compute_24h_trend,
    format_bucket_trend,
    highest_severity,
    to_utc,
)


def _compute_population_totals(
    db: Session,
    active_ids: List[str],
    dash_repo: Optional[DashboardRepository],
) -> Tuple[Optional[int], int, List[Optional[datetime]], bool]:
    pop_total: Optional[int] = None
    pop_completed_count = 0
    pop_timestamps: List[Optional[datetime]] = []
    pop_is_demo = False
    if not active_ids:
        return pop_total, pop_completed_count, pop_timestamps, pop_is_demo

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

    return pop_total, pop_completed_count, pop_timestamps, pop_is_demo


def _compute_team_and_facility_counts(
    db: Session,
    active_ids: List[str],
    incident_id: Optional[str],
    include_demo: bool,
    now: datetime,
    pg_counts: Optional[Tuple[Dict[str, Any], Dict[str, Any]]],
) -> Dict[str, Any]:
    if pg_counts is not None:
        team_stats, fac_stats = pg_counts
        return {
            "team_total": team_stats["total"],
            "active_team_cnt": team_stats["active"],
            "deployed_team_cnt": team_stats["deployed"],
            "avail_team_cnt": team_stats["available"],
            "team_has_demo": team_stats["has_demo"],
            "team_last_upd": to_utc(team_stats["last_updated"]) or now,
            "team_trend_tuple": format_bucket_trend(team_stats["recent_24h"], team_stats["prev_24h"]),
            "hosp_total": fac_stats["hospital"]["total"],
            "hosp_op": fac_stats["hospital"]["operational"],
            "hosp_open": fac_stats["hospital"]["confirmed_open"],
            "hosp_has_demo": fac_stats["hospital"]["has_demo"],
            "hosp_last_upd": to_utc(fac_stats["hospital"]["last_updated"]) or now,
            "shl_total": fac_stats["shelter"]["total"],
            "shl_active": fac_stats["shelter"]["operational"],
            "shl_has_demo": fac_stats["shelter"]["has_demo"],
            "shl_last_upd": to_utc(fac_stats["shelter"]["last_updated"]) or now,
        }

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

    return {
        "team_total": len(teams),
        "active_team_cnt": len(active_teams),
        "deployed_team_cnt": len(deployed_teams),
        "avail_team_cnt": sum(1 for t in teams if t.status == "available"),
        "team_has_demo": any(t.is_demo for t in teams),
        "team_last_upd": max((to_utc(t.updated_at) for t in teams), default=now),
        "team_trend_tuple": compute_24h_trend([t.updated_at for t in teams], now),
        "hosp_total": len(hospitals),
        "hosp_op": len(operational_hospitals),
        "hosp_open": sum(1 for h in hospitals if h.operational_status == "open"),
        "hosp_has_demo": any(h.is_demo for h in hospitals),
        "hosp_last_upd": max((to_utc(h.created_at) for h in hospitals), default=now),
        "shl_total": len(shelters),
        "shl_active": len(active_shelters),
        "shl_has_demo": any(s.is_demo for s in shelters),
        "shl_last_upd": max((to_utc(s.created_at) for s in shelters), default=now),
    }


def _latest_satellite_observation(
    db: Session,
    include_demo: bool,
    incident_id: Optional[str],
    settings_fn: Callable[[], Any],
) -> Dict[str, Any]:
    scene_stmt = select(SatelliteScene).order_by(desc(SatelliteScene.acquisition_time))
    if not include_demo:
        scene_stmt = scene_stmt.where(SatelliteScene.is_demo.is_(False))
    if incident_id:
        scene_stmt = scene_stmt.where(SatelliteScene.incident_id == incident_id)
    latest_scene = db.execute(scene_stmt.limit(1)).scalars().first()
    if latest_scene:
        return {
            "available": True,
            "last_observation_time": to_utc(latest_scene.acquisition_time or latest_scene.created_at),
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
    return {
        "available": False,
        "last_observation_time": None,
        "sensor": None,
        "provider": settings_fn().satellite_provider,
        "scene_id": None,
        "is_demo": False,
        "notice": "No satellite scenes ingested for active scope. Use CDSE discovery on Disaster Mapping.",
    }


def compute_national_overview(
    db: Session,
    include_demo: bool = True,
    incident_id: Optional[str] = None,
    pg_mode: bool = False,
    pg_counts_loader: Optional[Callable[[List[str]], Tuple[Dict[str, Any], Dict[str, Any]]]] = None,
    settings_fn: Callable[[], Any] = get_settings,
) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    all_inc_stmt = select(DisasterIncident)
    if not include_demo:
        all_inc_stmt = all_inc_stmt.where(DisasterIncident.is_demo.is_(False))
    if incident_id:
        all_inc_stmt = all_inc_stmt.where(DisasterIncident.id == incident_id)
    all_incidents = db.execute(all_inc_stmt).scalars().all()

    active_incidents = [
        inc for inc in all_incidents if (inc.status or "").lower() not in ACTIVE_INCIDENT_EXCLUSIONS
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

    dash_repo = DashboardRepository(db) if pg_mode else None
    pop_total, pop_completed_count, pop_timestamps, pop_is_demo = _compute_population_totals(
        db, active_ids, dash_repo
    )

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

    pg_counts = pg_counts_loader(active_ids) if (pg_mode and pg_counts_loader is not None) else None
    tf = _compute_team_and_facility_counts(db, active_ids, incident_id, include_demo, now, pg_counts)
    team_trend, team_dir = tf["team_trend_tuple"]
    obs_summary = _latest_satellite_observation(db, include_demo, incident_id, settings_fn)

    dis_trend, dis_dir = compute_24h_trend([i.created_at for i in active_incidents], now)
    alt_trend, alt_dir = compute_24h_trend(
        [a.issued_at or a.retrieved_at for a in official_alerts] + [n.created_at for n in crit_notifs],
        now,
    )

    team_total = tf["team_total"]
    active_team_cnt = tf["active_team_cnt"]
    deployed_team_cnt = tf["deployed_team_cnt"]
    avail_team_cnt = tf["avail_team_cnt"]
    hosp_total = tf["hosp_total"]
    hosp_op = tf["hosp_op"]
    hosp_open = tf["hosp_open"]
    shl_total = tf["shl_total"]
    shl_active = tf["shl_active"]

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
            "severity": highest_severity([i.severity for i in active_incidents]),
            "status": "available",
            "is_demo": demo_only or has_demo,
            "detail_route": "/explore",
            "breakdown": {"by_hazard": hazard_counts, "demo_count": sum(1 for i in active_incidents if i.is_demo)},
            "last_updated": max((to_utc(i.updated_at) for i in active_incidents), default=now),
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
            "last_updated": max((to_utc(ts) for ts in pop_timestamps if ts), default=now),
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
                [to_utc(a.retrieved_at) for a in official_alerts if a.retrieved_at]
                + [to_utc(n.created_at) for n in crit_notifs if n.created_at],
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
            "is_demo": tf["team_has_demo"],
            "detail_route": "/rescue",
            "breakdown": {
                "total": team_total,
                "deployed": deployed_team_cnt,
                "available": avail_team_cnt,
            },
            "last_updated": tf["team_last_upd"],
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
            "is_demo": tf["hosp_has_demo"],
            "detail_route": "/impact",
            "breakdown": {
                "total": hosp_total,
                "operational": hosp_op,
                "unavailable": hosp_total - hosp_op,
            },
            "last_updated": tf["hosp_last_upd"],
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
            "is_demo": tf["shl_has_demo"],
            "detail_route": "/rescue",
            "breakdown": {
                "total": shl_total,
                "active": shl_active,
                "unavailable": shl_total - shl_active,
            },
            "last_updated": tf["shl_last_upd"],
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
