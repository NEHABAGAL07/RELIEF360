from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import engine, get_db
from app.main import app
from app.services.geocoding_service import deduplicate_candidates, rank_candidates


def _isolated_db():
    conn = engine.connect()
    tx = conn.begin()
    db = Session(bind=conn, join_transaction_mode="create_savepoint")
    return conn, tx, db


def test_wagholi_deduplicates_amravati_pairs_and_ranks_pune_town_first():
    raw_wagholi = [
        {
            "external_id": "101",
            "name": "Wagholi",
            "feature_type": "town",
            "district": "Pune",
            "subdistrict": "Pune City Subdistrict",
            "state": "Maharashtra",
            "country": "India",
            "postcode": "412207",
            "importance": 0.16,
            "place_rank": 18,
            "lat": 18.5806,
            "lon": 73.9833,
            "display_name": "Wagholi, Pune City Subdistrict, Pune, Maharashtra, 412207, India",
        },
        # Amravati Morshi duplicate boundary + village node (~1.3 km apart)
        {
            "external_id": "102",
            "name": "Wagholi",
            "feature_type": "administrative",
            "district": "Amravati",
            "subdistrict": "Morshi",
            "state": "Maharashtra",
            "country": "India",
            "importance": 0.16,
            "place_rank": 18,
            "lat": 21.1968,
            "lon": 77.9238,
            "display_name": "Wagholi, Morshi, Amravati, Maharashtra, India",
        },
        {
            "external_id": "103",
            "name": "Wagholi",
            "feature_type": "village",
            "district": "Amravati",
            "subdistrict": "Morshi",
            "state": "Maharashtra",
            "country": "India",
            "importance": 0.147,
            "place_rank": 19,
            "lat": 21.2084,
            "lon": 77.9238,
            "display_name": "Wagholi, Morshi, Amravati, Maharashtra, India",
        },
        # Amravati Dhamangaon Railway duplicate boundary + village node (~0.3 km apart)
        {
            "external_id": "104",
            "name": "Wagholi",
            "feature_type": "administrative",
            "district": "Amravati",
            "subdistrict": "Dhamangaon Railway",
            "state": "Maharashtra",
            "country": "India",
            "importance": 0.16,
            "place_rank": 18,
            "lat": 20.8049,
            "lon": 78.1800,
            "display_name": "Wagholi, Dhamangaon Railway, Amravati, Maharashtra, India",
        },
        {
            "external_id": "105",
            "name": "Wagholi",
            "feature_type": "village",
            "district": "Amravati",
            "subdistrict": "Dhamangaon Railway",
            "state": "Maharashtra",
            "country": "India",
            "postcode": "444709",
            "importance": 0.147,
            "place_rank": 19,
            "lat": 20.8025,
            "lon": 78.1787,
            "display_name": "Wagholi, Dhamangaon Railway, Amravati, Maharashtra, 444709, India",
        },
        {
            "external_id": "106",
            "name": "Wagholi",
            "feature_type": "village",
            "district": "Yavatmal",
            "subdistrict": "Kelapur",
            "state": "Maharashtra",
            "country": "India",
            "importance": 0.147,
            "place_rank": 19,
            "lat": 20.0552,
            "lon": 78.4728,
            "display_name": "Wagholi, Kelapur, Yavatmal, Maharashtra, India",
        },
    ]

    deduped = deduplicate_candidates(raw_wagholi)
    # 6 raw candidates collapse cleanly into 4 unique locations
    assert len(deduped) == 4
    morshi = [d for d in deduped if d.get("subdistrict") == "Morshi"]
    assert len(morshi) == 1
    assert morshi[0]["feature_type"] == "village"  # Settlement preferred over generic boundary

    ranked = rank_candidates(deduped, "Wagholi")
    assert ranked[0]["district"] == "Pune"
    assert ranked[0]["feature_type"] == "town"
    assert ranked[0]["is_top_match"] is True

    # Context bias shifts Amravati up when user focuses an Amravati incident
    ctx_ranked = rank_candidates(deduped, "Wagholi", context_district="Amravati", context_state="Maharashtra")
    assert ctx_ranked[0]["district"] == "Amravati"

    # Explicit qualifier in query ("Wagholi Yavatmal") overrides incident context
    qual_ranked = rank_candidates(
        deduped, "Wagholi Yavatmal", context_district="Pune", context_state="Maharashtra"
    )
    assert qual_ranked[0]["district"] == "Yavatmal"


def test_multi_state_shared_name_and_major_cities_endpoint():
    conn, tx, db = _isolated_db()
    app.dependency_overrides[get_db] = lambda: db
    try:
        db.execute(text("DELETE FROM places"))
        db.flush()

        mock_map = {
            "pune": [
                {
                    "external_id": "p1",
                    "name": "Pune",
                    "feature_type": "city",
                    "district": "Pune",
                    "subdistrict": "Pune City Subdistrict",
                    "state": "Maharashtra",
                    "country": "India",
                    "importance": 0.64,
                    "place_rank": 16,
                    "lat": 18.5214,
                    "lon": 73.8545,
                    "display_name": "Pune, Maharashtra, India",
                },
                {
                    "external_id": "p2",
                    "name": "Pune",
                    "feature_type": "administrative",
                    "district": "Pune",
                    "state": "Maharashtra",
                    "country": "India",
                    "importance": 0.53,
                    "place_rank": 10,
                    "lat": 18.6449,
                    "lon": 73.9224,
                    "display_name": "Pune District, Maharashtra, India",
                },
            ],
            "rampur": [
                {
                    "external_id": "r1",
                    "name": "Rampur",
                    "feature_type": "town",
                    "district": "Rampur",
                    "subdistrict": "Rampur",
                    "state": "Uttar Pradesh",
                    "country": "India",
                    "importance": 0.407,
                    "place_rank": 18,
                    "lat": 28.8014,
                    "lon": 79.0284,
                    "display_name": "Rampur, Uttar Pradesh, India",
                },
                {
                    "external_id": "r2",
                    "name": "Rampur",
                    "feature_type": "administrative",
                    "district": "Rampur",
                    "subdistrict": "Rampur",
                    "state": "Uttar Pradesh",
                    "country": "India",
                    "importance": 0.24,
                    "place_rank": 12,
                    "lat": 28.8055,
                    "lon": 79.0592,
                    "display_name": "Rampur, Rampur, Uttar Pradesh, India",
                },
                {
                    "external_id": "r3",
                    "name": "Rampur",
                    "feature_type": "administrative",
                    "district": "Shimla",
                    "subdistrict": "Rampur",
                    "state": "Himachal Pradesh",
                    "country": "India",
                    "importance": 0.24,
                    "place_rank": 12,
                    "lat": 31.5091,
                    "lon": 77.7710,
                    "display_name": "Rampur, Shimla, Himachal Pradesh, India",
                },
                {
                    "external_id": "r4",
                    "name": "Rampur",
                    "feature_type": "administrative",
                    "district": "Subarnapur",
                    "subdistrict": "Rampur",
                    "state": "Odisha",
                    "country": "India",
                    "importance": 0.24,
                    "place_rank": 12,
                    "lat": 21.0507,
                    "lon": 83.6622,
                    "display_name": "Rampur, Subarnapur, Odisha, India",
                },
            ],
        }

        async def _fake_nominatim(q: str, country_codes: str = "in", limit: int = 8):
            rows = mock_map.get(q.strip().lower(), [])
            return {"status": "ok" if rows else "no_results", "results": rows}

        client = TestClient(app)
        with patch("app.services.geocoding_service.query_nominatim", new=AsyncMock(side_effect=_fake_nominatim)):
            r_pune = client.get("/api/geocoding/search?q=Pune")
            assert r_pune.status_code == 200
            assert r_pune.json()["results"][0]["feature_type"] == "city"

            r_rampur = client.get("/api/geocoding/search?q=Rampur")
            assert r_rampur.status_code == 200
            states = [x["state"] for x in r_rampur.json()["results"]]
            # Uttar Pradesh duplicate collapsed while preserving distinct states
            assert len(r_rampur.json()["results"]) == 3
            assert set(states) == {"Uttar Pradesh", "Himachal Pradesh", "Odisha"}
            assert states[0] == "Uttar Pradesh"

            # Subsequent cached query respects Himachal context
            r_hp = client.get("/api/geocoding/search?q=Rampur&context_state=Himachal%20Pradesh")
            assert r_hp.status_code == 200
            assert r_hp.json()["cached"] is True
            assert r_hp.json()["results"][0]["state"] == "Himachal Pradesh"
    finally:
        app.dependency_overrides.clear()
        db.close()
        tx.rollback()
        conn.close()
