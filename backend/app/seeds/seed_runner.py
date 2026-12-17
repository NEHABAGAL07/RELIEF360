"""
Repeatable idempotent database seed orchestrator for RESQ-X.

Run standalone inside `backend/`:
    python -m app.seeds.seed_runner
"""

from __future__ import annotations

import logging
from typing import Any, Dict

from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.seeds.demo_seed import seed_demo_incident
from app.seeds.reference_seed import (
    seed_demo_extended_entities,
    seed_reference_geography_and_orgs,
)
from app.services.archive_service import seed_historical_reference_records
from app.services.cache_service import invalidate_dashboard_cache
from app.services.copilot_service import seed_default_knowledge_base

logger = logging.getLogger("relief360.seed")


def seed_all(db: Session, include_demo: bool = True) -> Dict[str, Any]:
    """Execute all reference, historical, knowledge, and optional demo seeds idempotently."""
    summary: Dict[str, Any] = {
        "knowledge_docs_added": seed_default_knowledge_base(db),
        "reference": seed_reference_geography_and_orgs(db),
        "historical_incidents_added": seed_historical_reference_records(db),
        "demo_incident_created": False,
        "demo_extended": {},
    }
    if include_demo:
        summary["demo_incident_created"] = seed_demo_incident(db)
        summary["demo_extended"] = seed_demo_extended_entities(db)

    invalidate_dashboard_cache()
    return summary


if __name__ == "__main__":
    with SessionLocal() as session:
        result = seed_all(session, include_demo=True)
        print("RESQ-X seed summary:", result)
