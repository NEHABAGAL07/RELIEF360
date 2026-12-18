import logging
from typing import Any, Dict, List, Optional, Tuple
from geoalchemy2.shape import from_shape
import httpx
from pyproj import Geod
from shapely.geometry import LineString, Point
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.geospatial import InfrastructureAsset, RoadSegment, Settlement
from app.models.incident import DisasterIncident, new_id
from app.repositories import GeospatialRepository, transactional
from app.services.geometry_utils import geom_to_centroid_lonlat
from app.services.incident_service import record_audit

logger = logging.getLogger("relief360.osm")
_GEOD = Geod(ellps="WGS84")

OVERPASS_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]

HIGHWAY_DEFAULT_SPEED_KMH = {
    "motorway": 80.0,
    "trunk": 65.0,
    "primary": 55.0,
    "secondary": 45.0,
    "tertiary": 35.0,
    "residential": 25.0,
    "unclassified": 25.0,
    "service": 20.0,
    "track": 15.0,
}


def _line_length_m(coords: List[Tuple[float, float]]) -> float:
    total = 0.0
    for i in range(len(coords) - 1):
        _, _, d = _GEOD.inv(coords[i][0], coords[i][1], coords[i + 1][0], coords[i + 1][1])
        total += abs(d)
    return round(total, 1)


def _node_key(lon: float, lat: float) -> str:
    return f"osm_n_{round(lon, 5)}_{round(lat, 5)}"


def build_overpass_query(minx: float, miny: float, maxx: float, maxy: float) -> str:
    # South, West, North, East for Overpass
    bbox = f"{miny},{minx},{maxy},{maxx}"
    return f"""
[out:json][timeout:25];
(
  way["highway"~"motorway|trunk|primary|secondary|tertiary|unclassified|residential"]({bbox});
  node["place"~"town|village|hamlet|suburb"]({bbox});
  node["amenity"~"hospital|clinic|shelter|school|college|university|townhall|police|fire_station"]({bbox});
  way["amenity"~"hospital|clinic|shelter|school|college|university|townhall|police|fire_station"]({bbox});
  node["emergency"="assembly_point"]({bbox});
  way["emergency"="assembly_point"]({bbox});
  node["office"="government"]({bbox});
  way["office"="government"]({bbox});
  node["power"~"substation|plant|generator"]({bbox});
  way["power"~"substation|plant|generator"]({bbox});
  node["man_made"~"water_works|water_tower|pumping_station"]({bbox});
  way["man_made"~"water_works|water_tower|pumping_station"]({bbox});
  way["building"]({bbox});
);
out center body;
>;
out skel qt;
""".strip()


def parse_overpass_payload(data: Dict[str, Any]) -> Dict[str, list]:
    elements = data.get("elements", [])
    nodes_by_id: Dict[int, Tuple[float, float]] = {}
    for el in elements:
        if el.get("type") == "node" and "lat" in el and "lon" in el:
            nodes_by_id[el["id"]] = (float(el["lon"]), float(el["lat"]))

    roads = []
    assets = []
    settlements = []

    for el in elements:
        tags = el.get("tags") or {}
        el_type = el.get("type")
        el_id = str(el.get("id"))

        if el_type == "node" and "place" in tags and "name" in tags:
            lon, lat = float(el["lon"]), float(el["lat"])
            settlements.append({
                "osm_id": f"node/{el_id}",
                "name": tags["name"],
                "settlement_type": tags["place"],
                "geom": Point(lon, lat),
            })

        pt = None
        if el_type == "node" and "lon" in el and "lat" in el:
            pt = Point(float(el["lon"]), float(el["lat"]))
        elif "center" in el:
            pt = Point(float(el["center"]["lon"]), float(el["center"]["lat"]))

        amenity = tags.get("amenity")
        if amenity in ("hospital", "clinic", "shelter") or tags.get("emergency") == "assembly_point":
            if pt is not None:
                atype = "shelter" if (amenity == "shelter" or tags.get("emergency") == "assembly_point") else "hospital"
                assets.append({
                    "osm_id": f"{el_type}/{el_id}",
                    "asset_type": atype,
                    "name": tags.get("name") or f"OSM {atype.title()} {el_id}",
                    "geom": pt,
                    "attributes": {"amenity": amenity or tags.get("emergency")},
                })
        elif amenity in ("school", "college", "university"):
            if pt is not None:
                assets.append({
                    "osm_id": f"{el_type}/{el_id}",
                    "asset_type": "school",
                    "name": tags.get("name") or f"OSM School {el_id}",
                    "geom": pt,
                    "attributes": {"amenity": amenity},
                })
        elif tags.get("office") == "government" or amenity in ("townhall", "police", "fire_station"):
            if pt is not None:
                assets.append({
                    "osm_id": f"{el_type}/{el_id}",
                    "asset_type": "government",
                    "name": tags.get("name") or f"Government Facility {el_id}",
                    "geom": pt,
                    "attributes": {"office": tags.get("office"), "amenity": amenity},
                })
        elif tags.get("power") in ("substation", "plant", "generator") or tags.get("man_made") in (
            "water_works",
            "water_tower",
            "pumping_station",
        ):
            if pt is not None:
                assets.append({
                    "osm_id": f"{el_type}/{el_id}",
                    "asset_type": "critical_infra",
                    "name": tags.get("name") or f"Critical Infra {el_id}",
                    "geom": pt,
                    "attributes": {"power": tags.get("power"), "man_made": tags.get("man_made")},
                })
        elif el_type == "way" and "building" in tags and pt is not None:
            assets.append({
                "osm_id": f"way/{el_id}",
                "asset_type": "building",
                "name": tags.get("name") or f"Building {el_id}",
                "geom": pt,
                "attributes": {"building": tags.get("building")},
            })

        if el_type == "way" and "highway" in tags:
            nd_refs = el.get("nodes") or []
            coords = [nodes_by_id[nid] for nid in nd_refs if nid in nodes_by_id]
            if len(coords) >= 2:
                hwy = tags["highway"]
                is_br = tags.get("bridge") in ("yes", "viaduct", "aqueduct")
                roads.append({
                    "osm_id": f"way/{el_id}",
                    "name": tags.get("name") or f"{hwy.title()} Road {el_id}",
                    "highway_type": hwy,
                    "coords": coords,
                    "u_node": _node_key(*coords[0]),
                    "v_node": _node_key(*coords[-1]),
                    "length_m": _line_length_m(coords),
                    "max_speed_kmh": HIGHWAY_DEFAULT_SPEED_KMH.get(hwy, 30.0),
                    "is_bridge": is_br,
                })
                if is_br:
                    mid = coords[len(coords) // 2]
                    assets.append({
                        "osm_id": f"way/{el_id}",
                        "asset_type": "bridge",
                        "name": tags.get("name") or f"Bridge {el_id}",
                        "geom": Point(mid[0], mid[1]),
                        "attributes": {"highway": hwy},
                    })

    return {"roads": roads, "assets": assets, "settlements": settlements}


async def ingest_osm_for_incident(
    db: Session,
    incident_id: str,
    bbox: Optional[List[float]] = None,
    actor_role: str = "operator",
) -> Dict[str, Any]:
    """
    Fetch real pre-event OpenStreetMap infrastructure via Overpass API with ODbL attribution.
    Never fabricates features if Overpass fails; returns an honest error status instead.
    """
    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        raise ValueError("Incident not found.")

    if not bbox:
        from app.services.geometry_utils import geom_to_bbox, geom_to_centroid_lonlat

        bbox = geom_to_bbox(inc.affected_area_geom)
        if not bbox:
            centroid = geom_to_centroid_lonlat(inc.centroid_geom)
            if not centroid:
                raise ValueError("Incident has no bounding box or centroid for OSM ingestion.")
            lon, lat = centroid
            bbox = [lon - 0.05, lat - 0.05, lon + 0.05, lat + 0.05]

    minx, miny, maxx, maxy = bbox
    # Clamp query area to avoid Overpass abuse
    if abs(maxx - minx) > 0.5 or abs(maxy - miny) > 0.5:
        cx, cy = (minx + maxx) / 2.0, (miny + maxy) / 2.0
        minx, miny, maxx, maxy = cx - 0.15, cy - 0.15, cx + 0.15, cy + 0.15

    query = build_overpass_query(minx, miny, maxx, maxy)
    headers = {"User-Agent": "RELIEF360/1.0 (disaster-intelligence-platform)"}

    last_error = None
    payload = None
    async with httpx.AsyncClient(timeout=30.0, headers=headers) as client:
        for url in OVERPASS_ENDPOINTS:
            try:
                resp = await client.post(url, data={"data": query})
                if resp.status_code == 200:
                    payload = resp.json()
                    break
                last_error = f"Overpass HTTP {resp.status_code} from {url}"
            except Exception as exc:
                last_error = f"Overpass request error ({url}): {exc}"

    if payload is None:
        return {
            "status": "unavailable",
            "error": last_error or "Overpass API unavailable",
            "roads_added": 0,
            "assets_added": 0,
            "settlements_added": 0,
        }

    parsed = parse_overpass_payload(payload)
    geo_repo = GeospatialRepository(db)
    existing_road_osm, existing_asset_osm, existing_stl_osm = geo_repo.list_existing_osm_ids(incident_id)

    with transactional(db):
        roads_added = 0
        new_roads: List[RoadSegment] = []
        for rd in parsed["roads"][:800]:
            if rd["osm_id"] in existing_road_osm:
                continue
            existing_road_osm.add(rd["osm_id"])
            new_roads.append(
                RoadSegment(
                    id=new_id("rd"),
                    incident_id=incident_id,
                    osm_id=rd["osm_id"],
                    name=rd["name"],
                    highway_type=rd["highway_type"],
                    geom=from_shape(LineString(rd["coords"]), srid=4326),
                    u_node=rd["u_node"],
                    v_node=rd["v_node"],
                    length_m=rd["length_m"],
                    max_speed_kmh=rd["max_speed_kmh"],
                    is_bridge=rd["is_bridge"],
                    flood_exposed=False,
                    operational_status="open",
                    source_data="OpenStreetMap contributors (ODbL)",
                    is_demo=inc.is_demo,
                )
            )
            roads_added += 1
        db.add_all(new_roads)

        assets_added = 0
        new_assets: List[InfrastructureAsset] = []
        seen_asset_keys = {(osm, None) for osm in existing_asset_osm}
        for ast in parsed["assets"][:1500]:
            key = (ast["osm_id"], ast["asset_type"])
            if ast["osm_id"] in existing_asset_osm or key in seen_asset_keys:
                continue
            seen_asset_keys.add(key)
            new_assets.append(
                InfrastructureAsset(
                    id=new_id("inf"),
                    incident_id=incident_id,
                    asset_type=ast["asset_type"],
                    name=ast["name"],
                    osm_id=ast["osm_id"],
                    geom=from_shape(ast["geom"], srid=4326),
                    exposure_status="not_analyzed",
                    field_damage_status="unconfirmed",
                    operational_status="unknown",
                    source_data="OpenStreetMap contributors (ODbL)",
                    attributes=ast.get("attributes"),
                    is_demo=inc.is_demo,
                )
            )
            assets_added += 1
        db.add_all(new_assets)

        settlements_added = 0
        new_settlements: List[Settlement] = []
        for stl in parsed["settlements"][:300]:
            if stl["osm_id"] in existing_stl_osm:
                continue
            existing_stl_osm.add(stl["osm_id"])
            new_settlements.append(
                Settlement(
                    id=new_id("stl"),
                    incident_id=incident_id,
                    name=stl["name"],
                    settlement_type=stl["settlement_type"],
                    osm_id=stl["osm_id"],
                    geom=from_shape(stl["geom"], srid=4326),
                    exposure_status="not_analyzed",
                    isolation_status="not_analyzed",
                    source_data="OpenStreetMap contributors (ODbL)",
                    is_demo=inc.is_demo,
                )
            )
            settlements_added += 1
        db.add_all(new_settlements)

        avail = dict(inc.data_availability or {})
        avail["infrastructure"] = "available"
        inc.data_availability = avail

        record_audit(
            db,
            action="osm_infrastructure_ingested",
            entity_type="DisasterIncident",
            entity_id=incident_id,
            incident_id=incident_id,
            actor_role=actor_role,
            details={
                "roads_added": roads_added,
                "assets_added": assets_added,
                "settlements_added": settlements_added,
            },
        )
    return {
        "status": "completed",
        "attribution": "OpenStreetMap contributors (ODbL)",
        "roads_added": roads_added,
        "assets_added": assets_added,
        "settlements_added": settlements_added,
    }


def find_nearby_shelters(
    db: Session,
    incident_id: str,
    lon: float,
    lat: float,
    radius_m: float = 25_000.0,
    limit: int = 20,
) -> List[Dict[str, Any]]:
    rows = GeospatialRepository(db).find_nearby_shelters_with_status(
        incident_id=incident_id,
        lon=lon,
        lat=lat,
        radius_m=radius_m,
        limit=limit,
    )
    out: List[Dict[str, Any]] = []
    for item in rows:
        asset = item["asset"]
        ss = item["shelter_status"]
        out.append(
            {
                "id": asset.id,
                "name": asset.name,
                "operational_status": asset.operational_status,
                "exposure_status": asset.exposure_status,
                "coordinates": geom_to_centroid_lonlat(asset.geom),
                "distance_km": item["distance_km"],
                "capacity": ss.total_capacity if ss else (asset.attributes or {}).get("capacity"),
                "current_occupancy": ss.current_occupancy if ss else (asset.attributes or {}).get("occupancy"),
                "water_supply_status": ss.water_supply_status if ss else "unknown",
                "medical_aid_available": ss.medical_aid_available if ss else False,
            }
        )
    return out


def list_impact_assets(
    db: Session,
    incident_id: str,
    asset_type: Optional[str] = None,
    exposure_status: Optional[str] = None,
    limit: int = 200,
    offset: int = 0,
) -> List[Dict[str, Any]]:
    stmt = select(InfrastructureAsset).where(InfrastructureAsset.incident_id == incident_id)
    if asset_type:
        stmt = stmt.where(InfrastructureAsset.asset_type == asset_type)
    if exposure_status:
        stmt = stmt.where(InfrastructureAsset.exposure_status == exposure_status)
    rows = db.execute(stmt.offset(offset).limit(limit)).scalars().all()
    return [
        {
            "id": r.id,
            "asset_type": r.asset_type,
            "name": r.name,
            "osm_id": r.osm_id,
            "exposure_status": r.exposure_status,
            "field_damage_status": r.field_damage_status,
            "operational_status": r.operational_status,
            "confidence": r.confidence,
            "source_data": r.source_data,
            "is_demo": r.is_demo,
        }
        for r in rows
    ]
