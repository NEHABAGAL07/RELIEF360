"""
Thin orchestrator & backward-compatible public API for Command Center services.
Delegates implementation to `app.services.command_center.*` while preserving
caching, repository optimizations, and test patch hooks (`httpx`, `get_settings`,
`get_national_overview`, `get_national_map_layers`, `_optional_llm_narrative`).
"""
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.repositories import DashboardRepository, is_postgresql_session
from app.services.cache_service import dashboard_cache
from app.services.command_center.activity import get_activity_feed
from app.services.command_center.common import (
    ACTIVE_INCIDENT_EXCLUSIONS as _ACTIVE_INCIDENT_EXCLUSIONS,
    compute_24h_trend as _compute_24h_trend,
    format_bucket_trend as _format_bucket_trend,
    format_location as _format_location,
    highest_severity as _highest_severity,
    load_scoped_incidents as _load_scoped_incidents,
    to_utc as _to_utc,
)
from app.services.command_center.map_layers import compute_national_map_layers
from app.services.command_center.operations_status import (
    extract_numeric_attr as _extract_numeric_attr,
    get_operations_status,
)
from app.services.command_center.overview import compute_national_overview
from app.services.command_center.situation_report import (
    build_or_get_situation_report_impl,
    mark_situation_report_reviewed,
    synthesize_optional_llm_narrative,
)


def _get_national_overview_uncached(
    db: Session,
    include_demo: bool = True,
    incident_id: Optional[str] = None,
    pg_mode: bool = False,
) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)

    def _pg_counts_loader(active_ids: List[str]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        dash_repo = DashboardRepository(db)
        team_stats = dash_repo.get_team_overview_counts(
            active_ids=active_ids, incident_id=incident_id, include_demo=include_demo, now=now
        )
        fac_stats = dash_repo.get_facility_overview_counts(
            active_ids=active_ids, incident_id=incident_id, include_demo=include_demo
        )
        return team_stats, fac_stats

    return compute_national_overview(
        db,
        include_demo=include_demo,
        incident_id=incident_id,
        pg_mode=pg_mode,
        pg_counts_loader=_pg_counts_loader,
        settings_fn=get_settings,
    )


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


def _get_national_map_layers_uncached(
    db: Session,
    include_demo: bool = True,
    hazard: Optional[str] = None,
    severity: Optional[str] = None,
    state: Optional[str] = None,
    q: Optional[str] = None,
    pg_mode: bool = False,
) -> Dict[str, Any]:
    simplified_loader = (
        (lambda inc_ids: DashboardRepository(db).get_map_flood_features_simplified(inc_ids))
        if pg_mode
        else None
    )
    return compute_national_map_layers(
        db,
        include_demo=include_demo,
        hazard=hazard,
        severity=severity,
        state=state,
        q=q,
        simplified_flood_loader=simplified_loader,
        settings_fn=get_settings,
    )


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
            db,
            include_demo=include_demo,
            hazard=hazard,
            severity=severity,
            state=state,
            q=q,
            pg_mode=pg_mode,
        ),
    )


async def _optional_llm_narrative(context_payload: Dict[str, Any]) -> Tuple[Optional[str], Optional[str]]:
    return await synthesize_optional_llm_narrative(
        context_payload,
        settings_fn=get_settings,
        httpx_module=httpx,
    )


async def build_or_get_situation_report(
    db: Session,
    incident_id: Optional[str] = None,
    include_demo: bool = True,
    persist: bool = False,
    actor_role: str = "operator",
) -> Dict[str, Any]:
    return await build_or_get_situation_report_impl(
        db,
        incident_id=incident_id,
        include_demo=include_demo,
        persist=persist,
        actor_role=actor_role,
        overview_fn=get_national_overview,
        ops_fn=get_operations_status,
        llm_narrative_fn=_optional_llm_narrative,
    )


__all__ = [
    "_ACTIVE_INCIDENT_EXCLUSIONS",
    "_compute_24h_trend",
    "_extract_numeric_attr",
    "_format_bucket_trend",
    "_format_location",
    "_get_national_map_layers_uncached",
    "_get_national_overview_uncached",
    "_highest_severity",
    "_load_scoped_incidents",
    "_optional_llm_narrative",
    "_to_utc",
    "build_or_get_situation_report",
    "get_activity_feed",
    "get_national_map_layers",
    "get_national_overview",
    "get_operations_status",
    "get_settings",
    "httpx",
    "mark_situation_report_reviewed",
]
