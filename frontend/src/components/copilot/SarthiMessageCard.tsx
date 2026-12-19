import React from 'react';
import {
  Bot,
  Check,
  CheckCircle2,
  ChevronDown,
  Copy,
  ExternalLink,
  Info,
  Layers,
  MapPin,
  Navigation,
  RotateCcw,
  ShieldAlert,
} from 'lucide-react';
import { ReliefLogo } from '../brand';
import { ProvenanceBadge } from '../StatusBadges';
import { MarkdownRenderer } from './MarkdownRenderer';
import type { CopilotChatMessage, CopilotMapAction } from './copilotTypes';
import {
  AttachmentKindIcon,
  formatAttachmentBytes,
  formatCleanSourceTitle,
  formatFriendlyAssistantError,
  getSafeExternalUrl,
} from './sarthiHelpers';

interface SarthiMessageCardProps {
  msg: CopilotChatMessage;
  prevUserTurn: CopilotChatMessage | null;
  copiedId: string | null;
  onCopy: (id: string, text: string) => void;
  onRetry: (content: string, files?: File[]) => void;
  onApplyMapAction: (action: CopilotMapAction) => void;
}

export const SarthiMessageCard: React.FC<SarthiMessageCardProps> = ({
  msg,
  prevUserTurn,
  copiedId,
  onCopy,
  onRetry,
  onApplyMapAction,
}) => {
  if (msg.role === 'user') {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] space-y-1.5 rounded-lg border border-[var(--accent-primary)]/30 bg-[var(--accent-surface)] px-3 py-2 text-xs font-medium text-[var(--text-primary)]">
          {msg.attachments && msg.attachments.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {msg.attachments.map((att, attIdx) => (
                <span
                  key={`${att.name}-${attIdx}`}
                  className="inline-flex items-center gap-1 rounded border border-[var(--border-subtle)] bg-[var(--bg-panel)] px-2 py-0.5 text-[10px] font-medium text-[var(--text-secondary)]"
                >
                  <AttachmentKindIcon kind={att.kind} className="h-3 w-3 text-[var(--accent-text)]" />
                  <span className="max-w-[140px] truncate">{att.name}</span>
                  <span className="font-mono-data text-[var(--text-muted)]">
                    {formatAttachmentBytes(att.size)}
                  </span>
                </span>
              ))}
            </div>
          )}
          {msg.content && <div>{msg.content}</div>}
        </div>
      </div>
    );
  }

  const clickableSources = (msg.sources || []).reduce<Array<{ title: string; href: string }>>(
    (acc, src) => {
      const safeHref = getSafeExternalUrl(src.url);
      if (!safeHref) return acc;
      const cleanTitle = formatCleanSourceTitle(src.name) || safeHref;
      if (acc.some((item) => item.href === safeHref)) return acc;
      acc.push({ title: cleanTitle, href: safeHref });
      return acc;
    },
    []
  );

  return (
    <article className="r360-panel space-y-2.5 rounded-lg p-3.5">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] pb-1.5 text-[10px] text-[var(--text-muted)]">
        <div className="flex items-center gap-1.5">
          <Bot className="h-3.5 w-3.5 text-[var(--accent-text)]" />
          <span className="font-semibold text-[var(--text-secondary)]">
            {msg.mode === 'deterministic_fallback' ? 'Sarthi · Grounded' : 'Sarthi'}
          </span>
          {msg.isDemo !== undefined && <ProvenanceBadge isDemo={msg.isDemo} />}
        </div>
        <div className="flex items-center gap-1">
          {msg.content && (
            <button
              type="button"
              onClick={() => onCopy(msg.id, msg.content)}
              aria-label="Copy response"
              className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
            >
              {copiedId === msg.id ? (
                <>
                  <Check className="h-3 w-3 text-[var(--accent-text)]" />
                  Copied
                </>
              ) : (
                <>
                  <Copy className="h-3 w-3" />
                  Copy
                </>
              )}
            </button>
          )}
          {prevUserTurn &&
            !msg.streaming &&
            (Boolean(prevUserTurn.content) || Boolean(prevUserTurn.attachmentFiles?.length)) && (
              <button
                type="button"
                onClick={() => onRetry(prevUserTurn.content, prevUserTurn.attachmentFiles)}
                aria-label="Retry prompt"
                className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
              >
                <RotateCcw className="h-3 w-3" />
                Retry
              </button>
            )}
        </div>
      </div>

      {msg.streaming && msg.statusNote && (
        <div
          role="status"
          className="flex items-center gap-2 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-[11px] text-[var(--accent-text)]"
        >
          <ReliefLogo size={18} spinning />
          <span>{msg.statusNote}</span>
        </div>
      )}

      {!msg.streaming && msg.statusNote && (
        <div className="r360-badge-warning rounded-md px-2.5 py-1.5 text-[11px]">
          {msg.statusNote}
        </div>
      )}

      {msg.errorMessage && (
        <div className="r360-badge-critical rounded-md px-2.5 py-2 text-[11px]">
          <div>{formatFriendlyAssistantError(msg.errorCode, msg.errorMessage)}</div>
        </div>
      )}

      {msg.content ? (
        <MarkdownRenderer content={msg.content} />
      ) : msg.streaming ? (
        <div className="space-y-1.5">
          <div className="r360-skeleton h-3.5 w-4/5 rounded" />
          <div className="r360-skeleton h-3.5 w-2/3 rounded" />
        </div>
      ) : null}

      {(msg.verifiedFacts?.length || msg.estimates?.length || msg.unavailableInfo?.length) ? (
        <div className="grid grid-cols-1 gap-2 md:grid-cols-3">
          {msg.verifiedFacts && msg.verifiedFacts.length > 0 && (
            <div className="r360-badge-resolved rounded-lg p-2">
              <div className="mb-1 flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider">
                <CheckCircle2 className="h-3 w-3" /> Verified Facts
              </div>
              <ul className="list-disc space-y-0.5 pl-4 text-[11px] text-[var(--text-secondary)]">
                {msg.verifiedFacts.map((f, i) => (
                  <li key={i}>{f}</li>
                ))}
              </ul>
            </div>
          )}
          {msg.estimates && msg.estimates.length > 0 && (
            <div className="r360-badge-info rounded-lg p-2">
              <div className="mb-1 flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider">
                <Info className="h-3 w-3" /> Model / GIS Estimates
              </div>
              <ul className="list-disc space-y-0.5 pl-4 text-[11px] text-[var(--text-secondary)]">
                {msg.estimates.map((e, i) => (
                  <li key={i}>{e}</li>
                ))}
              </ul>
            </div>
          )}
          {msg.unavailableInfo && msg.unavailableInfo.length > 0 && (
            <div className="r360-badge-warning rounded-lg p-2">
              <div className="mb-1 flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider">
                <ShieldAlert className="h-3 w-3" /> Unavailable Data
              </div>
              <ul className="list-disc space-y-0.5 pl-4 text-[11px] text-[var(--text-secondary)]">
                {msg.unavailableInfo.map((u, i) => (
                  <li key={i}>{u}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      ) : null}

      {msg.mapActions && msg.mapActions.length > 0 && (
        <div className="flex flex-wrap gap-1.5 border-t border-[var(--border-subtle)] pt-2">
          {msg.mapActions.map((act, i) => (
            <button
              key={`${act.action_type}-${i}`}
              type="button"
              onClick={() => onApplyMapAction(act)}
              className="inline-flex items-center gap-1.5 rounded-md border border-[var(--accent-primary)]/40 bg-[var(--accent-surface)] px-2.5 py-1 text-[11px] font-medium text-[var(--accent-text)] hover:opacity-90"
            >
              {act.action_type === 'toggle_layer' ? (
                <Layers className="h-3 w-3" />
              ) : act.action_type === 'show_rescue_route' ? (
                <Navigation className="h-3 w-3" />
              ) : (
                <MapPin className="h-3 w-3" />
              )}
              {act.label}
            </button>
          ))}
        </div>
      )}

      {clickableSources.length > 0 && (
        <details className="group border-t border-[var(--border-subtle)] pt-2 text-[10px] text-[var(--text-muted)]">
          <summary className="flex cursor-pointer list-none items-center gap-1 font-semibold uppercase tracking-wider text-[var(--text-secondary)] hover:text-[var(--text-primary)]">
            <ChevronDown className="h-3 w-3 transition-transform group-open:rotate-180" />
            Sources ({clickableSources.length})
          </summary>
          <div className="mt-1.5 flex flex-wrap gap-1.5">
            {clickableSources.map((src, i) => (
              <a
                key={`${src.href}-${i}`}
                href={src.href}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-0.5 text-[var(--accent-text)] hover:border-[var(--accent-primary)]"
              >
                <ExternalLink className="h-2.5 w-2.5 shrink-0" />
                <span className="max-w-[260px] truncate">{src.title}</span>
              </a>
            ))}
          </div>
        </details>
      )}
    </article>
  );
};
