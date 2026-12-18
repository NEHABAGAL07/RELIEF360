from unittest.mock import AsyncMock, patch
import httpx
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.database import engine, get_db
from app.main import app
from app.models.incident import Place
from app.providers import basemap as basemap_provider
from app.providers import geocoding as geocoding_provider


def test_map_config_exposes_english_vector_styles():
    client = TestClient(app)
    resp = client.get("/api/map/config")
    assert resp.status_code == 200
    data = resp.json()
    by_id = {b["id"]: b for b in data["basemaps"]}

    assert data["default_basemap"] == "osm_dark"
    assert by_id["osm_dark"]["kind"] == "vector"
    assert by_id["osm_dark"]["style_url"] == "/api/map/styles/dark"
    assert "OpenFreeMap" in by_id["osm_dark"]["attribution"]

    assert by_id["osm_standard"]["kind"] == "vector"
    assert by_id["osm_standard"]["style_url"] == "/api/map/styles/liberty"


def test_english_vector_style_endpoint_rewrites_symbol_layers(monkeypatch):
    basemap_provider._STYLE_CACHE.clear()
    sample_style = {
        "version": 8,
        "sources": {
            "openmaptiles": {"type": "vector", "url": "https://tiles.openfreemap.org/planet"},
        },
        "layers": [
            {"id": "background", "type": "background", "paint": {"background-color": "rgb(12,12,12)"}},
            {"id": "water", "type": "fill", "paint": {"fill-color": "rgb(27,27,29)"}},
            {
                "id": "water_name",
                "type": "symbol",
                "source": "openmaptiles",
                "source-layer": "water_name",
                "layout": {
                    "text-field": [
                        "case",
                        ["has", "name:nonlatin"],
                        ["concat", ["get", "name:latin"], "\n", ["get", "name:nonlatin"]],
                        ["coalesce", ["get", "name_en"], ["get", "name"]],
                    ]
                },
                "paint": {"text-color": "hsla(0,0%,0%,0.7)"},
            },
            {
                "id": "highway_name_motorway",
                "type": "symbol",
                "source": "openmaptiles",
                "source-layer": "transportation_name",
                "layout": {"text-field": ["to-string", ["get", "ref"]]},
            },
            {
                "id": "place_country_major",
                "type": "symbol",
                "source": "openmaptiles",
                "source-layer": "place",
                "layout": {
                    "text-field": [
                        "case",
                        ["has", "name:nonlatin"],
                        ["concat", ["get", "name:latin"], "\n", ["get", "name:nonlatin"]],
                        ["coalesce", ["get", "name_en"], ["get", "name"]],
                    ]
                },
            },
        ],
    }

    class _FakeResp:
        status_code = 200

        def json(self):
            return sample_style

    class _FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, **kwargs):
            return _FakeResp()

    monkeypatch.setattr(basemap_provider.httpx, "AsyncClient", _FakeClient)

    client = TestClient(app)
    resp = client.get("/api/map/styles/dark")
    assert resp.status_code == 200
    body = resp.json()
    assert body["metadata"]["relief360:language"] == "en"
    assert body["metadata"]["relief360:palette"] == "dark_operational"

    by_layer = {lyr["id"]: lyr for lyr in body["layers"]}
    assert by_layer["background"]["paint"]["background-color"] == "#080909"
    assert by_layer["water_name"]["paint"]["text-color"] == "#FFFFFF"
    assert by_layer["place_country_major"]["layout"]["text-field"] == basemap_provider.ENGLISH_TEXT_FIELD_EXPR
    assert "name:nonlatin" not in str(by_layer["place_country_major"])
    assert by_layer["highway_name_motorway"]["layout"]["text-field"] == ["to-string", ["get", "ref"]]
    assert "waterway_line_label" in by_layer
    assert "airport_label" in by_layer

    assert client.get("/api/map/styles/unsupported_style").status_code == 404


def test_english_vector_style_handles_upstream_timeout(monkeypatch):
    basemap_provider._STYLE_CACHE.clear()

    class _TimeoutClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, **kwargs):
            raise httpx.TimeoutException("timed out")

    monkeypatch.setattr(basemap_provider.httpx, "AsyncClient", _TimeoutClient)
    client = TestClient(app)
    resp = client.get("/api/map/styles/dark")
    assert resp.status_code == 504


def test_nominatim_provider_forces_english_accept_language_and_namedetails(monkeypatch):
    captured = {}

    class _FakeResp:
        status_code = 200

        def json(self):
            return [
                {
                    "place_id": 1001,
                    "name": "Москва",
                    "namedetails": {"name:en": "Moscow", "name": "Москва"},
                    "display_name": "Moscow, Central Federal District, Russia",
                    "type": "city",
                    "category": "place",
                    "importance": 0.91,
                    "place_rank": 12,
                    "lat": "55.7504461",
                    "lon": "37.6174943",
                    "boundingbox": ["55.48", "56.02", "37.29", "37.96"],
                    "address": {
                        "city": "Moscow",
                        "state": "Moscow",
                        "country": "Russia",
                    },
                }
            ]

    class _FakeClient:
        def __init__(self, *args, **kwargs):
            captured["headers"] = kwargs.get("headers")

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, params=None):
            captured["url"] = url
            captured["params"] = params
            return _FakeResp()

    monkeypatch.setattr(geocoding_provider.httpx, "AsyncClient", _FakeClient)
    monkeypatch.setattr(geocoding_provider, "_LAST_NOMINATIM_TS", 0.0)

    import asyncio

    res = asyncio.run(geocoding_provider.query_nominatim("Moscow", country_codes="", limit=5))
    assert res["status"] == "ok"
    assert res["results"][0]["name"] == "Moscow"
    assert captured["params"]["accept-language"] == "en"
    assert captured["params"]["namedetails"] == 1
    assert "countrycodes" not in captured["params"]
    assert captured["headers"]["Accept-Language"] == "en"
    basemap_provider._STYLE_CACHE.clear()


def test_geocoding_service_bypasses_stale_non_latin_cache():
    conn = engine.connect()
    outer = conn.begin()
    db = Session(bind=conn, join_transaction_mode="create_savepoint")
    try:
        db.add(
            Place(
                id="plc_stale_cyrillic",
                normalized_query="moscow",
                display_name="Москва, Россия",
                name="Москва",
                feature_type="city",
                country="Russia",
                lat=55.75,
                lon=37.61,
                provider="nominatim",
            )
        )
        db.flush()

        app.dependency_overrides[get_db] = lambda: db
        fake_en = {
            "status": "ok",
            "results": [
                {
                    "external_id": "mow1",
                    "name": "Moscow",
                    "display_name": "Moscow, Central Federal District, Russia",
                    "feature_type": "city",
                    "country": "Russia",
                    "state": "Moscow",
                    "district": "Moscow",
                    "importance": 0.92,
                    "place_rank": 10,
                    "lat": 55.7504,
                    "lon": 37.6175,
                }
            ],
        }
        client = TestClient(app)
        with patch("app.services.geocoding_service.query_nominatim", new=AsyncMock(return_value=fake_en)):
            resp = client.get("/api/geocoding/search?q=Moscow")
            assert resp.status_code == 200
            body = resp.json()
            assert body["cached"] is False
            assert body["results"][0]["name"] == "Moscow"
    finally:
        app.dependency_overrides.clear()
        db.close()
        outer.rollback()
        conn.close()
