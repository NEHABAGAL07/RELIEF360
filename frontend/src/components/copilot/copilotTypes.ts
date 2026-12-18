export type CopilotMapActionType =
  | 'focus_location'
  | 'select_incident'
  | 'toggle_layer'
  | 'show_rescue_route'
  | 'open_impact_assessment';

export interface CopilotMapAction {
  action_type: CopilotMapActionType;
  label: string;
  incident_id?: string | null;
  location_name?: string | null;
  center?: [number, number] | null;
  bbox?: [number, number, number, number] | null;
  zoom?: number | null;
  layer_id?: string | null;
  layer_visible?: boolean | null;
  route_id?: string | null;
  target_route?: string | null;
  requires_confirmation?: boolean;
}

export interface CopilotMapBounds {
  min_lon: number;
  min_lat: number;
  max_lon: number;
  max_lat: number;
}

export interface CopilotUIContext {
  selected_incident_id?: string | null;
  incident_name?: string | null;
  district?: string | null;
  state?: string | null;
  region?: string | null;
  map_bounds?: CopilotMapBounds | null;
  active_layers?: string[];
  analysis_mode?: string;
  include_demo?: boolean;
}

export interface CopilotToolActivityItem {
  tool: string;
  label?: string;
  status: 'running' | 'ok' | 'error' | 'timeout';
  cached?: boolean;
  duration_ms?: number;
  summary?: string;
}

export interface CopilotV2Status {
  provider: string;
  sdk: string;
  model: string;
  configured: boolean;
  read_only: boolean;
  tool_count: number;
  tools: Array<{ name: string; description: string; status_label: string }>;
  cache?: { entries: number; hits: number; misses: number };
}

export type SarthiMediaKind = 'image' | 'pdf' | 'video';

export interface SarthiAttachment {
  id: string;
  file: File;
  name: string;
  size: number;
  mimeType: string;
  kind: SarthiMediaKind;
  previewUrl?: string;
}

export interface CopilotChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  attachments?: Array<{ name: string; kind: SarthiMediaKind; size: number }>;
  attachmentFiles?: File[];
  streaming?: boolean;
  statusNote?: string | null;
  errorCode?: string | null;
  errorMessage?: string | null;
  model?: string | null;
  mode?: 'gemini_stream' | 'deterministic_fallback';
  durationMs?: number;
  toolActivity?: CopilotToolActivityItem[];
  mapActions?: CopilotMapAction[];
  verifiedFacts?: string[];
  estimates?: string[];
  unavailableInfo?: string[];
  sources?: Array<{ name: string; type: string; url?: string | null; domain?: string | null }>;
  isDemo?: boolean;
}

export interface CopilotSourceItem {
  name: string;
  type: string;
  url?: string | null;
  domain?: string | null;
}

export type CopilotSSEEvent =
  | { event: 'status'; data: { stage?: string; model?: string; session_id?: string; message?: string } }
  | { event: 'tool_start'; data: { tool: string; label?: string; round?: number } }
  | { event: 'tool_result'; data: { tool: string; status: 'ok' | 'error' | 'timeout'; cached?: boolean; duration_ms?: number; summary?: string } }
  | { event: 'sources'; data: { sources: CopilotSourceItem[] } }
  | { event: 'token'; data: { text: string } }
  | { event: 'map_action'; data: CopilotMapAction }
  | { event: 'done'; data: { session_id: string; model?: string; answer?: string; tools_used?: string[]; tool_activity?: CopilotToolActivityItem[]; sources?: CopilotSourceItem[]; map_actions?: CopilotMapAction[]; duration_ms?: number; context_incident_id?: string | null } }
  | { event: 'error'; data: { code: string; message: string } }
  | { event: 'cancelled'; data: { reason?: string } };
