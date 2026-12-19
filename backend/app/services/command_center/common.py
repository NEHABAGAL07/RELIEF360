from datetime import datetime, timedelta, timezone
from typing import List, Optional, Tuple
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, joinedload

from app.models.incident import DisasterIncident

ACTIVE_INCIDENT_EXCLUSIONS = ("archived", "resolved", "closed")


def to_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def format_location(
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


def compute_24h_trend(timestamps: List[Optional[datetime]], now: datetime) -> Tuple[str, str]:
    """Compare last 24h vs previous 24h only when historical baseline records exist."""
    valid = [t for t in (to_utc(ts) for ts in timestamps) if t is not None]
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


def format_bucket_trend(recent: int, prev: int) -> Tuple[str, str]:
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


def highest_severity(severities: List[Optional[str]]) -> str:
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


def load_scoped_incidents(
    db: Session,
    include_demo: bool = True,
    incident_id: Optional[str] = None,
    active_only: bool = True,
) -> List[DisasterIncident]:
    stmt = select(DisasterIncident).options(joinedload(DisasterIncident.sources))
    if active_only:
        stmt = stmt.where(DisasterIncident.status.notin_(ACTIVE_INCIDENT_EXCLUSIONS))
    if not include_demo:
        stmt = stmt.where(DisasterIncident.is_demo.is_(False))
    if incident_id:
        stmt = stmt.where(DisasterIncident.id == incident_id)
    return db.execute(stmt.order_by(desc(DisasterIncident.updated_at))).unique().scalars().all()
