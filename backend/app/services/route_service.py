from typing import Any, Dict, List, Optional, Tuple
from geoalchemy2.shape import from_shape, to_shape
import networkx as nx
from shapely.geometry import LineString, mapping
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.geospatial import RoadSegment, Settlement
from app.models.incident import DisasterIncident, new_id
from app.models.operations import RescueRoute
from app.repositories import OperationsRepository, transactional
from app.services.connectivity_service import (
    ALGO_VERSION,
    GRAPH_VERSION,
    build_road_graph,
    snap_point_to_node,
)
from app.services.geometry_utils import geom_to_geojson
from app.services.incident_service import record_audit

FLOOD_ROUTE_PENALTY = 3.0


def _path_to_metrics_and_coords(
    g: nx.Graph,
    node_path: List[str],
) -> Tuple[List[Tuple[float, float]], Optional[float], Optional[float], bool, int, int]:
    coords: List[Tuple[float, float]] = []
    total_m = 0.0
    total_min = 0.0
    all_have_length = True
    all_have_speed = True
    flood_exposed_count = 0
    bridges_crossed = 0

    for i in range(len(node_path) - 1):
        u, v = node_path[i], node_path[i + 1]
        edge = g[u][v]
        seg_coords = list(edge["coords"])
        u_coord = g.nodes[u]["coord"]
        if abs(seg_coords[0][0] - u_coord[0]) + abs(seg_coords[0][1] - u_coord[1]) > 1e-4:
            seg_coords.reverse()
        if not coords:
            coords.extend(seg_coords)
        else:
            coords.extend(seg_coords[1:])

        if edge.get("flood_exposed"):
            flood_exposed_count += 1
        if edge.get("is_bridge"):
            bridges_crossed += 1

        if edge.get("length_m") is not None:
            total_m += float(edge["length_m"])
        else:
            all_have_length = False
        if edge.get("has_speed"):
            total_min += float(edge.get("base_time_min", edge["weight_min"]))
        else:
            all_have_speed = False

    dist_km = round(total_m / 1000.0, 2) if all_have_length else None
    est_min = round(total_min, 1) if (all_have_length and all_have_speed) else None
    return coords, dist_km, est_min, all_have_speed, flood_exposed_count, bridges_crossed


def compute_routes_between_points(
    roads: List[RoadSegment],
    origin_pt: Tuple[float, float],
    dest_pt: Tuple[float, float],
    flood_penalty_factor: float = FLOOD_ROUTE_PENALTY,
) -> Dict[str, Any]:
    """
    Compute primary flood-aware shortest route and edge-disjoint alternate route.
    Never fabricates a route if no passable road/bridge path exists.
    """
    g, node_coords = build_road_graph(
        roads,
        include_flood_exposed=True,
        ignore_operational_blocks=False,
        flood_penalty_factor=flood_penalty_factor,
    )
    orig_node = snap_point_to_node(origin_pt, node_coords)
    dest_node = snap_point_to_node(dest_pt, node_coords)

    if not orig_node or not dest_node or not nx.has_path(g, orig_node, dest_node):
        return {
            "primary": {
                "status": "no_route_available",
                "reason": "No passable road/bridge path connects origin and destination.",
                "geometry": None,
            },
            "alternate": {
                "status": "no_route_available",
                "reason": "No alternate route available.",
                "geometry": None,
            },
        }

    primary_nodes = nx.shortest_path(g, orig_node, dest_node, weight="weight_min")
    p_coords, p_dist, p_min, p_speed_ok, p_exposed_cnt, p_bridges = _path_to_metrics_and_coords(
        g, primary_nodes
    )
    p_geom = mapping(LineString(p_coords)) if len(p_coords) >= 2 else None

    primary = {
        "status": "feasible",
        "coords": p_coords,
        "geometry": p_geom,
        "distance_km": p_dist,
        "estimated_time_min": p_min,
        "flood_exposed_segments": p_exposed_cnt > 0,
        "flood_exposed_segments_count": p_exposed_cnt,
        "bridges_crossed": p_bridges,
        "assumptions": (
            f"Passable roads/bridges only ({flood_penalty_factor}x flood-exposure penalty applied; "
            f"{p_exposed_cnt} exposed segments, {p_bridges} bridges); speeds from OSM/highway defaults."
            if p_speed_ok
            else "Speed data missing on one or more segments; travel time omitted."
        ),
    }

    # Penalize primary edges heavily (100x) to find distinct alternate corridor
    g_alt = g.copy()
    for i in range(len(primary_nodes) - 1):
        u, v = primary_nodes[i], primary_nodes[i + 1]
        g_alt[u][v]["weight_min"] *= 100.0
    alt_nodes = nx.shortest_path(g_alt, orig_node, dest_node, weight="weight_min")

    if alt_nodes == primary_nodes:
        alternate = {
            "status": "no_route_available",
            "reason": "Only one passable corridor exists; no edge-disjoint alternate route.",
            "geometry": None,
        }
    else:
        a_coords, a_dist, a_min, a_speed_ok, a_exposed_cnt, a_bridges = _path_to_metrics_and_coords(
            g, alt_nodes
        )
        a_geom = mapping(LineString(a_coords)) if len(a_coords) >= 2 else None
        alternate = {
            "status": "feasible",
            "coords": a_coords,
            "geometry": a_geom,
            "distance_km": a_dist,
            "estimated_time_min": a_min,
            "flood_exposed_segments": a_exposed_cnt > 0,
            "flood_exposed_segments_count": a_exposed_cnt,
            "bridges_crossed": a_bridges,
            "assumptions": (
                f"Penalized-edge alternate corridor ({a_exposed_cnt} flood-exposed segments, {a_bridges} bridges)."
                if a_speed_ok
                else "Speed data missing on one or more segments; travel time omitted."
            ),
        }

    return {"primary": primary, "alternate": alternate}


def list_routes(db: Session, incident_id: str) -> List[Dict[str, Any]]:
    rows = OperationsRepository(db).list_routes(incident_id)
    return [
        {
            "id": r.id,
            "mission_id": r.mission_id,
            "origin_name": r.origin_name,
            "destination_name": r.destination_name,
            "route_kind": r.route_kind,
            "status": r.status,
            "distance_km": r.distance_km,
            "estimated_time_min": r.estimated_time_min,
            "assumptions": r.assumptions,
            "geometry": geom_to_geojson(r.geom),
            "algorithm_version": r.algorithm_version,
            "graph_version": r.graph_version,
            "is_demo": r.is_demo,
        }
        for r in rows
    ]


def compute_and_save_route(
    db: Session,
    incident_id: str,
    origin_settlement_id: str,
    dest_settlement_id: str,
    mission_id: Optional[str] = None,
    actor_role: str = "operator",
    auto_commit: bool = True,
    roads: Optional[List[RoadSegment]] = None,
) -> Dict[str, Any]:
    inc = db.get(DisasterIncident, incident_id)
    orig = db.get(Settlement, origin_settlement_id)
    dest = db.get(Settlement, dest_settlement_id)
    if not inc or not orig or not dest or orig.incident_id != incident_id or dest.incident_id != incident_id:
        raise ValueError("Incident or settlement not found.")

    road_list = (
        roads
        if roads is not None
        else db.execute(select(RoadSegment).where(RoadSegment.incident_id == incident_id)).scalars().all()
    )
    orig_pt = to_shape(orig.geom).centroid
    dest_pt = to_shape(dest.geom).centroid

    res = compute_routes_between_points(road_list, (orig_pt.x, orig_pt.y), (dest_pt.x, dest_pt.y))
    saved: Dict[str, Any] = {}

    with transactional(db, auto_commit=auto_commit):
        for kind in ("primary", "alternate"):
            r = res[kind]
            route_obj = RescueRoute(
                id=new_id("rte"),
                incident_id=incident_id,
                mission_id=mission_id,
                origin_name=orig.name,
                destination_name=dest.name,
                route_kind=kind,
                status=r["status"],
                geom=from_shape(LineString(r["coords"]), srid=4326)
                if r["status"] == "feasible" and len(r.get("coords", [])) >= 2
                else None,
                distance_km=r.get("distance_km"),
                estimated_time_min=r.get("estimated_time_min"),
                assumptions=r.get("assumptions") or r.get("reason"),
                algorithm_version=ALGO_VERSION,
                graph_version=GRAPH_VERSION,
                is_demo=inc.is_demo,
            )
            db.add(route_obj)
            saved[kind] = {
                "id": route_obj.id,
                "route_kind": kind,
                "status": route_obj.status,
                "origin_name": orig.name,
                "destination_name": dest.name,
                "distance_km": route_obj.distance_km,
                "estimated_time_min": route_obj.estimated_time_min,
                "flood_exposed_segments": r.get("flood_exposed_segments"),
                "bridges_crossed": r.get("bridges_crossed"),
                "geometry": r.get("geometry"),
                "assumptions": route_obj.assumptions,
                "algorithm_version": ALGO_VERSION,
                "graph_version": GRAPH_VERSION,
            }

        record_audit(
            db,
            action="rescue_route_computed",
            entity_type="RescueRoute",
            incident_id=incident_id,
            actor_role=actor_role,
            details={
                "origin": orig.name,
                "destination": dest.name,
                "primary_status": saved["primary"]["status"],
                "alternate_status": saved["alternate"]["status"],
            },
        )
    return saved
