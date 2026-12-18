import type {
  AppNotification,
  AoiRecord,
  DataAvailability,
  FeatureDetail,
  GeocodingSearchResponse,
  GeoJSONLayerResponse,
  HealthResponse,
  Incident,
  IncidentSummaryStats,
  MapConfig,
  TimelineEvent,
} from '../types/relief360';
import { API_BASE, requestJson } from './http';

export const incidentsApi = {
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
  updateIncident: (id: string, payload: Record<string, unknown>) =>
    requestJson<Incident>(`/api/incidents/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteIncident: (id: string) =>
    requestJson<{ deleted: boolean; incident_id: string }>(`/api/incidents/${id}`, {
      method: 'DELETE',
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
    requestJson<{
      status: string;
      attribution?: string;
      error?: string;
      roads_added: number;
      assets_added: number;
      settlements_added: number;
    }>(`/api/incidents/${id}/osm/ingest`, { method: 'POST' }),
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
    return requestJson<Array<Record<string, any>>>(
      `/api/incidents/${id}/impact/assets${q ? `?${q}` : ''}`
    );
  },
  getImpactSettlements: (id: string) =>
    requestJson<Array<Record<string, any>>>(`/api/incidents/${id}/impact/settlements`),
  getImpactExportUrl: (id: string) => `${API_BASE}/api/incidents/${id}/impact/export`,
  listSavedIncidents: () => requestJson<{ incident_ids: string[] }>('/api/saved-incidents'),
  toggleSavedIncident: (incidentId: string) =>
    requestJson<Record<string, unknown>>(`/api/saved-incidents/${incidentId}/toggle`, {
      method: 'POST',
    }),
  searchPlaces: (
    q: string,
    limit = 6,
    context?: {
      state?: string | null;
      district?: string | null;
      lat?: number | null;
      lon?: number | null;
      countryCodes?: string | null;
    }
  ) => {
    const qs = new URLSearchParams({
      q,
      limit: String(limit),
    });
    if (context?.countryCodes) qs.set('country_codes', context.countryCodes);
    if (context?.state) qs.set('context_state', context.state);
    if (context?.district) qs.set('context_district', context.district);
    if (context?.lat !== undefined && context?.lat !== null)
      qs.set('context_lat', String(context.lat));
    if (context?.lon !== undefined && context?.lon !== null)
      qs.set('context_lon', String(context.lon));
    return requestJson<GeocodingSearchResponse>(`/api/geocoding/search?${qs.toString()}`);
  },
  getIncidentWebSocketUrl: (incidentId?: string) => {
    const base = API_BASE || window.location.origin;
    const wsBase = base.replace(/^http/, 'ws');
    return incidentId ? `${wsBase}/api/ws/incidents/${incidentId}` : `${wsBase}/api/ws/incidents`;
  },
};
