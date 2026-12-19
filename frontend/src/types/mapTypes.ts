import type { Geometry } from 'geojson';
import type {
  CommandCenterMapLayersResponse,
  NationalIncidentMarkerDetail,
} from './relief360';

export type BasemapType = 'satellite' | 'terrain' | 'topo' | 'dark' | 'tactical-dark' | 'street';

export interface LayerVisibility {
  basemap: BasemapType;
  satellite: boolean;
  stateBoundaries: boolean;
  floodExtent: boolean;
  floodSeverity: boolean;
  settlements: boolean;
  isolatedOnly: boolean;
  bridges: boolean;
  roads: boolean;
  blockedRoads: boolean;
  buildings?: boolean;
  hospitals: boolean;
  shelters: boolean;
  rescueTeams: boolean;
  routes: boolean;
  alternateRoutes: boolean;
  floodPath: boolean;
  elevationContours?: boolean;
}

export interface FloodPolygon {
  id: string | number;
  severity: 'critical' | 'high' | 'medium' | 'low';
  depth_estimate_m: number;
  confidence: number;
  area_sqm: number;
  geometry_geojson: {
    type: string;
    coordinates: number[][][];
  };
  incident_id?: string;
  feature_type?: string;
}

export interface Settlement {
  id: string | number;
  name: string;
  settlement_type: string;
  estimated_population: number;
  population_source: string;
  latitude: number;
  longitude: number;
  elevation_m: number;
  is_isolated: boolean;
  isolation_reason?: string;
  nearest_hospital_name?: string;
  nearest_hospital_dist_km: number;
  nearest_town_dist_km: number;
  connectivity_status: string;
  flood_severity_exposure: string;
  priority_score?: number;
  priority_level?: string;
  explanations?: string[];
}

export interface Bridge {
  id: string | number;
  osm_id?: string;
  name: string;
  road_name: string;
  latitude: number;
  longitude: number;
  status: 'open' | 'at_risk' | 'critical' | 'destroyed';
  water_clearance_m: number;
  confidence: number;
  verification_status: string;
}

export interface RoadSegment {
  id: string | number;
  osm_id?: string;
  name: string;
  highway_type: string;
  length_m: number;
  status: string;
  is_blocked: boolean;
  blockage_reason?: string;
  geometry_geojson: {
    type: string;
    coordinates: number[][];
  };
}

export interface InfrastructureAsset {
  id: string | number;
  name?: string;
  asset_type: string;
  latitude: number;
  longitude: number;
  status: string;
  damage_probability: number;
  confidence: number;
  verification_status: string;
  source: string;
  incident_id?: string;
}

export interface RescueTeam {
  id: string | number;
  name: string;
  team_type: string;
  status: string;
  personnel_count: number;
  equipment_summary: string;
  current_lat: number;
  current_lon: number;
}

export interface Route {
  id: string | number;
  mission_id?: string | number;
  origin_name: string;
  origin_lat: number;
  origin_lon: number;
  dest_name: string;
  dest_lat: number;
  dest_lon: number;
  distance_km: number;
  eta_minutes: number;
  is_alternate: boolean;
  is_compromised: boolean;
  safety_score: number;
  waypoints_geojson: {
    type: string;
    coordinates: number[][];
  };
  blocked_segments: unknown[];
}

export interface MapDisasterEvent {
  id: string | number;
  name: string;
  disaster_type: string;
  status: string;
  state?: string;
  district?: string;
  severity?: string;
  center_lat: number;
  center_lon: number;
}

export interface LocationAssessment {
  query: {
    latitude: number;
    longitude: number;
    location_label: string;
    timestamp: string;
  };
  overall_status: {
    risk_tier: string;
    safety_score: number;
    status_heading: string;
    status_color: string;
    is_inundated: boolean;
    water_depth_est_m: number;
    distance_to_flood_m: number;
    is_isolated: boolean;
    isolation_reason?: string;
  };
  multi_source_comparison: {
    sar_satellite_ai: {
      sensor: string;
      resolution: string;
      inundation_detected: boolean;
      confidence: string;
      severity: string;
      distance_to_water_m: number;
      method: string;
    };
    copernicus_dem_topography: {
      elevation_m: number;
      in_drainage_corridor: boolean;
      distance_to_dem_hydro_path_m: number;
      slope_hazard: string;
      terrain_profile: string;
    };
    open_meteo_live_hydro: {
      source: string;
      live_river_discharge_m3s: number;
      forecast_3day_m3s: number[];
      forecast_dates: string[];
      elevation_from_gauge_m: number;
      trend: string;
      status: string;
    };
    infrastructure_connectivity: {
      nearest_settlement: {
        name: string;
        distance_km: number;
        is_isolated: boolean;
      };
      nearest_hospital: {
        name: string;
        distance_km: number;
        accessible: boolean;
      };
      nearest_shelter: {
        name: string;
        distance_km: number;
        elevation_m: number;
        status: string;
      };
      nearest_bridge: {
        name: string;
        status: string;
        distance_km: number;
      };
      nearest_road: {
        name: string;
        is_blocked: boolean;
        distance_km: number;
      };
    };
  };
  evacuation_advisory: {
    recommended_action: string;
    target_refuge_name: string;
    target_refuge_distance_km: number;
    target_refuge_elevation_m: number;
    action_advisories: string[];
  };
}

export interface AffectedAreaAnnotationPoint {
  label: string;
  subtitle?: string;
  lat: number;
  lon: number;
}

export interface AffectedAreaAnnotations {
  crown?: AffectedAreaAnnotationPoint;
  toe?: AffectedAreaAnnotationPoint;
  area_callouts?: AffectedAreaAnnotationPoint[];
  settlements?: AffectedAreaAnnotationPoint[];
  flow_path?: [number, number][];
  source_attribution?: string;
}

export interface AffectedAreaPolygon {
  id: string;
  incidentId: string;
  name: string;
  hazardType: string;
  severity: string;
  status: string;
  dataRole: string;
  isDemo?: boolean;
  isEstimatedBoundary: boolean;
  boundaryPrecision: string;
  areaKm2?: number | null;
  confidence?: number | null;
  sourceData: string;
  processingTimestamp?: string;
  limitations?: string;
  state?: string | null;
  district?: string | null;
  positions: [number, number][][];
  annotations?: AffectedAreaAnnotations | null;
}

export interface NationalPolygonFeature {
  id: string;
  layerKey: 'admin_boundaries' | 'satellite_footprints' | 'flood_risk';
  name: string;
  featureType: string;
  positions: [number, number][];
  incidentId?: string;
}

export interface Relief360MapProps {
  heightClass?: string;
  showLayerDrawerByDefault?: boolean;
  allowAoiDraw?: boolean;
  allowCompare?: boolean;
  onAoiDrawn?: (geometry: Geometry) => void;
  flyToTarget?: {
    center?: [number, number];
    zoom?: number;
    bbox?: [number, number, number, number];
    key?: string | number;
  } | null;
  commandCenterMode?: boolean;
  hasSelectedIncident?: boolean;
  nationalMapData?: CommandCenterMapLayersResponse | null;
  mapLoading?: boolean;
  onRefreshMap?: () => void;
  onSelectNationalIncident?: (incidentId: string) => void;
  onSelectIncidentDetail?: (detail: NationalIncidentMarkerDetail | null) => void;
  onReturnToOverview?: () => void;
}
