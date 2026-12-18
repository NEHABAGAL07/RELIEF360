import React from 'react';
import { FileText, Film, Image as ImageIcon } from 'lucide-react';
import type {
  CopilotSourceItem,
  SarthiAttachment,
  SarthiMediaKind,
} from './copilotTypes';

export function makeSarthiId(prefix: string): string {
  return `${prefix}_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
}

export function formatFriendlyAssistantError(
  errorCode?: string | null,
  detailMessage?: string | null
): string {
  if (errorCode === 'rate_limited') {
    return 'Sarthi is temporarily unavailable due to high demand. Please try again.';
  }
  if (errorCode === 'timeout') {
    return 'Sarthi timed out while analyzing disaster data. Please try again.';
  }
  if (errorCode === 'validation_error' || errorCode === 'file_processing_error') {
    if (detailMessage && !/gemini/i.test(detailMessage)) {
      return detailMessage;
    }
    return 'Sarthi could not process the attached file. Please verify its format and size and try again.';
  }
  return 'Sarthi is temporarily unavailable. Please try again.';
}

export const MAX_SARTHI_ATTACHMENTS = 5;

const MEDIA_MAX_BYTES: Record<SarthiMediaKind, number> = {
  image: 20 * 1024 * 1024,
  pdf: 50 * 1024 * 1024,
  video: 100 * 1024 * 1024,
};

const MIME_TO_MEDIA: Record<string, SarthiMediaKind> = {
  'image/png': 'image',
  'image/jpeg': 'image',
  'image/jpg': 'image',
  'image/webp': 'image',
  'application/pdf': 'pdf',
  'video/mp4': 'video',
  'video/quicktime': 'video',
  'video/webm': 'video',
};

const EXT_TO_MEDIA: Record<string, { kind: SarthiMediaKind; mime: string }> = {
  '.png': { kind: 'image', mime: 'image/png' },
  '.jpg': { kind: 'image', mime: 'image/jpeg' },
  '.jpeg': { kind: 'image', mime: 'image/jpeg' },
  '.webp': { kind: 'image', mime: 'image/webp' },
  '.pdf': { kind: 'pdf', mime: 'application/pdf' },
  '.mp4': { kind: 'video', mime: 'video/mp4' },
  '.mov': { kind: 'video', mime: 'video/quicktime' },
  '.webm': { kind: 'video', mime: 'video/webm' },
};

export function formatAttachmentBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function classifySarthiFile(
  file: File
): { attachment?: Omit<SarthiAttachment, 'id' | 'previewUrl'>; error?: string } {
  const name = file.name || 'attachment';
  const dotIdx = name.lastIndexOf('.');
  const ext = dotIdx >= 0 ? name.slice(dotIdx).toLowerCase() : '';
  const mime = (file.type || '').split(';')[0].trim().toLowerCase();

  let kind: SarthiMediaKind | undefined = MIME_TO_MEDIA[mime];
  let normalizedMime = mime;
  if (!kind && ext && EXT_TO_MEDIA[ext]) {
    kind = EXT_TO_MEDIA[ext].kind;
    normalizedMime = normalizedMime || EXT_TO_MEDIA[ext].mime;
  }

  if (!kind) {
    return {
      error: `Unsupported file "${name}". Supported formats: PNG, JPEG, WEBP images, PDF, or MP4/MOV/WEBM videos.`,
    };
  }
  if (file.size <= 0) {
    return { error: `Attached file "${name}" is empty.` };
  }
  const maxBytes = MEDIA_MAX_BYTES[kind];
  if (file.size > maxBytes) {
    const limitMb = Math.round(maxBytes / (1024 * 1024));
    return { error: `"${name}" exceeds the ${limitMb} MB ${kind} upload limit.` };
  }

  return {
    attachment: {
      file,
      name,
      size: file.size,
      mimeType: normalizedMime || 'application/octet-stream',
      kind,
    },
  };
}

export const AttachmentKindIcon: React.FC<{
  kind: SarthiMediaKind;
  className?: string;
}> = ({ kind, className = 'h-3.5 w-3.5' }) => {
  if (kind === 'image') return <ImageIcon className={className} />;
  if (kind === 'video') return <Film className={className} />;
  return <FileText className={className} />;
};

export function mergeUniqueSources(
  existing: CopilotSourceItem[] | undefined,
  incoming: CopilotSourceItem[] | undefined
): CopilotSourceItem[] | undefined {
  if ((!existing || existing.length === 0) && (!incoming || incoming.length === 0)) {
    return existing;
  }
  const merged: CopilotSourceItem[] = [];
  const seen = new Set<string>();
  for (const src of [...(existing || []), ...(incoming || [])]) {
    const key = `${src.url || ''}::${src.name}`;
    if (seen.has(key)) continue;
    seen.add(key);
    merged.push(src);
  }
  return merged;
}

export function getSafeExternalUrl(rawUrl?: string | null): string | null {
  if (!rawUrl) return null;
  const trimmed = rawUrl.trim();
  if (trimmed.startsWith('https://') || trimmed.startsWith('http://')) {
    return trimmed;
  }
  return null;
}

export function formatCleanSourceTitle(rawName?: string | null): string {
  let clean = (rawName || '').trim();
  let prev = '';
  while (clean !== prev) {
    prev = clean;
    clean = clean
      .replace(
        /\s*\((?:LIVE\s+WEB(?:\s*\/\s*(?:API|SEARCH)|\s+SEARCH)?|RELIEF360(?:\s+DB)?(?:\s*\(?(?:DEMO\s+DATA|Live\s+Mode)\)?)?|DEMO\s+DATA|(?:get|analyse|analyze|calculate|compare|recommend|search|generate|propose|live)_[a-z0-9_]*\.{0,3})\s*\)?\s*$/i,
        ''
      )
      .trim();
  }
  return clean || (rawName || '').trim();
}

export function getSuggestedPrompts(
  pathname: string,
  hasIncident: boolean,
  incidentName?: string,
  isLiveMode = false
): string[] {
  if (isLiveMode) {
    return [
      'Live weather & 24h rainfall forecast in Assam',
      'Latest USGS earthquakes in India',
      'Latest breaking news on cyclones or floods in India today',
      'Give Assam disaster information 2025',
    ];
  }
  if (pathname.startsWith('/impact')) {
    return [
      'Summarize the current disaster situation',
      'Which areas have the highest verified exposure?',
      'Which settlements are isolated?',
      'Inspect satellite SAR scenes and flood validation accuracy',
    ];
  }
  if (pathname.startsWith('/rescue')) {
    return [
      'Which settlements are isolated?',
      'Which roads are currently inaccessible?',
      'What are the available alternate rescue routes?',
      'Where should rescue resources be prioritized?',
    ];
  }
  if (hasIncident) {
    return [
      'Summarize the current disaster situation',
      `Which settlements are isolated in ${incidentName || 'this incident'}?`,
      'Recommend alternate rescue routes and resource priorities',
      'Generate an operational Situation Report',
    ];
  }
  return [
    'Summarize the current national disaster situation',
    'Which districts have critical priority alerts?',
    'Check rescue team, hospital, and relief shelter readiness',
    'List active disaster incidents and show focus location',
  ];
}
