import type {
  CopilotActionProposal,
  CopilotConversationDetail,
  CopilotConversationSummary,
  CopilotMonitoringDigest,
  CopilotResponse,
  CopilotStatusResponse,
  CopilotToolMeta,
  FieldReportAnalyzeResponse,
  PredictiveRiskResponse,
} from '../types/relief360';
import { requestJson } from './http';

export const copilotV1Api = {
  getCopilotStatus: () => requestJson<CopilotStatusResponse>('/api/copilot/status'),
  queryCopilot: (question: string, incidentId?: string, conversationId?: string) =>
    requestJson<CopilotResponse>('/api/copilot/query', {
      method: 'POST',
      body: JSON.stringify({
        question,
        incident_id: incidentId,
        conversation_id: conversationId,
      }),
    }),
  listCopilotTools: () => requestJson<{ tools: CopilotToolMeta[] }>('/api/copilot/tools'),
  invokeCopilotTool: (toolName: string, incidentId?: string, params?: Record<string, unknown>) =>
    requestJson<Record<string, any>>(`/api/copilot/tools/${toolName}`, {
      method: 'POST',
      body: JSON.stringify({ incident_id: incidentId, params: params || {} }),
    }),
  listCopilotConversations: (limit = 30) =>
    requestJson<{ conversations: CopilotConversationSummary[] }>(
      `/api/copilot/conversations?limit=${limit}`
    ),
  createCopilotConversation: (title?: string, incidentId?: string) =>
    requestJson<CopilotConversationSummary>('/api/copilot/conversations', {
      method: 'POST',
      body: JSON.stringify({ title, incident_id: incidentId }),
    }),
  getCopilotConversation: (conversationId: string) =>
    requestJson<CopilotConversationDetail>(`/api/copilot/conversations/${conversationId}`),
  deleteCopilotConversation: (conversationId: string) =>
    requestJson<{ status: string; conversation_id: string }>(
      `/api/copilot/conversations/${conversationId}`,
      { method: 'DELETE' }
    ),
  listCopilotActions: (incidentId?: string) =>
    requestJson<{ actions: CopilotActionProposal[] }>(
      `/api/copilot/actions${incidentId ? `?incident_id=${encodeURIComponent(incidentId)}` : ''}`
    ),
  approveCopilotAction: (proposalId: string, note?: string) =>
    requestJson<CopilotActionProposal>(`/api/copilot/actions/${proposalId}/approve`, {
      method: 'POST',
      body: JSON.stringify({ note }),
    }),
  rejectCopilotAction: (proposalId: string, note?: string) =>
    requestJson<CopilotActionProposal>(`/api/copilot/actions/${proposalId}/reject`, {
      method: 'POST',
      body: JSON.stringify({ note }),
    }),
  getCopilotMonitoring: (incidentId?: string) =>
    requestJson<CopilotMonitoringDigest>(
      `/api/copilot/monitoring${incidentId ? `?incident_id=${encodeURIComponent(incidentId)}` : ''}`
    ),
  getCopilotPredictiveRisk: (incidentId: string) =>
    requestJson<PredictiveRiskResponse>(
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
    requestJson<FieldReportAnalyzeResponse>('/api/copilot/field-report/analyze', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  listCopilotKnowledge: (q?: string) =>
    requestJson<Record<string, any>>(
      `/api/copilot/knowledge${q ? `?q=${encodeURIComponent(q)}` : ''}`
    ),
};
