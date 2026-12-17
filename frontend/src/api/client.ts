import type {
  ActivityFeedResponse,
  AppNotification,
  AoiRecord,
  CommandCenterMapLayersResponse,
  CriticalIntelligenceResponse,
  DataAvailability,
  FeatureDetail,
  GeocodingSearchResponse,
  GeoJSONLayerResponse,
  HealthResponse,
  Incident,
  IncidentSummaryStats,
  MapConfig,
  NationalOverviewResponse,
  OperationsStatusResponse,
  SituationReportResponse,
  TimelineEvent,
} from '../types/relief360';

const API_BASE = import.meta.env.VITE_API_BASE_URL || '';

export class ApiError extends Error {
  status: number;
  errorCode?: string;

  constructor(message: string, status: number, errorCode?: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.errorCode = errorCode;
  }
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers || {}),
    },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text();
<<<<<<< HEAD
    let message =
      text ||
      (res.status >= 500
        ? 'Cannot reach the backend. Start it on port 8000, then refresh.'
        : `HTTP ${res.status}`);
=======
    let message = text || `HTTP ${res.status}`;
>>>>>>> 86141b654dd012b17c616003a3b45046332198ff
    let errorCode: string | undefined;
    if (text) {
      try {
        const parsed = JSON.parse(text) as {
          detail?: unknown;
          message?: unknown;
          error_code?: unknown;
        };
        if (typeof parsed.error_code === 'string') {
          errorCode = parsed.error_code;
        }
        if (typeof parsed.detail === 'string' && parsed.detail.trim()) {
          message = parsed.detail;
        } else if (typeof parsed.message === 'string' && parsed.message.trim()) {
          message = parsed.message;
        }
      } catch {
        // Keep plain text response
      }
    }
    throw new ApiError(message, res.status, errorCode);
  }
  return res.json() as Promise<T>;
}

export const apiClient = {
  getHealth: () => requestJson<HealthResponse>('/api/health'),
  getMapConfig: () => requestJson<MapConfig>('/api/map/config'),
  listIncidents: (params?: Record<string, string | number | boolean | undefined>) => {
    const qs = new URLSearchParams();
    if (params) {
      Object.entries(params).forEach(([k, v]) => {
        if (v !== undefined && v !== '') qs.set(k, String(v));
      });
    }
    const query = qs.toString();
    return requestJson<{ items: Incident[]; total: number; page: number; page_size: number }>(
      `/api/incidents${query ? `?${query}` : ''}`
    );
  },
  getIncident: (id: string) => requestJson<Incident>(`/api/incidents/${id}`),
  createIncident: (payload: Record<string, unknown>) =>
    requestJson<Incident>('/api/incidents', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getIncidentSummary: (id: string) =>
    requestJson<IncidentSummaryStats>(`/api/incidents/${id}/summary`),
  getDataAvailability: (id: string) =>
    requestJson<DataAvailability>(`/api/incidents/${id}/data-availability`),
  getLayer: (id: string, layer: string, bbox?: string) =>
    requestJson<GeoJSONLayerResponse>(
      `/api/incidents/${id}/layers/${layer}${bbox ? `?bbox=${encodeURIComponent(bbox)}` : ''}`
    ),
  getFeatureDetail: (id: string, featureType: string, featureId: string) =>
    requestJson<FeatureDetail>(`/api/incidents/${id}/features/${featureType}/${featureId}`),
  listAois: (id: string) => requestJson<AoiRecord[]>(`/api/incidents/${id}/aois`),
  createAoi: (id: string, name: string, geometry: unknown) =>
    requestJson<AoiRecord>(`/api/incidents/${id}/aois`, {
      method: 'POST',
      body: JSON.stringify({ name, geometry }),
    }),
  getTimeline: (id: string) => requestJson<TimelineEvent[]>(`/api/incidents/${id}/timeline`),
  getNotifications: (id: string) =>
    requestJson<AppNotification[]>(`/api/incidents/${id}/notifications`),
  markNotificationRead: (notificationId: string) =>
    requestJson<AppNotification>(`/api/incidents/notifications/${notificationId}/read`, {
      method: 'POST',
    }),
  ingestOsm: (id: string) =>
    requestJson<{ status: string; attribution?: string; error?: string; roads_added: number; assets_added: number; settlements_added: number }>(
      `/api/incidents/${id}/osm/ingest`,
      { method: 'POST' }
    ),
  recomputeImpact: (id: string) =>
    requestJson<Record<string, unknown>>(`/api/incidents/${id}/impact/recompute`, {
      method: 'POST',
    }),
  getImpactSummary: (id: string) =>
    requestJson<Record<string, any>>(`/api/incidents/${id}/impact/summary`),
  getImpactAssets: (id: string, assetType?: string, exposureStatus?: string) => {
    const qs = new URLSearchParams();
    if (assetType) qs.set('asset_type', assetType);
    if (exposureStatus) qs.set('exposure_status', exposureStatus);
    const q = qs.toString();
    return requestJson<Array<Record<string, any>>>(`/api/incidents/${id}/impact/assets${q ? `?${q}` : ''}`);
  },
  getImpactSettlements: (id: string) =>
    requestJson<Array<Record<string, any>>>(`/api/incidents/${id}/impact/settlements`),
  getConnectivity: (id: string) =>
    requestJson<Record<string, any>>(`/api/incidents/${id}/connectivity`),
  recomputeConnectivity: (id: string) =>
    requestJson<Record<string, any>>(`/api/incidents/${id}/connectivity/recompute`, { method: 'POST' }),
  listRoutes: (id: string) =>
    requestJson<Array<Record<string, any>>>(`/api/incidents/${id}/routes`),
  computeRoute: (id: string, originSettlementId: string, destSettlementId: string) =>
    requestJson<Record<string, any>>(`/api/incidents/${id}/routes/compute`, {
      method: 'POST',
      body: JSON.stringify({
        origin_settlement_id: originSettlementId,
        dest_settlement_id: destSettlementId,
      }),
    }),
  listPriorities: (id: string) =>
    requestJson<Array<Record<string, any>>>(`/api/incidents/${id}/priority`),
  computePriorities: (id: string, weights?: Record<string, number>) =>
    requestJson<Array<Record<string, any>>>(`/api/incidents/${id}/priority/compute`, {
      method: 'POST',
      body: JSON.stringify({ weights }),
    }),
  listResources: (id: string) =>
    requestJson<Array<Record<string, any>>>(`/api/incidents/${id}/resources`),
  getResourceRecommendations: (id: string) =>
    requestJson<Record<string, any>>(`/api/incidents/${id}/resources/recommendations`),
  listTeams: (id: string) =>
    requestJson<Array<Record<string, any>>>(`/api/incidents/${id}/teams`),
  listMissions: (id: string) =>
    requestJson<Array<Record<string, any>>>(`/api/incidents/${id}/missions`),
  listFieldReports: (id: string) =>
    requestJson<Array<Record<string, any>>>(`/api/incidents/${id}/field-reports`),
  submitFieldReport: (id: string, payload: Record<string, unknown>) =>
    requestJson<Record<string, any>>(`/api/incidents/${id}/field-reports`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  searchPlaces: (
    q: string,
    limit = 6,
    context?: {
      state?: string | null;
      district?: string | null;
      lat?: number | null;
      lon?: number | null;
    }
  ) => {
    const qs = new URLSearchParams({
      q,
      country_codes: 'in',
      limit: String(limit),
    });
    if (context?.state) qs.set('context_state', context.state);
    if (context?.district) qs.set('context_district', context.district);
    if (context?.lat !== undefined && context?.lat !== null)
      qs.set('context_lat', String(context.lat));
    if (context?.lon !== undefined && context?.lon !== null)
      qs.set('context_lon', String(context.lon));
    return requestJson<GeocodingSearchResponse>(`/api/geocoding/search?${qs.toString()}`);
  },
  getCommandCenterOverview: (params?: { include_demo?: boolean; incident_id?: string }) => {
    const qs = new URLSearchParams();
    if (params?.include_demo !== undefined) qs.set('include_demo', String(params.include_demo));
    if (params?.incident_id) qs.set('incident_id', params.incident_id);
    const q = qs.toString();
    return requestJson<NationalOverviewResponse>(`/api/command-center/overview${q ? `?${q}` : ''}`);
  },
  getCommandCenterMapLayers: (params?: {
    include_demo?: boolean;
    hazard?: string;
    severity?: string;
    state?: string;
    q?: string;
  }) => {
    const qs = new URLSearchParams();
    if (params?.include_demo !== undefined) qs.set('include_demo', String(params.include_demo));
    if (params?.hazard) qs.set('hazard', params.hazard);
    if (params?.severity) qs.set('severity', params.severity);
    if (params?.state) qs.set('state', params.state);
    if (params?.q) qs.set('q', params.q);
    const q = qs.toString();
    return requestJson<CommandCenterMapLayersResponse>(
      `/api/command-center/map-layers${q ? `?${q}` : ''}`
    );
  },
  getCriticalIntelligence: (params?: { include_demo?: boolean; incident_id?: string }) => {
    const qs = new URLSearchParams();
    if (params?.include_demo !== undefined) qs.set('include_demo', String(params.include_demo));
    if (params?.incident_id) qs.set('incident_id', params.incident_id);
    const q = qs.toString();
    return requestJson<CriticalIntelligenceResponse>(
      `/api/command-center/intelligence${q ? `?${q}` : ''}`
    );
  },
  getCommandCenterActivity: (params?: {
    include_demo?: boolean;
    incident_id?: string;
    limit?: number;
  }) => {
    const qs = new URLSearchParams();
    if (params?.include_demo !== undefined) qs.set('include_demo', String(params.include_demo));
    if (params?.incident_id) qs.set('incident_id', params.incident_id);
    if (params?.limit) qs.set('limit', String(params.limit));
    const q = qs.toString();
    return requestJson<ActivityFeedResponse>(
      `/api/command-center/activity${q ? `?${q}` : ''}`
    );
  },
  getOperationsStatus: (params?: { include_demo?: boolean; incident_id?: string }) => {
    const qs = new URLSearchParams();
    if (params?.include_demo !== undefined) qs.set('include_demo', String(params.include_demo));
    if (params?.incident_id) qs.set('incident_id', params.incident_id);
    const q = qs.toString();
    return requestJson<OperationsStatusResponse>(
      `/api/command-center/operations-status${q ? `?${q}` : ''}`
    );
  },
  getSituationReport: (params?: { include_demo?: boolean; incident_id?: string }) => {
    const qs = new URLSearchParams();
    if (params?.include_demo !== undefined) qs.set('include_demo', String(params.include_demo));
    if (params?.incident_id) qs.set('incident_id', params.incident_id);
    const q = qs.toString();
    return requestJson<SituationReportResponse>(
      `/api/command-center/situation-report${q ? `?${q}` : ''}`
    );
  },
  generateSituationReport: (payload: { include_demo?: boolean; incident_id?: string }) =>
    requestJson<SituationReportResponse>('/api/command-center/situation-report/generate', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  reviewSituationReport: (reportId: string, reviewedBy: string) =>
    requestJson<SituationReportResponse>(`/api/command-center/situation-report/${reportId}/review`, {
      method: 'POST',
      body: JSON.stringify({ reviewed_by: reviewedBy }),
    }),
  getCommandCenterWsUrl: (params?: { include_demo?: boolean; incident_id?: string }) => {
    const qs = new URLSearchParams();
    if (params?.include_demo !== undefined) qs.set('include_demo', String(params.include_demo));
    if (params?.incident_id) qs.set('incident_id', params.incident_id);
    const q = qs.toString();
    const path = `/api/command-center/ws${q ? `?${q}` : ''}`;
    if (API_BASE && /^https?:\/\//i.test(API_BASE)) {
      return API_BASE.replace(/^http/i, 'ws').replace(/\/$/, '') + path;
    }
    if (typeof window !== 'undefined' && window.location) {
      const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      return `${proto}//${window.location.host}${path}`;
    }
    return `ws://localhost:8000${path}`;
  },
  updateIncident: (id: string, payload: Record<string, unknown>) =>
    requestJson<Incident>(`/api/incidents/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteIncident: (id: string) =>
    requestJson<{ deleted: boolean; incident_id: string }>(`/api/incidents/${id}`, {
      method: 'DELETE',
    }),
  getImpactExportUrl: (id: string) => `${API_BASE}/api/incidents/${id}/impact/export`,
  listSavedIncidents: () =>
    requestJson<{ incident_ids: string[] }>('/api/saved-incidents'),
  toggleSavedIncident: (incidentId: string) =>
    requestJson<Record<string, unknown>>(`/api/saved-incidents/${incidentId}/toggle`, {
      method: 'POST',
    }),
  updateTeam: (incidentId: string, teamId: string, payload: Record<string, unknown>) =>
    requestJson<Record<string, any>>(`/api/incidents/${incidentId}/teams/${teamId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  updateMission: (incidentId: string, missionId: string, payload: Record<string, unknown>) =>
    requestJson<Record<string, any>>(`/api/incidents/${incidentId}/missions/${missionId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  updateFieldReport: (incidentId: string, reportId: string, payload: Record<string, unknown>) =>
    requestJson<Record<string, any>>(`/api/incidents/${incidentId}/field-reports/${reportId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  allocateResource: (incidentId: string, payload: Record<string, unknown>) =>
    requestJson<Record<string, any>>(`/api/incidents/${incidentId}/resources/allocate`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getSatelliteStatus: () => requestJson<Record<string, any>>('/api/satellite/status'),
  discoverSentinel1: (payload: Record<string, unknown>) =>
    requestJson<Record<string, any>>('/api/satellite/discover/sentinel1', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  discoverIncidentSentinel1: (id: string, startDate?: string, endDate?: string, limit = 10) => {
    const qs = new URLSearchParams({ limit: String(limit) });
    if (startDate) qs.set('start_date', startDate);
    if (endDate) qs.set('end_date', endDate);
    return requestJson<Record<string, any>>(`/api/satellite/discover/sentinel1/incident/${id}?${qs.toString()}`);
  },
  listIncidentScenes: (id: string) =>
    requestJson<Array<Record<string, any>>>(`/api/satellite/incidents/${id}/scenes`),
  discoverAndSaveScenes: (id: string, payload: Record<string, unknown>) =>
    requestJson<Record<string, any>>(`/api/satellite/incidents/${id}/scenes/discover`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  analyzeFlood: (id: string, payload: Record<string, unknown>) =>
    requestJson<Record<string, any>>(`/api/satellite/incidents/${id}/analyze`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getFloodProgression: (id: string) =>
    requestJson<Record<string, any>>(`/api/incidents/${id}/flood/progression`),
  listReports: (id: string) =>
    requestJson<Array<Record<string, any>>>(`/api/incidents/${id}/reports`),
  generateReport: (id: string, payload?: Record<string, unknown>) =>
    requestJson<Record<string, any>>(`/api/incidents/${id}/reports/generate`, {
      method: 'POST',
      body: JSON.stringify(payload || {}),
    }),
  reviewReport: (id: string, reportId: string, reviewedBy: string) =>
    requestJson<Record<string, any>>(`/api/incidents/${id}/reports/${reportId}/review`, {
      method: 'POST',
      body: JSON.stringify({ reviewed_by: reviewedBy }),
    }),
  getReportPdfUrl: (id: string, reportId: string) =>
    `${API_BASE}/api/incidents/${id}/reports/${reportId}/pdf`,
  listVulnerability: (incidentId?: string) =>
    requestJson<Array<Record<string, any>>>(
      incidentId ? `/api/incidents/${incidentId}/vulnerability` : '/api/preparedness/vulnerability'
    ),
  computeVulnerability: (incidentId: string) =>
    requestJson<Record<string, any>>(`/api/incidents/${incidentId}/vulnerability/compute`, {
      method: 'POST',
    }),
  getWatchSources: () => requestJson<Record<string, any>>('/api/watch/sources'),
  getWatchAlerts: (params?: Record<string, string | number | undefined>) => {
    const qs = new URLSearchParams();
    if (params) {
      Object.entries(params).forEach(([k, v]) => {
        if (v !== undefined && v !== '') qs.set(k, String(v));
      });
    }
    const q = qs.toString();
    return requestJson<Record<string, any>>(`/api/watch/alerts${q ? `?${q}` : ''}`);
  },
  getWatchNews: () => requestJson<Record<string, any>>('/api/watch/news'),
  syncWatch: (provider?: string) =>
    requestJson<Record<string, any>>(
      `/api/watch/sync${provider ? `?provider=${encodeURIComponent(provider)}` : ''}`,
      { method: 'POST' }
    ),
  createTeam: (incidentId: string, payload: Record<string, unknown>) =>
    requestJson<Record<string, unknown>>(`/api/incidents/${incidentId}/teams`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  createMission: (incidentId: string, payload: Record<string, unknown>) =>
    requestJson<Record<string, unknown>>(`/api/incidents/${incidentId}/missions`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  createResource: (incidentId: string, payload: Record<string, unknown>) =>
    requestJson<Record<string, unknown>>(`/api/incidents/${incidentId}/resources`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  downloadScene: (incidentId: string, sceneId: string) =>
    requestJson<Record<string, unknown>>(
      `/api/satellite/incidents/${incidentId}/scenes/${sceneId}/download`,
      { method: 'POST' }
    ),
  listValidationRuns: (incidentId: string) =>
    requestJson<Array<Record<string, unknown>>>(
      `/api/satellite/incidents/${incidentId}/validation`
    ),
  createValidationRun: (incidentId: string, payload: Record<string, unknown>) =>
    requestJson<Record<string, unknown>>(
      `/api/satellite/incidents/${incidentId}/validation`,
      {
        method: 'POST',
        body: JSON.stringify(payload),
      }
    ),
  seedHistoricalArchive: () =>
    requestJson<Record<string, unknown>>('/api/archive/seed-historical', { method: 'POST' }),
  ingestUsgsArchive: (minMagnitude = 4.5) =>
    requestJson<Record<string, unknown>>(
      `/api/archive/ingest/usgs?min_magnitude=${encodeURIComponent(String(minMagnitude))}`,
      { method: 'POST' }
    ),
  getCopilotStatus: () =>
    requestJson<import('../types/relief360').CopilotStatusResponse>('/api/copilot/status'),
  queryCopilot: (question: string, incidentId?: string, conversationId?: string) =>
    requestJson<import('../types/relief360').CopilotResponse>('/api/copilot/query', {
      method: 'POST',
      body: JSON.stringify({
        question,
        incident_id: incidentId,
        conversation_id: conversationId,
      }),
    }),
  listCopilotTools: () =>
    requestJson<{ tools: import('../types/relief360').CopilotToolMeta[] }>('/api/copilot/tools'),
  invokeCopilotTool: (toolName: string, incidentId?: string, params?: Record<string, unknown>) =>
    requestJson<Record<string, any>>(`/api/copilot/tools/${toolName}`, {
      method: 'POST',
      body: JSON.stringify({ incident_id: incidentId, params: params || {} }),
    }),
  listCopilotConversations: (limit = 30) =>
    requestJson<{ conversations: import('../types/relief360').CopilotConversationSummary[] }>(
      `/api/copilot/conversations?limit=${limit}`
    ),
  createCopilotConversation: (title?: string, incidentId?: string) =>
    requestJson<import('../types/relief360').CopilotConversationSummary>(
      '/api/copilot/conversations',
      {
        method: 'POST',
        body: JSON.stringify({ title, incident_id: incidentId }),
      }
    ),
  getCopilotConversation: (conversationId: string) =>
    requestJson<import('../types/relief360').CopilotConversationDetail>(
      `/api/copilot/conversations/${conversationId}`
    ),
  deleteCopilotConversation: (conversationId: string) =>
    requestJson<{ status: string; conversation_id: string }>(
      `/api/copilot/conversations/${conversationId}`,
      { method: 'DELETE' }
    ),
  listCopilotActions: (incidentId?: string) =>
    requestJson<{ actions: import('../types/relief360').CopilotActionProposal[] }>(
      `/api/copilot/actions${incidentId ? `?incident_id=${encodeURIComponent(incidentId)}` : ''}`
    ),
  approveCopilotAction: (proposalId: string, note?: string) =>
    requestJson<import('../types/relief360').CopilotActionProposal>(
      `/api/copilot/actions/${proposalId}/approve`,
      {
        method: 'POST',
        body: JSON.stringify({ note }),
      }
    ),
  rejectCopilotAction: (proposalId: string, note?: string) =>
    requestJson<import('../types/relief360').CopilotActionProposal>(
      `/api/copilot/actions/${proposalId}/reject`,
      {
        method: 'POST',
        body: JSON.stringify({ note }),
      }
    ),
  getCopilotMonitoring: (incidentId?: string) =>
    requestJson<import('../types/relief360').CopilotMonitoringDigest>(
      `/api/copilot/monitoring${incidentId ? `?incident_id=${encodeURIComponent(incidentId)}` : ''}`
    ),
  getCopilotPredictiveRisk: (incidentId: string) =>
    requestJson<import('../types/relief360').PredictiveRiskResponse>(
      `/api/copilot/predictive-risk?incident_id=${encodeURIComponent(incidentId)}`
    ),
  getCopilotRescuePlan: (incidentId: string, settlementId?: string) =>
    requestJson<Record<string, any>>(
      `/api/copilot/rescue-plan?incident_id=${encodeURIComponent(incidentId)}${
        settlementId ? `&settlement_id=${encodeURIComponent(settlementId)}` : ''
      }`
    ),
  analyzeCopilotFieldReport: (payload: {
    incident_id: string;
    raw_text: string;
    reporter_name?: string;
    lat?: number;
    lon?: number;
    submit?: boolean;
  }) =>
    requestJson<import('../types/relief360').FieldReportAnalyzeResponse>(
      '/api/copilot/field-report/analyze',
      {
        method: 'POST',
        body: JSON.stringify(payload),
      }
    ),
  listCopilotKnowledge: (q?: string) =>
    requestJson<Record<string, any>>(`/api/copilot/knowledge${q ? `?q=${encodeURIComponent(q)}` : ''}`),
  getIncidentWebSocketUrl: (incidentId?: string) => {
    const base = API_BASE || window.location.origin;
    const wsBase = base.replace(/^http/, 'ws');
    return incidentId ? `${wsBase}/api/ws/incidents/${incidentId}` : `${wsBase}/api/ws/incidents`;
  },
};
