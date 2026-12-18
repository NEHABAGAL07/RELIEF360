import os
import sys
import pytest
from geoalchemy2 import Geometry
from sqlalchemy import Column, MetaData, String, Table
from sqlalchemy.dialects import postgresql

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.services import spatial_queries as sq  # noqa: E402


def _compile(expr) -> str:
    return str(expr.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}))


def test_point_and_envelope_4326_sql():
    pt_sql = _compile(sq.point_4326(92.125, 26.205))
    assert "ST_SetSRID" in pt_sql
    assert "ST_MakePoint(92.125, 26.205)" in pt_sql
    assert "4326" in pt_sql

    env_sql = _compile(sq.envelope_4326(92.0, 26.0, 92.5, 26.5))
    assert "ST_MakeEnvelope(92.0, 26.0, 92.5, 26.5, 4326)" in env_sql


def test_coordinate_and_bbox_bounds_validation():
    with pytest.raises(ValueError):
        sq.point_4326(185.0, 26.0)
    with pytest.raises(ValueError):
        sq.point_4326(92.0, -95.0)
    with pytest.raises(ValueError):
        sq.point_4326(float("nan"), 26.0)
    with pytest.raises(ValueError):
        sq.envelope_4326(92.5, 26.0, 92.0, 26.5)
    with pytest.raises(ValueError):
        sq.within_distance_m(Column("geom", Geometry("POINT", srid=4326)), sq.point_4326(92.0, 26.0), -10.0)


def test_spatial_predicates_and_geography_casts():
    meta = MetaData()
    shelters = Table(
        "shelters_test",
        meta,
        Column("id", String(64), primary_key=True),
        Column("geom", Geometry("POINT", srid=4326)),
    )
    floods = Table(
        "flood_polygons_test",
        meta,
        Column("incident_id", String(64)),
        Column("data_role", String(32)),
        Column("geom", Geometry("MULTIPOLYGON", srid=4326)),
    )

    target_pt = sq.point_4326(92.13, 26.20)
    dwithin_sql = _compile(sq.within_distance_m(shelters.c.geom, target_pt, 5000))
    assert "ST_DWithin" in dwithin_sql
    assert "::geography" in dwithin_sql.lower() or "CAST(" in dwithin_sql

    dist_sql = _compile(sq.geography_distance_m(shelters.c.geom, target_pt))
    assert "ST_Distance" in dist_sql

    knn_sql = _compile(sq.knn_distance_order(shelters.c.geom, 92.13, 26.20))
    assert "<->" in knn_sql

    area_sql = _compile(sq.geodesic_area_km2_expr(floods.c.geom))
    assert "ST_Area" in area_sql
    assert "1000000.0" in area_sql

    len_sql = _compile(sq.geodesic_length_m_expr(shelters.c.geom))
    assert "ST_Length" in len_sql

    gj_sql = _compile(sq.geojson_expr(floods.c.geom, simplify_tolerance=0.001))
    assert "ST_AsGeoJSON" in gj_sql
    assert "ST_SimplifyPreserveTopology" in gj_sql

    class _FakeFlood:
        incident_id = floods.c.incident_id
        data_role = floods.c.data_role
        geom = floods.c.geom

    exists_sql = _compile(sq.intersects_flood_exists(shelters.c.geom, _FakeFlood, "inc_123"))
    assert "EXISTS" in exists_sql
    assert "ST_Intersects" in exists_sql
    assert "validation_reference" in exists_sql
