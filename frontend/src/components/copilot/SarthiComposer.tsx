import React, { useRef } from 'react';
import { Paperclip, Send, Square, X } from 'lucide-react';
import type { SarthiAttachment } from './copilotTypes';
import { AttachmentKindIcon, formatAttachmentBytes } from './sarthiHelpers';

interface SarthiComposerProps {
  isDrawer: boolean;
  isStreaming: boolean;
  input: string;
  onInputChange: (val: string) => void;
  placeholder: string;
  attachments: SarthiAttachment[];
  fileNotice: string | null;
  onDismissNotice: () => void;
  onAddFiles: (files: FileList | File[]) => void;
  onRemoveAttachment: (attId: string) => void;
  onSubmitPrompt: (text: string) => void;
  onStopStreaming: () => void;
  quickPrompts: string[];
  showQuickPrompts: boolean;
}

export const SarthiComposer: React.FC<SarthiComposerProps> = ({
  isDrawer,
  isStreaming,
  input,
  onInputChange,
  placeholder,
  attachments,
  fileNotice,
  onDismissNotice,
  onAddFiles,
  onRemoveAttachment,
  onSubmitPrompt,
  onStopStreaming,
  quickPrompts,
  showQuickPrompts,
}) => {
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  return (
    <>
      {showQuickPrompts && (
        <div className="flex gap-1.5 overflow-x-auto border-t border-[var(--border-subtle)] bg-[var(--bg-surface)]/50 px-3.5 py-1.5">
          {quickPrompts.slice(0, 4).map((q) => (
            <button
              key={q}
              type="button"
              disabled={isStreaming}
              onClick={() => onSubmitPrompt(q)}
              className="shrink-0 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-panel)] px-2 py-0.5 text-[10px] text-[var(--text-secondary)] hover:border-[var(--accent-primary)] hover:text-[var(--accent-text)] disabled:opacity-50"
            >
              {q}
            </button>
          ))}
        </div>
      )}

      {fileNotice && (
        <div
          role="alert"
          className="r360-badge-warning flex items-center justify-between gap-2 border-x-0 border-b-0 px-3 py-1.5 text-[11px]"
        >
          <span>{fileNotice}</span>
          <button
            type="button"
            onClick={onDismissNotice}
            aria-label="Dismiss attachment notice"
            className="rounded p-0.5 hover:bg-[var(--bg-elevated)]"
          >
            <X className="h-3 w-3" />
          </button>
        </div>
      )}

      {attachments.length > 0 && (
        <div
          data-testid="sarthi-attachment-tray"
          className="flex flex-wrap gap-1.5 border-t border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-2"
        >
          {attachments.map((att) => (
            <div
              key={att.id}
              className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-panel)] px-2 py-1 text-[11px] text-[var(--text-primary)]"
            >
              {att.kind === 'image' && att.previewUrl ? (
                <img src={att.previewUrl} alt={att.name} className="h-5 w-5 rounded object-cover" />
              ) : (
                <AttachmentKindIcon kind={att.kind} className="h-3.5 w-3.5 text-[var(--accent-text)]" />
              )}
              <span className="max-w-[140px] truncate font-medium">{att.name}</span>
              <span className="font-mono-data text-[10px] text-[var(--text-muted)]">
                {formatAttachmentBytes(att.size)}
              </span>
              <button
                type="button"
                onClick={() => onRemoveAttachment(att.id)}
                aria-label={`Remove ${att.name}`}
                className="rounded p-0.5 text-[var(--text-muted)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
              >
                <X className="h-3 w-3" />
              </button>
            </div>
          ))}
        </div>
      )}

      <form
        onSubmit={(e) => {
          e.preventDefault();
          onSubmitPrompt(input);
        }}
        className="flex items-center gap-1.5 border-t border-[var(--border-subtle)] bg-[var(--bg-panel)] p-2 sm:gap-2 sm:p-2.5"
      >
        <input
          ref={fileInputRef}
          type="file"
          multiple
          accept="image/png,image/jpeg,image/webp,application/pdf,video/mp4,video/quicktime,video/webm,.png,.jpg,.jpeg,.webp,.pdf,.mp4,.mov,.webm"
          aria-label="Upload photos, PDFs, or videos"
          className="hidden"
          onChange={(e) => {
            if (e.target.files) onAddFiles(e.target.files);
            e.target.value = '';
          }}
        />
        <button
          type="button"
          onClick={() => fileInputRef.current?.click()}
          disabled={isStreaming}
          title="Attach photos, PDFs, or videos"
          aria-label="Attach files"
          className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-secondary)] transition-colors hover:border-[var(--accent-primary)] hover:text-[var(--accent-text)] disabled:opacity-45 sm:h-8 sm:w-8"
        >
          <Paperclip className="h-3.5 w-3.5" />
        </button>
        <input
          type="text"
          value={input}
          onChange={(e) => onInputChange(e.target.value)}
          placeholder={placeholder}
          aria-label="Sarthi question"
          className="r360-input min-w-0 flex-1 rounded-md px-2.5 py-2 text-xs sm:px-3 sm:py-1.5"
        />
        {isStreaming ? (
          <button
            type="button"
            onClick={onStopStreaming}
            aria-label="Stop streaming"
            className="r360-badge-critical inline-flex h-9 shrink-0 items-center gap-1 rounded-md px-2.5 py-1.5 text-xs font-medium sm:h-auto"
          >
            <Square className="h-3 w-3 fill-current" />
            Stop
          </button>
        ) : (
          <button
            type="submit"
            disabled={!input.trim() && attachments.length === 0}
            aria-label="Ask Sarthi"
            className="r360-btn-primary inline-flex h-9 shrink-0 items-center gap-1 rounded-md px-3 py-1.5 text-xs font-medium disabled:opacity-45 sm:h-auto"
          >
            <Send className="h-3.5 w-3.5" />
            {!isDrawer && <span>Ask</span>}
          </button>
        )}
      </form>
    </>
  );
};
