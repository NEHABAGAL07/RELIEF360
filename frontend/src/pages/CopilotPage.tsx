import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Bot, Send, Sparkles } from 'lucide-react';
import { useIncident } from '../context/IncidentContext';
import { ProvenanceBadge } from '../components/StatusBadges';
import { ConfirmDialog } from '../components/ui';
import { CopilotAssistantPanel } from '../components/copilot/CopilotAssistantPanel';
import { useResizableSidebar } from '../components/copilot/useResizableSidebar';
import { LegacyChatEntryCard } from '../components/copilot/legacy/LegacyChatEntryCard';
import { LegacyOpsSidebar } from '../components/copilot/legacy/LegacyOpsSidebar';
import { LegacySessionsSidebar } from '../components/copilot/legacy/LegacySessionsSidebar';
import { useLegacyCopilotState } from '../components/copilot/legacy/useLegacyCopilotState';

const SUGGESTED_QUESTIONS = [
  'Summarize the current disaster situation',
  'Which settlements are isolated?',
  'Which roads are currently inaccessible?',
  'Which areas have the highest verified exposure?',
  'Where should rescue resources be prioritized?',
  'What are the available alternate rescue routes?',
  'Generate a complete flood situation report',
];

export const CopilotPage: React.FC = () => {
  const {
    activeIncident,
    dataMode,
    setDataMode,
    includeDemo,
    setIncludeDemo,
    selectIncident,
    executeWorkspaceAction,
  } = useIncident();
  const effectiveMode: 'demo' | 'live' =
    dataMode ?? (includeDemo === true ? 'demo' : 'live');
  const navigate = useNavigate();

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

  const legacy = useLegacyCopilotState(activeIncident, selectIncident);
  const pendingCount = legacy.actionsQueue.filter((a) => a.status === 'pending_approval').length;

  return (
    <div className="flex h-full w-full flex-col overflow-hidden">
      {/* Legacy Header only shown when Sarthi v2 streaming endpoint is absent */}
      {!legacy.sarthiV2Available && (
        <div className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] bg-[var(--bg-panel)] px-4 py-2.5 text-xs">
          <div className="flex items-center gap-2">
            <Bot className="h-4 w-4 text-[var(--accent-text)]" />
            <h1 className="text-sm font-semibold text-[var(--text-primary)]">
              RELIEF360 Operational Copilot
            </h1>
            <span className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-1.5 py-0.5 font-mono-data text-[10px] text-[var(--accent-text)]">
              v{legacy.status?.version || '2.0'}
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
            <select
              aria-label="Sarthi Data Mode (Live or Archive / Ops DB)"
              title="Switch between Live Web & APIs and PostGIS Archive / Ops DB"
              value={effectiveMode}
              onChange={(e) => {
                const nextMode = e.target.value === 'demo' ? 'demo' : 'live';
                if (setDataMode) setDataMode(nextMode);
                else if (setIncludeDemo) setIncludeDemo(nextMode === 'demo');
              }}
              className="r360-input rounded-md px-2 py-1 text-[11px]"
            >
              <option value="live">Live</option>
              <option value="demo">Archive / Ops DB</option>
            </select>
            <span className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 font-mono-data text-[var(--text-secondary)]">
              {legacy.status?.configured ? 'Sarthi AI' : 'Deterministic Grounding'}
            </span>
            {pendingCount > 0 && (
              <button
                type="button"
                onClick={() => setRightTab('actions')}
                className="r360-badge-critical rounded-md px-2 py-1 font-semibold"
              >
                {pendingCount} Pending Approval
              </button>
            )}
          </div>
        </div>
      )}

      {/* Main Workspace */}
      <div className="flex min-h-0 flex-1 flex-col overflow-hidden lg:flex-row">
        {legacy.sarthiV2Available ? (
          <div className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
            <CopilotAssistantPanel variant="page" />
          </div>
        ) : (
          <>
            <LegacySessionsSidebar
              conversations={legacy.conversations}
              activeConversationId={legacy.activeConversationId}
              monitoring={legacy.monitoring}
              onNewConversation={legacy.handleNewConversation}
              onLoadConversation={(id) => void legacy.handleLoadConversation(id)}
              onRequestDeleteConversation={(id) => legacy.setPendingDeleteConvId(id)}
            />

            {/* Center: Interactive Query Stream */}
            <div className="flex min-h-0 min-w-0 flex-1 flex-col">
              <div className="border-b border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3.5 space-y-2.5">
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    void legacy.submitQuestion(legacy.question);
                  }}
                  className="flex gap-2"
                >
                  <input
                    type="text"
                    value={legacy.question}
                    onChange={(e) => legacy.setQuestion(e.target.value)}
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
                    disabled={legacy.loading || !legacy.question.trim()}
                    className="r360-btn-primary inline-flex items-center gap-1.5 rounded-lg px-3.5 py-2 text-xs font-medium disabled:opacity-50"
                  >
                    <Send className="h-3.5 w-3.5" />
                    {legacy.loading ? 'Analyzing...' : 'Ask Copilot'}
                  </button>
                </form>

                <div className="flex flex-wrap gap-1.5">
                  {SUGGESTED_QUESTIONS.map((q) => (
                    <button
                      key={q}
                      type="button"
                      disabled={legacy.loading}
                      onClick={() => void legacy.submitQuestion(q)}
                      className="inline-flex items-center gap-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-panel)] px-2.5 py-1 text-[11px] text-[var(--text-secondary)] transition-colors hover:border-[var(--accent-primary)] hover:text-[var(--accent-text)] disabled:opacity-50"
                    >
                      <Sparkles className="h-3 w-3 text-[var(--accent-text)]" />
                      {q}
                    </button>
                  ))}
                </div>

                {legacy.error && (
                  <div className="r360-badge-critical rounded-lg px-3 py-2 text-xs">
                    {legacy.error}
                  </div>
                )}
                {legacy.actionNotice && (
                  <div className="r360-badge-resolved rounded-lg px-3 py-2 text-xs">
                    {legacy.actionNotice}
                  </div>
                )}
              </div>

              <div className="min-h-0 flex-1 space-y-3 overflow-y-auto overscroll-contain p-4 text-xs">
                {legacy.loading && (
                  <div className="r360-panel space-y-2 rounded-lg p-4">
                    <div className="r360-skeleton h-4 w-1/3 rounded" />
                    <div className="r360-skeleton h-16 rounded" />
                  </div>
                )}

                {legacy.entries.length === 0 && !legacy.loading ? (
                  <div className="r360-panel rounded-lg p-5 text-center space-y-2">
                    <Bot className="mx-auto h-7 w-7 text-[var(--accent-text)]" />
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
                  legacy.entries.map((item) => (
                    <LegacyChatEntryCard
                      key={item.id}
                      item={item}
                      actionBusyId={legacy.actionBusyId}
                      onExecuteWorkspaceAction={executeWorkspaceAction}
                      onNavigate={(path) => navigate(path)}
                      onActionDecision={(id, approve) => void legacy.handleActionDecision(id, approve)}
                    />
                  ))
                )}
              </div>
            </div>
          </>
        )}

        <LegacyOpsSidebar
          opsSidebar={opsSidebar}
          rightTab={rightTab}
          setRightTab={setRightTab}
          pendingCount={pendingCount}
          kbQuery={legacy.kbQuery}
          setKbQuery={legacy.setKbQuery}
          kbDocs={legacy.kbDocs}
          kbChunks={legacy.kbChunks}
          kbLoading={legacy.kbLoading}
          onLoadKnowledge={(q) => void legacy.loadKnowledge(q)}
          actionsQueue={legacy.actionsQueue}
          actionBusyId={legacy.actionBusyId}
          onActionDecision={(id, approve) => void legacy.handleActionDecision(id, approve)}
          riskData={legacy.riskData}
          intakeReporter={legacy.intakeReporter}
          setIntakeReporter={legacy.setIntakeReporter}
          intakeText={legacy.intakeText}
          setIntakeText={legacy.setIntakeText}
          intakeBusy={legacy.intakeBusy}
          activeIncident={activeIncident}
          intakeResult={legacy.intakeResult}
          onAnalyzeFieldReport={(submit) => void legacy.handleAnalyzeFieldReport(submit)}
        />
      </div>

      <ConfirmDialog
        open={Boolean(legacy.pendingDeleteConvId)}
        title="Delete Conversation?"
        description="This permanently removes the selected Copilot session history and tool trace."
        confirmLabel="Delete Session"
        onCancel={() => legacy.setPendingDeleteConvId(null)}
        onConfirm={() => {
          if (legacy.pendingDeleteConvId) {
            const target = legacy.pendingDeleteConvId;
            legacy.setPendingDeleteConvId(null);
            void legacy.handleDeleteConversation(target);
          }
        }}
      />
    </div>
  );
};
