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

export interface KpiCard {
  id: string;
  label: string;
  value?: number | null;
  display_value: string;
  unit?: string | null;
  description: string;
  trend?: string | null;
  trend_direction: 'up' | 'down' | 'neutral' | 'unavailable';
  severity: 'critical' | 'high' | 'moderate' | 'normal' | 'unavailable';
  status: 'available' | 'unavailable';
  is_demo: boolean;
  detail_route?: string | null;
  breakdown: Record<string, unknown>;
  last_updated?: string | null;
}

export interface SatelliteObservationSummary {
  available: boolean;
  last_observation_time?: string | null;
  sensor?: string | null;
  provider?: string | null;
  scene_id?: string | null;
  is_demo: boolean;
  notice: string;
}

export interface NationalOverviewResponse {
  last_updated: string;
  data_scope: {
    total_incidents: number;
    active_count: number;
    demo_count: number;
    historical_count: number;
    has_demo_data: boolean;
    include_demo: boolean;
  };
  kpis: KpiCard[];
  severity_breakdown: Record<string, number>;
  last_satellite_observation: SatelliteObservationSummary;
}

export interface NationalMapLayerCollection {
  type: 'FeatureCollection';
  layer: string;
  status: string;
  source_attribution: string;
  features: Feature[];
}

export interface CommandCenterMapLayersResponse {
  generated_at: string;
  default_center: [number, number];
  default_zoom: number;
  boundaries_available: boolean;
  boundaries_notice: string;
  observation_summary: SatelliteObservationSummary;
  layers: Record<string, NationalMapLayerCollection>;
}

export interface NationalIncidentMarkerDetail {
  id: string;
  name: string;
  hazard_type: string;
  severity: string;
  status: string;
  mode: string;
  state?: string | null;
  district?: string | null;
  location: string;
  reported_at: string;
  updated_at: string;
  source_data: string;
  verification_status: string;
  affected_population?: number | null;
  population_status: string;
  coordinates: [number, number];
  bbox?: [number, number, number, number] | null;
  flood_area_km2?: number | null;
  active_missions_count: number;
  rescue_teams_count: number;
  missions_summary?: Array<{ id: string; title: string; status: string; priority: string }>;
  is_demo: boolean;
  data_role: string;
}

export type EpistemicClass =
  | 'verified_observation'
  | 'model_prediction'
  | 'rule_based_recommendation'
  | 'unverified_report';

export interface IntelligenceItem {
  id: string;
  category: string;
  title: string;
  location: string;
  state?: string | null;
  district?: string | null;
  incident_id?: string | null;
  coordinates?: [number, number] | null;
  bbox?: [number, number, number, number] | null;
  disaster_type: string;
  severity: string;
  risk_score?: number | null;
  reason: string;
  data_source: string;
  last_updated?: string | null;
  suggested_action: string;
  epistemic_class: EpistemicClass;
  is_demo: boolean;
}

export interface CriticalIntelligenceResponse {
  generated_at: string;
  methodology: string;
  total_items: number;
  epistemic_counts: Record<EpistemicClass, number>;
  items: IntelligenceItem[];
}

export interface ActivityEvent {
  id: string;
  activity_type: string;
  description: string;
  timestamp: string;
  location: string;
  category: string;
  severity: string;
  source: string;
  verification_status: string;
  incident_id?: string | null;
  coordinates?: [number, number] | null;
  is_demo: boolean;
}

export interface ActivityFeedResponse {
  generated_at: string;
  total: number;
  events: ActivityEvent[];
}

export interface RescueTeamSnapshot {
  id: string;
  incident_id: string;
  name: string;
  team_type: string;
  status: string;
  capacity?: number | null;
  last_reported_coords?: [number, number] | null;
  last_reported_at?: string | null;
  gps_mode: string;
  is_demo: boolean;
}

export interface ResourceBucketSummary {
  available: number;
  allocated: number;
  remaining: number;
  items_count: number;
}

export interface OperationsStatusResponse {
  generated_at: string;
  has_demo_data: boolean;
  rescue_teams: {
    total_registered: number;
    available: number;
    deployed: number;
    unavailable: number;
    gps_notice: string;
    teams: RescueTeamSnapshot[];
  };
  hospitals: {
    total: number;
    operational: number;
    reported_unavailable: number;
    capacity_total?: number | null;
    capacity_status: string;
    items: Array<{
      id: string;
      name: string;
      operational_status: string;
      capacity?: number | null;
      is_demo: boolean;
    }>;
  };
  relief_shelters: {
    total: number;
    active_shelters: number;
    total_capacity?: number | null;
    occupancy?: number | null;
    available_capacity?: number | null;
    capacity_status: string;
    items: Array<{
      id: string;
      name: string;
      operational_status: string;
      capacity?: number | null;
      occupancy?: number | null;
      is_demo: boolean;
    }>;
  };
  resources: {
    total_records: number;
    requires_human_review: boolean;
    categories: {
      rescue_boats: ResourceBucketSummary;
      ambulances: ResourceBucketSummary;
      emergency_vehicles: ResourceBucketSummary;
      medical_supplies: ResourceBucketSummary;
      food_and_water: ResourceBucketSummary;
    };
    items: Array<{
      id: string;
      incident_id: string;
      resource_type: string;
      unit: string;
      available_quantity: number;
      allocated_quantity: number;
      remaining_quantity: number;
      location_name: string;
      requires_human_review: boolean;
      is_demo: boolean;
    }>;
  };
  rescue_requests: {
    total: number;
    pending: number;
    high_priority: number;
    assigned: number;
    completed: number;
    field_rescue_reports: number;
  };
}

export interface SituationReportResponse {
  id?: string | null;
  incident_id?: string | null;
  title: string;
  report_status: 'DRAFT' | 'REVIEWED' | 'SNAPSHOT';
  report_kind: string;
  generated_at: string;
  reviewed_by?: string | null;
  generation_mode: string;
  is_demo: boolean;
  narrative_summary: string;
  sections: {
    overall_situation: {
      active_disasters: number;
      severity_breakdown: Record<string, number>;
      has_demo_data: boolean;
      isolated_settlements: number;
      blocked_roads: number;
      field_confirmations: number;
    };
    active_incidents: Array<{
      id: string;
      name: string;
      hazard_type: string;
      severity: string;
      status: string;
      location: string;
      is_demo: boolean;
      data_role: string;
    }>;
    highest_risk_locations: Array<{
      title: string;
      location: string;
      risk_score?: number | null;
      severity: string;
      epistemic_class: string;
      is_demo: boolean;
    }>;
    affected_population: {
      status: string;
      total_exposed?: number | null;
      display_value: string;
      note: string;
    };
    critical_alerts: Array<{
      id: string;
      headline: string;
      severity: string;
      issuer: string;
      verification_status: string;
    }>;
    rescue_operations: {
      teams_total: number;
      teams_deployed: number;
      teams_available: number;
      missions_pending: number;
      missions_assigned: number;
      missions_completed: number;
    };
    operational_resource_gaps: string[];
    recommended_priorities: Array<{
      title: string;
      location: string;
      suggested_action: string;
      epistemic_class: string;
    }>;
  };
  epistemic_summary: Record<string, number>;
  limitations: string[];
}

export interface PlaceSearchResult {
  id: string;
  display_name: string;
  name: string;
  feature_type: string;
  country?: string | null;
  state?: string | null;
  district?: string | null;
  subdistrict?: string | null;
  city_or_town?: string | null;
  postcode?: string | null;
  lat: number;
  lon: number;
  bbox?: [number, number, number, number] | null;
  provider: string;
  attribution: string;
  relevance_score?: number;
  is_top_match?: boolean;
}

export interface GeocodingSearchResponse {
  query: string;
  status: string;
  cached?: boolean;
  ambiguous?: boolean;
  total_candidates?: number;
  results: PlaceSearchResult[];
  error?: string;
}

export interface CopilotStatusResponse {
  provider: string;
  model: string | null;
  configured: boolean;
  supported_providers: string[];
  fallback_mode: string;
  version?: string;
  tool_count?: number;
}

export interface CopilotSourceRef {
  type: string;
  name: string;
  source?: string;
  freshness_timestamp?: string | null;
  incident_id?: string | null;
  is_demo?: boolean;
  organization?: string;
}

export interface CopilotToolCallRecord {
  tool_name: string;
  status: string;
  summary: string;
  source: string;
  freshness_timestamp?: string | null;
  is_demo?: boolean;
  unavailable_reason?: string | null;
}

export interface CopilotWorkspaceAction {
  action_type: string;
  workspace: string;
  label: string;
  params: Record<string, any>;
}

export interface CopilotActionProposal {
  id: string;
  conversation_id?: string | null;
  incident_id: string;
  risk_tier: string;
  action_type: string;
  title: string;
  target_location?: string | null;
  resources_involved: string[];
  expected_impact: string;
  warnings: string[];
  payload_json: Record<string, any>;
  requires_approval: boolean;
  status: string;
  execution_result_json?: Record<string, any> | null;
  decided_by?: string | null;
  decided_at?: string | null;
  created_at: string;
}

export interface CopilotActiveSettlement {
  id: string;
  name: string;
  isolation_status: string;
  exposure_status: string;
  priority_score?: number | null;
  coordinates?: [number, number] | null;
}

export interface CopilotMonitoringEvent {
  id: string;
  what_changed: string;
  location: string;
  why_it_matters: string;
  source: string;
  timestamp: string;
  recommended_next_action: string;
  severity: string;
}

export interface CopilotResponse {
  status: string;
  mode: string;
  conversation_id?: string | null;
  incident_id?: string | null;
  active_settlement?: CopilotActiveSettlement | null;
  is_demo?: boolean;
  answer: string;
  verified_facts: string[];
  estimates: string[];
  unavailable_information: string[];
  sources: CopilotSourceRef[];
  tool_calls?: CopilotToolCallRecord[];
  workspace_actions?: CopilotWorkspaceAction[];
  proposed_actions?: CopilotActionProposal[];
  predictive_risk?: PredictiveRiskResponse | null;
  rescue_plans?: Record<string, any> | null;
  monitoring_events?: CopilotMonitoringEvent[];
  llm: CopilotStatusResponse;
  llm_error?: string | null;
  timestamp?: string;
}

export interface CopilotConversationSummary {
  id: string;
  title: string;
  incident_id?: string | null;
  active_settlement_id?: string | null;
  created_at: string;
  updated_at: string;
}

export interface CopilotConversationMessage {
  id: string;
  role: 'user' | 'assistant' | string;
  content: string;
  tool_calls: CopilotToolCallRecord[];
  metadata: Record<string, any>;
  created_at: string;
}

export interface CopilotConversationDetail {
  id: string;
  title: string;
  incident_id?: string | null;
  active_settlement_id?: string | null;
  context: Record<string, any>;
  messages: CopilotConversationMessage[];
  proposals: CopilotActionProposal[];
}

export interface CopilotToolMeta {
  name: string;
  description: string;
}

export interface PredictiveRiskSettlement {
  settlement_id: string;
  settlement_name: string;
  risk_classification: string;
  risk_score: number;
  contributing_factors: string[];
  confidence: string;
}

export interface PredictiveRiskResponse {
  status: string;
  is_demo?: boolean;
  flood_observations: number;
  flood_expanding: boolean;
  blocked_road_segments: number;
  settlement_risks: PredictiveRiskSettlement[];
  limitations: string[];
}

export interface CopilotMonitoringDigest {
  generated_at: string;
  total_events: number;
  events: CopilotMonitoringEvent[];
  provider_statuses: WatchSource[];
}

export interface FieldReportAnalyzeResponse {
  structured_report: Record<string, any>;
  missing_fields: string[];
  potential_duplicates: string[];
  conflicts_detected: string[];
  submitted: boolean;
  submission_result?: Record<string, any>;
}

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

