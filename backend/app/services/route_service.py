from typing import Any, Dict, List, Optional, Tuple
from geoalchemy2.shape import from_shape, to_shape
import networkx as nx
from shapely.geometry import LineString
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.geospatial import RoadSegment, Settlement
from app.models.incident import DisasterIncident, new_id
from app.models.operations import RescueRoute
from app.services.connectivity_service import (
    ALGO_VERSION,
    GRAPH_VERSION,
    build_road_graph,
    snap_point_to_node,
)


def _path_to_metrics_and_coords(
    g: nx.Graph,
    node_path: List[str],
) -> Tuple[List[Tuple[float, float]], Optional[float], Optional[float], bool]:
    coords: List[Tuple[float, float]] = []
    total_m = 0.0
    total_min = 0.0
    all_have_length = True
    all_have_speed = True

    for i in range(len(node_path) - 1):
        u, v = node_path[i], node_path[i + 1]
        edge = g[u][v]
        seg_coords = list(edge["coords"])
        # Align segment orientation to u -> v
        u_coord = g.nodes[u]["coord"]
        if abs(seg_coords[0][0] - u_coord[0]) + abs(seg_coords[0][1] - u_coord[1]) > 1e-4:
            seg_coords.reverse()
        if not coords:
            coords.extend(seg_coords)
        else:
            coords.extend(seg_coords[1:])

        if edge.get("length_m") is not None:
            total_m += float(edge["length_m"])
        else:
            all_have_length = False
        if edge.get("has_speed"):
            total_min += float(edge["weight_min"])
        else:
            all_have_speed = False

    dist_km = round(total_m / 1000.0, 2) if all_have_length else None
    est_min = round(total_min, 1) if (all_have_length and all_have_speed) else None
    return coords, dist_km, est_min, all_have_speed


def compute_routes_between_points(
    roads: List[RoadSegment],
    origin_pt: Tuple[float, float],
    dest_pt: Tuple[float, float],
) -> Dict[str, Any]:
    """
    Compute primary shortest route and penalized/edge-disjoint alternate route.
    Never fabricates a route if no passable path exists.
    """
    g, node_coords = build_road_graph(roads)
    orig_node = snap_point_to_node(origin_pt, node_coords)
    dest_node = snap_point_to_node(dest_pt, node_coords)

    if not orig_node or not dest_node or not nx.has_path(g, orig_node, dest_node):
        return {
            "primary": {
                "status": "no_route_available",
                "reason": "No passable road/bridge path connects origin and destination.",
            },
            "alternate": {
                "status": "no_route_available",
                "reason": "No alternate route available.",
            },
        }

    primary_nodes = nx.shortest_path(g, orig_node, dest_node, weight="weight_min")
    p_coords, p_dist, p_min, p_speed_ok = _path_to_metrics_and_coords(g, primary_nodes)
    p_exposed = any(g[primary_nodes[i]][primary_nodes[i + 1]].get("flood_exposed") for i in range(len(primary_nodes) - 1))

    primary = {
        "status": "feasible",
        "coords": p_coords,
        "distance_km": p_dist,
        "estimated_time_min": p_min,
        "flood_exposed_segments": p_exposed,
        "assumptions": (
            "Passable road segments only; speeds from OSM/highway defaults."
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
        }
    else:
        a_coords, a_dist, a_min, a_speed_ok = _path_to_metrics_and_coords(g, alt_nodes)
        alternate = {
            "status": "feasible",
            "coords": a_coords,
            "distance_km": a_dist,
            "estimated_time_min": a_min,
            "assumptions": (
                "Penalized-edge alternate corridor avoiding primary route segments."
                if a_speed_ok
                else "Speed data missing on one or more segments; travel time omitted."
            ),
        }

    return {"primary": primary, "alternate": alternate}


def compute_and_save_route(
    db: Session,
    incident_id: str,
    origin_settlement_id: str,
    dest_settlement_id: str,
    mission_id: Optional[str] = None,
) -> Dict[str, Any]:
    inc = db.get(DisasterIncident, incident_id)
    orig = db.get(Settlement, origin_settlement_id)
    dest = db.get(Settlement, dest_settlement_id)
    if not inc or not orig or not dest:
        raise ValueError("Incident or settlement not found.")

    roads = db.execute(select(RoadSegment).where(RoadSegment.incident_id == incident_id)).scalars().all()
    orig_pt = to_shape(orig.geom).centroid
    dest_pt = to_shape(dest.geom).centroid

    res = compute_routes_between_points(roads, (orig_pt.x, orig_pt.y), (dest_pt.x, dest_pt.y))
    saved = {}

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
            geom=from_shape(LineString(r["coords"]), srid=4326) if r["status"] == "feasible" and len(r.get("coords", [])) >= 2 else None,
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
            "assumptions": route_obj.assumptions,
            "algorithm_version": ALGO_VERSION,
            "graph_version": GRAPH_VERSION,
        }

    db.commit()
    return saved
