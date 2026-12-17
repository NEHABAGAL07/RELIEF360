from __future__ import annotations

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import hashlib
import re
from typing import Any, Dict, List, Optional
import xml.etree.ElementTree as ET
import httpx

from app.core.config import get_settings

INDIA_BOUNDS = {
    "min_lat": 6.0,
    "max_lat": 37.5,
    "min_lon": 68.0,
    "max_lon": 98.0,
}


def normalize_severity(raw: Optional[str]) -> str:
    if not raw:
        return "moderate"
    v = raw.strip().lower()
    if any(k in v for k in ("extreme", "red", "critical", "severe_warning")):
        return "critical"
    if any(k in v for k in ("severe", "orange", "high", "warning")):
        return "high"
    if any(k in v for k in ("moderate", "yellow", "watch", "advisory")):
        return "moderate"
    if any(k in v for k in ("minor", "green", "low", "info")):
        return "low"
    return "moderate"


def normalize_hazard(raw: Optional[str]) -> str:
    if not raw:
        return "other"
    v = raw.strip().lower()
    if "flash" in v and "flood" in v:
        return "flash_flood"
    if "flood" in v or "fl" == v or "inundation" in v:
        return "flood"
    if "cyclone" in v or "tc" == v or "storm" in v or "depression" in v:
        return "cyclone"
    if "landslide" in v or "ls" == v or "mudslide" in v:
        return "landslide"
    if "earthquake" in v or "eq" == v or "seismic" in v:
        return "earthquake"
    if "heat" in v or "rain" in v or "thunder" in v or "weather" in v:
        return "weather"
    return v[:60]


def parse_timestamp(raw: Any) -> Optional[datetime]:
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        # Epoch ms vs s
        ts = raw / 1000.0 if raw > 1e12 else float(raw)
        return datetime.fromtimestamp(ts, tz=timezone.utc)
    if isinstance(raw, str):
        s = raw.strip()
        if not s:
            return None
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            pass
        try:
            dt = parsedate_to_datetime(s)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except Exception:
            return None
    return None


def make_dedup_hash(provider: str, external_id: str, headline: str) -> str:
    raw = f"{provider.lower()}|{external_id.strip()}|{headline.strip().lower()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _safe_xml_fromstring(xml_text: str) -> ET.Element:
    if "<!DOCTYPE" in xml_text.upper() or "<!ENTITY" in xml_text.upper():
        xml_text = re.sub(r"<!DOCTYPE[^>]*>", "", xml_text, flags=re.IGNORECASE)
        xml_text = re.sub(r"<!ENTITY[^>]*>", "", xml_text, flags=re.IGNORECASE)
    return ET.fromstring(xml_text)


def _in_india_bbox(lat: Optional[float], lon: Optional[float]) -> bool:
    if lat is None or lon is None:
        return False
    return (
        INDIA_BOUNDS["min_lat"] <= lat <= INDIA_BOUNDS["max_lat"]
        and INDIA_BOUNDS["min_lon"] <= lon <= INDIA_BOUNDS["max_lon"]
    )


async def fetch_usgs_earthquakes(url: str) -> Dict[str, Any]:
    if not url:
        return {"status": "not_configured", "alerts": [], "error": "USGS feed URL not configured."}
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(url)
            if resp.status_code != 200:
                return {"status": "error", "alerts": [], "error": f"USGS returned HTTP {resp.status_code}"}
            data = resp.json()
    except Exception as exc:
        return {"status": "error", "alerts": [], "error": f"USGS unreachable: {exc}"}

    alerts: List[Dict[str, Any]] = []
    for feat in data.get("features", []):
        eid = str(feat.get("id") or "")
        props = feat.get("properties") or {}
        coords = (feat.get("geometry") or {}).get("coordinates") or []
        lon = float(coords[0]) if len(coords) >= 2 else None
        lat = float(coords[1]) if len(coords) >= 2 else None
        place = props.get("place") or ""
        if not (_in_india_bbox(lat, lon) or "india" in place.lower()):
            continue
        mag = props.get("mag")
        sev = "critical" if (mag or 0) >= 6.5 else ("high" if (mag or 0) >= 5.5 else "moderate")
        headline = props.get("title") or f"M{mag} Earthquake — {place}"
        alerts.append(
            {
                "external_id": eid,
                "headline": headline[:500],
                "hazard_category": "earthquake",
                "severity": sev,
                "region_text": place[:250] or "India Region",
                "issuer": "USGS Earthquake Hazards Program",
                "source_url": props.get("url"),
                "issued_at": parse_timestamp(props.get("time")),
                "lat": lat,
                "lon": lon,
                "description": f"Magnitude {mag} seismic event reported by USGS.",
                "raw_payload": {"mag": mag, "place": place, "usgs_id": eid},
            }
        )
    return {"status": "ok", "alerts": alerts, "fetched_total": len(data.get("features", []))}


async def fetch_gdacs_alerts(url: str) -> Dict[str, Any]:
    if not url:
        return {"status": "not_configured", "alerts": [], "error": "GDACS RSS URL not configured."}
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(url)
            if resp.status_code != 200:
                return {"status": "error", "alerts": [], "error": f"GDACS returned HTTP {resp.status_code}"}
            xml_text = resp.text
    except Exception as exc:
        return {"status": "error", "alerts": [], "error": f"GDACS unreachable: {exc}"}

    try:
        root = _safe_xml_fromstring(xml_text)
    except ET.ParseError as exc:
        return {"status": "error", "alerts": [], "error": f"GDACS XML parse error: {exc}"}

    alerts: List[Dict[str, Any]] = []
    items = root.findall(".//item")
    for item in items:
        title = (item.findtext("title") or "").strip()
        desc_text = (item.findtext("description") or "").strip()
        link = (item.findtext("link") or "").strip()
        guid = (item.findtext("guid") or link or title).strip()
        pub_dt = parse_timestamp(item.findtext("pubDate"))

        lat = None
        lon = None
        event_type = None
        alert_level = None
        country = ""
        for child in item:
            tag = child.tag.split("}")[-1].lower()
            txt = (child.text or "").strip()
            if tag == "point" and txt:
                parts = txt.split()
                if len(parts) == 2:
                    try:
                        lat, lon = float(parts[0]), float(parts[1])
                    except ValueError:
                        pass
            elif tag == "eventtype":
                event_type = txt
            elif tag == "alertlevel":
                alert_level = txt
            elif tag == "country":
                country = txt

        is_india = _in_india_bbox(lat, lon) or "india" in f"{title} {country} {desc_text}".lower()
        if not is_india:
            continue

        alerts.append(
            {
                "external_id": guid[:240],
                "headline": (title or "GDACS Alert")[:500],
                "hazard_category": normalize_hazard(event_type or title),
                "severity": normalize_severity(alert_level or title),
                "region_text": (country or "India")[:250],
                "issuer": "GDACS (UN / EC)",
                "source_url": link or None,
                "issued_at": pub_dt,
                "lat": lat,
                "lon": lon,
                "description": desc_text[:2000] if desc_text else None,
                "raw_payload": {"event_type": event_type, "alert_level": alert_level, "country": country},
            }
        )
    return {"status": "ok", "alerts": alerts, "fetched_total": len(items)}


async def _fetch_generic_json_or_rss(
    url: str,
    provider_label: str,
    default_hazard: str,
) -> Dict[str, Any]:
    if not url:
        return {"status": "not_configured", "alerts": [], "error": f"{provider_label} feed URL not configured."}

    headers = {"User-Agent": "RELIEF360/1.0 (disaster-intelligence-platform)", "Accept": "application/json, application/xml, text/xml"}
    try:
        async with httpx.AsyncClient(timeout=15.0, headers=headers, follow_redirects=True) as client:
            resp = await client.get(url)
            if resp.status_code != 200:
                return {
                    "status": "error",
                    "alerts": [],
                    "error": f"{provider_label} returned HTTP {resp.status_code}",
                }
            content_type = resp.headers.get("content-type", "").lower()
            text = resp.text.strip()
    except Exception as exc:
        return {"status": "error", "alerts": [], "error": f"{provider_label} unreachable: {exc}"}

    if text.startswith("<!DOCTYPE html") or text.startswith("<html"):
        return {
            "status": "unavailable",
            "alerts": [],
            "error": f"{provider_label} returned HTML portal instead of machine-readable CAP/JSON feed.",
        }

    alerts: List[Dict[str, Any]] = []
    if "json" in content_type or text.startswith("{") or text.startswith("["):
        try:
            payload = resp.json()
            records = payload if isinstance(payload, list) else (
                payload.get("alerts") or payload.get("data") or payload.get("items") or payload.get("features") or []
            )
            for rec in records:
                if not isinstance(rec, dict):
                    continue
                props = rec.get("properties") if "properties" in rec else rec
                headline = (
                    props.get("headline")
                    or props.get("title")
                    or props.get("warning_message")
                    or props.get("disaster_type")
                    or f"{provider_label} Alert"
                )
                eid = str(props.get("identifier") or props.get("id") or props.get("alert_id") or headline)
                lat = props.get("lat") or props.get("latitude")
                lon = props.get("lon") or props.get("longitude")
                alerts.append(
                    {
                        "external_id": eid[:240],
                        "headline": str(headline)[:500],
                        "hazard_category": normalize_hazard(props.get("hazard") or props.get("disaster_type") or default_hazard),
                        "severity": normalize_severity(props.get("severity") or props.get("severity_level")),
                        "region_text": str(props.get("area_description") or props.get("state") or props.get("region") or "India")[:250],
                        "issuer": provider_label,
                        "source_url": props.get("url") or url,
                        "issued_at": parse_timestamp(props.get("effective_start_time") or props.get("issued_at") or props.get("sent")),
                        "lat": float(lat) if lat is not None else None,
                        "lon": float(lon) if lon is not None else None,
                        "description": str(props.get("description") or props.get("warning_message") or "")[:2000] or None,
                        "raw_payload": props,
                    }
                )
            return {"status": "ok", "alerts": alerts, "fetched_total": len(records)}
        except Exception as exc:
            return {"status": "error", "alerts": [], "error": f"{provider_label} JSON parse error: {exc}"}

    # XML / RSS / CAP fallback
    try:
        root = _safe_xml_fromstring(text)
        entries = root.findall(".//item") or root.findall(".//{http://www.w3.org/2005/Atom}entry") or root.findall(".//{urn:oasis:names:tc:emergency:cap:1.2}info")
        for idx, el in enumerate(entries):
            title = (
                el.findtext("title")
                or el.findtext("{http://www.w3.org/2005/Atom}title")
                or el.findtext("{urn:oasis:names:tc:emergency:cap:1.2}headline")
                or f"{provider_label} Bulletin {idx + 1}"
            ).strip()
            desc = (
                el.findtext("description")
                or el.findtext("{urn:oasis:names:tc:emergency:cap:1.2}description")
                or ""
            ).strip()
            sev = el.findtext("{urn:oasis:names:tc:emergency:cap:1.2}severity")
            pub = parse_timestamp(el.findtext("pubDate") or el.findtext("{urn:oasis:names:tc:emergency:cap:1.2}effective"))
            alerts.append(
                {
                    "external_id": (el.findtext("guid") or title)[:240],
                    "headline": title[:500],
                    "hazard_category": normalize_hazard(title or default_hazard),
                    "severity": normalize_severity(sev or title),
                    "region_text": "India",
                    "issuer": provider_label,
                    "source_url": (el.findtext("link") or url),
                    "issued_at": pub,
                    "lat": None,
                    "lon": None,
                    "description": desc[:2000] or None,
                    "raw_payload": {"title": title},
                }
            )
        return {"status": "ok", "alerts": alerts, "fetched_total": len(entries)}
    except Exception as exc:
        return {"status": "error", "alerts": [], "error": f"{provider_label} parse error: {exc}"}


def get_watch_provider_registry() -> Dict[str, Dict[str, Any]]:
    settings = get_settings()
    return {
        "ndma_sachet": {
            "display_name": "NDMA SACHET CAP Alerts",
            "feed_url": settings.sachet_cap_feed_url,
            "fetcher": lambda: _fetch_generic_json_or_rss(
                settings.sachet_cap_feed_url, "NDMA SACHET", "flood"
            ),
        },
        "imd": {
            "display_name": "IMD Weather Warnings",
            "feed_url": settings.imd_alerts_url,
            "fetcher": lambda: _fetch_generic_json_or_rss(
                settings.imd_alerts_url, "India Meteorological Department (IMD)", "weather"
            ),
        },
        "cwc": {
            "display_name": "CWC Flood Bulletins",
            "feed_url": settings.cwc_flood_url,
            "fetcher": lambda: _fetch_generic_json_or_rss(
                settings.cwc_flood_url, "Central Water Commission (CWC)", "flood"
            ),
        },
        "gdacs": {
            "display_name": "GDACS Global Disaster Alerts",
            "feed_url": settings.gdacs_rss_url,
            "fetcher": lambda: fetch_gdacs_alerts(settings.gdacs_rss_url),
        },
        "usgs": {
            "display_name": "USGS Earthquake Hazards Feed",
            "feed_url": settings.usgs_earthquake_url,
            "fetcher": lambda: fetch_usgs_earthquakes(settings.usgs_earthquake_url),
        },
    }
