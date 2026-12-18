from datetime import datetime, timedelta, timezone
import re
from typing import Any, Dict, List, Optional, Tuple
import httpx

from copilot_llm.config import get_copilot_settings
from copilot_llm.context_manager import sanitize_untrusted_text
from copilot_llm.tool_schemas import (
    LiveEarthquakesArgs,
    LiveWeatherArgs,
    SessionFactory,
    register_tool,
)

_COORDS_RE = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*[,;\s]\s*(-?\d+(?:\.\d+)?)\s*$")

_WMO_WEATHER_CODES: Dict[int, str] = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snow",
    73: "Moderate snow",
    75: "Heavy snow",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}

_REGION_BBOXES: Dict[str, Dict[str, float]] = {
    "india": {"minlatitude": 6.0, "maxlatitude": 38.0, "minlongitude": 68.0, "maxlongitude": 98.0},
    "south asia": {"minlatitude": 4.0, "maxlatitude": 38.5, "minlongitude": 60.0, "maxlongitude": 100.0},
    "assam": {"minlatitude": 24.0, "maxlatitude": 28.5, "minlongitude": 89.5, "maxlongitude": 96.2},
    "northeast india": {"minlatitude": 21.8, "maxlatitude": 29.6, "minlongitude": 88.0, "maxlongitude": 97.5},
    "himalayas": {"minlatitude": 26.0, "maxlatitude": 36.5, "minlongitude": 73.0, "maxlongitude": 97.5},
    "uttarakhand": {"minlatitude": 28.6, "maxlatitude": 31.6, "minlongitude": 77.5, "maxlongitude": 81.2},
    "himachal": {"minlatitude": 30.3, "maxlatitude": 33.3, "minlongitude": 75.5, "maxlongitude": 79.1},
    "kashmir": {"minlatitude": 32.2, "maxlatitude": 37.1, "minlongitude": 73.5, "maxlongitude": 80.5},
    "gujarat": {"minlatitude": 20.1, "maxlatitude": 24.8, "minlongitude": 68.1, "maxlongitude": 74.5},
    "andaman": {"minlatitude": 6.5, "maxlatitude": 14.0, "minlongitude": 92.0, "maxlongitude": 94.5},
    "nepal": {"minlatitude": 26.3, "maxlatitude": 30.5, "minlongitude": 80.0, "maxlongitude": 88.3},
    "japan": {"minlatitude": 24.0, "maxlatitude": 46.0, "minlongitude": 122.5, "maxlongitude": 146.5},
    "indonesia": {"minlatitude": -11.5, "maxlatitude": 6.5, "minlongitude": 94.5, "maxlongitude": 141.5},
    "turkey": {"minlatitude": 35.8, "maxlatitude": 42.2, "minlongitude": 25.8, "maxlongitude": 44.9},
}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_lat_lon(value: str) -> Optional[Tuple[float, float]]:
    m = _COORDS_RE.match(value or "")
    if not m:
        return None
    lat, lon = float(m.group(1)), float(m.group(2))
    if -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0:
        return lat, lon
    return None


async def _geocode_open_meteo(
    client: httpx.AsyncClient, geocoding_url: str, location_name: str
) -> Optional[Dict[str, Any]]:
    candidates = [location_name.strip()]
    if "," in location_name:
        primary_part = location_name.split(",", 1)[0].strip()
        if primary_part and primary_part not in candidates:
            candidates.append(primary_part)

    for candidate in candidates:
        if not candidate:
            continue
        resp = await client.get(
            geocoding_url,
            params={"name": candidate, "count": 1, "language": "en", "format": "json"},
        )
        if resp.status_code != 200:
            continue
        data = resp.json()
        results = data.get("results") or []
        if results:
            return results[0]
    return None


@register_tool(
    name="get_live_weather",
    description="Fetch live real-time weather, rainfall, wind speed, temperature, and 24h forecast via Open-Meteo API.",
    status_label="Fetching live weather & 24h forecast...",
    args_model=LiveWeatherArgs,
    cache_ttl=60.0,
)
async def _tool_get_live_weather(args: Dict[str, Any], sf: Optional[SessionFactory]) -> Dict[str, Any]:
    p = LiveWeatherArgs(**args)
    cfg = get_copilot_settings()
    fetched_at = _utc_now_iso()
    timeout = httpx.Timeout(cfg.copilot_live_api_timeout_seconds)

    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
            coords = _parse_lat_lon(p.location_or_coords)
            loc_meta: Dict[str, Any] = {"query": p.location_or_coords}
            if coords is not None:
                lat, lon = coords
                loc_meta.update({"name": f"{lat:.4f}, {lon:.4f}", "latitude": lat, "longitude": lon})
            else:
                geo = await _geocode_open_meteo(client, cfg.open_meteo_geocoding_url, p.location_or_coords)
                if not geo:
                    return {
                        "status": "unavailable",
                        "source_label": "LIVE WEB / API",
                        "provider": "Open-Meteo",
                        "source_url": "https://open-meteo.com/",
                        "fetched_at": fetched_at,
                        "location": loc_meta,
                        "error": f"Could not resolve coordinates for '{p.location_or_coords}'.",
                    }
                lat = float(geo["latitude"])
                lon = float(geo["longitude"])
                loc_meta.update(
                    {
                        "name": geo.get("name") or p.location_or_coords,
                        "admin1": geo.get("admin1"),
                        "country": geo.get("country"),
                        "latitude": lat,
                        "longitude": lon,
                    }
                )

            resp = await client.get(
                cfg.open_meteo_base_url,
                params={
                    "latitude": lat,
                    "longitude": lon,
                    "current": "temperature_2m,relative_humidity_2m,precipitation,rain,weather_code,wind_speed_10m,wind_gusts_10m",
                    "hourly": "temperature_2m,precipitation_probability,precipitation,rain,wind_speed_10m,wind_gusts_10m,weather_code",
                    "forecast_days": 2,
                    "timezone": "auto",
                },
            )
            if resp.status_code != 200:
                return {
                    "status": "error",
                    "source_label": "LIVE WEB / API",
                    "provider": "Open-Meteo",
                    "source_url": "https://open-meteo.com/",
                    "fetched_at": fetched_at,
                    "location": loc_meta,
                    "error": f"Live weather API returned HTTP {resp.status_code}.",
                }
            payload = resp.json()
    except httpx.TimeoutException:
        return {
            "status": "error",
            "source_label": "LIVE WEB / API",
            "provider": "Open-Meteo",
            "source_url": "https://open-meteo.com/",
            "fetched_at": fetched_at,
            "error": "Live weather request timed out.",
        }
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        return {
            "status": "error",
            "source_label": "LIVE WEB / API",
            "provider": "Open-Meteo",
            "source_url": "https://open-meteo.com/",
            "fetched_at": fetched_at,
            "error": f"Live weather service unavailable ({type(exc).__name__}).",
        }

    cur = payload.get("current") or {}
    cur_code = cur.get("weather_code")
    cur_time = str(cur.get("time") or "")
    hourly = payload.get("hourly") or {}
    times = hourly.get("time") or []
    temps = hourly.get("temperature_2m") or []
    probs = hourly.get("precipitation_probability") or []
    precips = hourly.get("precipitation") or []
    rains = hourly.get("rain") or []
    winds = hourly.get("wind_speed_10m") or []
    gusts = hourly.get("wind_gusts_10m") or []
    codes = hourly.get("weather_code") or []

    start_idx = 0
    if cur_time and times:
        prefix = cur_time[:13]
        for idx, ts in enumerate(times):
            if str(ts)[:13] >= prefix:
                start_idx = idx
                break
    end_idx = min(len(times), start_idx + 24)

    win_temps = [float(x) for x in temps[start_idx:end_idx] if x is not None]
    win_probs = [int(x) for x in probs[start_idx:end_idx] if x is not None]
    win_rains = [
        float(rains[i] if i < len(rains) and rains[i] is not None else (precips[i] if i < len(precips) and precips[i] is not None else 0.0))
        for i in range(start_idx, end_idx)
    ]
    win_winds = [float(x) for x in winds[start_idx:end_idx] if x is not None]
    win_gusts = [float(x) for x in gusts[start_idx:end_idx] if x is not None]

    hourly_samples = []
    for i in range(start_idx, end_idx, 3):
        wcode = codes[i] if i < len(codes) else None
        hourly_samples.append(
            {
                "time": times[i],
                "temp_c": temps[i] if i < len(temps) else None,
                "rain_mm": rains[i] if i < len(rains) else (precips[i] if i < len(precips) else None),
                "precip_prob_pct": probs[i] if i < len(probs) else None,
                "wind_speed_kmh": winds[i] if i < len(winds) else None,
                "condition": _WMO_WEATHER_CODES.get(wcode, "Unknown") if wcode is not None else None,
            }
        )

    loc_meta["timezone"] = payload.get("timezone")
    return {
        "status": "ok",
        "source_label": "LIVE WEB / API",
        "provider": "Open-Meteo",
        "source_url": "https://open-meteo.com/",
        "fetched_at": fetched_at,
        "location": loc_meta,
        "current": {
            "observation_time": cur_time or fetched_at,
            "temperature_c": cur.get("temperature_2m"),
            "humidity_pct": cur.get("relative_humidity_2m"),
            "precipitation_mm": cur.get("precipitation"),
            "rain_mm": cur.get("rain"),
            "wind_speed_kmh": cur.get("wind_speed_10m"),
            "wind_gusts_kmh": cur.get("wind_gusts_10m"),
            "weather_code": cur_code,
            "condition": _WMO_WEATHER_CODES.get(cur_code, "Unknown") if cur_code is not None else None,
        },
        "forecast_24h": {
            "window_hours": max(0, end_idx - start_idx),
            "min_temp_c": round(min(win_temps), 1) if win_temps else None,
            "max_temp_c": round(max(win_temps), 1) if win_temps else None,
            "total_rainfall_mm": round(sum(win_rains), 2) if win_rains else None,
            "max_precip_probability_pct": max(win_probs) if win_probs else None,
            "peak_wind_speed_kmh": round(max(win_winds), 1) if win_winds else None,
            "peak_wind_gusts_kmh": round(max(win_gusts), 1) if win_gusts else None,
            "hourly_samples": hourly_samples,
        },
    }


@register_tool(
    name="get_live_earthquakes",
    description="Fetch latest live seismic/earthquake events for a region or worldwide via USGS Earthquake API.",
    status_label="Fetching live USGS seismic events...",
    args_model=LiveEarthquakesArgs,
    cache_ttl=60.0,
)
async def _tool_get_live_earthquakes(args: Dict[str, Any], sf: Optional[SessionFactory]) -> Dict[str, Any]:
    p = LiveEarthquakesArgs(**args)
    cfg = get_copilot_settings()
    fetched_at = _utc_now_iso()
    starttime = (datetime.now(timezone.utc) - timedelta(hours=p.hours)).strftime("%Y-%m-%dT%H:%M:%S")
    timeout = httpx.Timeout(cfg.copilot_live_api_timeout_seconds)
    region_clean = p.region.strip()
    region_key = region_clean.lower()

    params: Dict[str, Any] = {
        "format": "geojson",
        "starttime": starttime,
        "minmagnitude": p.min_magnitude,
        "orderby": "time",
        "limit": p.limit,
    }
    text_filter: Optional[str] = None
    is_global = region_key in {"global", "world", "worldwide", "all"}

    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
            if not is_global:
                coords = _parse_lat_lon(region_clean)
                if coords is not None:
                    params["latitude"], params["longitude"] = coords[0], coords[1]
                    params["maxradiuskm"] = 600
                elif region_key in _REGION_BBOXES:
                    params.update(_REGION_BBOXES[region_key])
                else:
                    geo = await _geocode_open_meteo(client, cfg.open_meteo_geocoding_url, region_clean)
                    if geo:
                        params["latitude"] = float(geo["latitude"])
                        params["longitude"] = float(geo["longitude"])
                        params["maxradiuskm"] = 600
                    else:
                        text_filter = region_key
                        params["limit"] = max(p.limit, 50)

            resp = await client.get(cfg.usgs_earthquake_api_url, params=params)
            if resp.status_code != 200:
                return {
                    "status": "error",
                    "source_label": "LIVE WEB / API",
                    "provider": "USGS Earthquake Hazards Program",
                    "source_url": "https://earthquake.usgs.gov/",
                    "fetched_at": fetched_at,
                    "region": region_clean,
                    "error": f"USGS API returned HTTP {resp.status_code}.",
                }
            data = resp.json()
    except httpx.TimeoutException:
        return {
            "status": "error",
            "source_label": "LIVE WEB / API",
            "provider": "USGS Earthquake Hazards Program",
            "source_url": "https://earthquake.usgs.gov/",
            "fetched_at": fetched_at,
            "region": region_clean,
            "error": "USGS earthquake feed request timed out.",
        }
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        return {
            "status": "error",
            "source_label": "LIVE WEB / API",
            "provider": "USGS Earthquake Hazards Program",
            "source_url": "https://earthquake.usgs.gov/",
            "fetched_at": fetched_at,
            "region": region_clean,
            "error": f"Live USGS earthquake service unavailable ({type(exc).__name__}).",
        }

    events: List[Dict[str, Any]] = []
    for feat in data.get("features") or []:
        props = feat.get("properties") or {}
        place_raw = str(props.get("place") or "")
        if text_filter and text_filter not in place_raw.lower():
            continue
        coords = (feat.get("geometry") or {}).get("coordinates") or []
        lon = float(coords[0]) if len(coords) >= 2 and coords[0] is not None else None
        lat = float(coords[1]) if len(coords) >= 2 and coords[1] is not None else None
        depth_km = round(float(coords[2]), 1) if len(coords) >= 3 and coords[2] is not None else None
        raw_time = props.get("time")
        occurred_iso = (
            datetime.fromtimestamp(float(raw_time) / 1000.0, tz=timezone.utc).isoformat()
            if isinstance(raw_time, (int, float))
            else None
        )
        events.append(
            {
                "id": str(feat.get("id") or ""),
                "title": sanitize_untrusted_text(props.get("title") or place_raw, max_len=160),
                "place": sanitize_untrusted_text(place_raw, max_len=140),
                "magnitude": props.get("mag"),
                "depth_km": depth_km,
                "coordinates": [lon, lat] if (lon is not None and lat is not None) else None,
                "occurred_at_utc": occurred_iso,
                "tsunami_warning": bool(props.get("tsunami")),
                "pager_alert": props.get("alert"),
                "url": props.get("url"),
            }
        )
        if len(events) >= p.limit:
            break

    return {
        "status": "ok",
        "source_label": "LIVE WEB / API",
        "provider": "USGS Earthquake Hazards Program",
        "source_url": "https://earthquake.usgs.gov/",
        "fetched_at": fetched_at,
        "region": region_clean,
        "window_hours": p.hours,
        "min_magnitude": p.min_magnitude,
        "total": len(events),
        "earthquakes": events,
    }
