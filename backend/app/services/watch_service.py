from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from geoalchemy2.shape import from_shape
from shapely.geometry import Point
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.incident import DisasterIncident, new_id
from app.models.operations import NewsItem, OfficialAlert, ProviderSyncStatus
from app.providers.disaster_watch import get_watch_provider_registry, make_dedup_hash
from app.services.geometry_utils import geom_to_centroid_lonlat
from app.services.incident_service import record_audit
from app.services.realtime_service import ws_hub


def _match_incident_id(db: Session, region_text: Optional[str]) -> Optional[str]:
    if not region_text:
        return None
    reg_low = region_text.lower()
    incidents = db.execute(
        select(DisasterIncident).where(DisasterIncident.is_demo.is_(False))
    ).scalars().all()
    for inc in incidents:
        if inc.state and inc.state.lower() in reg_low:
            return inc.id
        if inc.district and inc.district.lower() in reg_low:
            return inc.id
    return None


def list_provider_statuses(db: Session) -> List[Dict[str, Any]]:
    registry = get_watch_provider_registry()
    existing = {
        row.provider_name: row
        for row in db.execute(select(ProviderSyncStatus)).scalars().all()
    }
    out = []
    for pname, meta in registry.items():
        row = existing.get(pname)
        configured = bool(meta["feed_url"])
        out.append(
            {
                "provider_name": pname,
                "display_name": meta["display_name"],
                "configured": configured,
                "feed_url": meta["feed_url"] or None,
                "status": row.status if row else ("ready" if configured else "not_configured"),
                "last_attempt_at": row.last_attempt_at.isoformat() if row and row.last_attempt_at else None,
                "last_success_at": row.last_success_at.isoformat() if row and row.last_success_at else None,
                "records_fetched": row.records_fetched if row else 0,
                "records_inserted": row.records_inserted if row else 0,
                "error_message": row.error_message if row else (None if configured else "Feed URL not configured in .env"),
            }
        )
    return out


async def sync_provider(
    db: Session,
    provider_name: str,
    actor_role: str = "operator",
) -> Dict[str, Any]:
    registry = get_watch_provider_registry()
    if provider_name not in registry:
        raise ValueError(f"Unknown Disaster Watch provider: {provider_name}")

    meta = registry[provider_name]
    now = datetime.now(timezone.utc)
    sync_row = db.get(ProviderSyncStatus, provider_name)
    if not sync_row:
        sync_row = ProviderSyncStatus(
            provider_name=provider_name,
            display_name=meta["display_name"],
            feed_url=meta["feed_url"] or None,
        )
        db.add(sync_row)

    sync_row.feed_url = meta["feed_url"] or None
    sync_row.last_attempt_at = now

    res = await meta["fetcher"]()
    status = res.get("status", "error")
    alerts = res.get("alerts", [])
    sync_row.status = status
    sync_row.records_fetched = len(alerts)
    sync_row.error_message = res.get("error")

    inserted = 0
    if status == "ok":
        sync_row.last_success_at = now
        existing_hashes = {
            r[0] for r in db.execute(select(OfficialAlert.dedup_hash)).all()
        }
        for a in alerts:
            dhash = make_dedup_hash(provider_name, a.get("external_id", ""), a.get("headline", ""))
            if dhash in existing_hashes:
                continue
            lat, lon = a.get("lat"), a.get("lon")
            geom = from_shape(Point(lon, lat), srid=4326) if (lat is not None and lon is not None) else None
            matched_inc = _match_incident_id(db, a.get("region_text"))
            alert = OfficialAlert(
                id=new_id("alt"),
                incident_id=matched_inc,
                headline=a["headline"],
                hazard_category=a["hazard_category"],
                severity=a.get("severity"),
                region_text=a.get("region_text"),
                issuer=a["issuer"],
                source_url=a.get("source_url"),
                issued_at=a.get("issued_at"),
                retrieved_at=now,
                verification_status="official_verified",
                dedup_hash=dhash,
                external_id=a.get("external_id"),
                description=a.get("description"),
                geom=geom,
                raw_payload=a.get("raw_payload"),
            )
            db.add(alert)
            existing_hashes.add(dhash)
            inserted += 1

    sync_row.records_inserted = inserted
    if inserted > 0:
        record_audit(
            db,
            action="watch_alerts_synced",
            entity_type="OfficialAlert",
            actor_role=actor_role,
            details={"provider": provider_name, "inserted": inserted, "fetched": len(alerts)},
        )
    db.commit()

    if inserted > 0:
        ws_hub.emit_sync(
            "official_alerts_synced",
            {"provider": provider_name, "inserted": inserted},
        )

    return {
        "provider": provider_name,
        "display_name": meta["display_name"],
        "status": status,
        "fetched": len(alerts),
        "inserted": inserted,
        "error": res.get("error"),
    }


async def sync_all_providers(
    db: Session,
    provider: Optional[str] = None,
    actor_role: str = "operator",
) -> Dict[str, Any]:
    registry = get_watch_provider_registry()
    targets = [provider] if provider else list(registry.keys())
    results = []
    for pname in targets:
        results.append(await sync_provider(db, pname, actor_role=actor_role))
    return {
        "synced_at": datetime.now(timezone.utc).isoformat(),
        "total_inserted": sum(r["inserted"] for r in results),
        "providers": results,
    }


def list_official_alerts(
    db: Session,
    hazard: Optional[str] = None,
    severity: Optional[str] = None,
    incident_id: Optional[str] = None,
    limit: int = 50,
) -> List[Dict[str, Any]]:
    stmt = select(OfficialAlert).order_by(
        desc(OfficialAlert.issued_at), desc(OfficialAlert.retrieved_at)
    )
    if hazard:
        stmt = stmt.where(OfficialAlert.hazard_category == hazard)
    if severity:
        stmt = stmt.where(OfficialAlert.severity == severity)
    if incident_id:
        stmt = stmt.where(OfficialAlert.incident_id == incident_id)
    rows = db.execute(stmt.limit(limit)).scalars().all()
    return [
        {
            "id": a.id,
            "incident_id": a.incident_id,
            "headline": a.headline,
            "hazard_category": a.hazard_category,
            "severity": a.severity,
            "region_text": a.region_text,
            "issuer": a.issuer,
            "source_url": a.source_url,
            "issued_at": a.issued_at.isoformat() if a.issued_at else None,
            "retrieved_at": a.retrieved_at.isoformat(),
            "verification_status": a.verification_status,
            "description": a.description,
            "coordinates": geom_to_centroid_lonlat(a.geom),
        }
        for a in rows
    ]


def list_news_items(
    db: Session,
    hazard: Optional[str] = None,
    incident_id: Optional[str] = None,
    limit: int = 50,
) -> List[Dict[str, Any]]:
    stmt = select(NewsItem).order_by(desc(NewsItem.published_at), desc(NewsItem.retrieved_at))
    if hazard:
        stmt = stmt.where(NewsItem.hazard_category == hazard)
    if incident_id:
        stmt = stmt.where(NewsItem.incident_id == incident_id)
    rows = db.execute(stmt.limit(limit)).scalars().all()
    return [
        {
            "id": n.id,
            "incident_id": n.incident_id,
            "headline": n.headline,
            "hazard_category": n.hazard_category,
            "location_text": n.location_text,
            "publisher": n.publisher,
            "source_url": n.source_url,
            "published_at": n.published_at.isoformat() if n.published_at else None,
            "classification": n.classification,
            "verification_status": n.verification_status,
            "summary": n.summary,
        }
        for n in rows
    ]
