from datetime import datetime, timezone
import math
import re
from typing import Any, Dict, List, Optional, Tuple
from geoalchemy2.shape import from_shape
from shapely.geometry import Point
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.incident import Place, new_id
from app.providers.geocoding import query_nominatim

_TYPE_PRIORITY = {
    "city": 6,
    "municipality": 6,
    "metropolis": 6,
    "town": 5,
    "suburb": 4,
    "neighbourhood": 3,
    "quarter": 3,
    "village": 2,
    "hamlet": 2,
    "administrative": 1,
}

_STOPWORDS = {"in", "india", "near", "dist", "district", "tehsil", "taluka", "subdistrict"}


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.asin(min(1.0, math.sqrt(a)))


def _norm_text(val: Optional[str]) -> str:
    return re.sub(r"\s+", " ", (val or "").strip().lower())


def _tokenize_query(q: str) -> List[str]:
    return [t for t in re.split(r"[\s,;/]+", q.strip().lower()) if t and t not in _STOPWORDS]


def _extract_subdistrict(
    display_name: str,
    name: str,
    district: Optional[str],
    state: Optional[str],
    country: Optional[str],
) -> Optional[str]:
    """Derive subdistrict/locality cleanly from Nominatim display_name when omitted."""
    parts = [p.strip() for p in (display_name or "").split(",") if p.strip()]
    skip = {
        _norm_text(name),
        _norm_text(district),
        _norm_text(state),
        _norm_text(country),
    }
    for part in parts[1:]:
        norm = _norm_text(part)
        if not norm or norm in skip:
            continue
        if re.fullmatch(r"\d{5,6}", norm):
            continue
        return part
    return None


def _serialize_place(p: Place, extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    subdistrict = (extra or {}).get("subdistrict") or _extract_subdistrict(
        p.display_name, p.name, p.district, p.state, p.country
    )
    out = {
        "id": p.id,
        "display_name": p.display_name,
        "name": p.name,
        "feature_type": p.feature_type,
        "country": p.country,
        "state": p.state,
        "district": p.district,
        "subdistrict": subdistrict,
        "city_or_town": (extra or {}).get("city_or_town"),
        "postcode": (extra or {}).get("postcode"),
        "lat": p.lat,
        "lon": p.lon,
        "bbox": p.bbox,
        "provider": p.provider,
        "attribution": p.attribution,
    }
    if extra and "relevance_score" in extra:
        out["relevance_score"] = extra["relevance_score"]
    if extra and "is_top_match" in extra:
        out["is_top_match"] = extra["is_top_match"]
    return out


def _candidate_quality(item: Dict[str, Any]) -> Tuple[int, float, int]:
    ftype = _norm_text(item.get("feature_type"))
    imp = float(item.get("importance") or 0.0)
    # Prefer urban settlement features over generic boundary polygons when merging duplicates
    type_score = _TYPE_PRIORITY.get(ftype, 2)
    has_bbox = 1 if item.get("bbox") else 0
    return (type_score, imp, has_bbox)


def deduplicate_candidates(candidates: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Collapse duplicate representations of the same geographic place (e.g., an OSM
    administrative boundary relation alongside its village/town centroid node).
    Legitimate distinct villages/towns in different subdistricts (>5 km apart) are preserved.
    """
    merged: List[Dict[str, Any]] = []
    seen_ext_ids: set[str] = set()

    for cand in candidates:
        ext_id = str(cand.get("external_id") or "").strip()
        if ext_id and ext_id in seen_ext_ids:
            continue

        c_name = _norm_text(cand.get("name"))
        c_dist = _norm_text(cand.get("district"))
        c_state = _norm_text(cand.get("state"))
        c_sub = _norm_text(cand.get("subdistrict")) or _norm_text(
            _extract_subdistrict(
                cand.get("display_name", ""),
                cand.get("name", ""),
                cand.get("district"),
                cand.get("state"),
                cand.get("country"),
            )
        )
        c_lat = float(cand["lat"])
        c_lon = float(cand["lon"])

        dup_idx: Optional[int] = None
        for idx, existing in enumerate(merged):
            e_name = _norm_text(existing.get("name"))
            e_dist = _norm_text(existing.get("district"))
            e_state = _norm_text(existing.get("state"))
            e_sub = _norm_text(existing.get("subdistrict"))
            dist_km = _haversine_km(c_lat, c_lon, float(existing["lat"]), float(existing["lon"]))

            if c_name == e_name and c_state == e_state and c_dist == e_dist:
                if c_sub and e_sub and c_sub == e_sub:
                    dup_idx = idx
                    break
                if dist_km < 5.0:
                    dup_idx = idx
                    break

        if dup_idx is not None:
            existing = merged[dup_idx]
            if _candidate_quality(cand) > _candidate_quality(existing):
                winner = dict(cand)
                loser = existing
            else:
                winner = dict(existing)
                loser = cand
            if not winner.get("bbox") and loser.get("bbox"):
                winner["bbox"] = loser["bbox"]
            if not winner.get("subdistrict") and loser.get("subdistrict"):
                winner["subdistrict"] = loser["subdistrict"]
            if not winner.get("postcode") and loser.get("postcode"):
                winner["postcode"] = loser["postcode"]
            if float(loser.get("importance") or 0.0) > float(winner.get("importance") or 0.0):
                winner["importance"] = loser["importance"]
            merged[dup_idx] = winner
        else:
            item_copy = dict(cand)
            if not item_copy.get("subdistrict") and c_sub:
                item_copy["subdistrict"] = _extract_subdistrict(
                    item_copy.get("display_name", ""),
                    item_copy.get("name", ""),
                    item_copy.get("district"),
                    item_copy.get("state"),
                    item_copy.get("country"),
                )
            merged.append(item_copy)

        if ext_id:
            seen_ext_ids.add(ext_id)

    return merged


def rank_candidates(
    candidates: List[Dict[str, Any]],
    query: str,
    context_state: Optional[str] = None,
    context_district: Optional[str] = None,
    context_lat: Optional[float] = None,
    context_lon: Optional[float] = None,
) -> List[Dict[str, Any]]:
    """
    Score and sort deduplicated places by query match specificity, settlement prominence,
    Nominatim importance, and optional active-incident geographic context.
    """
    tokens = _tokenize_query(query)
    primary = tokens[0] if tokens else _norm_text(query)
    qualifiers = tokens[1:]
    ctx_state_n = _norm_text(context_state)
    ctx_dist_n = _norm_text(context_district)

    # Suppress context bias if the user explicitly typed a different region qualifier
    apply_context = True
    if qualifiers:
        for qt in qualifiers:
            if ctx_state_n and qt in ctx_state_n:
                continue
            if ctx_dist_n and qt in ctx_dist_n:
                continue
            apply_context = False
            break

    scored: List[Tuple[float, Dict[str, Any]]] = []
    for item in candidates:
        name_n = _norm_text(item.get("name"))
        dist_n = _norm_text(item.get("district"))
        state_n = _norm_text(item.get("state"))
        sub_n = _norm_text(item.get("subdistrict"))
        disp_n = _norm_text(item.get("display_name"))
        ftype = _norm_text(item.get("feature_type"))
        imp = float(item.get("importance") or 0.0)
        place_rank = int(item.get("place_rank") or 20)

        score = 0.0

        # 1. Name exactness
        if name_n == _norm_text(query) or name_n == primary:
            score += 28.0
        elif name_n.startswith(primary):
            score += 16.0
        elif primary and primary in name_n:
            score += 8.0

        # 2. Explicit user location qualifiers (e.g., "Wagholi Pune")
        for qt in qualifiers:
            if qt in dist_n or qt in sub_n:
                score += 65.0
            elif qt in state_n:
                score += 45.0
            elif qt in disp_n:
                score += 30.0
            else:
                score -= 20.0

        # 3. Settlement prominence & Nominatim importance
        score += imp * 45.0
        score += max(0.0, (22 - place_rank) * 0.65)
        if ftype in ("city", "municipality", "metropolis"):
            score += 24.0
        elif ftype in ("town", "suburb"):
            score += 16.0
        elif ftype == "administrative" and (name_n == dist_n or name_n == state_n):
            score += 17.0
        elif ftype in ("village", "hamlet"):
            score += 6.0
        elif ftype == "administrative":
            score += 2.0

        # 4. Address completeness
        if sub_n:
            score += 2.0
        if item.get("postcode") or re.search(r"\b\d{6}\b", disp_n):
            score += 1.5

        # 5. Geographic context tie-breaker (soft preference, never hides real alternatives)
        if apply_context:
            if ctx_state_n and ctx_state_n == state_n:
                score += 22.0
            if ctx_dist_n and ctx_dist_n == dist_n:
                score += 28.0
            if context_lat is not None and context_lon is not None:
                d_km = _haversine_km(
                    float(item["lat"]), float(item["lon"]), context_lat, context_lon
                )
                if d_km < 300.0:
                    score += 8.0 * (1.0 - d_km / 300.0)

        enriched = dict(item)
        enriched["relevance_score"] = round(score, 2)
        scored.append((score, enriched))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    ranked = [pair[1] for pair in scored]
    if ranked:
        ranked[0]["is_top_match"] = True
    return ranked


def _contains_non_latin_script(text: Optional[str]) -> bool:
    return any(ord(ch) > 0x024F and ch not in "°—–·" for ch in (text or ""))


async def search_places(
    db: Session,
    q: str,
    country_codes: str = "",
    limit: int = 8,
    context_state: Optional[str] = None,
    context_district: Optional[str] = None,
    context_lat: Optional[float] = None,
    context_lon: Optional[float] = None,
) -> Dict[str, Any]:
    cleaned = q.strip()
    if len(cleaned) < 2:
        return {
            "query": cleaned,
            "status": "invalid",
            "ambiguous": False,
            "results": [],
            "error": "Enter at least 2 characters.",
        }

    norm_base = _norm_text(cleaned)
    cc = country_codes.strip().lower()
    norm = f"{norm_base}|cc={cc}"[:250] if cc else norm_base[:250]
    settings = get_settings()

    # Check cache first to respect Nominatim rate limits; skip stale non-Latin cache entries
    cached = db.execute(
        select(Place)
        .where(Place.normalized_query == norm, Place.provider == settings.geocoding_provider)
        .limit(max(limit * 4, 24))
    ).scalars().all()
    if cached and not any(
        _contains_non_latin_script(c.name) or _contains_non_latin_script(c.display_name)
        for c in cached
    ):
        raw_cached = [_serialize_place(c) for c in cached]
        deduped = deduplicate_candidates(raw_cached)
        ranked = rank_candidates(
            deduped,
            cleaned,
            context_state=context_state,
            context_district=context_district,
            context_lat=context_lat,
            context_lon=context_lon,
        )[:limit]
        return {
            "query": cleaned,
            "status": "ok",
            "cached": True,
            "ambiguous": len(ranked) > 1,
            "total_candidates": len(raw_cached),
            "results": ranked,
        }

    upstream = await query_nominatim(cleaned, country_codes=country_codes, limit=limit)
    if upstream["status"] == "error":
        return {
            "query": cleaned,
            "status": "error",
            "cached": False,
            "ambiguous": False,
            "results": [],
            "error": upstream["error"],
        }

    if not upstream["results"]:
        return {
            "query": cleaned,
            "status": "no_results",
            "cached": False,
            "ambiguous": False,
            "results": [],
            "error": f"No geographic matches found for '{cleaned}'. Try adding state or district name.",
        }

    deduped = deduplicate_candidates(upstream["results"])
    ranked = rank_candidates(
        deduped,
        cleaned,
        context_state=context_state,
        context_district=context_district,
        context_lat=context_lat,
        context_lon=context_lon,
    )

    # Persist deduplicated & ranked candidates cleanly to DB cache
    saved: List[Dict[str, Any]] = []
    now = datetime.now(timezone.utc)
    for r in ranked[: max(limit, 12)]:
        place = Place(
            id=new_id("plc"),
            normalized_query=norm,
            display_name=r["display_name"][:510],
            name=r["name"][:250],
            feature_type=str(r["feature_type"])[:60],
            country=r.get("country"),
            state=r.get("state"),
            district=r.get("district"),
            lat=r["lat"],
            lon=r["lon"],
            bbox=r.get("bbox"),
            centroid_geom=from_shape(Point(r["lon"], r["lat"]), srid=4326),
            provider=settings.geocoding_provider,
            external_id=r.get("external_id"),
            attribution=r.get("attribution", "OpenStreetMap Nominatim"),
            cached_at=now,
        )
        db.add(place)
        db.flush()
        saved.append(_serialize_place(place, extra=r))

    db.commit()
    final_results = saved[:limit]
    return {
        "query": cleaned,
        "status": "ok",
        "cached": False,
        "ambiguous": len(final_results) > 1,
        "total_candidates": len(upstream["results"]),
        "results": final_results,
    }


def get_place_by_id(db: Session, place_id: str) -> Optional[Dict[str, Any]]:
    place = db.get(Place, place_id)
    if not place:
        return None
    return _serialize_place(place)
