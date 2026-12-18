import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import {
  Bot,
  Check,
  CheckCircle2,
  ChevronDown,
  Copy,
  Eraser,
  ExternalLink,
  FileText,
  Film,
  Image as ImageIcon,
  Info,
  Layers,
  MapPin,
  Navigation,
  Paperclip,
  Plus,
  RotateCcw,
  Send,
  ShieldAlert,
  Sparkles,
  Square,
  Wrench,
  X,
} from 'lucide-react';
import { apiClient } from '../../api/client';
import { useIncident } from '../../context/IncidentContext';
import { ProvenanceBadge } from '../StatusBadges';
import { MarkdownRenderer } from './MarkdownRenderer';
import {
  clearCopilotV2Session,
  getCopilotV2Status,
  streamCopilotChat,
  streamCopilotChatWithFiles,
} from './copilotApi';
import {
  dispatchCopilotMapAction,
  getMapViewportSnapshot,
} from './copilotMapBridge';
import type {
  CopilotChatMessage,
  CopilotMapAction,
  CopilotSourceItem,
  CopilotToolActivityItem,
  CopilotUIContext,
  CopilotV2Status,
  SarthiAttachment,
  SarthiMediaKind,
} from './copilotTypes';

interface CopilotAssistantPanelProps {
  variant: 'page' | 'drawer';
  onClose?: () => void;
}

function makeId(prefix: string): string {
  return `${prefix}_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
}

function formatFriendlyAssistantError(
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

const MAX_SARTHI_ATTACHMENTS = 5;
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

function formatAttachmentBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function classifySarthiFile(
  file: File
): { attachment?: Omit<SarthiAttachment, 'id' | 'previewUrl'>; error?: string } {
  const name = file.name || 'attachment';
  const dotIdx = name.lastIndexOf('.');
  const ext = dotIdx >= 0 ? name.slice(dotIdx).toLowerCase() : '';
  const mime = (file.type || '').toLowerCase();

  let kind: SarthiMediaKind | undefined = MIME_TO_MEDIA[mime];
  let resolvedMime = mime === 'image/jpg' ? 'image/jpeg' : mime;
  if (!kind && ext && EXT_TO_MEDIA[ext]) {
    kind = EXT_TO_MEDIA[ext].kind;
    resolvedMime = EXT_TO_MEDIA[ext].mime;
  }

  if (!kind) {
    return {
      error: `Unsupported file "${name}". Supported: PNG, JPEG, WEBP, PDF, MP4, MOV, WEBM.`,
    };
  }
  if (file.size <= 0) {
    return { error: `File "${name}" is empty.` };
  }
  const maxBytes = MEDIA_MAX_BYTES[kind];
  if (file.size > maxBytes) {
    const maxMb = Math.round(maxBytes / (1024 * 1024));
    return { error: `File "${name}" exceeds the ${maxMb} MB limit for ${kind} uploads.` };
  }

  return {
    attachment: {
      file,
      name,
      size: file.size,
      mimeType: resolvedMime || 'application/octet-stream',
      kind,
    },
  };
}

function AttachmentKindIcon({ kind, className = 'h-3.5 w-3.5' }: { kind: SarthiMediaKind; className?: string }) {
  if (kind === 'image') return <ImageIcon className={className} />;
  if (kind === 'video') return <Film className={className} />;
  return <FileText className={className} />;
}

function mergeUniqueSources(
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

function getSafeExternalUrl(rawUrl?: string | null): string | null {
  if (!rawUrl) return null;
  const trimmed = rawUrl.trim();
  if (trimmed.startsWith('https://') || trimmed.startsWith('http://')) {
    return trimmed;
  }
  return null;
}

function getSuggestedPrompts(
  pathname: string,
  hasIncident: boolean,
  incidentName?: string
): string[] {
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
      'Which settlements are isolated?',
      'Which roads are currently inaccessible?',
      'Where should rescue resources be prioritized?',
      'What are the available alternate rescue routes?',
      ...(incidentName ? [`Generate a quick SITREP for ${incidentName}`] : []),
      'Check live weather & 24h rainfall forecast for this area',
    ];
  }
  return [
    'Summarize the current national disaster situation',
    'Which districts have critical priority scores right now?',
    'Which settlements are isolated?',
    'What rescue teams, hospitals, and shelters are available?',
    'Latest USGS earthquakes & live weather forecast in India',
  ];
}

export const CopilotAssistantPanel: React.FC<CopilotAssistantPanelProps> = ({
  variant,
  onClose,
}) => {
  const { activeIncident, selectIncident, includeDemo } = useIncident();
  const location = useLocation();
  const navigate = useNavigate();

  const [sessionId, setSessionId] = useState<string>(() => makeId('sess'));
  const [contextPinned, setContextPinned] = useState<boolean>(true);
  const [v2Status, setV2Status] = useState<CopilotV2Status | null>(null);
  const [v2Available, setV2Available] = useState<boolean>(true);
  const [legacyProviderLabel, setLegacyProviderLabel] = useState<string>('Active');

  const [input, setInput] = useState('');
  const [messages, setMessages] = useState<CopilotChatMessage[]>([]);
  const [attachments, setAttachments] = useState<SarthiAttachment[]>([]);
  const [fileNotice, setFileNotice] = useState<string | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const [isStreaming, setIsStreaming] = useState(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const abortRef = useRef<AbortController | null>(null);
  const listBottomRef = useRef<HTMLDivElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const previewUrlsRef = useRef<Set<string>>(new Set());

  const revokePreviewUrl = useCallback((url?: string) => {
    if (!url) return;
    if (typeof URL !== 'undefined' && typeof URL.revokeObjectURL === 'function') {
      URL.revokeObjectURL(url);
    }
    previewUrlsRef.current.delete(url);
  }, []);

  useEffect(() => {
    const urls = previewUrlsRef.current;
    return () => {
      for (const url of urls) {
        if (typeof URL !== 'undefined' && typeof URL.revokeObjectURL === 'function') {
          URL.revokeObjectURL(url);
        }
      }
      urls.clear();
    };
  }, []);

  const addSelectedFiles = useCallback(
    (fileList: FileList | File[]) => {
      const incoming = Array.from(fileList);
      if (incoming.length === 0) return;

      const errors: string[] = [];
      setAttachments((prev) => {
        const next = [...prev];
        for (const file of incoming) {
          if (next.length >= MAX_SARTHI_ATTACHMENTS) {
            errors.push(`Maximum ${MAX_SARTHI_ATTACHMENTS} files can be attached per message.`);
            break;
          }
          const check = classifySarthiFile(file);
          if (check.error || !check.attachment) {
            if (check.error) errors.push(check.error);
            continue;
          }
          let previewUrl: string | undefined;
          if (
            check.attachment.kind === 'image' &&
            typeof URL !== 'undefined' &&
            typeof URL.createObjectURL === 'function'
          ) {
            previewUrl = URL.createObjectURL(file);
            previewUrlsRef.current.add(previewUrl);
          }
          next.push({
            ...check.attachment,
            id: makeId('att'),
            previewUrl,
          });
        }
        return next;
      });
      setFileNotice(errors.length > 0 ? errors[0] : null);
    },
    []
  );

  const removeAttachment = useCallback(
    (attId: string) => {
      setAttachments((prev) => {
        const target = prev.find((item) => item.id === attId);
        if (target?.previewUrl) revokePreviewUrl(target.previewUrl);
        return prev.filter((item) => item.id !== attId);
      });
    },
    [revokePreviewUrl]
  );

  const clearAttachedDrafts = useCallback(() => {
    setAttachments((prev) => {
      for (const item of prev) {
        if (item.previewUrl) revokePreviewUrl(item.previewUrl);
      }
      return [];
    });
    setFileNotice(null);
  }, [revokePreviewUrl]);

  const effectiveIncident = contextPinned ? activeIncident : null;

  useEffect(() => {
    setContextPinned(true);
  }, [activeIncident?.id]);

  useEffect(() => {
    let active = true;
    const ctrl = new AbortController();
    getCopilotV2Status(ctrl.signal)
      .then((res) => {
        if (!active) return;
        setV2Status(res);
        setV2Available(true);
      })
      .catch(() => {
        if (!active) return;
        setV2Available(false);
        apiClient
          .getCopilotStatus()
          .then((legacy) => {
            if (!active) return;
            setLegacyProviderLabel(legacy.configured ? 'Sarthi AI' : 'Active');
          })
          .catch(() => {
            if (active) setLegacyProviderLabel('Active');
          });
      });
    return () => {
      active = false;
      ctrl.abort();
    };
  }, []);

  useEffect(() => {
    if (typeof listBottomRef.current?.scrollIntoView === 'function') {
      listBottomRef.current.scrollIntoView({ behavior: 'smooth', block: 'end' });
    }
  }, [messages.length, isStreaming]);

  const suggestedPrompts = useMemo(
    () => getSuggestedPrompts(location.pathname, Boolean(effectiveIncident), effectiveIncident?.name),
    [location.pathname, effectiveIncident]
  );

  const applyMapAction = useCallback(
    (action: CopilotMapAction) => {
      if (action.action_type === 'select_incident' && action.incident_id) {
        selectIncident(action.incident_id);
        return;
      }
      if (action.action_type === 'open_impact_assessment') {
        if (action.incident_id) selectIncident(action.incident_id);
        navigate('/impact');
        return;
      }
      const onMapPage =
        location.pathname === '/command' ||
        location.pathname === '/mapping' ||
        location.pathname === '/impact' ||
        location.pathname === '/rescue' ||
        location.pathname === '/explore';
      if (!onMapPage) {
        navigate('/command');
        window.setTimeout(() => dispatchCopilotMapAction(action), 200);
        return;
      }
      dispatchCopilotMapAction(action);
    },
    [location.pathname, navigate, selectIncident]
  );

  const buildCompactContext = useCallback((): CopilotUIContext => {
    const viewport = getMapViewportSnapshot();
    const mode = location.pathname.replace(/^\//, '') || 'command_center';
    return {
      selected_incident_id: effectiveIncident?.id || null,
      incident_name: effectiveIncident?.name || null,
      district: effectiveIncident?.district || null,
      state: effectiveIncident?.state || null,
      region: effectiveIncident?.country || 'India',
      map_bounds: viewport.map_bounds,
      active_layers: viewport.active_layers,
      analysis_mode: mode,
      include_demo: includeDemo ?? true,
    };
  }, [effectiveIncident, includeDemo, location.pathname]);

  const runDeterministicFallback = useCallback(
    async (assistantId: string, promptText: string, notePrefix?: string) => {
      try {
        const res = await apiClient.queryCopilot(promptText, effectiveIncident?.id);
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId
              ? {
                  ...m,
                  streaming: false,
                  mode: 'deterministic_fallback',
                  content: res.answer,
                  statusNote: notePrefix || res.llm_error || null,
                  verifiedFacts: res.verified_facts,
                  estimates: res.estimates,
                  unavailableInfo: res.unavailable_information,
                  sources: res.sources?.map((s) => ({ name: s.name, type: s.type })),
                  isDemo: res.is_demo,
                  errorCode: null,
                  errorMessage: null,
                }
              : m
          )
        );
      } catch {
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId
              ? {
                  ...m,
                  streaming: false,
                  errorCode: 'fallback_failed',
                  errorMessage: 'Sarthi is temporarily unavailable. Please try again.',
                }
              : m
          )
        );
      }
    },
    [effectiveIncident?.id]
  );

  const sendPrompt = useCallback(
    async (rawPrompt: string, retryFiles?: File[]) => {
      const trimmed = rawPrompt.trim();
      const draftFiles = retryFiles ? [] : attachments;
      const filesToSend = retryFiles ?? draftFiles.map((item) => item.file);
      if ((!trimmed && filesToSend.length === 0) || isStreaming) return;

      const attachmentSummaries = retryFiles
        ? retryFiles.map((file) => {
            const classified = classifySarthiFile(file).attachment;
            return {
              name: file.name,
              kind: classified?.kind ?? 'pdf',
              size: file.size,
            };
          })
        : draftFiles.map((item) => ({
            name: item.name,
            kind: item.kind,
            size: item.size,
          }));

      const hasLargeOrVideo =
        attachmentSummaries.some((a) => a.kind === 'video') ||
        filesToSend.some((f) => f.size > 5 * 1024 * 1024);

      const userMsgId = makeId('usr');
      const assistantMsgId = makeId('ast');

      setInput('');
      setFileNotice(null);
      if (!retryFiles && draftFiles.length > 0) {
        clearAttachedDrafts();
      }
      setIsStreaming(true);
      setMessages((prev) => [
        ...prev,
        {
          id: userMsgId,
          role: 'user',
          content: trimmed,
          attachments: attachmentSummaries.length > 0 ? attachmentSummaries : undefined,
          attachmentFiles: filesToSend.length > 0 ? filesToSend : undefined,
        },
        {
          id: assistantMsgId,
          role: 'assistant',
          content: '',
          streaming: true,
          mode: 'gemini_stream',
          statusNote:
            filesToSend.length > 0
              ? hasLargeOrVideo
                ? 'Uploading media to Sarthi...'
                : 'Uploading attachments and analyzing...'
              : 'Connecting to intelligence tools...',
          toolActivity: [],
          mapActions: [],
        },
      ]);

      const controller = new AbortController();
      abortRef.current = controller;

      if (!v2Available) {
        await runDeterministicFallback(
          assistantMsgId,
          trimmed || 'Summarize the current disaster situation',
          filesToSend.length > 0
            ? 'Attached media analysis requires Sarthi AI connectivity; showing grounded local data summary.'
            : undefined
        );
        setIsStreaming(false);
        abortRef.current = null;
        return;
      }

      let missingKeyFallback = false;
      try {
        const streamCall =
          filesToSend.length > 0
            ? (onEvent: Parameters<typeof streamCopilotChat>[1]) =>
                streamCopilotChatWithFiles(
                  {
                    message: trimmed,
                    sessionId,
                    context: buildCompactContext(),
                    files: filesToSend,
                    signal: controller.signal,
                  },
                  onEvent
                )
            : (onEvent: Parameters<typeof streamCopilotChat>[1]) =>
                streamCopilotChat(
                  {
                    message: trimmed,
                    sessionId,
                    context: buildCompactContext(),
                    signal: controller.signal,
                  },
                  onEvent
                );

        await streamCall(
          (evt) => {
            if (evt.event === 'status') {
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantMsgId ? { ...m, statusNote: evt.data.message || null, model: evt.data.model } : m
                )
              );
            } else if (evt.event === 'tool_start') {
              const newItem: CopilotToolActivityItem = {
                tool: evt.data.tool,
                label: evt.data.label,
                status: 'running',
              };
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantMsgId
                    ? {
                        ...m,
                        statusNote: evt.data.label || `Running ${evt.data.tool}...`,
                        toolActivity: [...(m.toolActivity || []), newItem],
                      }
                    : m
                )
              );
            } else if (evt.event === 'tool_result') {
              setMessages((prev) =>
                prev.map((m) => {
                  if (m.id !== assistantMsgId) return m;
                  const updated = [...(m.toolActivity || [])];
                  const idx = updated.findIndex(
                    (it) => it.tool === evt.data.tool && it.status === 'running'
                  );
                  const completed: CopilotToolActivityItem = {
                    tool: evt.data.tool,
                    label: idx >= 0 ? updated[idx].label : undefined,
                    status: evt.data.status,
                    cached: evt.data.cached,
                    duration_ms: evt.data.duration_ms,
                    summary: evt.data.summary,
                  };
                  if (idx >= 0) updated[idx] = completed;
                  else updated.push(completed);
                  return { ...m, toolActivity: updated };
                })
              );
            } else if (evt.event === 'sources') {
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantMsgId
                    ? { ...m, sources: mergeUniqueSources(m.sources, evt.data.sources) }
                    : m
                )
              );
            } else if (evt.event === 'token') {
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantMsgId
                    ? { ...m, content: `${m.content}${evt.data.text}`, statusNote: null }
                    : m
                )
              );
            } else if (evt.event === 'map_action') {
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantMsgId
                    ? { ...m, mapActions: [...(m.mapActions || []), evt.data] }
                    : m
                )
              );
            } else if (evt.event === 'error') {
              if (evt.data.code === 'missing_api_key') {
                missingKeyFallback = true;
              } else {
                setMessages((prev) =>
                  prev.map((m) =>
                    m.id === assistantMsgId
                      ? {
                          ...m,
                          streaming: false,
                          statusNote: null,
                          errorCode: evt.data.code,
                          errorMessage: evt.data.message,
                        }
                      : m
                  )
                );
              }
            } else if (evt.event === 'done') {
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantMsgId
                    ? {
                        ...m,
                        streaming: false,
                        statusNote: null,
                        model: evt.data.model || m.model,
                        content: m.content || evt.data.answer || '',
                        durationMs: evt.data.duration_ms,
                        toolActivity:
                          evt.data.tool_activity && evt.data.tool_activity.length > 0
                            ? evt.data.tool_activity
                            : m.toolActivity,
                        sources: mergeUniqueSources(m.sources, evt.data.sources),
                        mapActions:
                          evt.data.map_actions && evt.data.map_actions.length > 0
                            ? evt.data.map_actions
                            : m.mapActions,
                      }
                    : m
                )
              );
            } else if (evt.event === 'cancelled') {
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantMsgId
                    ? {
                        ...m,
                        streaming: false,
                        statusNote: 'Generation stopped by operator.',
                      }
                    : m
                )
              );
            }
          }
        );

        if (missingKeyFallback) {
          await runDeterministicFallback(
            assistantMsgId,
            trimmed || 'Summarize the current disaster situation',
            'Sarthi is operating in deterministic geospatial grounding mode.'
          );
        }
      } catch (err) {
        if (err instanceof DOMException && err.name === 'AbortError') {
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantMsgId
                ? { ...m, streaming: false, statusNote: 'Generation cancelled.' }
                : m
            )
          );
        } else {
          const msg = err instanceof Error ? err.message : '';
          const status = (err as { status?: number })?.status;
          if (status === 404 || msg.includes('HTTP 404')) {
            setV2Available(false);
            await runDeterministicFallback(
              assistantMsgId,
              trimmed || 'Summarize the current disaster situation'
            );
          } else if (status === 422) {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId
                  ? {
                      ...m,
                      streaming: false,
                      statusNote: null,
                      errorCode: 'validation_error',
                      errorMessage: formatFriendlyAssistantError('validation_error', msg),
                    }
                  : m
              )
            );
          } else {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId
                  ? {
                      ...m,
                      streaming: false,
                      statusNote: null,
                      errorCode: 'stream_error',
                      errorMessage: formatFriendlyAssistantError('stream_error'),
                    }
                  : m
              )
            );
          }
        }
      } finally {
        setMessages((prev) =>
          prev.map((m) => (m.id === assistantMsgId && m.streaming ? { ...m, streaming: false } : m))
        );
        setIsStreaming(false);
        abortRef.current = null;
      }
    },
    [attachments, buildCompactContext, clearAttachedDrafts, isStreaming, runDeterministicFallback, sessionId, v2Available]
  );

  const stopStreaming = () => {
    abortRef.current?.abort();
  };

  const handleNewChat = () => {
    abortRef.current?.abort();
    void clearCopilotV2Session(sessionId, false).catch(() => {});
    clearAttachedDrafts();
    setMessages([]);
    setSessionId(makeId('sess'));
  };

  const handleClearContext = () => {
    abortRef.current?.abort();
    void clearCopilotV2Session(sessionId, true).catch(() => {});
    clearAttachedDrafts();
    setContextPinned(false);
    setSessionId(makeId('sess'));
  };

  const handleCopy = async (id: string, text: string) => {
    try {
      await navigator.clipboard?.writeText(text);
      setCopiedId(id);
      window.setTimeout(() => setCopiedId((cur) => (cur === id ? null : cur)), 1600);
    } catch {
      // Clipboard unavailable in restricted browser context
    }
  };

  const activeProviderBadge = v2Status?.configured
    ? 'Sarthi AI'
    : v2Available
    ? 'Active'
    : legacyProviderLabel;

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
          <div className="rounded-lg border border-[var(--accent-primary)] bg-[var(--bg-panel)] px-4 py-2.5 text-xs font-semibold text-[var(--accent-primary)] shadow-sm">
            Drop images, PDFs, or videos to attach to Sarthi
          </div>
        </div>
      )}
      {/* Header Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] bg-[var(--bg-panel)] px-3.5 py-2.5">
        <div className="flex min-w-0 items-center gap-2">
          <Bot className="h-4 w-4 shrink-0 text-[var(--accent-primary)]" />
          <span className="truncate font-semibold text-[var(--text-primary)]">
            {isDrawer ? 'Sarthi' : 'Sarthi — RELIEF360 Disaster Intelligence'}
          </span>
          {effectiveIncident && (
            <ProvenanceBadge
              isDemo={effectiveIncident.is_demo}
              mode={effectiveIncident.mode}
              dataRole={effectiveIncident.data_role}
            />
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

      {/* Compact Context Pill */}
      <div className="flex flex-wrap items-center gap-1.5 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)]/70 px-3.5 py-1.5 text-[10px] text-[var(--text-muted)]">
        <span className="shrink-0 font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
          Context:
        </span>
        <span className="min-w-0 flex-1 truncate">
          {effectiveIncident
            ? `${effectiveIncident.name} (${effectiveIncident.district || effectiveIncident.state || 'Scoped'})`
            : 'National / Global Overview (Unpinned)'}
        </span>
        <span className="shrink-0 font-mono-data">Read-Only Tools</span>
      </div>

      {/* Message Stream */}
      <div className="flex-1 space-y-3 overflow-y-auto p-3.5">
        {messages.length === 0 ? (
          <div className="space-y-3">
            <div className="r360-panel rounded-lg p-4 text-center space-y-1.5">
              <Bot className="mx-auto h-6 w-6 text-[var(--accent-primary)]" />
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
                    className="inline-flex items-center gap-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-panel)] px-2.5 py-1 text-left text-[11px] text-[var(--text-secondary)] transition-colors hover:border-[var(--accent-primary)] hover:text-[var(--accent-primary)] disabled:opacity-50"
                  >
                    <Sparkles className="h-3 w-3 shrink-0 text-[var(--accent-primary)]" />
                    {q}
                  </button>
                ))}
              </div>
            </div>
          </div>
        ) : (
          messages.map((msg, idx) => {
            if (msg.role === 'user') {
              return (
                <div key={msg.id} className="flex justify-end">
                  <div className="max-w-[85%] space-y-1.5 rounded-lg border border-[var(--accent-primary)]/30 bg-[var(--accent-surface)] px-3 py-2 text-xs font-medium text-[var(--text-primary)]">
                    {msg.attachments && msg.attachments.length > 0 && (
                      <div className="flex flex-wrap gap-1.5">
                        {msg.attachments.map((att, attIdx) => (
                          <span
                            key={`${att.name}-${attIdx}`}
                            className="inline-flex items-center gap-1 rounded border border-[var(--border-subtle)] bg-[var(--bg-panel)] px-2 py-0.5 text-[10px] font-medium text-[var(--text-secondary)]"
                          >
                            <AttachmentKindIcon kind={att.kind} className="h-3 w-3 text-[var(--accent-primary)]" />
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

            const prevUserTurn = idx > 0 && messages[idx - 1].role === 'user' ? messages[idx - 1] : null;

            return (
              <article
                key={msg.id}
                className="r360-panel space-y-2.5 rounded-lg p-3.5"
              >
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] pb-1.5 text-[10px] text-[var(--text-muted)]">
                  <div className="flex items-center gap-1.5">
                    <Bot className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
                    <span className="font-semibold text-[var(--text-secondary)]">
                      {msg.mode === 'deterministic_fallback' ? 'Sarthi · Grounded' : 'Sarthi'}
                    </span>
                    {msg.isDemo !== undefined && <ProvenanceBadge isDemo={msg.isDemo} />}
                    {msg.durationMs !== undefined && (
                      <span className="font-mono-data">{Math.round(msg.durationMs)} ms</span>
                    )}
                  </div>
                  <div className="flex items-center gap-1">
                    {msg.content && (
                      <button
                        type="button"
                        onClick={() => void handleCopy(msg.id, msg.content)}
                        aria-label="Copy response"
                        className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                      >
                        {copiedId === msg.id ? (
                          <>
                            <Check className="h-3 w-3 text-emerald-500" />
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
                        onClick={() => void sendPrompt(prevUserTurn.content, prevUserTurn.attachmentFiles)}
                        aria-label="Retry prompt"
                        className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                      >
                        <RotateCcw className="h-3 w-3" />
                        Retry
                      </button>
                    )}
                  </div>
                </div>

                {/* Live Tool Activity Indicator */}
                {msg.streaming && msg.statusNote && (
                  <div
                    role="status"
                    className="flex items-center gap-2 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-[11px] text-[var(--accent-primary)]"
                  >
                    <span className="h-2 w-2 animate-pulse rounded-full bg-[var(--accent-primary)]" />
                    <span>{msg.statusNote}</span>
                  </div>
                )}

                {msg.toolActivity && msg.toolActivity.some((t) => t.status === 'running') && (
                  <div className="flex flex-wrap gap-1.5">
                    {msg.toolActivity
                      .filter((t) => t.status === 'running')
                      .map((t, i) => (
                        <span
                          key={`${t.tool}-${i}`}
                          className="inline-flex items-center gap-1 rounded-full border border-[var(--accent-primary)]/40 bg-[var(--accent-surface)] px-2 py-0.5 text-[10px] text-[var(--accent-primary)]"
                        >
                          <Wrench className="h-2.5 w-2.5 animate-spin" />
                          {t.label || t.tool}
                        </span>
                      ))}
                  </div>
                )}

                {/* Non-streaming status note (fallback / cancelled) */}
                {!msg.streaming && msg.statusNote && (
                  <div className="rounded-md border border-amber-300 bg-amber-50/80 px-2.5 py-1.5 text-[11px] text-amber-900 dark:border-amber-500/35 dark:bg-amber-950/30 dark:text-amber-200">
                    {msg.statusNote}
                  </div>
                )}

                {/* Friendly Error Display (no raw provider/model codes shown to user) */}
                {msg.errorMessage && (
                  <div className="rounded-md border border-red-300 bg-red-50 px-2.5 py-2 text-[11px] text-red-700 dark:border-red-500/40 dark:bg-red-950/30 dark:text-red-300">
                    <div>{formatFriendlyAssistantError(msg.errorCode, msg.errorMessage)}</div>
                  </div>
                )}

                {/* Streamed / Rendered Markdown Body */}
                {msg.content ? (
                  <MarkdownRenderer content={msg.content} />
                ) : msg.streaming ? (
                  <div className="space-y-1.5">
                    <div className="r360-skeleton h-3.5 w-4/5 rounded" />
                    <div className="r360-skeleton h-3.5 w-2/3 rounded" />
                  </div>
                ) : null}

                {/* Structured Fallback Epistemic Cards */}
                {(msg.verifiedFacts?.length || msg.estimates?.length || msg.unavailableInfo?.length) ? (
                  <div className="grid grid-cols-1 gap-2 md:grid-cols-3">
                    {msg.verifiedFacts && msg.verifiedFacts.length > 0 && (
                      <div className="rounded-lg border border-emerald-300 bg-emerald-50/60 p-2 dark:border-emerald-500/30 dark:bg-emerald-950/20">
                        <div className="mb-1 flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider text-emerald-700 dark:text-emerald-300">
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
                      <div className="rounded-lg border border-sky-300 bg-sky-50/60 p-2 dark:border-sky-500/30 dark:bg-sky-950/20">
                        <div className="mb-1 flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider text-sky-700 dark:text-sky-300">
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
                      <div className="rounded-lg border border-amber-300 bg-amber-50/60 p-2 dark:border-amber-500/30 dark:bg-amber-950/20">
                        <div className="mb-1 flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider text-amber-800 dark:text-amber-300">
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

                {/* Validated Map Action Buttons */}
                {msg.mapActions && msg.mapActions.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 border-t border-[var(--border-subtle)] pt-2">
                    {msg.mapActions.map((act, i) => (
                      <button
                        key={`${act.action_type}-${i}`}
                        type="button"
                        onClick={() => applyMapAction(act)}
                        className="inline-flex items-center gap-1.5 rounded-md border border-[var(--accent-primary)]/40 bg-[var(--accent-surface)] px-2.5 py-1 text-[11px] font-medium text-[var(--accent-primary)] hover:opacity-90"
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

                {/* Collapsible Sources & Tool Activity */}
                {((msg.toolActivity && msg.toolActivity.length > 0) ||
                  (msg.sources && msg.sources.length > 0)) && (
                  <details className="group border-t border-[var(--border-subtle)] pt-2 text-[10px] text-[var(--text-muted)]">
                    <summary className="flex cursor-pointer list-none items-center gap-1 font-semibold uppercase tracking-wider text-[var(--text-secondary)] hover:text-[var(--text-primary)]">
                      <ChevronDown className="h-3 w-3 transition-transform group-open:rotate-180" />
                      Sources &amp; Tool Activity (
                      {(msg.toolActivity?.length || 0) + (msg.sources?.length || 0)})
                    </summary>
                    <div className="mt-1.5 space-y-1">
                      {msg.toolActivity?.map((ta, i) => (
                        <div
                          key={`${ta.tool}-${i}`}
                          className="flex flex-wrap items-center justify-between gap-2 rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1"
                        >
                          <span className="font-mono-data text-[var(--text-primary)]">
                            {ta.summary || ta.tool}
                          </span>
                          <span className="flex items-center gap-1.5">
                            {ta.cached && (
                              <span className="rounded bg-[var(--accent-surface)] px-1 text-[9px] text-[var(--accent-primary)]">
                                cached
                              </span>
                            )}
                            {ta.duration_ms !== undefined && (
                              <span className="font-mono-data">{Math.round(ta.duration_ms)}ms</span>
                            )}
                            <span
                              className={
                                ta.status === 'ok'
                                  ? 'text-emerald-600 dark:text-emerald-400'
                                  : 'text-amber-600 dark:text-amber-400'
                              }
                            >
                              {ta.status}
                            </span>
                          </span>
                        </div>
                      ))}
                      {msg.sources?.map((src, i) => {
                        const safeHref = getSafeExternalUrl(src.url);
                        if (safeHref) {
                          return (
                            <a
                              key={`${src.name}-${i}`}
                              href={safeHref}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="mr-1.5 inline-flex items-center gap-1 rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-1.5 py-0.5 text-[var(--accent-primary)] hover:border-[var(--accent-primary)]"
                            >
                              <ExternalLink className="h-2.5 w-2.5 shrink-0" />
                              <span className="max-w-[220px] truncate">{src.name}</span>
                              <span className="text-[9px] text-[var(--text-muted)]">({src.type})</span>
                            </a>
                          );
                        }
                        return (
                          <span
                            key={`${src.name}-${i}`}
                            className="mr-1.5 inline-block rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-1.5 py-0.5"
                          >
                            {src.name} ({src.type})
                          </span>
                        );
                      })}
                    </div>
                  </details>
                )}
              </article>
            );
          })
        )}
        <div ref={listBottomRef} />
      </div>

      {/* Quick Prompt Chips when conversation already active (page mode) */}
      {!isDrawer && messages.length > 0 && (
        <div className="flex gap-1.5 overflow-x-auto border-t border-[var(--border-subtle)] bg-[var(--bg-surface)]/50 px-3.5 py-1.5">
          {suggestedPrompts.slice(0, 4).map((q) => (
            <button
              key={q}
              type="button"
              disabled={isStreaming}
              onClick={() => void sendPrompt(q)}
              className="shrink-0 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-panel)] px-2 py-0.5 text-[10px] text-[var(--text-secondary)] hover:border-[var(--accent-primary)] hover:text-[var(--accent-primary)] disabled:opacity-50"
            >
              {q}
            </button>
          ))}
        </div>
      )}

      {/* Attachment Validation Notice & Preview Chips */}
      {fileNotice && (
        <div
          role="alert"
          className="flex items-center justify-between gap-2 border-t border-amber-300/60 bg-amber-50/90 px-3 py-1.5 text-[11px] text-amber-900 dark:border-amber-500/35 dark:bg-amber-950/40 dark:text-amber-200"
        >
          <span>{fileNotice}</span>
          <button
            type="button"
            onClick={() => setFileNotice(null)}
            aria-label="Dismiss attachment notice"
            className="rounded p-0.5 hover:bg-amber-200/60 dark:hover:bg-amber-900/50"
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
                <img
                  src={att.previewUrl}
                  alt={att.name}
                  className="h-5 w-5 rounded object-cover"
                />
              ) : (
                <AttachmentKindIcon kind={att.kind} className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
              )}
              <span className="max-w-[140px] truncate font-medium">{att.name}</span>
              <span className="font-mono-data text-[10px] text-[var(--text-muted)]">
                {formatAttachmentBytes(att.size)}
              </span>
              <button
                type="button"
                onClick={() => removeAttachment(att.id)}
                aria-label={`Remove ${att.name}`}
                className="rounded p-0.5 text-[var(--text-muted)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
              >
                <X className="h-3 w-3" />
              </button>
            </div>
          ))}
        </div>
      )}

      {/* Composer Bar */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void sendPrompt(input);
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
            if (e.target.files) addSelectedFiles(e.target.files);
            e.target.value = '';
          }}
        />
        <button
          type="button"
          onClick={() => fileInputRef.current?.click()}
          disabled={isStreaming}
          title="Attach photos, PDFs, or videos"
          aria-label="Attach files"
          className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-secondary)] transition-colors hover:border-[var(--accent-primary)] hover:text-[var(--accent-primary)] disabled:opacity-45 sm:h-8 sm:w-8"
        >
          <Paperclip className="h-3.5 w-3.5" />
        </button>
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder={
            effectiveIncident
              ? `Ask Sarthi about ${effectiveIncident.name}...`
              : 'Ask Sarthi across active disasters...'
          }
          aria-label="Sarthi question"
          className="r360-input min-w-0 flex-1 rounded-md px-2.5 py-2 text-xs sm:px-3 sm:py-1.5"
        />
        {isStreaming ? (
          <button
            type="button"
            onClick={stopStreaming}
            aria-label="Stop streaming"
            className="inline-flex h-9 shrink-0 items-center gap-1 rounded-md border border-red-400/60 bg-red-500/10 px-2.5 py-1.5 text-xs font-medium text-red-600 dark:text-red-300 sm:h-auto"
          >
            <Square className="h-3 w-3 fill-current" />
            Stop
          </button>
        ) : (
          <button
            type="submit"
            disabled={!input.trim() && attachments.length === 0}
            aria-label="Ask Sarthi"
            className="inline-flex h-9 shrink-0 items-center gap-1 rounded-md bg-[var(--accent-primary)] px-3 py-1.5 text-xs font-medium text-white transition-opacity hover:opacity-90 disabled:opacity-45 sm:h-auto"
          >
            <Send className="h-3.5 w-3.5" />
            {!isDrawer && <span>Ask</span>}
          </button>
        )}
      </form>
    </div>
  );
};
