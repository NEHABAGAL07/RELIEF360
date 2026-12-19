import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { apiClient } from '../../api/client';
import { useIncident } from '../../context/IncidentContext';
import {
  clearCopilotV2Session,
  getCopilotV2Status,
  streamCopilotChat,
  streamCopilotChatWithFiles,
} from './copilotApi';
import { dispatchCopilotMapAction, getMapViewportSnapshot } from './copilotMapBridge';
import type {
  CopilotChatMessage,
  CopilotMapAction,
  CopilotUIContext,
  CopilotV2Status,
  SarthiAttachment,
} from './copilotTypes';
import {
  classifySarthiFile,
  formatFriendlyAssistantError,
  getSuggestedPrompts,
  makeSarthiId,
} from './sarthiHelpers';
import { reduceAssistantMessageFromEvent } from './sseEventReducer';

interface UseCopilotStreamSessionParams {
  attachments: SarthiAttachment[];
  clearAttachedDrafts: () => void;
}

export function useCopilotStreamSession({
  attachments,
  clearAttachedDrafts,
}: UseCopilotStreamSessionParams) {
  const { activeIncident, selectIncident, includeDemo, dataMode } = useIncident();
  const effectiveMode: 'demo' | 'live' =
    dataMode ?? (includeDemo === true ? 'demo' : 'live');
  const isLiveMode = effectiveMode === 'live';
  const location = useLocation();
  const navigate = useNavigate();

  const [sessionId, setSessionId] = useState<string>(() => makeSarthiId('sess'));
  const prevModeRef = useRef<'demo' | 'live'>(effectiveMode);
  const [contextPinned, setContextPinned] = useState<boolean>(true);
  const [v2Status, setV2Status] = useState<CopilotV2Status | null>(null);
  const [v2Available, setV2Available] = useState<boolean>(true);
  const [legacyProviderLabel, setLegacyProviderLabel] = useState<string>('Active');

  const [input, setInput] = useState('');
  const [messages, setMessages] = useState<CopilotChatMessage[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const abortRef = useRef<AbortController | null>(null);
  const listBottomRef = useRef<HTMLDivElement | null>(null);

  const effectiveIncident = !isLiveMode && contextPinned ? activeIncident : null;

  useEffect(() => {
    setContextPinned(true);
  }, [activeIncident?.id]);

  useEffect(() => {
    if (prevModeRef.current !== effectiveMode) {
      const oldSession = sessionId;
      prevModeRef.current = effectiveMode;
      abortRef.current?.abort();
      void clearCopilotV2Session(oldSession, false).catch(() => {});
      setSessionId(makeSarthiId('sess'));
    }
  }, [effectiveMode, sessionId]);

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
    () =>
      getSuggestedPrompts(
        location.pathname,
        Boolean(effectiveIncident),
        effectiveIncident?.name,
        isLiveMode
      ),
    [location.pathname, effectiveIncident, isLiveMode]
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
    const mode = isLiveMode ? 'live' : location.pathname.replace(/^\//, '') || 'command_center';
    return {
      selected_incident_id: isLiveMode ? null : effectiveIncident?.id || null,
      incident_name: isLiveMode ? null : effectiveIncident?.name || null,
      district: isLiveMode ? null : effectiveIncident?.district || null,
      state: isLiveMode ? null : effectiveIncident?.state || null,
      region: (!isLiveMode && effectiveIncident?.country) || 'India',
      map_bounds: viewport.map_bounds,
      active_layers: viewport.active_layers,
      analysis_mode: mode,
      include_demo: !isLiveMode,
    };
  }, [effectiveIncident, isLiveMode, location.pathname]);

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
              name: file.name || 'attachment',
              kind: classified?.kind || ('image' as const),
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

      const userMsgId = makeSarthiId('usr');
      const assistantMsgId = makeSarthiId('ast');

      setInput('');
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
      let bufferedTokens = '';
      let rafHandle: number | null = null;
      let timeoutHandle: number | null = null;
      let lastFlushAt = 0;

      const cancelScheduledFlush = () => {
        if (rafHandle !== null && typeof window.cancelAnimationFrame === 'function') {
          window.cancelAnimationFrame(rafHandle);
          rafHandle = null;
        }
        if (timeoutHandle !== null) {
          window.clearTimeout(timeoutHandle);
          timeoutHandle = null;
        }
      };

      const flushBufferedTokens = () => {
        cancelScheduledFlush();
        if (!bufferedTokens) return;
        const batched = bufferedTokens;
        bufferedTokens = '';
        lastFlushAt = typeof performance !== 'undefined' ? performance.now() : Date.now();
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantMsgId
              ? reduceAssistantMessageFromEvent(m, { event: 'token', data: { text: batched } })
              : m
          )
        );
      };

      const scheduleTokenFlush = () => {
        if (rafHandle !== null || timeoutHandle !== null) return;
        const now = typeof performance !== 'undefined' ? performance.now() : Date.now();
        const waitMs = Math.max(0, 35 - (now - lastFlushAt));
        const flushOnFrame = () => {
          timeoutHandle = null;
          if (typeof window.requestAnimationFrame === 'function') {
            rafHandle = window.requestAnimationFrame(() => {
              rafHandle = null;
              flushBufferedTokens();
            });
          } else {
            flushBufferedTokens();
          }
        };
        if (waitMs > 0) {
          timeoutHandle = window.setTimeout(flushOnFrame, waitMs);
        } else {
          flushOnFrame();
        }
      };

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

        await streamCall((evt) => {
          if (evt.event === 'error' && evt.data.code === 'missing_api_key') {
            cancelScheduledFlush();
            bufferedTokens = '';
            missingKeyFallback = true;
            return;
          }
          if (evt.event === 'token') {
            bufferedTokens += evt.data.text;
            scheduleTokenFlush();
            return;
          }
          flushBufferedTokens();
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantMsgId ? reduceAssistantMessageFromEvent(m, evt) : m
            )
          );
        });

        flushBufferedTokens();
        if (missingKeyFallback) {
          await runDeterministicFallback(
            assistantMsgId,
            trimmed || 'Summarize the current disaster situation',
            'Sarthi is operating in deterministic geospatial grounding mode.'
          );
        }
      } catch (err) {
        flushBufferedTokens();
        if (err instanceof DOMException && err.name === 'AbortError') {
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantMsgId ? { ...m, streaming: false, statusNote: 'Generation cancelled.' } : m
            )
          );
        } else {
          const msg = err instanceof Error ? err.message : '';
          const status = (err as { status?: number })?.status;
          if (status === 404 || msg.includes('HTTP 404')) {
            setV2Available(false);
            await runDeterministicFallback(assistantMsgId, trimmed || 'Summarize the current disaster situation');
          } else {
            const errorCode = status === 422 ? 'validation_error' : 'stream_error';
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId
                  ? {
                      ...m,
                      streaming: false,
                      statusNote: null,
                      errorCode,
                      errorMessage: formatFriendlyAssistantError(
                        errorCode,
                        status === 422 ? msg : undefined
                      ),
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

  const stopStreaming = () => abortRef.current?.abort();

  const handleNewChat = () => {
    abortRef.current?.abort();
    void clearCopilotV2Session(sessionId, false).catch(() => {});
    clearAttachedDrafts();
    setMessages([]);
    setSessionId(makeSarthiId('sess'));
  };

  const handleClearContext = () => {
    abortRef.current?.abort();
    void clearCopilotV2Session(sessionId, true).catch(() => {});
    clearAttachedDrafts();
    setContextPinned(false);
    setSessionId(makeSarthiId('sess'));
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

  return {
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
  };
}
