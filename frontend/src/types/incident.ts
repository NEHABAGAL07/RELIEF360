import type { Feature, Geometry } from 'geojson';

export interface IncidentSource {
  id: string;
  source_organization: string;
  external_ref: string;
  source_url?: string | null;
  source_publication_date?: string | null;
  retrieval_timestamp: string;
  official_verification_status: string;
  summary?: string | null;
}

export interface Incident {
  id: string;
  name: string;
  hazard_type: string;
  mode: 'active' | 'historical' | 'demo';
  status: string;
  start_date?: string | null;
  end_date?: string | null;
  date_precision: string;
  date_notes?: string | null;
  country: string;
  state?: string | null;
  district?: string | null;
  place_names?: string[] | null;
  centroid?: [number, number] | null;
  bbox?: [number, number, number, number] | null;
  description?: string | null;
  severity?: string | null;
  severity_evidence?: string | null;
  is_demo: boolean;
  data_role: string;
  analysis_status: string;
  data_availability?: Record<string, string> | null;
  confidence?: number | null;
  limitations?: string | null;
  provenance?: Record<string, unknown> | null;
  version: number;
  created_at: string;
  updated_at: string;
  sources: IncidentSource[];
}

export interface IncidentSummaryStats {
  incident_id: string;
  is_demo: boolean;
  data_role: string;
  analysis_status: string;
  flood_area_km2?: number | null;
  flood_status: string;
  buildings_total: number;
  buildings_exposed?: number | null;
  roads_total: number;
  roads_exposed?: number | null;
  roads_blocked: number;
  bridges_total: number;
  bridges_blocked: number;
  settlements_total: number;
  settlements_isolated?: number | null;
  hospitals_total: number;
  shelters_total: number;
  population_exposed?: number | null;
  population_status: string;
  population_methodology?: string | null;
  active_missions: number;
  field_reports_count: number;
  last_updated?: string | null;
}

export interface DataAvailability {
  incident_id: string;
  is_demo: boolean;
  incident_record: string;
  imagery_status: string;
  analysis_status: string;
  infrastructure_status: string;
  population_status: string;
  connectivity_status: string;
  report_status: string;
  notes: string[];
}

export interface FeatureDetail {
  id: string;
  feature_type: string;
  incident_id: string;
  name: string;
  properties: Record<string, unknown>;
  geometry?: Geometry | null;
  source_data: string;
  data_role: string;
  is_demo: boolean;
  confidence?: number | null;
  timestamp?: string | null;
  limitations?: string | null;
}

export interface BasemapOption {
  id: string;
  label: string;
  kind: string;
  style_url?: string | null;
  tiles: string[];
  attribution: string;
  max_zoom: number;
  is_satellite: boolean;
  notice: string;
}

export interface MapConfig {
  default_basemap: string;
  basemaps: BasemapOption[];
  terrain: {
    enabled: boolean;
    tile_url?: string | null;
    notice: string;
  };
  default_center: [number, number];
  default_zoom: number;
}

export interface GeoJSONLayerResponse {
  type: 'FeatureCollection';
  layer: string;
  incident_id: string;
  is_demo: boolean;
  data_role: string;
  status: string;
  source_attribution: string;
  features: Feature[];
}

export interface HealthResponse {
  status: string;
  service: string;
  environment: string;
  timestamp: string;
  database: {
    connected: boolean;
    postgis: boolean;
    postgis_version?: string | null;
    pgvector: boolean;
    schema_ready?: boolean;
    error_code?: string | null;
    error?: string | null;
  };
  providers: Record<string, string>;
}

export interface AoiRecord {
  id: string;
  incident_id: string;
  name: string;
  geometry: Geometry;
  area_km2: number;
  source_data: string;
  is_demo: boolean;
  created_at: string;
}

export interface TimelineEvent {
  id: string;
  kind: 'scene' | 'job' | 'field_report' | 'alert' | 'audit';
  title: string;
  subtitle?: string | null;
  timestamp: string;
  status: string;
  is_demo: boolean;
}

export interface AppNotification {
  id: string;
  incident_id?: string | null;
  target_role: string;
  severity: string;
  title: string;
  message: string;
  is_read: boolean;
  created_at: string;
}
