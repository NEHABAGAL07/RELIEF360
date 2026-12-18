import type { Geometry } from 'geojson';
import type {
  BasemapOption,
  CommandCenterMapLayersResponse,
  NationalIncidentMarkerDetail,
} from '../../types/relief360';

export const FALLBACK_BASEMAP: BasemapOption = {
  id: 'osm_dark',
  label: 'OpenFreeMap Dark (English Vector)',
  kind: 'vector',
  style_url: '/api/map/styles/dark',
  tiles: ['https://tiles.openfreemap.org/planet'],
  attribution: '© OpenFreeMap · © OpenMapTiles · © OpenStreetMap contributors (ODbL)',
  max_zoom: 19,
  is_satellite: false,
  notice:
    'English vector basemap (name:en → name:latin fallback). Geographic context only.',
};

export const FALLBACK_LIGHT_BASEMAP: BasemapOption = {
  id: 'osm_standard',
  label: 'OpenFreeMap Liberty (English Light)',
  kind: 'vector',
  style_url: '/api/map/styles/liberty',
  tiles: ['https://tiles.openfreemap.org/planet'],
  attribution: '© OpenFreeMap · © OpenMapTiles · © OpenStreetMap contributors (ODbL)',
  max_zoom: 19,
  is_satellite: false,
  notice:
    'English light vector basemap with terrain relief (name:en → name:latin fallback).',
};

export const DEFAULT_VISIBLE_LAYERS: Record<string, boolean> = {
  flood: true,
  roads: true,
  blocked_roads: true,
  bridges: true,
  settlements: true,
  isolated_settlements: true,
  hospitals: true,
  shelters: true,
  affected_buildings: true,
  buildings: false,
  rescue_teams: true,
  rescue_routes: true,
  alternate_routes: true,
  vulnerability: false,
};

export const COMMAND_CENTER_DEFAULT_LAYERS: Record<string, boolean> = {
  active_disasters: true,
  flood_risk: true,
  cyclone_alerts: true,
  earthquake_activity: true,
  landslide_risk: true,
  fire_incidents: true,
  rescue_locations: true,
  relief_shelters: true,
  hospitals: true,
  population_exposure: true,
  admin_boundaries: true,
  satellite_footprints: false,
};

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
  nationalMapData?: CommandCenterMapLayersResponse | null;
  mapLoading?: boolean;
  onRefreshMap?: () => void;
  onSelectNationalIncident?: (incidentId: string) => void;
  onSelectIncidentDetail?: (detail: NationalIncidentMarkerDetail | null) => void;
}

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
