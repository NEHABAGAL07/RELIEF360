from geoalchemy2.shape import from_shape
from shapely.geometry import LineString, Point

from app.models.geospatial import InfrastructureAsset, RoadSegment, Settlement
from app.services.connectivity_service import analyze_connectivity_in_memory
from app.services.route_service import compute_routes_between_points


def _make_road(rid: str, u: str, v: str, c1: tuple, c2: tuple, length_m: float, speed: float, status: str = "open"):
    return RoadSegment(
        id=rid,
        incident_id="inc_test",
        name=rid,
        highway_type="secondary",
        geom=from_shape(LineString([c1, c2]), srid=4326),
        u_node=u,
        v_node=v,
        length_m=length_m,
        max_speed_kmh=speed,
        operational_status=status,
    )


def test_connectivity_isolation_and_rerouting_on_known_graph():
    n_hub = (92.10, 26.15)
    n_mid = (92.12, 26.17)
    n_alt = (92.14, 26.16)
    n_island = (92.10, 26.20)

    # Hub <-> Mid <-> Island, plus alternate Hub <-> Alt <-> Mid
    roads = [
        _make_road("r1", "hub", "mid", n_hub, n_mid, 3000.0, 60.0, "open"),
        _make_road("r_alt1", "hub", "alt", n_hub, n_alt, 4000.0, 50.0, "open"),
        _make_road("r_alt2", "alt", "mid", n_alt, n_mid, 4000.0, 50.0, "open"),
        _make_road("r_br", "mid", "island", n_mid, n_island, 2000.0, 30.0, "open"),
    ]
    settlements = [
        Settlement(id="s_hub", incident_id="inc_test", name="Hub", geom=from_shape(Point(*n_hub), srid=4326)),
        Settlement(id="s_mid", incident_id="inc_test", name="Mid", geom=from_shape(Point(*n_mid), srid=4326)),
        Settlement(id="s_isl", incident_id="inc_test", name="Island", geom=from_shape(Point(*n_island), srid=4326)),
    ]
    hospitals = [
        InfrastructureAsset(
            id="h1", incident_id="inc_test", asset_type="hospital", name="Base Hosp",
            geom=from_shape(Point(*n_hub), srid=4326), operational_status="open",
        )
    ]

    # Initially all connected and Hub->Mid has both primary and alternate routes
    conn1 = analyze_connectivity_in_memory(roads, settlements, hospitals)
    assert conn1["isolated_settlements"] == 0

    routes_mid = compute_routes_between_points(roads, n_hub, n_mid)
    assert routes_mid["primary"]["status"] == "feasible"
    assert routes_mid["alternate"]["status"] == "feasible"
    assert routes_mid["primary"]["distance_km"] == 3.0
    assert routes_mid["alternate"]["distance_km"] == 8.0

    # Block r_br bridge -> Island becomes isolated and has NO route available
    roads[3].operational_status = "blocked"
    conn2 = analyze_connectivity_in_memory(roads, settlements, hospitals)
    assert conn2["isolated_settlements"] == 1
    assert conn2["isolated_names"] == ["Island"]

    routes_isl = compute_routes_between_points(roads, n_hub, n_island)
    assert routes_isl["primary"]["status"] == "no_route_available"
    assert routes_isl["alternate"]["status"] == "no_route_available"

    # Block r1 primary -> Mid reroutes via alternate r_alt1 -> r_alt2
    roads[0].operational_status = "blocked"
    routes_mid_reroute = compute_routes_between_points(roads, n_hub, n_mid)
    assert routes_mid_reroute["primary"]["status"] == "feasible"
    assert routes_mid_reroute["primary"]["distance_km"] == 8.0
    assert routes_mid_reroute["alternate"]["status"] == "no_route_available"
