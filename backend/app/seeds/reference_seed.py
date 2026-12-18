"""
Idempotent, repeatable seeds for RESQ-X Phase 10:
- Geographic hierarchy (`admin_regions`) with PostGIS WGS84 polygons
- Disaster response agencies (`organizations`) and non-login demo operator identity
- Extended clearly-labelled DEMO telemetry, shelters, allocations, evacuations, and sample alert
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
from typing import Any, Dict, Optional

from geoalchemy2.shape import from_shape
from shapely.geometry import MultiPolygon, Point, Polygon
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.geography import AdminRegion
from app.models.geospatial import InfrastructureAsset, ShelterStatus
from app.models.identity import Organization, User
from app.models.incident import DisasterIncident
from app.models.operations import (
    EvacuationRequest,
    OfficialAlert,
    RescueTeam,
    ResourceAllocation,
)
from app.models.telemetry import HydroWeatherObservation, MonitoringStation, WeatherForecast
from app.repositories import GeographyRepository, IdentityRepository, TelemetryRepository, transactional
from app.seeds.demo_seed import DEMO_INCIDENT_ID


def _bbox_multipolygon(minx: float, miny: float, maxx: float, maxy: float):
    poly = Polygon([(minx, miny), (maxx, miny), (maxx, maxy), (minx, maxy), (minx, miny)])
    return from_shape(MultiPolygon([poly]), srid=4326)


def seed_reference_geography_and_orgs(db: Session) -> Dict[str, Any]:
    """
    Idempotently seed India administrative regions and partner response organizations.
    Safe to execute repeatedly without duplicating rows.
    """
    geo_repo = GeographyRepository(db)
    id_repo = IdentityRepository(db)

    with transactional(db):
        # 1. Country -> State -> District hierarchy
        india = geo_repo.upsert_region(
            name="India",
            region_level="country",
            country_code="IN",
            lgd_code="IN-00",
            centroid_geom=from_shape(Point(78.9629, 22.5937), srid=4326),
            boundary_geom=_bbox_multipolygon(68.10, 6.75, 97.40, 35.50),
        )
        db.flush()

        assam = geo_repo.upsert_region(
            name="Assam",
            region_level="state",
            country_code="IN",
            parent_id=india.id,
            lgd_code="18",
            centroid_geom=from_shape(Point(92.9376, 26.2006), srid=4326),
            boundary_geom=_bbox_multipolygon(89.68, 24.13, 96.02, 27.98),
        )
        kerala = geo_repo.upsert_region(
            name="Kerala",
            region_level="state",
            country_code="IN",
            parent_id=india.id,
            lgd_code="32",
            centroid_geom=from_shape(Point(76.2711, 10.8505), srid=4326),
            boundary_geom=_bbox_multipolygon(74.85, 8.29, 77.41, 12.79),
        )
        sikkim = geo_repo.upsert_region(
            name="Sikkim",
            region_level="state",
            country_code="IN",
            parent_id=india.id,
            lgd_code="11",
            centroid_geom=from_shape(Point(88.5122, 27.5330), srid=4326),
            boundary_geom=_bbox_multipolygon(88.01, 27.08, 88.92, 28.13),
        )
        db.flush()

        morigaon = geo_repo.upsert_region(
            name="Morigaon",
            region_level="district",
            country_code="IN",
            parent_id=assam.id,
            lgd_code="309",
            centroid_geom=from_shape(Point(92.1900, 26.2200), srid=4326),
            boundary_geom=_bbox_multipolygon(91.95, 26.05, 92.48, 26.42),
        )
        cachar = geo_repo.upsert_region(
            name="Cachar",
            region_level="district",
            country_code="IN",
            parent_id=assam.id,
            lgd_code="287",
            centroid_geom=from_shape(Point(92.7789, 24.8333), srid=4326),
            boundary_geom=_bbox_multipolygon(92.40, 24.55, 93.15, 25.15),
        )
        wayanad = geo_repo.upsert_region(
            name="Wayanad",
            region_level="district",
            country_code="IN",
            parent_id=kerala.id,
            lgd_code="560",
            centroid_geom=from_shape(Point(76.1320, 11.6854), srid=4326),
            boundary_geom=_bbox_multipolygon(75.78, 11.40, 76.45, 11.98),
        )
        mangan = geo_repo.upsert_region(
            name="Mangan",
            region_level="district",
            country_code="IN",
            parent_id=sikkim.id,
            lgd_code="228",
            centroid_geom=from_shape(Point(88.5320, 27.5110), srid=4326),
            boundary_geom=_bbox_multipolygon(88.25, 27.10, 88.90, 28.05),
        )
        db.flush()

        # 2. Disaster response organizations
        ndma = id_repo.upsert_organization(
            name="National Disaster Management Authority (NDMA)",
            short_code="NDMA",
            org_type="ndma",
            contact_email="ops-coord@ndma.example.in",
        )
        asdma = id_repo.upsert_organization(
            name="Assam State Disaster Management Authority (ASDMA)",
            short_code="ASDMA",
            org_type="sdma",
            contact_email="state-eoc@asdma.example.in",
        )
        ndrf = id_repo.upsert_organization(
            name="NDRF 1st Battalion (Guwahati)",
            short_code="NDRF_BN01",
            org_type="ndrf",
            contact_email="bn01@ndrf.example.in",
        )
        db.flush()

        # 3. Non-privileged reference demo user (never stores plaintext password)
        if not id_repo.get_user_by_username("demo_operator"):
            placeholder_digest = hashlib.sha256(b"disabled_demo_login_only").hexdigest()
            id_repo.create_user(
                email="demo.operator@relief360.local",
                username="demo_operator",
                full_name="RELIEF360 Demo EOC Operator",
                password_hash=f"sha256-disabled:{placeholder_digest}",
                role="operator",
                organization_id=asdma.id,
            )

    return {
        "regions": {
            "country": str(india.id),
            "assam": str(assam.id),
            "morigaon": str(morigaon.id),
            "cachar": str(cachar.id),
            "wayanad": str(wayanad.id),
            "mangan": str(mangan.id),
        },
        "organizations": {
            "ndma": str(ndma.id),
            "asdma": str(asdma.id),
            "ndrf": str(ndrf.id),
        },
    }


def seed_demo_extended_entities(db: Session) -> Dict[str, int]:
    """
    Idempotently enrich DEMO incident and historical records with geographic links,
    telemetry gauges, weather forecasts, shelter occupancy, resource allocations,
    evacuation requests, and a clearly tagged DEMO sample alert.
    """
    created = {
        "stations": 0,
        "observations": 0,
        "forecasts": 0,
        "shelters": 0,
        "allocations": 0,
        "evacuations": 0,
        "alerts": 0,
    }

    demo_inc = db.get(DisasterIncident, DEMO_INCIDENT_ID)
    if not demo_inc:
        return created

    tel_repo = TelemetryRepository(db)
    geo_repo = GeographyRepository(db)
    id_repo = IdentityRepository(db)
    ref_time = datetime(2024, 7, 15, 6, 0, 0, tzinfo=timezone.utc)

    with transactional(db):
        # Link incidents to AdminRegion rows where unset
        morigaon = geo_repo.get_by_lgd_code("309")
        if morigaon and demo_inc.admin_region_id is None:
            demo_inc.admin_region_id = morigaon.id

        hist_region_map = {
            "inc_hist_assam_2022": "287",
            "inc_hist_sikkim_2023": "228",
            "inc_hist_wayanad_2024": "560",
        }
        for inc_id, lgd in hist_region_map.items():
            h_inc = db.get(DisasterIncident, inc_id)
            if h_inc and h_inc.admin_region_id is None:
                reg = geo_repo.get_by_lgd_code(lgd)
                if reg:
                    h_inc.admin_region_id = reg.id

        # Link demo RescueTeam to NDRF organization
        ndrf_org = id_repo.get_organization_by_code("NDRF_BN01")
        demo_team = db.get(RescueTeam, "team_demo_ndrf_1")
        if ndrf_org and demo_team and demo_team.organization_id is None:
            demo_team.organization_id = ndrf_org.id

        # Monitoring Stations (clearly labelled DEMO)
        cwc_existed = tel_repo.get_station_by_code("DEMO-CWC-MORIGAON-01") is not None
        cwc_stn = tel_repo.upsert_station(
            station_code="DEMO-CWC-MORIGAON-01",
            name="Morigaon Brahmaputra South Gauge (DEMO)",
            station_type="river_gauge",
            source_agency="CWC (DEMO)",
            river_basin="Brahmaputra / Kolong",
            admin_region_id=morigaon.id if morigaon else None,
            geom=from_shape(Point(92.0925, 26.2240), srid=4326),
            warning_level_m=50.5,
            danger_level_m=51.5,
        )
        if not cwc_existed:
            created["stations"] += 1

        imd_existed = tel_repo.get_station_by_code("DEMO-IMD-JAGIROAD-01") is not None
        imd_stn = tel_repo.upsert_station(
            station_code="DEMO-IMD-JAGIROAD-01",
            name="Jagiroad AWS Weather Station (DEMO)",
            station_type="weather_station",
            source_agency="IMD (DEMO)",
            river_basin="Brahmaputra",
            admin_region_id=morigaon.id if morigaon else None,
            geom=from_shape(Point(92.1950, 26.1560), srid=4326),
            warning_level_m=None,
            danger_level_m=None,
        )
        if not imd_existed:
            created["stations"] += 1
        db.flush()

        # Observations (idempotent via unique (station_id, observed_at))
        obs_specs = [
            (cwc_stn.id, ref_time - timedelta(hours=12), 50.15, 28400.0, 62.0, "normal"),
            (cwc_stn.id, ref_time - timedelta(hours=6), 50.85, 31200.0, 94.5, "above_warning"),
            (cwc_stn.id, ref_time, 51.62, 34900.0, 128.0, "above_danger"),
            (imd_stn.id, ref_time, None, None, 134.2, "normal"),
        ]
        for stn_id, ts, wl, disch, rain24, a_stat in obs_specs:
            existing_obs = db.execute(
                select(HydroWeatherObservation).where(
                    HydroWeatherObservation.station_id == stn_id,
                    HydroWeatherObservation.observed_at == ts,
                )
            ).scalars().first()
            if not existing_obs:
                tel_repo.record_observation(
                    station_id=stn_id,
                    observed_at=ts,
                    incident_id=DEMO_INCIDENT_ID,
                    water_level_m=wl,
                    discharge_cumecs=disch,
                    rainfall_mm_24h=rain24,
                    temperature_c=27.4,
                    wind_speed_kmh=24.0,
                    humidity_pct=91.0,
                    alert_status=a_stat,
                    raw_payload={"is_demo": True},
                )
                created["observations"] += 1

        # Weather forecast (idempotent check by issuer + start time)
        fc_start = ref_time
        existing_fc = db.execute(
            select(WeatherForecast).where(
                WeatherForecast.incident_id == DEMO_INCIDENT_ID,
                WeatherForecast.issuer == "IMD RMC Guwahati (DEMO)",
                WeatherForecast.forecast_for_start == fc_start,
            )
        ).scalars().first()
        if not existing_fc:
            tel_repo.record_forecast(
                issuer="IMD RMC Guwahati (DEMO)",
                forecast_for_start=fc_start,
                forecast_for_end=fc_start + timedelta(hours=24),
                incident_id=DEMO_INCIDENT_ID,
                admin_region_id=morigaon.id if morigaon else None,
                rainfall_mm_expected=115.0,
                wind_speed_max_kmh=42.0,
                severity="high",
                summary="DEMO Outlook: Continued heavy monsoon rainfall along Brahmaputra south bank (Morigaon–Mayong).",
                forecast_geom=_bbox_multipolygon(92.02, 26.135, 92.225, 26.265),
                raw_payload={"is_demo": True},
                issued_at=ref_time,
            )
            created["forecasts"] += 1

        # Shelter Status rows (1:1 with seeded shelter InfrastructureAssets)
        shelter_specs = [
            ("inf_demo_shlt_1", 250, 85, True, "available", True),
            ("inf_demo_shlt_2", 180, 42, True, "available", False),
        ]
        for asset_id, cap, occ, med, wat, pwr in shelter_specs:
            if not db.get(InfrastructureAsset, asset_id):
                continue
            existing_shl = db.execute(
                select(ShelterStatus).where(ShelterStatus.asset_id == asset_id)
            ).scalars().first()
            if not existing_shl:
                db.add(
                    ShelterStatus(
                        asset_id=asset_id,
                        incident_id=DEMO_INCIDENT_ID,
                        total_capacity=cap,
                        current_occupancy=occ,
                        medical_aid_available=med,
                        water_supply_status=wat,
                        power_backup=pwr,
                        updated_by="demo_seed",
                        updated_at=ref_time,
                    )
                )
                created["shelters"] += 1

        # Resource Allocations matching seeded ResourceInventory allocated_quantity
        existing_allocs = db.execute(
            select(ResourceAllocation).where(ResourceAllocation.incident_id == DEMO_INCIDENT_ID)
        ).scalars().first()
        if not existing_allocs:
            db.add_all([
                ResourceAllocation(
                    resource_id="res_demo_boats",
                    incident_id=DEMO_INCIDENT_ID,
                    mission_id="msn_demo_1",
                    target_settlement_id="stl_demo_mayong",
                    quantity=2,
                    status="dispatched",
                    notes="DEMO initial NDRF inflatable boat deployment.",
                    allocated_by="demo_seed",
                    allocated_at=ref_time,
                ),
                ResourceAllocation(
                    resource_id="res_demo_med",
                    incident_id=DEMO_INCIDENT_ID,
                    mission_id="msn_demo_1",
                    target_settlement_id="stl_demo_mayong",
                    quantity=40,
                    status="reserved",
                    notes="DEMO staged emergency medical kits for Mayong corridor.",
                    allocated_by="demo_seed",
                    allocated_at=ref_time,
                ),
            ])
            created["allocations"] += 2

        # Evacuation Request for isolated island settlement
        existing_evac = db.execute(
            select(EvacuationRequest).where(
                EvacuationRequest.incident_id == DEMO_INCIDENT_ID,
                EvacuationRequest.settlement_id == "stl_demo_raja_char",
            )
        ).scalars().first()
        if not existing_evac:
            db.add(
                EvacuationRequest(
                    incident_id=DEMO_INCIDENT_ID,
                    settlement_id="stl_demo_raja_char",
                    shelter_asset_id="inf_demo_shlt_1",
                    mission_id="msn_demo_2",
                    headcount=24,
                    vulnerable_count=6,
                    vulnerability_tags=["elderly", "children"],
                    masked_contact="+91-XXXX-XX8910",
                    priority_level="critical",
                    status="triaged",
                    geom=from_shape(Point(92.0550, 26.2450), srid=4326),
                    is_demo=True,
                    created_at=ref_time,
                )
            )
            created["evacuations"] += 1

        # Clearly labelled DEMO flood bulletin alert
        demo_hash = hashlib.sha256(b"DEMO_CWC_BRAHMAPUTRA_2024_MORIGAON").hexdigest()
        existing_alt = db.execute(
            select(OfficialAlert).where(OfficialAlert.dedup_hash == demo_hash)
        ).scalars().first()
        if not existing_alt:
            db.add(
                OfficialAlert(
                    id="alt_demo_cwc_1",
                    incident_id=DEMO_INCIDENT_ID,
                    headline="[DEMO] Brahmaputra South Bank Flood Watch — Morigaon Corridor",
                    hazard_category="flood",
                    severity="high",
                    region_text="Morigaon, Assam (DEMO)",
                    issuer="CWC / ASDMA (DEMO SAMPLE)",
                    issued_at=ref_time,
                    retrieved_at=ref_time,
                    verification_status="demo",
                    dedup_hash=demo_hash,
                    external_id="DEMO-CWC-2024-01",
                    description="DEMO sample early-warning bulletin linked to Morigaon corridor.",
                    geom=from_shape(Point(92.125, 26.205), srid=4326),
                    raw_payload={"is_demo": True},
                )
            )
            created["alerts"] += 1

    return created
