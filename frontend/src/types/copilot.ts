import type { WatchSource } from './watch';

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
