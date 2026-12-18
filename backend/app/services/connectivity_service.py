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
from app.repositories import transactional
from app.services.incident_service import record_audit

GRAPH_VERSION = "nx-graph-v2"
ALGO_VERSION = "nx-dijkstra-v2"


def _dist_deg(p1: Tuple[float, float], p2: Tuple[float, float]) -> float:
    return math.hypot(p1[0] - p2[0], p1[1] - p2[1])


def build_road_graph(
    roads: List[RoadSegment],
    include_flood_exposed: bool = True,
    ignore_operational_blocks: bool = False,
    flood_penalty_factor: float = 1.0,
) -> Tuple[nx.Graph, Dict[str, Tuple[float, float]]]:
    """
    Build an undirected NetworkX road graph from RoadSegments.
    - When `ignore_operational_blocks=False` (default), excludes `blocked`/`destroyed` segments.
    - When `include_flood_exposed=False`, excludes `flood_exposed` segments.
    - `flood_penalty_factor` applies a travel-time multiplier to flood-exposed passable edges.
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

        if not ignore_operational_blocks and rd.operational_status in ("blocked", "destroyed"):
            continue
        if not include_flood_exposed and rd.flood_exposed:
            continue

        length_m = rd.length_m
        speed_kmh = rd.max_speed_kmh
        if length_m is not None and speed_kmh and speed_kmh > 0:
            base_min = (length_m / 1000.0) / speed_kmh * 60.0
            has_speed = True
        else:
            base_min = (length_m or 1000.0) / 1000.0 / 30.0 * 60.0
            has_speed = False

        penalized_min = base_min * (flood_penalty_factor if rd.flood_exposed else 1.0)

        if g.has_edge(u, v) and g[u][v]["weight_min"] <= penalized_min:
            continue

        g.add_edge(
            u,
            v,
            road_id=rd.id,
            name=rd.name or "Road",
            length_m=length_m,
            max_speed_kmh=speed_kmh,
            has_speed=has_speed,
            base_time_min=base_min,
            weight_min=penalized_min,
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


def _evaluate_settlements_against_graph(
    g: nx.Graph,
    node_coords: Dict[str, Tuple[float, float]],
    settlements: List[Settlement],
    facilities: List[InfrastructureAsset],
) -> Dict[str, Any]:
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

    components = [c for c in nx.connected_components(g) if len(c) > 1]
    largest_comp: set = max(components, key=len) if components else set()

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
        settlement_results.append(
            {
                "id": stl.id,
                "name": stl.name,
                "node_id": snid,
                "isolation_status": iso_status,
            }
        )

    return {
        "isolated_names": isolated_names,
        "settlements": settlement_results,
        "reachable_hospitals": open_hospitals,
        "reachable_shelters": open_shelters,
        "connected_components": len(components),
    }


def analyze_connectivity_in_memory(
    roads: List[RoadSegment],
    settlements: List[Settlement],
    facilities: List[InfrastructureAsset],
) -> Dict[str, Any]:
    """
    Compare normal (baseline) vs. disaster-affected road networks (and dry-only fallback).
    Returns machine-readable connectivity deltas, disconnected components, and isolated settlements.
    """
    g_base, nc_base = build_road_graph(roads, include_flood_exposed=True, ignore_operational_blocks=True)
    g_dis, nc_dis = build_road_graph(roads, include_flood_exposed=True, ignore_operational_blocks=False)
    g_dry, nc_dry = build_road_graph(roads, include_flood_exposed=False, ignore_operational_blocks=False)

    base_eval = _evaluate_settlements_against_graph(g_base, nc_base, settlements, facilities)
    dis_eval = _evaluate_settlements_against_graph(g_dis, nc_dis, settlements, facilities)
    dry_eval = _evaluate_settlements_against_graph(g_dry, nc_dry, settlements, facilities)

    base_isolated = set(base_eval["isolated_names"])
    dis_isolated = set(dis_eval["isolated_names"])
    newly_isolated = sorted(dis_isolated - base_isolated)

    blocked_roads = [r for r in roads if r.operational_status in ("blocked", "destroyed")]
    flood_exposed_roads = [r for r in roads if r.flood_exposed]
    lost_km = round(sum((r.length_m or 0.0) for r in blocked_roads) / 1000.0, 2)
    total_km = round(sum((r.length_m or 0.0) for r in roads) / 1000.0, 2)
    loss_pct = round((lost_km / total_km) * 100.0, 2) if total_km > 0 else 0.0

    # Machine-readable connected components with member settlement names
    stl_node_map = {s["id"]: s["node_id"] for s in dis_eval["settlements"]}
    stl_name_by_id = {s.id: s.name for s in settlements}
    comp_summaries: List[Dict[str, Any]] = []
    for idx, comp in enumerate(sorted(nx.connected_components(g_dis), key=len, reverse=True), start=1):
        if len(comp) <= 1:
            continue
        member_stls = [
            stl_name_by_id[sid]
            for sid, nid in stl_node_map.items()
            if nid in comp
        ]
        comp_summaries.append(
            {
                "component_index": idx,
                "node_count": len(comp),
                "settlements": member_stls,
            }
        )

    return {
        "total_settlements": len(settlements),
        "isolated_settlements": len(dis_eval["isolated_names"]),
        "isolated_names": dis_eval["isolated_names"],
        "reachable_hospitals": dis_eval["reachable_hospitals"],
        "reachable_shelters": dis_eval["reachable_shelters"],
        "settlements": dis_eval["settlements"],
        "graph_nodes": g_dis.number_of_nodes(),
        "graph_edges": g_dis.number_of_edges(),
        "baseline_comparison": {
            "baseline_isolated_settlements": len(base_eval["isolated_names"]),
            "disaster_isolated_settlements": len(dis_eval["isolated_names"]),
            "newly_isolated_settlements": len(newly_isolated),
            "newly_isolated_names": newly_isolated,
            "dry_only_isolated_settlements": len(dry_eval["isolated_names"]),
            "baseline_connected_components": base_eval["connected_components"],
            "disaster_connected_components": dis_eval["connected_components"],
            "total_road_segments": len(roads),
            "blocked_road_segments": len(blocked_roads),
            "flood_exposed_road_segments": len(flood_exposed_roads),
            "total_road_length_km": total_km,
            "lost_road_length_km": lost_km,
            "connectivity_loss_pct": loss_pct,
        },
        "components": comp_summaries,
    }


def recompute_connectivity(
    db: Session,
    incident_id: str,
    actor_role: str = "operator",
    auto_commit: bool = True,
) -> Optional[ConnectivityResult]:
    inc = db.get(DisasterIncident, incident_id)
    if not inc:
        return None

    with transactional(db, auto_commit=auto_commit):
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
                "baseline_comparison": res["baseline_comparison"],
                "components": res["components"],
            },
            is_demo=inc.is_demo,
            computed_at=datetime.now(timezone.utc),
        )
        db.add(conn)
        record_audit(
            db,
            action="connectivity_recomputed",
            entity_type="ConnectivityResult",
            entity_id=conn.id,
            incident_id=incident_id,
            actor_role=actor_role,
            details={
                "isolated_settlements": conn.isolated_settlements,
                "newly_isolated": res["baseline_comparison"]["newly_isolated_settlements"],
            },
        )
    if auto_commit:
        db.refresh(conn)
    return conn
