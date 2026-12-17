# Sentinel-1 Discovery Connector — Phase 8 Milestone 1

## Overview

The Sentinel-1 Discovery Connector queries the Copernicus Data Space Ecosystem (CDSE) OData catalogue for Sentinel-1 GRD (Ground Range Detected) products matching a bounding box and optional date range. It performs product discovery only — no imagery download, no segmentation, and no fabricated metadata.

## Endpoints

### POST `/api/satellite/discover/sentinel1`

Discover Sentinel-1 products by bounding box and optional date range.

**Request body:**
```json
{
  "bbox": [minx, miny, maxx, maxy],   // optional, WGS84 EPSG:4326
  "start_date": "2026-06-01T00:00:00Z",  // optional ISO 8601
  "end_date": "2026-06-30T23:59:59Z",    // optional ISO 8601
  "limit": 10                          // optional, 1–50, default 10
}
```

**Response:**
```json
{
  "status": "ok",
  "source": "Copernicus Data Space Ecosystem (CDSE) OData",
  "total_matched": 1,
  "products": [...],
  "error": null
}
```

Requires `operator` role.

### GET `/api/satellite/discover/sentinel1/incident/{incident_id}`

Discover Sentinel-1 products for an incident's geometry (used as AOI).

**Query params:**
- `start_date` (optional ISO 8601)
- `end_date` (optional ISO 8601)
- `limit` (optional, 1–50, default 10)

The incident's `affected_area_geom` is used as the AOI; falls back to a centroid-based buffer (~0.5°). Returns 400 if the incident has no usable geometry, 404 if not found.

Requires `operator` role.

## Product fields

Each product contains normalized metadata sourced from CDSE:

| Field | Type | Notes |
|-------|------|-------|
| `product_id` | string | CDSE product ID (UUID) |
| `product_name` | string | Product name |
| `platform` | string | e.g. "Sentinel-1A" |
| `product_type` | string | "GRD" |
| `sensor_mode` | string | e.g. "IW" |
| `polarisation` | string | e.g. "VV,VH" |
| `orbit_direction` | string | "ASCENDING"/"DESCENDING" |
| `acquisition_start` | string | ISO 8601 |
| `acquisition_end` | string | ISO 8601 |
| `product_size_mb` | float | Size in MB |
| `online_availability` | bool | Online status |
| `footprint_wkt` | string | Well-known text geometry |
| `source_url` | string | Direct CDSE product URL |

Optional fields may be `null` when CDSE does not return them.

## Error handling

- Catalogue HTTP errors (non-200) return `{"status": "error", ...}` with HTTP 200 and an `error` message.
- Catalogue timeouts return `{"status": "error", ...}`.
- Missing `source`/`total_matched` on error responses are enforced by the API layer.
- Invalid bbox or date format returns HTTP 400.

## Limitations

- Discovery only: no product download, no segmentation, no change analysis.
- Metadata comes strictly from CDSE; unavailable fields are left as `null` (never fabricated).
- Requires network access to `catalogue.dataspace.copernicus.eu`.
- Date filters apply to `ContentDate/Start` (acquisition start).

## Tests

`backend/tests/test_satellite_discovery.py` — 9 tests covering success, empty results, invalid geometry, invalid date, catalogue timeout, catalogue HTTP error, and missing optional metadata. All pass against a mocked provider.
