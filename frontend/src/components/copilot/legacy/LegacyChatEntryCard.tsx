import React from 'react';
import {
  CheckCircle2,
  Clock,
  FileText,
  Info,
  MapPin,
  ShieldAlert,
  Wrench,
  XCircle,
} from 'lucide-react';
import type { CopilotResponse, CopilotWorkspaceAction } from '../../../types/relief360';

export interface LegacyChatEntry {
  id: string;
  question: string;
  response: CopilotResponse;
}

interface LegacyChatEntryCardProps {
  item: LegacyChatEntry;
  actionBusyId: string | null;
  onExecuteWorkspaceAction?: (act: CopilotWorkspaceAction, navigateFn: (path: string) => void) => void;
  onNavigate: (path: string) => void;
  onActionDecision: (proposalId: string, approve: boolean) => void;
}

export const LegacyChatEntryCard: React.FC<LegacyChatEntryCardProps> = ({
  item,
  actionBusyId,
  onExecuteWorkspaceAction,
  onNavigate,
  onActionDecision,
}) => {
  return (
    <div className="r360-panel space-y-3 rounded-lg p-3.5">
      {/* Question & Context Header */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] pb-2">
        <span className="font-semibold text-[var(--text-primary)]">{item.question}</span>
        <div className="flex flex-wrap items-center gap-1.5 text-[10px]">
          {item.response.active_settlement && (
            <span className="r360-badge-forest inline-flex items-center gap-1 rounded px-1.5 py-0.5 font-medium">
              <MapPin className="h-3 w-3" />
              {item.response.active_settlement.name}
            </span>
          )}
          {item.response.is_demo && (
            <span className="rounded r360-badge-warning border-transparent px-1.5 py-0.5">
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
              className={`rounded px-1.5 py-0.5 font-mono-data text-[10px] ${
                tc.status === 'ok' ? 'r360-badge-resolved' : 'r360-badge-warning'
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
              onClick={() => onExecuteWorkspaceAction?.(act, onNavigate)}
              className="inline-flex items-center gap-1 rounded-md border border-[var(--accent-primary)]/40 bg-[var(--accent-primary)]/10 px-2.5 py-1 text-[11px] font-medium text-[var(--accent-text)] transition-colors hover:bg-[var(--accent-primary)]/20"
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
            <div key={prop.id} className="r360-badge-critical rounded-md p-2.5 space-y-1.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold text-[var(--text-primary)]">
                  Proposed Action: {prop.title}
                </span>
                <span className="r360-badge-critical rounded px-1.5 py-0.5 font-mono-data text-[10px] uppercase">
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
                  <div key={wIdx} className="text-[var(--status-warning-text)]">
                    ⚠ {w}
                  </div>
                ))}
              </div>
              {prop.status === 'pending_approval' && (
                <div className="flex items-center gap-2 pt-1">
                  <button
                    type="button"
                    disabled={actionBusyId === prop.id}
                    onClick={() => onActionDecision(prop.id, true)}
                    className="r360-btn-primary inline-flex items-center gap-1 rounded px-2.5 py-1 text-[11px] font-medium disabled:opacity-50"
                  >
                    <CheckCircle2 className="h-3 w-3" />
                    Approve & Execute
                  </button>
                  <button
                    type="button"
                    disabled={actionBusyId === prop.id}
                    onClick={() => onActionDecision(prop.id, false)}
                    className="inline-flex items-center gap-1 rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1 text-[11px] font-medium text-[var(--text-secondary)] hover:text-[var(--status-critical-text)] disabled:opacity-50"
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
        <div className="r360-badge-resolved rounded-md p-2.5">
          <div className="mb-1 flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider">
            <CheckCircle2 className="h-3 w-3" /> Verified Facts
          </div>
          <ul className="list-disc space-y-0.5 pl-4 text-[11px] text-[var(--text-primary)]">
            {item.response.verified_facts.map((f, idx) => (
              <li key={idx}>{f}</li>
            ))}
          </ul>
        </div>
      )}

      {item.response.estimates.length > 0 && (
        <div className="r360-badge-info rounded-md p-2.5">
          <div className="mb-1 flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider">
            <Info className="h-3 w-3" /> Model / GIS Estimates
          </div>
          <ul className="list-disc space-y-0.5 pl-4 text-[11px] text-[var(--text-primary)]">
            {item.response.estimates.map((e, idx) => (
              <li key={idx}>{e}</li>
            ))}
          </ul>
        </div>
      )}

      {item.response.unavailable_information.length > 0 && (
        <div className="r360-badge-warning rounded-md p-2.5">
          <div className="mb-1 flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider">
            <ShieldAlert className="h-3 w-3" /> Unavailable / Not Analyzed
          </div>
          <ul className="list-disc space-y-0.5 pl-4 text-[11px] text-[var(--text-primary)]">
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
  );
};
