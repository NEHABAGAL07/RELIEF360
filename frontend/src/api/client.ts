import type {
  AppNotification,
  AoiRecord,
  DataAvailability,
  FeatureDetail,
  GeoJSONLayerResponse,
  HealthResponse,
  Incident,
  IncidentSummaryStats,
  MapConfig,
  TimelineEvent,
} from '../types/relief360';

const API_BASE = import.meta.env.VITE_API_BASE_URL || '';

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
    throw new Error(
      text || (res.status >= 500 ? 'Cannot reach the backend. Start it on port 8000, then refresh.' : `HTTP ${res.status}`)
    );
  }
  return res.json() as Promise<T>;
}

export const apiClient = {
  getHealth: () => requestJson<HealthResponse>('/api/health'),
  getMapConfig: () => requestJson<MapConfig>('/api/map/config'),
  listIncidents: (params?: Record<string, string | number | undefined>) => {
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
};
