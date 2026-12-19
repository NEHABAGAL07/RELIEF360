import json
import logging
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple
import httpx
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, load_only

from app.core.config import get_settings
from app.models.geospatial import RoadSegment, Settlement
from app.models.incident import DisasterIncident, new_id
from app.models.operations import FieldReport, NewsItem, OfficialAlert, SituationReport
from app.services import priority_service, resource_service
from app.services.command_center.common import format_location, load_scoped_incidents, to_utc
from app.services.incident_service import record_audit

logger = logging.getLogger("relief360.command_center")


async def synthesize_optional_llm_narrative(
    context_payload: Dict[str, Any],
    settings_fn: Callable[[], Any] = get_settings,
    httpx_module: Any = httpx,
) -> Tuple[Optional[str], Optional[str]]:
    """
    If LLM_PROVIDER (openai | gemini | anthropic | ollama) is configured, synthesize an
    executive narrative strictly grounded in verified backend data. Otherwise returns (None, None).
    """
    settings = settings_fn()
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
        async with httpx_module.AsyncClient(timeout=12.0) as client:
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


async def build_or_get_situation_report_impl(
    db: Session,
    incident_id: Optional[str] = None,
    include_demo: bool = True,
    persist: bool = False,
    actor_role: str = "operator",
    overview_fn: Callable[..., Dict[str, Any]] = None,
    ops_fn: Callable[..., Dict[str, Any]] = None,
    llm_narrative_fn: Callable[[Dict[str, Any]], Awaitable[Tuple[Optional[str], Optional[str]]]] = None,
) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    if incident_id:
        scoped_target = db.execute(
            select(DisasterIncident).where(DisasterIncident.id == incident_id)
        ).scalars().first()
        if not scoped_target:
            raise ValueError("Incident not found.")

    overview = overview_fn(db, include_demo=include_demo, incident_id=incident_id)
    intel = priority_service.compute_national_intelligence(db, include_demo=include_demo, incident_id=incident_id)
    ops = ops_fn(db, include_demo=include_demo, incident_id=incident_id)
    incidents = load_scoped_incidents(db, include_demo=include_demo, incident_id=incident_id, active_only=True)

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
                "generated_at": to_utc(existing.generated_at) or now,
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
                "location": format_location(inc.state, inc.district, inc.place_names),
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

    llm_text, llm_mode = await llm_narrative_fn({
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
            "generated_at": to_utc(rpt.generated_at) or now,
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
        "generated_at": to_utc(rpt.generated_at) or datetime.now(timezone.utc),
        "reviewed_by": rpt.reviewed_by,
        "generation_mode": content.get("generation_mode", "deterministic_verified"),
        "is_demo": rpt.is_demo,
        "narrative_summary": content.get("narrative_summary", ""),
        "sections": content.get("sections", {}),
        "epistemic_summary": content.get("epistemic_summary", {}),
        "limitations": content.get("limitations", []),
    }
