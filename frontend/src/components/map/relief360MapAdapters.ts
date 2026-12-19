import type { Feature, Geometry } from 'geojson';
import type {
  AffectedAreaAnnotations,
  AffectedAreaPolygon,
  Bridge,
  FloodPolygon,
  InfrastructureAsset,
  LocationAssessment,
  NationalPolygonFeature,
  RescueTeam,
  RoadSegment,
  Route,
  Settlement,
} from '../../types/mapTypes';
import type {
  GeoJSONLayerResponse,
  NationalIncidentMarkerDetail,
} from '../../types/relief360';

export function parseIncidentProps(raw: Record<string, unknown>): NationalIncidentMarkerDetail {
  const parseJson = <T,>(val: unknown, fallback: T): T => {
    if (typeof val === 'string') {
      try {
        return JSON.parse(val) as T;
      } catch {
        return fallback;
      }
    }
    return (val as T) ?? fallback;
  };
  return {
    id: String(raw.id || ''),
    name: String(raw.name || 'Disaster Incident'),
    hazard_type: String(raw.hazard_type || 'unknown'),
    severity: String(raw.severity || 'unknown'),
    status: String(raw.status || 'monitoring'),
    mode: String(raw.mode || 'active'),
    state: raw.state ? String(raw.state) : null,
    district: raw.district ? String(raw.district) : null,
    location: String(raw.location || 'India'),
    reported_at: String(raw.reported_at || ''),
    updated_at: String(raw.updated_at || ''),
    source_data: String(raw.source_data || 'RESQ-X Registry'),
    verification_status: String(raw.verification_status || 'unverified'),
    affected_population:
      typeof raw.affected_population === 'number' ? raw.affected_population : null,
    population_status: String(raw.population_status || 'unavailable'),
    coordinates: parseJson<[number, number]>(raw.coordinates, [78.9629, 22.5937]),
    bbox: parseJson<[number, number, number, number] | null>(raw.bbox, null),
    flood_area_km2: typeof raw.flood_area_km2 === 'number' ? raw.flood_area_km2 : null,
    active_missions_count: Number(raw.active_missions_count || 0),
    rescue_teams_count: Number(raw.rescue_teams_count || 0),
    missions_summary: parseJson<
      Array<{ id: string; title: string; status: string; priority: string }>
    >(raw.missions_summary, []),
    is_demo: raw.is_demo === true || raw.is_demo === 'true',
    data_role: String(raw.data_role || 'official_reported'),
  };
}

function extractPointLonLat(geom?: Geometry | null): [number, number] | null {
  if (!geom) return null;
  if (geom.type === 'Point' && Array.isArray(geom.coordinates) && geom.coordinates.length >= 2) {
    return [Number(geom.coordinates[0]), Number(geom.coordinates[1])];
  }
  if (geom.type === 'Polygon' && geom.coordinates[0]?.length) {
    const ring = geom.coordinates[0];
    const sum = ring.reduce<[number, number]>((acc, pt) => [acc[0] + pt[0], acc[1] + pt[1]], [0, 0]);
    return [sum[0] / ring.length, sum[1] / ring.length];
  }
  if (geom.type === 'MultiPolygon' && geom.coordinates[0]?.[0]?.length) {
    const ring = geom.coordinates[0][0];
    const sum = ring.reduce<[number, number]>((acc, pt) => [acc[0] + pt[0], acc[1] + pt[1]], [0, 0]);
    return [sum[0] / ring.length, sum[1] / ring.length];
  }
  return null;
}

function extractPolygonRings(geom?: Geometry | null): number[][][][] {
  if (!geom) return [];
  if (geom.type === 'Polygon' && Array.isArray(geom.coordinates) && geom.coordinates.length > 0) {
    return [geom.coordinates as number[][][]];
  }
  if (geom.type === 'MultiPolygon' && Array.isArray(geom.coordinates)) {
    return (geom.coordinates as number[][][][]).filter((poly) => poly.length > 0);
  }
  return [];
}

function extractLineStrings(geom?: Geometry | null): number[][][] {
  if (!geom) return [];
  if (geom.type === 'LineString' && Array.isArray(geom.coordinates)) {
    return [geom.coordinates as number[][]];
  }
  if (geom.type === 'MultiLineString' && Array.isArray(geom.coordinates)) {
    return geom.coordinates as number[][][];
  }
  return [];
}

function normalizeSeverity(raw?: unknown): 'critical' | 'high' | 'medium' | 'low' {
  const s = String(raw || '').toLowerCase();
  if (s === 'critical' || s === 'severe') return 'critical';
  if (s === 'high') return 'high';
  if (s === 'moderate' || s === 'medium') return 'medium';
  return 'low';
}

export function adaptFloodFeatures(features: Feature[]): FloodPolygon[] {
  const out: FloodPolygon[] = [];
  for (const f of features) {
    const p = (f.properties || {}) as Record<string, unknown>;
    const ringsList = extractPolygonRings(f.geometry);
    ringsList.forEach((coords, idx) => {
      out.push({
        id: `${String(p.id || f.id || out.length)}_${idx}`,
        severity: normalizeSeverity(p.severity_class ?? p.severity),
        depth_estimate_m: Number(p.depth_estimate_m ?? p.depth_m ?? 0),
        confidence: Number(p.confidence ?? 0.85),
        area_sqm: Number(p.area_km2 ?? 0) * 1_000_000,
        geometry_geojson: { type: 'Polygon', coordinates: coords },
        incident_id: p.incident_id ? String(p.incident_id) : undefined,
        feature_type: String(p.feature_type || 'flood_polygon'),
      });
    });
  }
  return out;
}

export function adaptRoadFeatures(features: Feature[]): RoadSegment[] {
  const out: RoadSegment[] = [];
  for (const f of features) {
    const p = (f.properties || {}) as Record<string, unknown>;
    const opStatus = String(p.operational_status ?? p.status ?? 'open').toLowerCase();
    const isBlocked =
      Boolean(p.is_blocked) || opStatus === 'blocked' || opStatus === 'destroyed';
    const lines = extractLineStrings(f.geometry);
    lines.forEach((coords, idx) => {
      out.push({
        id: `${String(p.id || f.id || out.length)}_${idx}`,
        osm_id: p.osm_id ? String(p.osm_id) : undefined,
        name: String(p.name || 'Road Segment'),
        highway_type: String(p.highway_type || 'road'),
        length_m: Number(p.length_m ?? 0),
        status: opStatus,
        is_blocked: isBlocked,
        blockage_reason: p.flood_exposed ? 'Flood inundated segment' : undefined,
        geometry_geojson: { type: 'LineString', coordinates: coords },
      });
    });
  }
  return out;
}

export function adaptRouteFeatures(features: Feature[]): Route[] {
  const out: Route[] = [];
  for (const f of features) {
    const p = (f.properties || {}) as Record<string, unknown>;
    const lines = extractLineStrings(f.geometry);
    const kind = String(p.route_kind || '').toLowerCase();
    lines.forEach((coords, idx) => {
      const start = coords[0] || [78.96, 22.59];
      const end = coords[coords.length - 1] || start;
      out.push({
        id: `${String(p.id || f.id || out.length)}_${idx}`,
        origin_name: String(p.origin_name || 'Staging Hub'),
        origin_lon: Number(start[0]),
        origin_lat: Number(start[1]),
        dest_name: String(p.name || p.destination_name || 'Target Settlement'),
        dest_lon: Number(end[0]),
        dest_lat: Number(end[1]),
        distance_km: Number(p.distance_km ?? 0),
        eta_minutes: Number(p.estimated_time_min ?? p.eta_minutes ?? 0),
        is_alternate: kind === 'alternate' || Boolean(p.is_alternate),
        is_compromised: String(p.status || '').toLowerCase() === 'blocked',
        safety_score: Number(p.safety_score ?? 85),
        waypoints_geojson: { type: 'LineString', coordinates: coords },
        blocked_segments: [],
      });
    });
  }
  return out;
}

export function adaptSettlementFeatures(features: Feature[]): Settlement[] {
  const out: Settlement[] = [];
  for (const f of features) {
    const pt = extractPointLonLat(f.geometry);
    if (!pt) continue;
    const p = (f.properties || {}) as Record<string, unknown>;
    const iso = String(p.isolation_status || '').toLowerCase();
    out.push({
      id: String(p.id || f.id || out.length),
      name: String(p.name || 'Settlement'),
      settlement_type: String(p.settlement_type || 'village'),
      estimated_population: Number(p.population_estimate ?? p.estimated_population ?? 0),
      population_source: String(p.source_data || 'RELIEF360'),
      longitude: pt[0],
      latitude: pt[1],
      elevation_m: Number(p.elevation_m ?? 0),
      is_isolated: iso === 'isolated' || Boolean(p.is_isolated),
      nearest_hospital_dist_km: Number(p.nearest_hospital_dist_km ?? 0),
      nearest_town_dist_km: Number(p.nearest_town_dist_km ?? 0),
      connectivity_status: iso || 'accessible',
      flood_severity_exposure: String(p.exposure_status || 'unknown'),
      priority_score: typeof p.priority_score === 'number' ? p.priority_score : undefined,
      priority_level: p.priority_level ? String(p.priority_level) : undefined,
    });
  }
  return out;
}

export function adaptBridgeFeatures(features: Feature[]): Bridge[] {
  const out: Bridge[] = [];
  for (const f of features) {
    const pt = extractPointLonLat(f.geometry);
    if (!pt) continue;
    const p = (f.properties || {}) as Record<string, unknown>;
    const rawSt = String(p.operational_status ?? p.field_damage_status ?? p.status ?? 'open').toLowerCase();
    const status: Bridge['status'] =
      rawSt === 'destroyed' || rawSt === 'blocked'
        ? 'destroyed'
        : rawSt === 'critical' || rawSt === 'damaged'
        ? 'critical'
        : rawSt === 'at_risk' || p.exposure_status === 'potentially_exposed'
        ? 'at_risk'
        : 'open';
    out.push({
      id: String(p.id || f.id || out.length),
      osm_id: p.osm_id ? String(p.osm_id) : undefined,
      name: String(p.name || 'River Bridge'),
      road_name: String(p.road_name || 'Primary Span'),
      longitude: pt[0],
      latitude: pt[1],
      status,
      water_clearance_m: Number(p.water_clearance_m ?? 0),
      confidence: Number(p.confidence ?? 0.8),
      verification_status: String(p.source_data || 'RELIEF360'),
    });
  }
  return out;
}

export function adaptTeamFeatures(features: Feature[]): RescueTeam[] {
  const out: RescueTeam[] = [];
  for (const f of features) {
    const pt = extractPointLonLat(f.geometry);
    if (!pt) continue;
    const p = (f.properties || {}) as Record<string, unknown>;
    out.push({
      id: String(p.id || f.id || out.length),
      name: String(p.name || 'Rescue Unit'),
      team_type: String(p.team_type || 'NDRF'),
      status: String(p.status || 'deployed'),
      personnel_count: Number(p.capacity ?? p.personnel_count ?? 12),
      equipment_summary: String(p.team_type || 'Emergency Rescue Gear'),
      current_lon: pt[0],
      current_lat: pt[1],
    });
  }
  return out;
}

export function adaptAssetFeatures(
  features: Feature[],
  defaultType: string
): InfrastructureAsset[] {
  const out: InfrastructureAsset[] = [];
  for (const f of features) {
    const pt = extractPointLonLat(f.geometry);
    if (!pt) continue;
    const p = (f.properties || {}) as Record<string, unknown>;
    const rawStatus = String(
      p.operational_status ?? p.field_damage_status ?? p.exposure_status ?? 'operational'
    ).toLowerCase();
    const status =
      rawStatus === 'potentially_exposed' || rawStatus === 'affected' ? 'affected' : rawStatus;
    out.push({
      id: String(p.id || f.id || out.length),
      name: String(p.name || `${defaultType} asset`),
      asset_type: String(p.feature_type || defaultType),
      longitude: pt[0],
      latitude: pt[1],
      status,
      damage_probability: status === 'destroyed' ? 0.95 : status === 'affected' ? 0.55 : 0.1,
      confidence: Number(p.confidence ?? 0.8),
      verification_status: String(p.source_data || 'RELIEF360'),
      source: String(p.source_data || 'RELIEF360'),
      incident_id: p.incident_id ? String(p.incident_id) : undefined,
    });
  }
  return out;
}

export function adaptNationalPolygonLayer(
  features: Feature[],
  layerKey: NationalPolygonFeature['layerKey']
): NationalPolygonFeature[] {
  const out: NationalPolygonFeature[] = [];
  for (const f of features) {
    const p = (f.properties || {}) as Record<string, unknown>;
    const ringsList = extractPolygonRings(f.geometry);
    ringsList.forEach((poly, idx) => {
      const outer = poly[0] || [];
      if (outer.length >= 3) {
        out.push({
          id: `${layerKey}_${String(p.id || f.id || out.length)}_${idx}`,
          layerKey,
          name: String(p.name || layerKey),
          featureType: String(p.feature_type || layerKey),
          positions: outer.map(([lon, lat]) => [lat, lon] as [number, number]),
          incidentId: p.incident_id ? String(p.incident_id) : undefined,
        });
      }
    });
  }
  return out;
}

export function adaptAffectedAreaFeatures(features: Feature[]): AffectedAreaPolygon[] {
  const out: AffectedAreaPolygon[] = [];
  for (const f of features) {
    const p = (f.properties || {}) as Record<string, unknown>;
    const ringsList = extractPolygonRings(f.geometry);
    if (!ringsList.length) continue;
    const outerRings: [number, number][][] = [];
    for (const poly of ringsList) {
      const outer = poly[0] || [];
      if (outer.length >= 3) {
        outerRings.push(outer.map(([lon, lat]) => [lat, lon] as [number, number]));
      }
    }
    if (!outerRings.length) continue;

    out.push({
      id: String(p.id || f.id || out.length),
      incidentId: String(p.incident_id || p.id || ''),
      name: String(p.name || 'Affected Area'),
      hazardType: String(p.hazard_type || 'flood').toLowerCase(),
      severity: String(p.severity || 'unknown').toLowerCase(),
      status: String(p.status || 'monitoring'),
      dataRole: String(p.data_role || 'historical_reference'),
      isDemo: Boolean(p.is_demo),
      isEstimatedBoundary: Boolean(p.is_estimated_boundary),
      boundaryPrecision: String(p.boundary_precision || 'incident_footprint'),
      areaKm2: typeof p.area_km2 === 'number' ? p.area_km2 : null,
      confidence: typeof p.confidence === 'number' ? p.confidence : null,
      sourceData: String(p.source_data || 'RELIEF360 Incident Boundary'),
      processingTimestamp: p.processing_timestamp ? String(p.processing_timestamp) : undefined,
      limitations: p.limitations ? String(p.limitations) : undefined,
      state: p.state ? String(p.state) : null,
      district: p.district ? String(p.district) : null,
      positions: outerRings,
      annotations: (p.annotations as AffectedAreaAnnotations | null | undefined) || null,
    });
  }
  return out;
}

export function extractIncidentFeatureCollections(
  rawLayers: Record<string, GeoJSONLayerResponse>
) {
  const floodPolys = adaptFloodFeatures(rawLayers.flood?.features || []);
  const affectedAreas = adaptAffectedAreaFeatures(rawLayers.affected_area?.features || []);
  const allRoads = adaptRoadFeatures([
    ...(rawLayers.roads?.features || []),
    ...(rawLayers.blocked_roads?.features || []),
  ]);
  const dedupRoads = Array.from(new Map(allRoads.map((r) => [r.id, r])).values());

  const routes = adaptRouteFeatures([
    ...(rawLayers.rescue_routes?.features || []),
    ...(rawLayers.alternate_routes?.features || []),
  ]);
  const settlements = adaptSettlementFeatures([
    ...(rawLayers.settlements?.features || []),
    ...(rawLayers.isolated_settlements?.features || []),
  ]);
  const dedupSettlements = Array.from(new Map(settlements.map((s) => [s.id, s])).values());

  const bridges = adaptBridgeFeatures(rawLayers.bridges?.features || []);
  const teams = adaptTeamFeatures(rawLayers.rescue_teams?.features || []);
  const assets: InfrastructureAsset[] = [
    ...adaptAssetFeatures(rawLayers.hospitals?.features || [], 'hospital'),
    ...adaptAssetFeatures(rawLayers.shelters?.features || [], 'shelter'),
    ...adaptAssetFeatures(rawLayers.affected_buildings?.features || [], 'building'),
    ...adaptAssetFeatures(rawLayers.buildings?.features || [], 'building'),
  ];
  const dedupAssets = Array.from(new Map(assets.map((a) => [`${a.asset_type}:${a.id}`, a])).values());

  return {
    floodPolygons: floodPolys,
    affectedAreas,
    roads: dedupRoads,
    routes,
    settlements: dedupSettlements,
    bridges,
    teams,
    assets: dedupAssets,
  };
}

function haversineKm(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const toRad = (deg: number) => (deg * Math.PI) / 180;
  const R = 6371;
  const dLat = toRad(lat2 - lat1);
  const dLon = toRad(lon2 - lon1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2;
  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

function pointInRing(lat: number, lon: number, ring: number[][]): boolean {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const xi = ring[i][0];
    const yi = ring[i][1];
    const xj = ring[j][0];
    const yj = ring[j][1];
    const intersect = yi > lat !== yj > lat && lon < ((xj - xi) * (lat - yi)) / (yj - yi || 1e-12) + xi;
    if (intersect) inside = !inside;
  }
  return inside;
}

export function buildLocalLocationAssessment(
  lat: number,
  lng: number,
  label: string,
  floodPolygons: FloodPolygon[],
  settlements: Settlement[],
  assets: InfrastructureAsset[],
  bridges: Bridge[],
  roads: RoadSegment[]
): LocationAssessment {
  let inundatedPoly: FloodPolygon | null = null;
  let minFloodDistM = -1;

  for (const fp of floodPolygons) {
    const ring = fp.geometry_geojson.coordinates[0] || [];
    if (ring.length >= 3 && pointInRing(lat, lng, ring)) {
      inundatedPoly = fp;
      minFloodDistM = 0;
      break;
    }
    for (const [ptLon, ptLat] of ring) {
      const distM = Math.round(haversineKm(lat, lng, ptLat, ptLon) * 1000);
      if (minFloodDistM < 0 || distM < minFloodDistM) {
        minFloodDistM = distM;
      }
    }
  }

  let nearestSet: { item: Settlement; dist: number } | null = null;
  for (const s of settlements) {
    const d = haversineKm(lat, lng, s.latitude, s.longitude);
    if (!nearestSet || d < nearestSet.dist) nearestSet = { item: s, dist: d };
  }

  let nearestHosp: { item: InfrastructureAsset; dist: number } | null = null;
  let nearestShel: { item: InfrastructureAsset; dist: number } | null = null;
  for (const a of assets) {
    const d = haversineKm(lat, lng, a.latitude, a.longitude);
    if (a.asset_type === 'hospital' && (!nearestHosp || d < nearestHosp.dist)) {
      nearestHosp = { item: a, dist: d };
    }
    if (a.asset_type === 'shelter' && (!nearestShel || d < nearestShel.dist)) {
      nearestShel = { item: a, dist: d };
    }
  }

  let nearestBridge: { item: Bridge; dist: number } | null = null;
  for (const b of bridges) {
    const d = haversineKm(lat, lng, b.latitude, b.longitude);
    if (!nearestBridge || d < nearestBridge.dist) nearestBridge = { item: b, dist: d };
  }

  const isInundated = Boolean(inundatedPoly);
  const nearFlood = minFloodDistM >= 0 && minFloodDistM < 1500;
  const riskTier = isInundated ? 'critical' : nearFlood ? 'high' : nearestSet?.item.is_isolated ? 'moderate' : 'low';
  const safetyScore = isInundated ? 22 : nearFlood ? 54 : nearestSet?.item.is_isolated ? 68 : 92;

  return {
    query: { latitude: lat, longitude: lng, location_label: label, timestamp: new Date().toISOString() },
    overall_status: {
      risk_tier: riskTier,
      safety_score: safetyScore,
      status_heading: isInundated
        ? 'INSIDE MAPPED FLOOD EXTENT'
        : nearFlood
        ? 'ADJACENT TO FLOOD PERIMETER'
        : 'OUTSIDE MAPPED FLOOD ZONE',
      status_color: riskTier,
      is_inundated: isInundated,
      water_depth_est_m: inundatedPoly ? inundatedPoly.depth_estimate_m : 0,
      distance_to_flood_m: minFloodDistM,
      is_isolated: Boolean(nearestSet?.item.is_isolated),
    },
    multi_source_comparison: {
      sar_satellite_ai: {
        sensor: 'Sentinel-1 SAR',
        resolution: '10m',
        inundation_detected: isInundated,
        confidence: inundatedPoly ? `${Math.round(inundatedPoly.confidence * 100)}%` : 'N/A',
        severity: inundatedPoly?.severity || (nearFlood ? 'moderate' : 'clear'),
        distance_to_water_m: minFloodDistM,
        method: 'RELIEF360 PostGIS Layer Check',
      },
      copernicus_dem_topography: {
        elevation_m: 0,
        in_drainage_corridor: false,
        distance_to_dem_hydro_path_m: 0,
        slope_hazard: 'N/A',
        terrain_profile: 'Check Sentinel/DEM layers',
      },
      open_meteo_live_hydro: {
        source: 'Unavailable in pin summary',
        live_river_discharge_m3s: 0,
        forecast_3day_m3s: [],
        forecast_dates: [],
        elevation_from_gauge_m: 0,
        trend: 'unknown',
        status: 'unavailable',
      },
      infrastructure_connectivity: {
        nearest_settlement: {
          name: nearestSet ? nearestSet.item.name : 'None loaded',
          distance_km: nearestSet ? Number(nearestSet.dist.toFixed(2)) : -1,
          is_isolated: Boolean(nearestSet?.item.is_isolated),
        },
        nearest_hospital: {
          name: nearestHosp ? nearestHosp.item.name || 'Hospital' : 'None loaded',
          distance_km: nearestHosp ? Number(nearestHosp.dist.toFixed(2)) : -1,
          accessible: Boolean(nearestHosp),
        },
        nearest_shelter: {
          name: nearestShel ? nearestShel.item.name || 'Relief Shelter' : 'None loaded',
          distance_km: nearestShel ? Number(nearestShel.dist.toFixed(2)) : -1,
          elevation_m: 0,
          status: nearestShel ? nearestShel.item.status : 'unavailable',
        },
        nearest_bridge: {
          name: nearestBridge ? nearestBridge.item.name : 'None loaded',
          status: nearestBridge ? nearestBridge.item.status : 'unknown',
          distance_km: nearestBridge ? Number(nearestBridge.dist.toFixed(2)) : -1,
        },
        nearest_road: {
          name: roads[0]?.name || 'None loaded',
          is_blocked: Boolean(roads.some((r) => r.is_blocked)),
          distance_km: 0,
        },
      },
    },
    evacuation_advisory: {
      recommended_action: isInundated
        ? 'Point falls inside mapped flood extent. Evacuate to nearest high-ground shelter or stage boats.'
        : nearFlood
        ? 'Point is within 1.5 km of mapped flood water. Monitor road egress and bridge status.'
        : 'No mapped flood polygon covers this coordinate in the active incident layers.',
      target_refuge_name: nearestShel ? nearestShel.item.name || 'Nearest Shelter' : 'Nearest High Ground',
      target_refuge_distance_km: nearestShel ? Number(nearestShel.dist.toFixed(2)) : 0,
      target_refuge_elevation_m: 0,
      action_advisories: [],
    },
  };
}
