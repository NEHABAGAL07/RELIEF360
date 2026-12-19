import React, { useState } from 'react';
import { Bot, Eraser, Plus, Sparkles, X } from 'lucide-react';
import { ProvenanceBadge } from '../StatusBadges';
import { SarthiComposer } from './SarthiComposer';
import { SarthiMessageCard } from './SarthiMessageCard';
import { useCopilotStreamSession } from './useCopilotStreamSession';
import { useSarthiAttachments } from './useSarthiAttachments';

export {
  classifySarthiFile,
  formatCleanSourceTitle,
  formatFriendlyAssistantError,
} from './sarthiHelpers';

interface CopilotAssistantPanelProps {
  variant: 'page' | 'drawer';
  onClose?: () => void;
}

export const CopilotAssistantPanel: React.FC<CopilotAssistantPanelProps> = ({
  variant,
  onClose,
}) => {
  const [dragOver, setDragOver] = useState(false);

  const {
    attachments,
    fileNotice,
    setFileNotice,
    addSelectedFiles,
    removeAttachment,
    clearAttachedDrafts,
  } = useSarthiAttachments();

  const {
    input,
    setInput,
    messages,
    isStreaming,
    copiedId,
    contextPinned,
    setContextPinned,
    isLiveMode,
    effectiveIncident,
    suggestedPrompts,
    activeProviderBadge,
    listBottomRef,
    sendPrompt,
    stopStreaming,
    handleNewChat,
    handleClearContext,
    handleCopy,
    applyMapAction,
  } = useCopilotStreamSession({
    attachments,
    clearAttachedDrafts,
  });

  const isDrawer = variant === 'drawer';

  return (
    <div
      className={`relative flex h-full min-h-0 flex-col bg-[var(--bg-canvas)] text-xs ${
        dragOver ? 'ring-2 ring-inset ring-[var(--accent-primary)]' : ''
      }`}
      onDragOver={(e) => {
        if (e.dataTransfer?.types?.includes('Files')) {
          e.preventDefault();
          setDragOver(true);
        }
      }}
      onDragLeave={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node | null)) {
          setDragOver(false);
        }
      }}
      onDrop={(e) => {
        e.preventDefault();
        setDragOver(false);
        if (e.dataTransfer?.files?.length) {
          addSelectedFiles(e.dataTransfer.files);
        }
      }}
    >
      {dragOver && (
        <div className="pointer-events-none absolute inset-0 z-20 flex items-center justify-center bg-[var(--accent-surface)]/80 backdrop-blur-[1px]">
          <div className="rounded-lg border border-[var(--accent-primary)] bg-[var(--bg-panel)] px-4 py-2.5 text-xs font-semibold text-[var(--accent-text)] shadow-sm">
            Drop images, PDFs, or videos to attach to Sarthi
          </div>
        </div>
      )}

      {/* Header Bar */}
      <div className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] bg-[var(--bg-panel)] px-3.5 py-2.5">
        <div className="flex min-w-0 items-center gap-2">
          <Bot className="h-4 w-4 shrink-0 text-[var(--accent-text)]" />
          <span className="truncate font-semibold text-[var(--text-primary)]">
            {isDrawer ? 'Sarthi' : 'Sarthi — RELIEF360 Disaster Intelligence'}
          </span>
          {isLiveMode ? (
            <span className="inline-flex items-center gap-1 rounded border border-emerald-500/40 bg-emerald-500/15 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-emerald-700 dark:text-emerald-300">
              LIVE
            </span>
          ) : (
            effectiveIncident && (
              <ProvenanceBadge
                isDemo={effectiveIncident.is_demo}
                mode={effectiveIncident.mode}
                dataRole={effectiveIncident.data_role}
              />
            )
          )}
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <span
            data-testid="copilot-provider-badge"
            className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-0.5 font-mono-data text-[10px] text-[var(--text-secondary)]"
          >
            {activeProviderBadge}
          </span>
          <button
            type="button"
            onClick={handleNewChat}
            title="Start a new chat thread"
            aria-label="New chat"
            className="inline-flex items-center gap-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 text-[10px] font-medium text-[var(--text-secondary)] hover:border-[var(--accent-primary)] hover:text-[var(--text-primary)]"
          >
            <Plus className="h-3 w-3" />
            New Chat
          </button>
          {!isLiveMode && (
            <button
              type="button"
              onClick={contextPinned ? handleClearContext : () => setContextPinned(true)}
              title={
                contextPinned
                  ? 'Clear pinned incident and session context'
                  : 'Restore active workspace incident context'
              }
              aria-label={contextPinned ? 'Clear context' : 'Pin active context'}
              className="inline-flex items-center gap-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 text-[10px] font-medium text-[var(--text-secondary)] hover:border-[var(--accent-primary)] hover:text-[var(--text-primary)]"
            >
              <Eraser className="h-3 w-3" />
              {contextPinned ? 'Clear Context' : 'Use Active Incident'}
            </button>
          )}
          {isDrawer && onClose && (
            <button
              type="button"
              onClick={onClose}
              aria-label="Close Sarthi drawer"
              className="inline-flex h-8 w-8 items-center justify-center rounded-md text-[var(--text-muted)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)] sm:h-7 sm:w-7"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>
      </div>

      {/* Message Stream (independent scroll container above anchored composer) */}
      <div
        data-testid="sarthi-message-stream"
        className="min-h-0 flex-1 space-y-3 overflow-y-auto overscroll-contain p-3.5 sm:p-4"
      >
        {messages.length === 0 ? (
          <div className="space-y-3">
            <div className="r360-panel rounded-lg p-4 text-center space-y-1.5">
              <Bot className="mx-auto h-6 w-6 text-[var(--accent-text)]" />
              <div className="text-xs font-semibold text-[var(--text-primary)]">
                Evidence-Grounded Disaster Intelligence
              </div>
              <p className="mx-auto max-w-md text-[11px] leading-relaxed text-[var(--text-muted)]">
                Streams verified incident status, isolated settlements, road accessibility, rescue
                routes, resource recommendations, and satellite metrics using strictly read-only tools.
              </p>
            </div>

            <div className="space-y-1.5">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                Suggested Operational Prompts
              </div>
              <div className="flex flex-wrap gap-1.5">
                {suggestedPrompts.map((q) => (
                  <button
                    key={q}
                    type="button"
                    disabled={isStreaming}
                    onClick={() => void sendPrompt(q)}
                    className="inline-flex items-center gap-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-panel)] px-2.5 py-1 text-left text-[11px] text-[var(--text-secondary)] transition-colors hover:border-[var(--accent-primary)] hover:text-[var(--accent-text)] disabled:opacity-50"
                  >
                    <Sparkles className="h-3 w-3 shrink-0 text-[var(--accent-text)]" />
                    {q}
                  </button>
                ))}
              </div>
            </div>
          </div>
        ) : (
          messages.map((msg, idx) => (
            <SarthiMessageCard
              key={msg.id}
              msg={msg}
              prevUserTurn={idx > 0 && messages[idx - 1].role === 'user' ? messages[idx - 1] : null}
              copiedId={copiedId}
              onCopy={(id, text) => void handleCopy(id, text)}
              onRetry={(content, files) => void sendPrompt(content, files)}
              onApplyMapAction={applyMapAction}
            />
          ))
        )}
        <div ref={listBottomRef} />
      </div>

      <div className="shrink-0">
        <SarthiComposer
          isDrawer={isDrawer}
          isStreaming={isStreaming}
          input={input}
          onInputChange={setInput}
          placeholder={
            effectiveIncident
              ? `Ask Sarthi about ${effectiveIncident.name}...`
              : 'Ask Sarthi across active disasters...'
          }
          attachments={attachments}
          fileNotice={fileNotice}
          onDismissNotice={() => setFileNotice(null)}
          onAddFiles={addSelectedFiles}
          onRemoveAttachment={removeAttachment}
          onSubmitPrompt={(text) => void sendPrompt(text)}
          onStopStreaming={stopStreaming}
          quickPrompts={suggestedPrompts}
          showQuickPrompts={!isDrawer && messages.length > 0}
        />
      </div>
    </div>
  );
};
