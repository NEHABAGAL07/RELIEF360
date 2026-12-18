import type {
  ActivityFeedResponse,
  CommandCenterMapLayersResponse,
  CriticalIntelligenceResponse,
  NationalOverviewResponse,
  OperationsStatusResponse,
  SituationReportResponse,
} from '../types/relief360';
import { API_BASE, requestJson } from './http';

export const commandCenterApi = {
  getCommandCenterOverview: (params?: { include_demo?: boolean; incident_id?: string }) => {
    const qs = new URLSearchParams();
    if (params?.include_demo !== undefined) qs.set('include_demo', String(params.include_demo));
    if (params?.incident_id) qs.set('incident_id', params.incident_id);
    const q = qs.toString();
    return requestJson<NationalOverviewResponse>(
      `/api/command-center/overview${q ? `?${q}` : ''}`
    );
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
    return requestJson<ActivityFeedResponse>(`/api/command-center/activity${q ? `?${q}` : ''}`);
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
    requestJson<SituationReportResponse>(
      `/api/command-center/situation-report/${reportId}/review`,
      {
        method: 'POST',
        body: JSON.stringify({ reviewed_by: reviewedBy }),
      }
    ),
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
    return `ws://127.0.0.1:8001${path}`;
  },
};
