import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Activity,
  AlertTriangle,
  BookOpen,
  Bot,
  CheckCircle2,
  Clock,
  FileText,
  Info,
  MapPin,
  MessageSquarePlus,
  PanelRightClose,
  PanelRightOpen,
  Radio,
  Search,
  Send,
  ShieldAlert,
  Sparkles,
  Trash2,
  Wrench,
  XCircle,
} from 'lucide-react';
import { apiClient } from '../api/client';
import { useIncident } from '../context/IncidentContext';
import { ProvenanceBadge } from '../components/StatusBadges';
import { CopilotAssistantPanel } from '../components/copilot/CopilotAssistantPanel';
import { SidebarResizeHandle } from '../components/copilot/SidebarResizeHandle';
import { getCopilotV2Status } from '../components/copilot/copilotApi';
import { useResizableSidebar } from '../components/copilot/useResizableSidebar';
import type {
  CopilotActionProposal,
  CopilotConversationSummary,
  CopilotMonitoringDigest,
  CopilotResponse,
  CopilotStatusResponse,
  FieldReportAnalyzeResponse,
  PredictiveRiskResponse,
} from '../types/relief360';

const SUGGESTED_QUESTIONS = [
  'Summarize the current disaster situation',
  'Which settlements are isolated?',
  'Which roads are currently inaccessible?',
  'Which areas have the highest verified exposure?',
  'Where should rescue resources be prioritized?',
  'What are the available alternate rescue routes?',
  'Generate a complete flood situation report',
];

interface ChatEntry {
  id: string;
  question: string;
  response: CopilotResponse;
}

export const CopilotPage: React.FC = () => {
  const {
    incidents,
    activeIncident,
    selectIncident,
    executeWorkspaceAction,
  } = useIncident();
  const navigate = useNavigate();

  const [sarthiV2Available, setSarthiV2Available] = useState(false);
  const [status, setStatus] = useState<CopilotStatusResponse | null>(null);
  const [question, setQuestion] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [conversations, setConversations] = useState<CopilotConversationSummary[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string | undefined>(undefined);
  const [entries, setEntries] = useState<ChatEntry[]>([]);

  const [actionsQueue, setActionsQueue] = useState<CopilotActionProposal[]>([]);
  const [actionBusyId, setActionBusyId] = useState<string | null>(null);
  const [actionNotice, setActionNotice] = useState<string | null>(null);

  const [rightTab, setRightTab] = useState<'knowledge' | 'actions' | 'risk' | 'intake'>('knowledge');
  const opsSidebar = useResizableSidebar({
    widthStorageKey: 'sarthi_ops_sidebar_width',
    collapsedStorageKey: 'sarthi_ops_sidebar_collapsed',
    defaultWidth: 340,
    minWidth: 240,
    maxWidth: 520,
    side: 'right',
    cssVarName: '--sarthi-sidebar-w',
  });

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
          void apiClient.getCopilotStatus().then((res) => {
            if (active) setStatus(res);
          }).catch(() => {});
        }
      });
    return () => {
      active = false;
      ctrl.abort();
    };
  }, []);
  const [kbQuery, setKbQuery] = useState('');
  const [kbDocs, setKbDocs] = useState<Array<Record<string, any>>>([]);
  const [kbChunks, setKbChunks] = useState<Array<Record<string, any>>>([]);
  const [kbLoading, setKbLoading] = useState(false);

  const [monitoring, setMonitoring] = useState<CopilotMonitoringDigest | null>(null);
  const [riskData, setRiskData] = useState<PredictiveRiskResponse | null>(null);

  // Field report intelligent intake state
  const [intakeText, setIntakeText] = useState('');
  const [intakeReporter, setIntakeReporter] = useState('');
  const [intakeResult, setIntakeResult] = useState<FieldReportAnalyzeResponse | null>(null);
  const [intakeBusy, setIntakeBusy] = useState(false);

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
      const paired: ChatEntry[] = [];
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

  const pendingCount = actionsQueue.filter((a) => a.status === 'pending_approval').length;

  return (
    <div className="flex h-full w-full flex-col overflow-hidden">
      {/* Legacy Header only shown when Sarthi v2 streaming endpoint is absent */}
      {!sarthiV2Available && (
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] bg-[var(--bg-panel)] px-4 py-2.5 text-xs">
        <div className="flex items-center gap-2">
          <Bot className="h-4 w-4 text-[var(--accent-primary)]" />
          <h1 className="text-sm font-semibold text-[var(--text-primary)]">
            RELIEF360 Operational Copilot
          </h1>
          <span className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-1.5 py-0.5 font-mono-data text-[10px] text-[var(--accent-primary)]">
            v{status?.version || '2.0'}
          </span>
          {activeIncident && (
            <ProvenanceBadge
              isDemo={activeIncident.is_demo}
              mode={activeIncident.mode}
              dataRole={activeIncident.data_role}
            />
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2 text-[11px]">
          {incidents.length > 0 && (
            <select
              aria-label="Copilot Incident Context"
              value={activeIncident?.id || ''}
              onChange={(e) => selectIncident(e.target.value)}
              className="r360-input rounded-md px-2 py-1 text-[11px]"
            >
              {incidents.map((inc) => (
                <option key={inc.id} value={inc.id}>
                  {inc.name}
                </option>
              ))}
            </select>
          )}
          <span className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 font-mono-data text-[var(--text-secondary)]">
            LLM:{' '}
            {status?.configured
              ? `${status.provider}${status.model ? ` (${status.model})` : ''}`
              : 'Deterministic Grounding'}
          </span>
          {pendingCount > 0 && (
            <button
              type="button"
              onClick={() => setRightTab('actions')}
              className="rounded-md border border-rose-400/50 bg-rose-500/15 px-2 py-1 font-semibold text-rose-600 dark:text-rose-300"
            >
              {pendingCount} Pending Approval
            </button>
          )}
        </div>
      </div>
      )}

      {/* Main Workspace */}
      <div className="flex min-h-0 flex-1 flex-col overflow-hidden lg:flex-row">
        {sarthiV2Available ? (
          <div className="flex min-h-0 min-w-0 flex-1 flex-col">
            <CopilotAssistantPanel variant="page" />
          </div>
        ) : (
        <>
        {/* Left: Conversation Sessions & Live Monitoring */}
        <aside className="hidden lg:flex lg:w-64 xl:w-72 shrink-0 flex-col border-r border-[var(--border-subtle)] bg-[var(--bg-canvas)] overflow-y-auto p-3 space-y-3 text-xs">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-[var(--text-primary)]">Sessions</span>
            <button
              type="button"
              onClick={handleNewConversation}
              className="inline-flex items-center gap-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 text-[11px] font-medium text-[var(--accent-primary)] hover:border-[var(--accent-primary)]"
            >
              <MessageSquarePlus className="h-3.5 w-3.5" />
              New Session
            </button>
          </div>

          <div className="space-y-1.5">
            {conversations.length === 0 ? (
              <div className="r360-surface rounded-md p-2.5 text-[11px] text-[var(--text-muted)]">
                Ask a question to start a multi-turn operational thread.
              </div>
            ) : (
              conversations.map((c) => {
                const isSelected = c.id === activeConversationId;
                return (
                  <div
                    key={c.id}
                    className={`flex items-center justify-between gap-1 rounded-md border px-2.5 py-1.5 text-[11px] ${
                      isSelected
                        ? 'border-[var(--accent-primary)] bg-[var(--accent-primary)]/10 text-[var(--text-primary)]'
                        : 'border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-secondary)]'
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => void handleLoadConversation(c.id)}
                      className="min-w-0 flex-1 truncate text-left font-medium"
                    >
                      {c.title}
                    </button>
                    <button
                      type="button"
                      title="Delete conversation"
                      onClick={() => void handleDeleteConversation(c.id)}
                      className="shrink-0 text-[var(--text-muted)] hover:text-rose-500"
                    >
                      <Trash2 className="h-3 w-3" />
                    </button>
                  </div>
                );
              })
            )}
          </div>

          {/* Live Monitoring Feed */}
          <div className="border-t border-[var(--border-subtle)] pt-3 space-y-2">
            <div className="flex items-center gap-1.5 font-semibold text-[var(--text-primary)]">
              <Radio className="h-3.5 w-3.5 text-amber-500" />
              <span>Monitoring Watch</span>
            </div>
            {!monitoring || monitoring.events.length === 0 ? (
              <div className="r360-surface rounded-md p-2 text-[11px] text-[var(--text-muted)]">
                No active escalations or disrupted corridors detected.
              </div>
            ) : (
              <div className="space-y-1.5">
                {monitoring.events.slice(0, 4).map((ev) => (
                  <div key={ev.id} className="r360-surface rounded-md p-2 space-y-0.5 text-[11px]">
                    <div className="flex items-center justify-between gap-1">
                      <span className="font-semibold text-[var(--text-primary)] line-clamp-1">
                        {ev.what_changed}
                      </span>
                      <span className="shrink-0 rounded bg-amber-500/15 px-1 text-[9px] uppercase text-amber-700 dark:text-amber-300">
                        {ev.severity}
                      </span>
                    </div>
                    <div className="text-[10px] text-[var(--text-muted)]">{ev.location} · {ev.source}</div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </aside>

        {/* Center: Interactive Query Stream */}
        <div className="flex min-h-0 min-w-0 flex-1 flex-col">
          <div className="border-b border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3.5 space-y-2.5">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                void submitQuestion(question);
              }}
              className="flex gap-2"
            >
              <input
                type="text"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder={
                  activeIncident
                    ? `Ask Copilot 2.0 about ${activeIncident.name} (routes, risk, teams, sitrep)...`
                    : 'Ask an operational question across active disasters...'
                }
                aria-label="Copilot question"
                className="r360-input flex-1 rounded-lg px-3 py-2 text-xs"
              />
              <button
                type="submit"
                disabled={loading || !question.trim()}
                className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--accent-primary)] px-3.5 py-2 text-xs font-medium text-white transition-opacity hover:opacity-90 disabled:opacity-50"
              >
                <Send className="h-3.5 w-3.5" />
                {loading ? 'Analyzing...' : 'Ask Copilot'}
              </button>
            </form>

            <div className="flex flex-wrap gap-1.5">
              {SUGGESTED_QUESTIONS.map((q) => (
                <button
                  key={q}
                  type="button"
                  disabled={loading}
                  onClick={() => void submitQuestion(q)}
                  className="inline-flex items-center gap-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-panel)] px-2.5 py-1 text-[11px] text-[var(--text-secondary)] transition-colors hover:border-[var(--accent-primary)] hover:text-[var(--accent-primary)] disabled:opacity-50"
                >
                  <Sparkles className="h-3 w-3 text-[var(--accent-primary)]" />
                  {q}
                </button>
              ))}
            </div>

            {error && (
              <div className="rounded-lg border border-red-300 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-500/40 dark:bg-red-950/30 dark:text-red-300">
                {error}
              </div>
            )}
            {actionNotice && (
              <div className="rounded-lg border border-emerald-300 bg-emerald-50 px-3 py-2 text-xs text-emerald-800 dark:border-emerald-500/40 dark:bg-emerald-950/30 dark:text-emerald-200">
                {actionNotice}
              </div>
            )}
          </div>

          <div className="flex-1 space-y-3 overflow-y-auto p-4 text-xs">
            {loading && (
              <div className="r360-panel space-y-2 rounded-lg p-4">
                <div className="r360-skeleton h-4 w-1/3 rounded" />
                <div className="r360-skeleton h-16 rounded" />
              </div>
            )}

            {entries.length === 0 && !loading ? (
              <div className="r360-panel rounded-lg p-5 text-center space-y-2">
                <Bot className="mx-auto h-7 w-7 text-[var(--accent-primary)]" />
                <div className="text-sm font-semibold text-[var(--text-primary)]">
                  Tool-Enabled Disaster Operations Intelligence
                </div>
                <p className="mx-auto max-w-md text-[11px] text-[var(--text-muted)]">
                  Copilot 2.0 invokes PostGIS impact, NetworkX routing, satellite discovery,
                  resource inventory, and alert feeds directly. Follow-up questions remember active
                  incidents and settlements. Critical actions always require explicit operator
                  approval.
                </p>
              </div>
            ) : (
              entries.map((item) => (
                <div key={item.id} className="r360-panel space-y-3 rounded-lg p-3.5">
                  {/* Question & Context Header */}
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] pb-2">
                    <span className="font-semibold text-[var(--text-primary)]">{item.question}</span>
                    <div className="flex flex-wrap items-center gap-1.5 text-[10px]">
                      {item.response.active_settlement && (
                        <span className="inline-flex items-center gap-1 rounded bg-sky-500/15 px-1.5 py-0.5 font-medium text-sky-700 dark:text-sky-300">
                          <MapPin className="h-3 w-3" />
                          {item.response.active_settlement.name}
                        </span>
                      )}
                      {item.response.is_demo && (
                        <span className="rounded bg-amber-500/15 px-1.5 py-0.5 text-amber-700 dark:text-amber-300">
                          DEMO DATA
                        </span>
                      )}
                      <span className="rounded border border-[var(--border-subtle)] px-1.5 py-0.5 font-mono-data text-[var(--text-muted)]">
                        {item.response.mode}
                      </span>
                      {item.response.timestamp && (
                        <span className="inline-flex items-center gap-0.5 font-mono-data text-[var(--text-muted)]">
                          <Clock className="h-2.5 w-2.5" />
                          {new Date(item.response.timestamp).toLocaleTimeString()}
                        </span>
                      )}
                    </div>
                  </div>

                  {/* Tool Execution Pills */}
                  {item.response.tool_calls && item.response.tool_calls.length > 0 && (
                    <div className="flex flex-wrap items-center gap-1">
                      <Wrench className="h-3 w-3 text-[var(--text-muted)]" />
                      {item.response.tool_calls.map((tc, tIdx) => (
                        <span
                          key={tIdx}
                          title={`${tc.source}: ${tc.summary}`}
                          className={`rounded border px-1.5 py-0.5 font-mono-data text-[10px] ${
                            tc.status === 'ok'
                              ? 'border-emerald-400/40 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300'
                              : 'border-amber-400/40 bg-amber-500/10 text-amber-700 dark:text-amber-300'
                          }`}
                        >
                          {tc.tool_name}
                        </span>
                      ))}
                    </div>
                  )}

                  {/* Main Answer */}
                  <p className="whitespace-pre-wrap leading-relaxed text-[var(--text-primary)]">
                    {item.response.answer}
                  </p>

                  {/* Workspace & Map Action Buttons */}
                  {item.response.workspace_actions && item.response.workspace_actions.length > 0 && (
                    <div className="flex flex-wrap gap-1.5 pt-1">
                      {item.response.workspace_actions.map((act, aIdx) => (
                        <button
                          key={aIdx}
                          type="button"
                          onClick={() => executeWorkspaceAction?.(act, (path) => navigate(path))}
                          className="inline-flex items-center gap-1 rounded-md border border-[var(--accent-primary)]/40 bg-[var(--accent-primary)]/10 px-2.5 py-1 text-[11px] font-medium text-[var(--accent-primary)] transition-colors hover:bg-[var(--accent-primary)]/20"
                        >
                          {act.action_type === 'open_report' ? (
                            <FileText className="h-3 w-3" />
                          ) : (
                            <MapPin className="h-3 w-3" />
                          )}
                          {act.label}
                        </button>
                      ))}
                    </div>
                  )}

                  {/* Pending Critical Action Proposals Inline Cards */}
                  {item.response.proposed_actions && item.response.proposed_actions.length > 0 && (
                    <div className="space-y-2 pt-1">
                      {item.response.proposed_actions.map((prop) => (
                        <div
                          key={prop.id}
                          className="rounded-md border border-rose-300 bg-rose-50/70 p-2.5 space-y-1.5 dark:border-rose-500/40 dark:bg-rose-950/25"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-semibold text-rose-800 dark:text-rose-200">
                              Proposed Action: {prop.title}
                            </span>
                            <span className="rounded bg-rose-600/15 px-1.5 py-0.5 font-mono-data text-[10px] uppercase text-rose-700 dark:text-rose-300">
                              {prop.status}
                            </span>
                          </div>
                          <div className="text-[11px] text-[var(--text-secondary)] space-y-0.5">
                            <div>
                              <strong>Target:</strong> {prop.target_location || 'Active Incident'} ·{' '}
                              <strong>Impact:</strong> {prop.expected_impact}
                            </div>
                            {prop.resources_involved.length > 0 && (
                              <div>
                                <strong>Resources:</strong> {prop.resources_involved.join(', ')}
                              </div>
                            )}
                            {prop.warnings.map((w, wIdx) => (
                              <div key={wIdx} className="text-amber-700 dark:text-amber-300">
                                ⚠ {w}
                              </div>
                            ))}
                          </div>
                          {prop.status === 'pending_approval' && (
                            <div className="flex items-center gap-2 pt-1">
                              <button
                                type="button"
                                disabled={actionBusyId === prop.id}
                                onClick={() => void handleActionDecision(prop.id, true)}
                                className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2.5 py-1 text-[11px] font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
                              >
                                <CheckCircle2 className="h-3 w-3" />
                                Approve & Execute
                              </button>
                              <button
                                type="button"
                                disabled={actionBusyId === prop.id}
                                onClick={() => void handleActionDecision(prop.id, false)}
                                className="inline-flex items-center gap-1 rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1 text-[11px] font-medium text-[var(--text-secondary)] hover:text-rose-600 disabled:opacity-50"
                              >
                                <XCircle className="h-3 w-3" />
                                Reject
                              </button>
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  )}

                  {/* Grounded Epistemic Separation */}
                  {item.response.verified_facts.length > 0 && (
                    <div className="rounded-md border border-emerald-300 bg-emerald-50/70 p-2.5 dark:border-emerald-500/35 dark:bg-emerald-950/20">
                      <div className="mb-1 flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider text-emerald-700 dark:text-emerald-300">
                        <CheckCircle2 className="h-3 w-3" /> Verified Facts
                      </div>
                      <ul className="list-disc space-y-0.5 pl-4 text-[11px] text-emerald-900 dark:text-emerald-200">
                        {item.response.verified_facts.map((f, idx) => (
                          <li key={idx}>{f}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {item.response.estimates.length > 0 && (
                    <div className="rounded-md border border-sky-300 bg-sky-50/70 p-2.5 dark:border-sky-500/35 dark:bg-sky-950/20">
                      <div className="mb-1 flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider text-sky-700 dark:text-sky-300">
                        <Info className="h-3 w-3" /> Model / GIS Estimates
                      </div>
                      <ul className="list-disc space-y-0.5 pl-4 text-[11px] text-sky-900 dark:text-sky-200">
                        {item.response.estimates.map((e, idx) => (
                          <li key={idx}>{e}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {item.response.unavailable_information.length > 0 && (
                    <div className="rounded-md border border-amber-300 bg-amber-50/70 p-2.5 dark:border-amber-500/35 dark:bg-amber-950/20">
                      <div className="mb-1 flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider text-amber-800 dark:text-amber-300">
                        <ShieldAlert className="h-3 w-3" /> Unavailable / Not Analyzed
                      </div>
                      <ul className="list-disc space-y-0.5 pl-4 text-[11px] text-amber-900 dark:text-amber-200">
                        {item.response.unavailable_information.map((u, idx) => (
                          <li key={idx}>{u}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {item.response.sources.length > 0 && (
                    <div className="flex flex-wrap gap-1 pt-0.5 text-[10px] text-[var(--text-muted)]">
                      <span>Sources:</span>
                      {item.response.sources.map((s, idx) => (
                        <span
                          key={idx}
                          className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-1.5 py-0.5 font-mono-data"
                        >
                          {s.name}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              ))
            )}
          </div>
        </div>
        </>
        )}

        {/* Resizable & Collapsible Right Operational Sidebar */}
        {opsSidebar.collapsed ? (
          <aside
            aria-label="Sarthi operational sidebar"
            className="flex shrink-0 items-center justify-between border-t border-[var(--border-subtle)] bg-[var(--bg-panel)] px-3 py-1.5 text-xs lg:w-10 lg:flex-col lg:justify-start lg:gap-2.5 lg:border-t-0 lg:border-l lg:px-1 lg:py-2.5"
          >
            <button
              type="button"
              onClick={opsSidebar.toggleCollapsed}
              aria-label="Expand Sarthi sidebar"
              aria-expanded={false}
              title="Expand sidebar"
              className="inline-flex items-center gap-1.5 rounded-md p-1.5 text-[var(--text-secondary)] transition-colors hover:bg-[var(--bg-hover)] hover:text-[var(--accent-primary)]"
            >
              <PanelRightOpen className="h-4 w-4 shrink-0" />
              <span className="text-[11px] font-medium lg:hidden">Expand Sidebar</span>
            </button>
            {pendingCount > 0 && (
              <span
                title={`${pendingCount} pending action(s)`}
                className="rounded-full bg-rose-500/15 px-1.5 py-0.5 font-mono-data text-[10px] font-semibold text-rose-600 dark:text-rose-300"
              >
                {pendingCount}
              </span>
            )}
          </aside>
        ) : (
        <>
        <SidebarResizeHandle
          className="hidden lg:flex"
          handleRef={opsSidebar.handleRef}
          ariaLabel="Resize Sarthi sidebar"
          valueNow={opsSidebar.width}
          valueMin={opsSidebar.minWidth}
          valueMax={opsSidebar.maxWidth}
          isDragging={opsSidebar.isDragging}
          onPointerDown={opsSidebar.handlePointerDown}
          onDoubleClick={opsSidebar.resetWidth}
          onKeyDown={opsSidebar.handleKeyDown}
        />
        <aside
          ref={opsSidebar.panelRef}
          aria-label="Sarthi operational sidebar"
          style={{ '--sarthi-sidebar-w': `${opsSidebar.width}px` } as React.CSSProperties}
          className="flex max-h-[42vh] min-h-0 w-full shrink-0 flex-col overflow-hidden border-t border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-xs lg:max-h-none lg:w-[var(--sarthi-sidebar-w)] lg:border-t-0"
        >
          <div className="flex items-stretch border-b border-[var(--border-subtle)] bg-[var(--bg-panel)]">
            <div className="grid flex-1 grid-cols-4 text-[10px] font-medium">
              {[
                { id: 'knowledge', label: 'SOP Docs' },
                { id: 'actions', label: `Actions${pendingCount ? ` (${pendingCount})` : ''}` },
                { id: 'risk', label: 'Risk' },
                { id: 'intake', label: 'Field Intake' },
              ].map((tab) => (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setRightTab(tab.id as any)}
                  className={`border-b-2 px-1.5 py-2 text-center transition-colors ${
                    rightTab === tab.id
                      ? 'border-[var(--accent-primary)] text-[var(--accent-primary)]'
                      : 'border-transparent text-[var(--text-muted)] hover:text-[var(--text-primary)]'
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>
            <button
              type="button"
              onClick={opsSidebar.toggleCollapsed}
              aria-label="Collapse Sarthi sidebar"
              aria-expanded={true}
              title="Collapse sidebar"
              className="flex shrink-0 items-center justify-center border-l border-[var(--border-subtle)] px-2.5 text-[var(--text-muted)] transition-colors hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
            >
              <PanelRightClose className="h-3.5 w-3.5" />
            </button>
          </div>

          <div className="flex-1 overflow-y-auto p-3.5 space-y-3">
            {rightTab === 'knowledge' && (
              <>
                <div className="flex items-center gap-1.5 font-semibold text-[var(--text-primary)]">
                  <BookOpen className="h-4 w-4 text-[var(--accent-primary)]" />
                  <span>SOP & Guideline Knowledge</span>
                </div>

                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    void loadKnowledge(kbQuery);
                  }}
                  className="flex gap-1.5"
                >
                  <input
                    type="text"
                    value={kbQuery}
                    onChange={(e) => setKbQuery(e.target.value)}
                    placeholder="Search NDMA SOP..."
                    className="r360-input flex-1 rounded-md px-2.5 py-1.5 text-xs"
                  />
                  <button
                    type="submit"
                    aria-label="Search knowledge"
                    className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                  >
                    <Search className="h-3.5 w-3.5" />
                  </button>
                </form>

                {kbLoading ? (
                  <div className="space-y-2">
                    <div className="r360-skeleton h-14 rounded" />
                    <div className="r360-skeleton h-14 rounded" />
                  </div>
                ) : kbChunks.length > 0 ? (
                  <div className="space-y-2">
                    {kbChunks.map((chk, idx) => (
                      <div key={idx} className="r360-surface rounded-md p-2.5 space-y-1">
                        <div className="font-semibold text-[var(--text-primary)]">
                          {String(chk.document_title || 'Guideline')}
                        </div>
                        <div className="text-[11px] leading-relaxed text-[var(--text-secondary)]">
                          {String(chk.content || '')}
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="space-y-2">
                    {kbDocs.map((doc) => (
                      <div key={String(doc.id)} className="r360-surface rounded-md p-2.5 space-y-0.5">
                        <div className="font-semibold text-[var(--text-primary)]">
                          {String(doc.title)}
                        </div>
                        <div className="text-[11px] text-[var(--text-muted)]">
                          {String(doc.source_organization)} · {String(doc.category)}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </>
            )}

            {rightTab === 'actions' && (
              <div className="space-y-2">
                <div className="flex items-center gap-1.5 font-semibold text-[var(--text-primary)]">
                  <ShieldAlert className="h-4 w-4 text-rose-500" />
                  <span>Operator Action Queue</span>
                </div>
                {actionsQueue.length === 0 ? (
                  <div className="r360-surface rounded-md p-3 text-[11px] text-[var(--text-muted)]">
                    No proposed actions yet. Ask Copilot to assign a team, allocate boats, or stage evacuation.
                  </div>
                ) : (
                  actionsQueue.map((prop) => (
                    <div key={prop.id} className="r360-surface rounded-md p-2.5 space-y-1.5">
                      <div className="flex items-center justify-between gap-1">
                        <span className="font-semibold text-[var(--text-primary)]">{prop.title}</span>
                        <span className="rounded border border-[var(--border-subtle)] px-1 text-[9px] uppercase">
                          {prop.status}
                        </span>
                      </div>
                      <div className="text-[11px] text-[var(--text-secondary)]">{prop.expected_impact}</div>
                      {prop.status === 'pending_approval' && (
                        <div className="flex gap-1.5">
                          <button
                            type="button"
                            disabled={actionBusyId === prop.id}
                            onClick={() => void handleActionDecision(prop.id, true)}
                            className="rounded bg-emerald-600 px-2 py-1 text-[10px] font-medium text-white hover:bg-emerald-700"
                          >
                            Approve & Execute
                          </button>
                          <button
                            type="button"
                            disabled={actionBusyId === prop.id}
                            onClick={() => void handleActionDecision(prop.id, false)}
                            className="rounded border border-[var(--border-subtle)] px-2 py-1 text-[10px] text-[var(--text-secondary)]"
                          >
                            Reject
                          </button>
                        </div>
                      )}
                    </div>
                  ))
                )}
              </div>
            )}

            {rightTab === 'risk' && (
              <div className="space-y-2">
                <div className="flex items-center gap-1.5 font-semibold text-[var(--text-primary)]">
                  <Activity className="h-4 w-4 text-sky-500" />
                  <span>Predictive Geospatial Risk</span>
                </div>
                {!riskData || riskData.settlement_risks.length === 0 ? (
                  <div className="r360-surface rounded-md p-3 text-[11px] text-[var(--text-muted)]">
                    No settlement risk profiles computed yet for this incident.
                  </div>
                ) : (
                  <div className="space-y-2">
                    {riskData.settlement_risks.map((sr) => (
                      <div key={sr.settlement_id} className="r360-surface rounded-md p-2.5 space-y-1">
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-[var(--text-primary)]">
                            {sr.settlement_name}
                          </span>
                          <span className="font-mono-data text-[10px] font-bold uppercase text-amber-600 dark:text-amber-300">
                            {sr.risk_classification} ({sr.risk_score})
                          </span>
                        </div>
                        <div className="text-[10px] text-[var(--text-muted)]">
                          {sr.contributing_factors.join(' · ')}
                        </div>
                      </div>
                    ))}
                    <div className="rounded border border-amber-400/30 bg-amber-500/10 p-2 text-[10px] text-amber-800 dark:text-amber-200">
                      {riskData.limitations.join(' ')}
                    </div>
                  </div>
                )}
              </div>
            )}

            {rightTab === 'intake' && (
              <div className="space-y-2.5">
                <div className="flex items-center gap-1.5 font-semibold text-[var(--text-primary)]">
                  <AlertTriangle className="h-4 w-4 text-amber-500" />
                  <span>Field Intelligence Intake</span>
                </div>
                <input
                  type="text"
                  value={intakeReporter}
                  onChange={(e) => setIntakeReporter(e.target.value)}
                  placeholder="Reporter / Team Name"
                  className="r360-input w-full rounded-md px-2.5 py-1.5 text-xs"
                />
                <textarea
                  rows={3}
                  value={intakeText}
                  onChange={(e) => setIntakeText(e.target.value)}
                  placeholder="e.g. Bridge submerged near Sector 4 at 26.25, 92.34, 15 families stranded"
                  className="r360-input w-full rounded-md p-2 text-xs"
                />
                <div className="flex gap-1.5">
                  <button
                    type="button"
                    disabled={intakeBusy || !activeIncident || intakeText.trim().length < 5}
                    onClick={() => void handleAnalyzeFieldReport(false)}
                    className="flex-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1.5 text-[11px] font-medium text-[var(--text-primary)] hover:border-[var(--accent-primary)] disabled:opacity-50"
                  >
                    Extract & Validate
                  </button>
                  <button
                    type="button"
                    disabled={intakeBusy || !activeIncident || intakeText.trim().length < 5}
                    onClick={() => void handleAnalyzeFieldReport(true)}
                    className="flex-1 rounded-md bg-[var(--accent-primary)] px-2 py-1.5 text-[11px] font-medium text-white disabled:opacity-50"
                  >
                    Submit & Reroute
                  </button>
                </div>

                {intakeResult && (
                  <div className="r360-surface rounded-md p-2.5 space-y-1 text-[11px]">
                    <div>
                      <strong>Detected Type:</strong>{' '}
                      <span className="font-mono-data">
                        {String(intakeResult.structured_report.report_type)}
                      </span>
                    </div>
                    {intakeResult.missing_fields.length > 0 && (
                      <div className="text-amber-700 dark:text-amber-300">
                        Missing: {intakeResult.missing_fields.join(', ')}
                      </div>
                    )}
                    {intakeResult.potential_duplicates.length > 0 && (
                      <div className="text-amber-700 dark:text-amber-300">
                        Potential duplicate of: {intakeResult.potential_duplicates.join(', ')}
                      </div>
                    )}
                    {intakeResult.conflicts_detected.length > 0 && (
                      <div className="text-rose-600 dark:text-rose-300">
                        Conflicts: {intakeResult.conflicts_detected.join(' ')}
                      </div>
                    )}
                    {intakeResult.submitted && (
                      <div className="font-semibold text-emerald-600 dark:text-emerald-300">
                        Submitted to Field Operations (status: unverified until command verification).
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>
        </aside>
        </>
        )}
      </div>
    </div>
  );
};
