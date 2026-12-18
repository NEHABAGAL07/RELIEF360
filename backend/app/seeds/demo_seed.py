from datetime import datetime, timezone
from geoalchemy2.shape import from_shape
from pyproj import Geod
from shapely.geometry import LineString, MultiPolygon, Point, Polygon
from sqlalchemy.orm import Session

from app.models.geospatial import (
    FloodPolygon,
    FloodResult,
    InfrastructureAsset,
    PopulationExposure,
    RoadSegment,
    SatelliteScene,
    Settlement,
    VulnerabilityAssessment,
)
from app.models.incident import DisasterIncident, IncidentSource
from app.models.operations import (
    ConnectivityResult,
    FieldReport,
    PriorityAssessment,
    RescueMission,
    RescueRoute,
    RescueTeam,
    ResourceInventory,
)
from app.services.geometry_utils import compute_geodesic_area_km2

DEMO_INCIDENT_ID = "inc_demo_assam_2024"
_GEOD = Geod(ellps="WGS84")


def _line_length_m(coords: list[tuple[float, float]]) -> float:
    total = 0.0
    for i in range(len(coords) - 1):
        _, _, dist = _GEOD.inv(coords[i][0], coords[i][1], coords[i + 1][0], coords[i + 1][1])
        total += abs(dist)
    return round(total, 1)


def seed_demo_incident(db: Session) -> bool:
    """
    Idempotently seed the clearly labelled India DEMO incident (Assam Brahmaputra Corridor).
    Returns True if created, False if already present.
    """
    existing = db.get(DisasterIncident, DEMO_INCIDENT_ID)
    if existing:
        return False

    now = datetime(2024, 7, 15, 6, 0, 0, tzinfo=timezone.utc)

    # Geographic bounding polygon around Mayong - Pobitora - Jagiroad - Morigaon (Assam)
    aoi_poly = Polygon([
        (92.020, 26.135),
        (92.225, 26.135),
        (92.225, 26.265),
        (92.020, 26.265),
        (92.020, 26.135),
    ])

    incident = DisasterIncident(
        id=DEMO_INCIDENT_ID,
        name="Assam Brahmaputra Flood Corridor — Mayong & Morigaon (DEMO)",
        hazard_type="flood",
        mode="demo",
        status="active",
        start_date=datetime(2024, 7, 12, 0, 0, 0, tzinfo=timezone.utc),
        end_date=None,
        date_precision="day",
        date_notes="Synthetic demonstration scenario aligned to Assam floodplain geography.",
        country="India",
        state="Assam",
        district="Morigaon",
        place_names=["Mayong", "Pobitora", "Jagiroad", "Gagalmari", "Brahmaputra South Bank"],
        centroid_geom=from_shape(Point(92.125, 26.205), srid=4326),
        affected_area_geom=from_shape(MultiPolygon([aoi_poly]), srid=4326),
        description=(
            "DEMO SCENARIO: Geographically consistent synthetic flood dataset along the Brahmaputra "
            "south bank floodplain (Mayong–Pobitora–Jagiroad) for end-to-end verification of RELIEF360 "
            "mapping, exposure intersection, road-graph connectivity, and rescue coordination."
        ),
        severity="high",
        severity_evidence="DEMO scenario — synthetic flood polygon and simulated road closure.",
        is_demo=True,
        data_role="demo",
        analysis_status="completed",
        data_availability={
            "incident_record": "available",
            "imagery": "demo_sample",
            "analysis": "completed_demo",
            "infrastructure": "demo_sample",
            "population": "unavailable_live_demo_only",
        },
        confidence=0.84,
        limitations="DEMO DATA ONLY: Not derived from live satellite downloads or live field sensors.",
        provenance={
            "dataset": "RELIEF360 India Demo Seed v1",
            "is_demo": True,
            "attribution": "Synthetic geometry anchored to Assam OSM geography (ODbL reference)",
        },
        version=1,
        created_at=now,
        updated_at=now,
    )
    db.add(incident)
    db.flush()

    db.add(
        IncidentSource(
            id="src_demo_assam_1",
            incident_id=DEMO_INCIDENT_ID,
            source_organization="RELIEF360 Synthetic Demo Generator",
            external_ref="DEMO-ASSAM-2024",
            source_url=None,
            source_publication_date=now,
            retrieval_timestamp=now,
            official_verification_status="demo",
            summary="Synthetic demonstration record for Phase 1–12 verification.",
        )
    )

    # Demo satellite scene metadata (explicitly tagged is_demo=True)
    db.add_all([
        SatelliteScene(
            id="scn_demo_s1_pre",
            incident_id=DEMO_INCIDENT_ID,
            provider="demo_sample",
            scene_id="DEMO_S1A_IW_GRDH_PRE_20240628",
            sensor="Sentinel-1",
            role="pre_event",
            acquisition_time=datetime(2024, 6, 28, 12, 10, tzinfo=timezone.utc),
            relative_orbit=41,
            polarization="VV+VH",
            cloud_cover_pct=None,
            bbox_geom=from_shape(aoi_poly, srid=4326),
            is_demo=True,
            data_role="demo",
        ),
        SatelliteScene(
            id="scn_demo_s1_post",
            incident_id=DEMO_INCIDENT_ID,
            provider="demo_sample",
            scene_id="DEMO_S1A_IW_GRDH_POST_20240714",
            sensor="Sentinel-1",
            role="post_event",
            acquisition_time=datetime(2024, 7, 14, 12, 10, tzinfo=timezone.utc),
            relative_orbit=41,
            polarization="VV+VH",
            cloud_cover_pct=None,
            bbox_geom=from_shape(aoi_poly, srid=4326),
            is_demo=True,
            data_role="demo",
        ),
    ])

    # Flood polygons (critical bank overflow + moderate floodplain)
    flood_poly_critical = Polygon([
        (92.045, 26.222),
        (92.118, 26.222),
        (92.125, 26.248),
        (92.052, 26.252),
        (92.045, 26.222),
    ])
    flood_poly_moderate = Polygon([
        (92.105, 26.192),
        (92.165, 26.196),
        (92.162, 26.224),
        (92.100, 26.220),
        (92.105, 26.192),
    ])
    area_crit = compute_geodesic_area_km2(flood_poly_critical)
    area_mod = compute_geodesic_area_km2(flood_poly_moderate)
    total_area = round(area_crit + area_mod, 4)

    flood_result = FloodResult(
        id="fld_demo_assam_1",
        incident_id=DEMO_INCIDENT_ID,
        source_data="DEMO Synthetic Flood Mask (Sentinel-1 SAR style)",
        processing_timestamp=now,
        status="completed",
        pipeline_version="demo-seed-v1",
        total_area_km2=total_area,
        confidence=0.84,
        methodology="Synthetic demo polygons with WGS84 geodesic area computation.",
        limitations="DEMO ONLY — not real satellite inference.",
        is_demo=True,
        data_role="demo",
    )
    db.add(flood_result)
    db.flush()

    db.add_all([
        FloodPolygon(
            id="fpoly_demo_crit",
            flood_result_id=flood_result.id,
            incident_id=DEMO_INCIDENT_ID,
            geom=from_shape(MultiPolygon([flood_poly_critical]), srid=4326),
            area_km2=area_crit,
            severity_class="critical",
            confidence=0.88,
            source_data="DEMO Synthetic Flood Mask",
            processing_timestamp=now,
            pipeline_version="demo-seed-v1",
            is_demo=True,
            data_role="demo",
        ),
        FloodPolygon(
            id="fpoly_demo_mod",
            flood_result_id=flood_result.id,
            incident_id=DEMO_INCIDENT_ID,
            geom=from_shape(MultiPolygon([flood_poly_moderate]), srid=4326),
            area_km2=area_mod,
            severity_class="moderate",
            confidence=0.79,
            source_data="DEMO Synthetic Flood Mask",
            processing_timestamp=now,
            pipeline_version="demo-seed-v1",
            is_demo=True,
            data_role="demo",
        ),
    ])

    # Nodes for geographically consistent road network
    nodes = {
        "n_jagiroad": (92.1950, 26.1550),
        "n_khetri": (92.1650, 26.1750),
        "n_pobitora": (92.1300, 26.1950),
        "n_bridge_s": (92.1000, 26.2150),
        "n_mayong": (92.0850, 26.2280),
        "n_raja_char": (92.0550, 26.2450),
        "n_morigaon_e": (92.1850, 26.2150),
        "n_gagalmari": (92.1400, 26.2350),
    }

    # Settlements
    settlements_data = [
        ("stl_demo_jagiroad", "Jagiroad Town", "town", nodes["n_jagiroad"], "unexposed", "connected", 82.0),
        ("stl_demo_khetri", "Khetri Gaon", "village", nodes["n_khetri"], "unexposed", "connected", 34.0),
        ("stl_demo_pobitora", "Pobitora Edge", "village", nodes["n_pobitora"], "potentially_exposed", "connected", 64.5),
        ("stl_demo_mayong", "Burha Mayong", "village", nodes["n_mayong"], "potentially_exposed", "connected", 78.0),
        ("stl_demo_raja_char", "Raja Mayong Char", "hamlet", nodes["n_raja_char"], "potentially_exposed", "isolated", 93.5),
        ("stl_demo_gagalmari", "Gagalmari", "village", nodes["n_gagalmari"], "unexposed", "connected", 45.0),
    ]
    for sid, sname, stype, (lon, lat), exp, iso, pscore in settlements_data:
        db.add(
            Settlement(
                id=sid,
                incident_id=DEMO_INCIDENT_ID,
                name=sname,
                settlement_type=stype,
                geom=from_shape(Point(lon, lat), srid=4326),
                exposure_status=exp,
                isolation_status=iso,
                population_estimate=None,
                population_methodology="Unavailable — no permitted gridded population dataset loaded",
                priority_score=pscore,
                source_data="DEMO (Assam OSM Reference)",
                is_demo=True,
            )
        )

    # Road segments (consistent endpoints for graph routing)
    roads_spec = [
        ("rd_demo_nh27", "NH-27 Jagiroad–Khetri", "trunk", "n_jagiroad", "n_khetri", 60.0, False, False, "open"),
        ("rd_demo_pob_1", "Khetri–Pobitora Road", "secondary", "n_khetri", "n_pobitora", 45.0, False, True, "open"),
        ("rd_demo_pob_2", "Pobitora–Mayong Approach", "secondary", "n_pobitora", "n_bridge_s", 40.0, False, True, "open"),
        ("rd_demo_bridge_mayong", "Kolong–Mayong Bridge", "secondary", "n_bridge_s", "n_mayong", 30.0, True, True, "open"),
        ("rd_demo_char_bridge", "Raja Char Causeway Bridge", "unclassified", "n_mayong", "n_raja_char", 25.0, True, True, "blocked"),
        ("rd_demo_bypass_1", "Jagiroad–Morigaon East Bypass", "primary", "n_jagiroad", "n_morigaon_e", 55.0, False, False, "open"),
        ("rd_demo_bypass_2", "Morigaon–Gagalmari Link", "secondary", "n_morigaon_e", "n_gagalmari", 45.0, False, False, "open"),
        ("rd_demo_bypass_3", "Gagalmari–Mayong North Spur", "tertiary", "n_gagalmari", "n_mayong", 35.0, False, False, "open"),
        ("rd_demo_cross_1", "Khetri–Morigaon East Link", "tertiary", "n_khetri", "n_morigaon_e", 40.0, False, False, "open"),
    ]
    for rid, rname, hwy, u, v, spd, is_br, f_exp, op_st in roads_spec:
        c1, c2 = nodes[u], nodes[v]
        line = LineString([c1, c2])
        db.add(
            RoadSegment(
                id=rid,
                incident_id=DEMO_INCIDENT_ID,
                name=rname,
                highway_type=hwy,
                geom=from_shape(line, srid=4326),
                u_node=u,
                v_node=v,
                length_m=_line_length_m([c1, c2]),
                max_speed_kmh=spd,
                is_bridge=is_br,
                flood_exposed=f_exp,
                operational_status=op_st,
                source_data="DEMO (Assam OSM Reference)",
                is_demo=True,
            )
        )

    # Infrastructure Assets: Hospitals, Shelters, Bridges, Buildings
    assets = [
        ("inf_demo_hosp_1", "hospital", "Jagiroad CHC Hospital", Point(92.1965, 26.1562), "unexposed", "intact", "open", 0.95),
        ("inf_demo_hosp_2", "hospital", "Morigaon District Hospital (East)", Point(92.1870, 26.2165), "unexposed", "intact", "open", 0.95),
        ("inf_demo_shlt_1", "shelter", "Gagalmari High School Relief Camp", Point(92.1412, 26.2360), "unexposed", "intact", "open", 0.92),
        ("inf_demo_shlt_2", "shelter", "Khetri Community Shelter", Point(92.1665, 26.1740), "unexposed", "intact", "open", 0.92),
        ("inf_demo_br_1", "bridge", "Kolong–Mayong Bridge", Point(92.0925, 26.2215), "potentially_exposed", "unconfirmed", "open", 0.85),
        ("inf_demo_br_2", "bridge", "Raja Char Causeway Bridge", Point(92.0700, 26.2365), "potentially_exposed", "damaged", "blocked", 0.90),
        ("inf_demo_bld_1", "building", "Mayong Health Sub-Centre", Point(92.0860, 26.2290), "potentially_exposed", "unconfirmed", "unknown", 0.82),
        ("inf_demo_bld_2", "building", "Raja Char Primary School", Point(92.0570, 26.2440), "potentially_exposed", "unconfirmed", "unknown", 0.86),
        ("inf_demo_bld_3", "building", "Pobitora Forest Gate Post", Point(92.1310, 26.1970), "potentially_exposed", "unconfirmed", "unknown", 0.80),
        ("inf_demo_bld_4", "building", "Mayong Market Block A", Point(92.0820, 26.2260), "potentially_exposed", "unconfirmed", "unknown", 0.83),
        ("inf_demo_bld_5", "building", "Jagiroad Relief Depot", Point(92.1935, 26.1540), "unexposed", "intact", "open", 0.95),
        ("inf_demo_bld_6", "building", "Gagalmari Panchayat Office", Point(92.1390, 26.2340), "unexposed", "intact", "open", 0.94),
    ]
    for aid, atype, aname, pt, exp, f_dmg, op_st, conf in assets:
        db.add(
            InfrastructureAsset(
                id=aid,
                incident_id=DEMO_INCIDENT_ID,
                asset_type=atype,
                name=aname,
                geom=from_shape(pt, srid=4326),
                exposure_status=exp,
                field_damage_status=f_dmg,
                operational_status=op_st,
                confidence=conf,
                source_data="DEMO (Synthetic Assam Reference)",
                is_demo=True,
            )
        )

    # Honest population exposure record (no arbitrary multiplier!)
    db.add(
        PopulationExposure(
            id="pop_demo_assam_1",
            incident_id=DEMO_INCIDENT_ID,
            status="unavailable",
            total_exposed=None,
            dataset_name=None,
            methodology="Not computed: no permitted gridded population raster (WorldPop/GPW) configured.",
            uncertainty_notes="RELIEF360 never estimates population by multiplying building count by a constant.",
            source_data="Unavailable",
            pipeline_version="pop-exp-v0.1",
            processing_timestamp=now,
            is_demo=True,
            data_role="demo",
        )
    )

    # Rescue teams, missions, routes, connectivity, priority, resources, field report
    db.add_all([
        RescueTeam(
            id="team_demo_ndrf_1",
            incident_id=DEMO_INCIDENT_ID,
            name="NDRF Bravo Boat Unit (DEMO)",
            team_type="Water Rescue / Boats",
            status="deployed",
            capacity=18,
            current_geom=from_shape(Point(92.1300, 26.1950), srid=4326),
            is_demo=True,
        ),
        RescueTeam(
            id="team_demo_sdrf_2",
            incident_id=DEMO_INCIDENT_ID,
            name="SDRF Medical Evacuation Unit (DEMO)",
            team_type="Medical / Ambulance",
            status="available",
            capacity=12,
            current_geom=from_shape(Point(92.1950, 26.1550), srid=4326),
            is_demo=True,
        ),
    ])
    db.flush()

    db.add_all([
        RescueMission(
            id="msn_demo_1",
            incident_id=DEMO_INCIDENT_ID,
            title="Medical & Boat Evac — Burha Mayong",
            target_settlement_id="stl_demo_mayong",
            assigned_team_id="team_demo_ndrf_1",
            priority_level="high",
            status="active",
            route_status="available",
            notes="DEMO mission along NH-27 / Khetri / Pobitora corridor.",
            is_demo=True,
        ),
        RescueMission(
            id="msn_demo_2",
            incident_id=DEMO_INCIDENT_ID,
            title="Boat Access Assessment — Raja Mayong Char (Road Cut Off)",
            target_settlement_id="stl_demo_raja_char",
            assigned_team_id="team_demo_ndrf_1",
            priority_level="critical",
            status="planned",
            route_status="no_route_available",
            notes="Road access blocked at Raja Char Causeway Bridge; requires boat dispatch.",
            is_demo=True,
        ),
    ])
    db.flush()

    primary_line = LineString([
        nodes["n_jagiroad"], nodes["n_khetri"], nodes["n_pobitora"], nodes["n_bridge_s"], nodes["n_mayong"]
    ])
    alt_line = LineString([
        nodes["n_jagiroad"], nodes["n_morigaon_e"], nodes["n_gagalmari"], nodes["n_mayong"]
    ])
    db.add_all([
        RescueRoute(
            id="rte_demo_primary",
            incident_id=DEMO_INCIDENT_ID,
            mission_id="msn_demo_1",
            origin_name="Jagiroad Town",
            destination_name="Burha Mayong",
            route_kind="primary",
            status="feasible",
            geom=from_shape(primary_line, srid=4326),
            distance_km=round(_line_length_m(list(primary_line.coords)) / 1000.0, 2),
            estimated_time_min=22.0,
            assumptions="Assumes Kolong–Mayong Bridge remains passable; speeds from OSM highway defaults.",
            algorithm_version="nx-dijkstra-v1",
            graph_version="demo-graph-v1",
            is_demo=True,
        ),
        RescueRoute(
            id="rte_demo_alternate",
            incident_id=DEMO_INCIDENT_ID,
            mission_id="msn_demo_1",
            origin_name="Jagiroad Town",
            destination_name="Burha Mayong",
            route_kind="alternate",
            status="feasible",
            geom=from_shape(alt_line, srid=4326),
            distance_km=round(_line_length_m(list(alt_line.coords)) / 1000.0, 2),
            estimated_time_min=24.5,
            assumptions="Bypass via Morigaon East and Gagalmari avoiding flood-exposed Pobitora road.",
            algorithm_version="nx-dijkstra-v1",
            graph_version="demo-graph-v1",
            is_demo=True,
        ),
    ])

    db.add(
        ConnectivityResult(
            id="conn_demo_1",
            incident_id=DEMO_INCIDENT_ID,
            total_settlements=6,
            isolated_settlements=1,
            reachable_hospitals=2,
            reachable_shelters=2,
            graph_version="demo-graph-v1",
            algorithm_version="nx-dijkstra-v1",
            details={"isolated_names": ["Raja Mayong Char"]},
            is_demo=True,
            computed_at=now,
        )
    )

    db.add_all([
        PriorityAssessment(
            id="pri_demo_1",
            incident_id=DEMO_INCIDENT_ID,
            settlement_id="stl_demo_raja_char",
            settlement_name="Raja Mayong Char",
            total_score=93.5,
            rank=1,
            factor_breakdown={"flood_exposure": 35.0, "road_isolation": 35.0, "facility_deficit": 15.0, "field_urgency": 8.5},
            weights_used={"flood_exposure": 0.35, "road_isolation": 0.35, "facility_deficit": 0.15, "field_urgency": 0.15},
            is_demo=True,
            computed_at=now,
        ),
        PriorityAssessment(
            id="pri_demo_2",
            incident_id=DEMO_INCIDENT_ID,
            settlement_id="stl_demo_mayong",
            settlement_name="Burha Mayong",
            total_score=78.0,
            rank=2,
            factor_breakdown={"flood_exposure": 32.0, "road_isolation": 15.0, "facility_deficit": 16.0, "field_urgency": 15.0},
            weights_used={"flood_exposure": 0.35, "road_isolation": 0.35, "facility_deficit": 0.15, "field_urgency": 0.15},
            is_demo=True,
            computed_at=now,
        ),
    ])

    db.add_all([
        ResourceInventory(
            id="res_demo_boats",
            incident_id=DEMO_INCIDENT_ID,
            resource_type="Inflatable Rescue Boats",
            unit="boats",
            available_quantity=6,
            allocated_quantity=2,
            location_name="Jagiroad Staging Hub",
            is_decision_support=True,
            requires_human_review=True,
            is_demo=True,
        ),
        ResourceInventory(
            id="res_demo_med",
            incident_id=DEMO_INCIDENT_ID,
            resource_type="Emergency Medical Kits",
            unit="kits",
            available_quantity=120,
            allocated_quantity=40,
            location_name="Gagalmari Relief Camp",
            is_decision_support=True,
            requires_human_review=True,
            is_demo=True,
        ),
    ])

    db.add(
        FieldReport(
            id="frp_demo_1",
            incident_id=DEMO_INCIDENT_ID,
            team_id="team_demo_ndrf_1",
            reporter_name="Insp. R. Das (DEMO Field Unit)",
            report_type="bridge_blocked",
            target_feature_type="bridge",
            target_feature_id="inf_demo_br_2",
            operational_status="blocked",
            geom=from_shape(Point(92.0700, 26.2365), srid=4326),
            summary="DEMO Field Report: Raja Char Causeway Bridge submerged by ~1.2m; impassable for wheeled vehicles.",
            verification_status="field_confirmed",
            data_role="demo",
            is_demo=True,
            created_at=now,
        )
    )

    vuln_poly = Polygon([
        (92.040, 26.215),
        (92.155, 26.215),
        (92.155, 26.255),
        (92.040, 26.255),
        (92.040, 26.215),
    ])
    db.add(
        VulnerabilityAssessment(
            id="vuln_demo_1",
            region_name="Mayong–Brahmaputra Low-Lying Floodplain (DEMO)",
            incident_id=DEMO_INCIDENT_ID,
            geom=from_shape(MultiPolygon([vuln_poly]), srid=4326),
            susceptibility_level="high",
            mean_elevation_m=56.2,
            mean_slope_deg=0.8,
            drainage_proximity_m=320.0,
            methodology="DEMO Terrain Susceptibility (low elevation & low slope near Brahmaputra channel). Not a flood forecast.",
            limitations="Pre-disaster susceptibility indicator only; does not predict event timing or depth.",
            source_data="DEMO (Copernicus DEM reference values)",
            is_demo=True,
            data_role="demo",
        )
    )

    db.commit()
    return True
