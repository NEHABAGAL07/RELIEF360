export interface WatchSource {
  provider_name: string;
  display_name: string;
  configured: boolean;
  feed_url?: string | null;
  status: string;
  last_attempt_at?: string | null;
  last_success_at?: string | null;
  records_fetched: number;
  records_inserted: number;
  error_message?: string | null;
}

export interface WatchAlert {
  id: string;
  incident_id?: string | null;
  headline: string;
  hazard_category: string;
  severity: string;
  region_text?: string | null;
  issuer: string;
  source_url?: string | null;
  issued_at?: string | null;
  retrieved_at?: string | null;
  verification_status?: string;
  description?: string | null;
  coordinates?: [number, number] | null;
  is_demo?: boolean;
}

export interface WatchNewsItem {
  id: string;
  incident_id?: string | null;
  headline: string;
  hazard_category?: string | null;
  location_text?: string | null;
  publisher: string;
  source_url?: string | null;
  published_at?: string | null;
  classification?: string | null;
  verification_status?: string | null;
  summary?: string | null;
}

export interface ReportRecord {
  id: string;
  incident_id: string;
  title: string;
  report_status: string;
  report_kind: string;
  incident_version?: number;
  content_json: Record<string, unknown>;
  generated_at: string;
  reviewed_by?: string | null;
  is_demo?: boolean;
}

export interface VulnerabilityZone {
  id: string;
  region_name: string;
  incident_id?: string | null;
  susceptibility_level: string;
  mean_elevation_m?: number | null;
  mean_slope_deg?: number | null;
  drainage_proximity_m?: number | null;
  methodology?: string | null;
  limitations?: string | null;
  source_data?: string | null;
  is_demo?: boolean;
  data_role?: string | null;
  created_at?: string;
}

export interface SatelliteScene {
  id: string;
  incident_id: string;
  provider: string;
  scene_id: string;
  sensor: string;
  role: string;
  acquisition_time?: string | null;
  relative_orbit?: number | null;
  polarization?: string | null;
  product_type?: string | null;
  sensor_mode?: string | null;
  orbit_direction?: string | null;
  online_availability?: boolean | null;
  download_status: string;
  local_path?: string | null;
  product_size_mb?: number | null;
  asset_url?: string | null;
  is_demo?: boolean;
  data_role?: string;
  created_at?: string;
}
