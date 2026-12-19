import React from 'react';
import {
  Activity,
  AlertTriangle,
  BookOpen,
  PanelRightClose,
  PanelRightOpen,
  Search,
  ShieldAlert,
} from 'lucide-react';
import type {
  CopilotActionProposal,
  FieldReportAnalyzeResponse,
  Incident,
  PredictiveRiskResponse,
} from '../../../types/relief360';
import { SidebarResizeHandle } from '../SidebarResizeHandle';
import type { useResizableSidebar } from '../useResizableSidebar';

interface LegacyOpsSidebarProps {
  opsSidebar: ReturnType<typeof useResizableSidebar>;
  rightTab: 'knowledge' | 'actions' | 'risk' | 'intake';
  setRightTab: React.Dispatch<React.SetStateAction<'knowledge' | 'actions' | 'risk' | 'intake'>>;
  pendingCount: number;
  kbQuery: string;
  setKbQuery: React.Dispatch<React.SetStateAction<string>>;
  kbDocs: Array<Record<string, any>>;
  kbChunks: Array<Record<string, any>>;
  kbLoading: boolean;
  onLoadKnowledge: (q?: string) => void;
  actionsQueue: CopilotActionProposal[];
  actionBusyId: string | null;
  onActionDecision: (proposalId: string, approve: boolean) => void;
  riskData: PredictiveRiskResponse | null;
  intakeReporter: string;
  setIntakeReporter: React.Dispatch<React.SetStateAction<string>>;
  intakeText: string;
  setIntakeText: React.Dispatch<React.SetStateAction<string>>;
  intakeBusy: boolean;
  activeIncident: Incident | null;
  intakeResult: FieldReportAnalyzeResponse | null;
  onAnalyzeFieldReport: (submitReport: boolean) => void;
}

export const LegacyOpsSidebar: React.FC<LegacyOpsSidebarProps> = ({
  opsSidebar,
  rightTab,
  setRightTab,
  pendingCount,
  kbQuery,
  setKbQuery,
  kbDocs,
  kbChunks,
  kbLoading,
  onLoadKnowledge,
  actionsQueue,
  actionBusyId,
  onActionDecision,
  riskData,
  intakeReporter,
  setIntakeReporter,
  intakeText,
  setIntakeText,
  intakeBusy,
  activeIncident,
  intakeResult,
  onAnalyzeFieldReport,
}) => {
  if (opsSidebar.collapsed) {
    return (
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
          className="inline-flex items-center gap-1.5 rounded-md p-1.5 text-[var(--text-secondary)] transition-colors hover:bg-[var(--bg-hover)] hover:text-[var(--accent-text)]"
        >
          <PanelRightOpen className="h-4 w-4 shrink-0" />
          <span className="text-[11px] font-medium lg:hidden">Expand Sidebar</span>
        </button>
        {pendingCount > 0 && (
          <span
            title={`${pendingCount} pending action(s)`}
            className="r360-badge-critical rounded-full px-1.5 py-0.5 font-mono-data text-[10px] font-semibold"
          >
            {pendingCount}
          </span>
        )}
      </aside>
    );
  }

  return (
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
        <div className="flex shrink-0 items-stretch border-b border-[var(--border-subtle)] bg-[var(--bg-panel)]">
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
                    ? 'border-[var(--accent-primary)] text-[var(--accent-text)]'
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

        <div className="min-h-0 flex-1 space-y-3 overflow-y-auto overscroll-contain p-3.5">
          {rightTab === 'knowledge' && (
            <>
              <div className="flex items-center gap-1.5 font-semibold text-[var(--text-primary)]">
                <BookOpen className="h-4 w-4 text-[var(--accent-text)]" />
                <span>SOP & Guideline Knowledge</span>
              </div>

              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  onLoadKnowledge(kbQuery);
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
                <ShieldAlert className="h-4 w-4 text-[var(--accent-action)]" />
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
                          onClick={() => onActionDecision(prop.id, true)}
                          className="r360-btn-primary rounded px-2 py-1 text-[10px] font-medium"
                        >
                          Approve & Execute
                        </button>
                        <button
                          type="button"
                          disabled={actionBusyId === prop.id}
                          onClick={() => onActionDecision(prop.id, false)}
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
                <Activity className="h-4 w-4 text-[var(--accent-text)]" />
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
                        <span className="font-mono-data text-[10px] font-bold uppercase text-[var(--status-warning-text)]">
                          {sr.risk_classification} ({sr.risk_score})
                        </span>
                      </div>
                      <div className="text-[10px] text-[var(--text-muted)]">
                        {sr.contributing_factors.join(' · ')}
                      </div>
                    </div>
                  ))}
                  <div className="r360-badge-warning rounded p-2 text-[10px]">
                    {riskData.limitations.join(' ')}
                  </div>
                </div>
              )}
            </div>
          )}

          {rightTab === 'intake' && (
            <div className="space-y-2.5">
              <div className="flex items-center gap-1.5 font-semibold text-[var(--text-primary)]">
                <AlertTriangle className="h-4 w-4 text-[var(--accent-action)]" />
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
                  onClick={() => onAnalyzeFieldReport(false)}
                  className="flex-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1.5 text-[11px] font-medium text-[var(--text-primary)] hover:border-[var(--accent-primary)] disabled:opacity-50"
                >
                  Extract & Validate
                </button>
                <button
                  type="button"
                  disabled={intakeBusy || !activeIncident || intakeText.trim().length < 5}
                  onClick={() => onAnalyzeFieldReport(true)}
                  className="r360-btn-primary flex-1 rounded-md px-2 py-1.5 text-[11px] font-medium disabled:opacity-50"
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
                    <div className="text-[var(--status-warning-text)]">
                      Missing: {intakeResult.missing_fields.join(', ')}
                    </div>
                  )}
                  {intakeResult.potential_duplicates.length > 0 && (
                    <div className="text-[var(--status-warning-text)]">
                      Potential duplicate of: {intakeResult.potential_duplicates.join(', ')}
                    </div>
                  )}
                  {intakeResult.conflicts_detected.length > 0 && (
                    <div className="text-[var(--status-critical-text)]">
                      Conflicts: {intakeResult.conflicts_detected.join(' ')}
                    </div>
                  )}
                  {intakeResult.submitted && (
                    <div className="font-semibold text-[var(--status-resolved-text)]">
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
  );
};
