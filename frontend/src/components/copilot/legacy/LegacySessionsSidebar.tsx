import React from 'react';
import { MessageSquarePlus, Radio, Trash2 } from 'lucide-react';
import type {
  CopilotConversationSummary,
  CopilotMonitoringDigest,
} from '../../../types/relief360';

interface LegacySessionsSidebarProps {
  conversations: CopilotConversationSummary[];
  activeConversationId?: string;
  monitoring: CopilotMonitoringDigest | null;
  onNewConversation: () => void;
  onLoadConversation: (convId: string) => void;
  onRequestDeleteConversation: (convId: string) => void;
}

export const LegacySessionsSidebar: React.FC<LegacySessionsSidebarProps> = ({
  conversations,
  activeConversationId,
  monitoring,
  onNewConversation,
  onLoadConversation,
  onRequestDeleteConversation,
}) => {
  return (
    <aside className="hidden lg:flex lg:w-64 xl:w-72 shrink-0 flex-col border-r border-[var(--border-subtle)] bg-[var(--bg-canvas)] overflow-y-auto p-3 space-y-3 text-xs">
      <div className="flex items-center justify-between">
        <span className="font-semibold text-[var(--text-primary)]">Sessions</span>
        <button
          type="button"
          onClick={onNewConversation}
          className="inline-flex items-center gap-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 text-[11px] font-medium text-[var(--accent-text)] hover:border-[var(--accent-primary)]"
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
                  onClick={() => onLoadConversation(c.id)}
                  className="min-w-0 flex-1 truncate text-left font-medium"
                >
                  {c.title}
                </button>
                <button
                  type="button"
                  title="Delete conversation"
                  onClick={() => onRequestDeleteConversation(c.id)}
                  className="shrink-0 text-[var(--text-muted)] hover:text-[var(--status-critical-text)]"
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
          <Radio className="h-3.5 w-3.5 text-[#8F252D]" />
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
                  <span className="shrink-0 rounded r360-badge-warning border-transparent px-1 text-[9px] uppercase">
                    {ev.severity}
                  </span>
                </div>
                <div className="text-[10px] text-[var(--text-muted)]">
                  {ev.location} · {ev.source}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </aside>
  );
};
