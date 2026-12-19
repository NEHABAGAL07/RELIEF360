import { useCallback, useEffect, useState } from 'react';
import { apiClient } from '../../../api/client';
import type {
  CopilotActionProposal,
  CopilotConversationSummary,
  CopilotMonitoringDigest,
  CopilotStatusResponse,
  FieldReportAnalyzeResponse,
  Incident,
  PredictiveRiskResponse,
} from '../../../types/relief360';
import { getCopilotV2Status } from '../copilotApi';
import type { LegacyChatEntry } from './LegacyChatEntryCard';

export function useLegacyCopilotState(
  activeIncident: Incident | null,
  selectIncident: (id: string) => void
) {
  const [sarthiV2Available, setSarthiV2Available] = useState(false);
  const [status, setStatus] = useState<CopilotStatusResponse | null>(null);
  const [question, setQuestion] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [conversations, setConversations] = useState<CopilotConversationSummary[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string | undefined>(undefined);
  const [entries, setEntries] = useState<LegacyChatEntry[]>([]);

  const [actionsQueue, setActionsQueue] = useState<CopilotActionProposal[]>([]);
  const [actionBusyId, setActionBusyId] = useState<string | null>(null);
  const [actionNotice, setActionNotice] = useState<string | null>(null);

  const [kbQuery, setKbQuery] = useState('');
  const [kbDocs, setKbDocs] = useState<Array<Record<string, any>>>([]);
  const [kbChunks, setKbChunks] = useState<Array<Record<string, any>>>([]);
  const [kbLoading, setKbLoading] = useState(false);

  const [monitoring, setMonitoring] = useState<CopilotMonitoringDigest | null>(null);
  const [riskData, setRiskData] = useState<PredictiveRiskResponse | null>(null);

  const [intakeText, setIntakeText] = useState('');
  const [intakeReporter, setIntakeReporter] = useState('');
  const [intakeResult, setIntakeResult] = useState<FieldReportAnalyzeResponse | null>(null);
  const [intakeBusy, setIntakeBusy] = useState(false);
  const [pendingDeleteConvId, setPendingDeleteConvId] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const ctrl = new AbortController();
    getCopilotV2Status(ctrl.signal)
      .then(() => {
        if (active) setSarthiV2Available(true);
      })
      .catch(() => {
        if (active) {
          setSarthiV2Available(false);
          void apiClient
            .getCopilotStatus()
            .then((res) => {
              if (active) setStatus(res);
            })
            .catch(() => {});
        }
      });
    return () => {
      active = false;
      ctrl.abort();
    };
  }, []);

  const loadKnowledge = useCallback(async (q?: string) => {
    setKbLoading(true);
    try {
      const res = await apiClient.listCopilotKnowledge(q?.trim() || undefined);
      if (Array.isArray(res.documents)) {
        setKbDocs(res.documents);
        setKbChunks([]);
      } else {
        setKbChunks(Array.isArray(res.matched_chunks) ? res.matched_chunks : []);
      }
    } catch {
      setKbDocs([]);
      setKbChunks([]);
    } finally {
      setKbLoading(false);
    }
  }, []);

  const loadSidebarTelemetry = useCallback(async () => {
    try {
      const [convRes, actRes, monRes] = await Promise.all([
        apiClient.listCopilotConversations(25).catch(() => ({ conversations: [] })),
        apiClient.listCopilotActions(activeIncident?.id).catch(() => ({ actions: [] })),
        apiClient.getCopilotMonitoring(activeIncident?.id).catch(() => null),
      ]);
      setConversations(convRes.conversations || []);
      setActionsQueue(actRes.actions || []);
      setMonitoring(monRes);
      if (activeIncident) {
        const rk = await apiClient.getCopilotPredictiveRisk(activeIncident.id).catch(() => null);
        setRiskData(rk);
      } else {
        setRiskData(null);
      }
    } catch {
      // Auxiliary panels degrade cleanly without crashing primary workflow
    }
  }, [activeIncident]);

  useEffect(() => {
    void loadKnowledge();
    void loadSidebarTelemetry();
  }, [loadKnowledge, loadSidebarTelemetry]);

  const handleNewConversation = () => {
    setActiveConversationId(undefined);
    setEntries([]);
    setError(null);
    setActionNotice(null);
  };

  const handleLoadConversation = async (convId: string) => {
    setLoading(true);
    setError(null);
    try {
      const detail = await apiClient.getCopilotConversation(convId);
      setActiveConversationId(detail.id);
      if (detail.incident_id) {
        selectIncident(detail.incident_id);
      }
      const paired: LegacyChatEntry[] = [];
      let lastQuestion = '';
      for (const m of detail.messages) {
        if (m.role === 'user') {
          lastQuestion = m.content;
        } else if (m.role === 'assistant') {
          const meta = m.metadata || {};
          paired.push({
            id: m.id,
            question: lastQuestion || 'Operational Query',
            response: {
              status: 'ok',
              mode: String(meta.mode || 'grounded_deterministic'),
              conversation_id: detail.id,
              incident_id: (meta.incident_id as string) || detail.incident_id || undefined,
              active_settlement: (meta.active_settlement as any) || undefined,
              answer: m.content,
              verified_facts: (meta.verified_facts as string[]) || [],
              estimates: (meta.estimates as string[]) || [],
              unavailable_information: (meta.unavailable_information as string[]) || [],
              sources: (meta.sources as any[]) || [],
              tool_calls: m.tool_calls || [],
              workspace_actions: (meta.workspace_actions as any[]) || [],
              proposed_actions: (meta.proposed_actions as any[]) || [],
              llm: status || {
                provider: 'none',
                model: null,
                configured: false,
                supported_providers: [],
                fallback_mode: 'grounded_deterministic',
              },
              timestamp: m.created_at,
            },
          });
        }
      }
      setEntries(paired.reverse());
      if (detail.proposals?.length) {
        setActionsQueue(detail.proposals);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load conversation.');
    } finally {
      setLoading(false);
    }
  };

  const handleDeleteConversation = async (convId: string) => {
    try {
      await apiClient.deleteCopilotConversation(convId);
      if (activeConversationId === convId) {
        handleNewConversation();
      }
      await loadSidebarTelemetry();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to delete session.');
    }
  };

  const submitQuestion = async (prompt: string) => {
    const trimmed = prompt.trim();
    if (!trimmed) return;
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.queryCopilot(
        trimmed,
        activeIncident?.id,
        activeConversationId
      );
      if (res.conversation_id) {
        setActiveConversationId(res.conversation_id);
      }
      setEntries((prev) => [{ id: `${Date.now()}`, question: trimmed, response: res }, ...prev]);
      setQuestion('');
      if (res.proposed_actions && res.proposed_actions.length > 0) {
        setActionsQueue((prev) => {
          const ids = new Set(res.proposed_actions!.map((a) => a.id));
          return [...res.proposed_actions!, ...prev.filter((p) => !ids.has(p.id))];
        });
      }
      void loadSidebarTelemetry();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to query Copilot.');
    } finally {
      setLoading(false);
    }
  };

  const handleActionDecision = async (proposalId: string, approve: boolean) => {
    setActionBusyId(proposalId);
    setActionNotice(null);
    try {
      const updated = approve
        ? await apiClient.approveCopilotAction(proposalId, 'Approved in RELIEF360 Copilot')
        : await apiClient.rejectCopilotAction(proposalId, 'Rejected by operator');
      setActionsQueue((prev) => prev.map((a) => (a.id === proposalId ? updated : a)));
      setEntries((prev) =>
        prev.map((e) => ({
          ...e,
          response: {
            ...e.response,
            proposed_actions: e.response.proposed_actions?.map((a) =>
              a.id === proposalId ? updated : a
            ),
          },
        }))
      );
      setActionNotice(
        approve
          ? `Action executed (${updated.action_type}): status=${updated.status}.`
          : `Action rejected: ${updated.title}.`
      );
    } catch (err) {
      setActionNotice(err instanceof Error ? err.message : 'Action decision failed.');
    } finally {
      setActionBusyId(null);
    }
  };

  const handleAnalyzeFieldReport = async (submitReport: boolean) => {
    if (!activeIncident || !intakeText.trim()) return;
    setIntakeBusy(true);
    try {
      const res = await apiClient.analyzeCopilotFieldReport({
        incident_id: activeIncident.id,
        raw_text: intakeText.trim(),
        reporter_name: intakeReporter.trim() || undefined,
        submit: submitReport,
      });
      setIntakeResult(res);
      if (submitReport) {
        void loadSidebarTelemetry();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Field report analysis failed.');
    } finally {
      setIntakeBusy(false);
    }
  };

  return {
    sarthiV2Available,
    status,
    question,
    setQuestion,
    loading,
    error,
    conversations,
    activeConversationId,
    entries,
    actionsQueue,
    actionBusyId,
    actionNotice,
    kbQuery,
    setKbQuery,
    kbDocs,
    kbChunks,
    kbLoading,
    monitoring,
    riskData,
    intakeText,
    setIntakeText,
    intakeReporter,
    setIntakeReporter,
    intakeResult,
    intakeBusy,
    pendingDeleteConvId,
    setPendingDeleteConvId,
    loadKnowledge,
    handleNewConversation,
    handleLoadConversation,
    handleDeleteConversation,
    submitQuestion,
    handleActionDecision,
    handleAnalyzeFieldReport,
  };
}
