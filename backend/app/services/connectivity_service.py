import math
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from geoalchemy2.shape import to_shape
import networkx as nx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.geospatial import InfrastructureAsset, RoadSegment, Settlement
from app.models.incident import DisasterIncident, new_id
from app.models.operations import ConnectivityResult

GRAPH_VERSION = "nx-graph-v1"
ALGO_VERSION = "nx-dijkstra-v1"


def _dist_deg(p1: Tuple[float, float], p2: Tuple[float, float]) -> float:
    return math.hypot(p1[0] - p2[0], p1[1] - p2[1])


def build_road_graph(
    roads: List[RoadSegment],
    include_flood_exposed: bool = True,
) -> Tuple[nx.Graph, Dict[str, Tuple[float, float]]]:
    """
    Build an undirected NetworkX road graph from RoadSegments.
    Excludes segments with operational_status in ('blocked', 'destroyed').
    Stores node coordinates so settlements/hospitals can snap to nearest passable node.
    """
    g = nx.Graph()
    node_coords: Dict[str, Tuple[float, float]] = {}

    for rd in roads:
        shp = to_shape(rd.geom)
        coords = list(shp.coords)
        if len(coords) < 2:
            continue
        u = rd.u_node or f"n_{round(coords[0][0], 5)}_{round(coords[0][1], 5)}"
        v = rd.v_node or f"n_{round(coords[-1][0], 5)}_{round(coords[-1][1], 5)}"
        node_coords[u] = (float(coords[0][0]), float(coords[0][1]))
        node_coords[v] = (float(coords[-1][0]), float(coords[-1][1]))
        g.add_node(u, coord=node_coords[u])
        g.add_node(v, coord=node_coords[v])

        if rd.operational_status in ("blocked", "destroyed"):
            continue
        if not include_flood_exposed and rd.flood_exposed:
            continue

        length_m = rd.length_m
        speed_kmh = rd.max_speed_kmh
        if length_m is not None and speed_kmh and speed_kmh > 0:
            time_min = (length_m / 1000.0) / speed_kmh * 60.0
            has_speed = True
        else:
            time_min = (length_m or 1000.0) / 1000.0 / 30.0 * 60.0
            has_speed = False

        # Keep fastest edge if parallel roads connect same endpoints
        if g.has_edge(u, v) and g[u][v]["weight_min"] <= time_min:
            continue

        g.add_edge(
            u,
            v,
            road_id=rd.id,
            name=rd.name or "Road",
            length_m=length_m,
            max_speed_kmh=speed_kmh,
            has_speed=has_speed,
            weight_min=time_min,
            flood_exposed=rd.flood_exposed,
            is_bridge=rd.is_bridge,
            coords=coords,
        )

    return g, node_coords


def snap_point_to_node(
    pt: Tuple[float, float],
    node_coords: Dict[str, Tuple[float, float]],
    max_deg_dist: float = 0.05,
) -> Optional[str]:
    if not node_coords:
        return None
    best_id = None
    best_d = float("inf")
    for nid, coord in node_coords.items():
        d = _dist_deg(pt, coord)
        if d < best_d:
            best_d = d
            best_id = nid
    if best_d > max_deg_dist:
        return None
    return best_id


def analyze_connectivity_in_memory(
    roads: List[RoadSegment],
    settlements: List[Settlement],
    facilities: List[InfrastructureAsset],
) -> Dict[str, Any]:
    """Pure connectivity analysis usable for both DB workflows and unit tests."""
    g, node_coords = build_road_graph(roads)

    # Active hub/facility nodes (open hospitals, shelters, or staging hubs)
    hub_nodes: List[str] = []
    open_hospitals = 0
    open_shelters = 0
    for fac in facilities:
        if fac.asset_type not in ("hospital", "shelter"):
            continue
        if fac.operational_status in ("blocked", "destroyed"):
            continue
        pt = to_shape(fac.geom).centroid
        nid = snap_point_to_node((pt.x, pt.y), node_coords)
        if nid and g.degree(nid) > 0:
            hub_nodes.append(nid)
            if fac.asset_type == "hospital":
                open_hospitals += 1
            else:
                open_shelters += 1

    # If no hospitals/shelters exist, fallback to largest connected component as reachable core
    largest_comp: set = set()
    if g.number_of_nodes() > 0:
        comps = [c for c in nx.connected_components(g) if len(c) > 1]
        if comps:
            largest_comp = max(comps, key=len)

    settlement_results: List[Dict[str, Any]] = []
    isolated_names: List[str] = []

    for stl in settlements:
        pt = to_shape(stl.geom).centroid
        snid = snap_point_to_node((pt.x, pt.y), node_coords)
        is_connected = False
        if snid and g.degree(snid) > 0:
            if hub_nodes:
                is_connected = any(nx.has_path(g, snid, hn) for hn in hub_nodes)
            else:
                is_connected = snid in largest_comp

        iso_status = "connected" if is_connected else "isolated"
        if not is_connected:
            isolated_names.append(stl.name)
        settlement_results.append({
            "id": stl.id,
            "name": stl.name,
            "node_id": snid,
            "isolation_status": iso_status,
        })

    return {
        "total_settlements": len(settlements),
        "isolated_settlements": len(isolated_names),
        "isolated_names": isolated_names,
        "reachable_hospitals": open_hospitals,
        "reachable_shelters": open_shelters,
        "settlements": settlement_results,
        "graph_nodes": g.number_of_nodes(),
        "graph_edges": g.number_of_edges(),
    }


def recompute_connectivity(db: Session, incident_id: str) -> Optional[ConnectivityResult]:
    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        return None

    roads = db.execute(select(RoadSegment).where(RoadSegment.incident_id == incident_id)).scalars().all()
    settlements = db.execute(select(Settlement).where(Settlement.incident_id == incident_id)).scalars().all()
    facilities = db.execute(
        select(InfrastructureAsset).where(
            InfrastructureAsset.incident_id == incident_id,
            InfrastructureAsset.asset_type.in_(["hospital", "shelter"]),
        )
    ).scalars().all()

    res = analyze_connectivity_in_memory(roads, settlements, facilities)
    status_by_id = {item["id"]: item["isolation_status"] for item in res["settlements"]}
    for stl in settlements:
        if stl.id in status_by_id:
            stl.isolation_status = status_by_id[stl.id]

    conn = ConnectivityResult(
        id=new_id("conn"),
        incident_id=incident_id,
        total_settlements=res["total_settlements"],
        isolated_settlements=res["isolated_settlements"],
        reachable_hospitals=res["reachable_hospitals"],
        reachable_shelters=res["reachable_shelters"],
        graph_version=GRAPH_VERSION,
        algorithm_version=ALGO_VERSION,
        details={
            "isolated_names": res["isolated_names"],
            "graph_nodes": res["graph_nodes"],
            "graph_edges": res["graph_edges"],
        },
        is_demo=inc.is_demo,
        computed_at=datetime.now(timezone.utc),
    )
    db.add(conn)
    db.commit()
    db.refresh(conn)
    return conn
