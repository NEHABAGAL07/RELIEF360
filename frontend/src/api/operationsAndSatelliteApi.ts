import { API_BASE, requestJson } from './http';

export const operationsAndSatelliteApi = {
  getConnectivity: (id: string) => requestJson<Record<string, any>>(`/api/incidents/${id}/connectivity`),
  recomputeConnectivity: (id: string) =>
    requestJson<Record<string, any>>(`/api/incidents/${id}/connectivity/recompute`, {
      method: 'POST',
    }),
  listRoutes: (id: string) => requestJson<Array<Record<string, any>>>(`/api/incidents/${id}/routes`),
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
  createResource: (incidentId: string, payload: Record<string, unknown>) =>
    requestJson<Record<string, unknown>>(`/api/incidents/${incidentId}/resources`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  allocateResource: (incidentId: string, payload: Record<string, unknown>) =>
    requestJson<Record<string, any>>(`/api/incidents/${incidentId}/resources/allocate`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  listTeams: (id: string) => requestJson<Array<Record<string, any>>>(`/api/incidents/${id}/teams`),
  createTeam: (incidentId: string, payload: Record<string, unknown>) =>
    requestJson<Record<string, unknown>>(`/api/incidents/${incidentId}/teams`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateTeam: (incidentId: string, teamId: string, payload: Record<string, unknown>) =>
    requestJson<Record<string, any>>(`/api/incidents/${incidentId}/teams/${teamId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  listMissions: (id: string) =>
    requestJson<Array<Record<string, any>>>(`/api/incidents/${id}/missions`),
  createMission: (incidentId: string, payload: Record<string, unknown>) =>
    requestJson<Record<string, unknown>>(`/api/incidents/${incidentId}/missions`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateMission: (incidentId: string, missionId: string, payload: Record<string, unknown>) =>
    requestJson<Record<string, any>>(`/api/incidents/${incidentId}/missions/${missionId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  listFieldReports: (id: string) =>
    requestJson<Array<Record<string, any>>>(`/api/incidents/${id}/field-reports`),
  submitFieldReport: (id: string, payload: Record<string, unknown>) =>
    requestJson<Record<string, any>>(`/api/incidents/${id}/field-reports`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateFieldReport: (incidentId: string, reportId: string, payload: Record<string, unknown>) =>
    requestJson<Record<string, any>>(
      `/api/incidents/${incidentId}/field-reports/${reportId}`,
      {
        method: 'PATCH',
        body: JSON.stringify(payload),
      }
    ),
  getSatelliteStatus: () => requestJson<Record<string, any>>('/api/satellite/status'),
  discoverSentinel1: (payload: Record<string, unknown>) =>
    requestJson<Record<string, any>>('/api/satellite/discover/sentinel1', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  discoverIncidentSentinel1: (
    id: string,
    startDate?: string,
    endDate?: string,
    limit = 10
  ) => {
    const qs = new URLSearchParams({ limit: String(limit) });
    if (startDate) qs.set('start_date', startDate);
    if (endDate) qs.set('end_date', endDate);
    return requestJson<Record<string, any>>(
      `/api/satellite/discover/sentinel1/incident/${id}?${qs.toString()}`
    );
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
      incidentId
        ? `/api/incidents/${incidentId}/vulnerability`
        : '/api/preparedness/vulnerability'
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
  seedHistoricalArchive: () =>
    requestJson<Record<string, unknown>>('/api/archive/seed-historical', { method: 'POST' }),
  ingestUsgsArchive: (minMagnitude = 4.5) =>
    requestJson<Record<string, unknown>>(
      `/api/archive/ingest/usgs?min_magnitude=${encodeURIComponent(String(minMagnitude))}`,
      { method: 'POST' }
    ),
};
