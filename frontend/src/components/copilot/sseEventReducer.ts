import type {
  CopilotChatMessage,
  CopilotSSEEvent,
  CopilotToolActivityItem,
} from './copilotTypes';
import { mergeUniqueSources } from './sarthiHelpers';

export function reduceAssistantMessageFromEvent(
  msg: CopilotChatMessage,
  evt: CopilotSSEEvent
): CopilotChatMessage {
  if (evt.event === 'status') {
    return { ...msg, statusNote: evt.data.message || null, model: evt.data.model };
  }
  if (evt.event === 'tool_start') {
    const newItem: CopilotToolActivityItem = {
      tool: evt.data.tool,
      label: evt.data.label,
      status: 'running',
    };
    return {
      ...msg,
      statusNote: evt.data.label || 'Gathering disaster data...',
      toolActivity: [...(msg.toolActivity || []), newItem],
    };
  }
  if (evt.event === 'tool_result') {
    const updated = [...(msg.toolActivity || [])];
    const idx = updated.findIndex((it) => it.tool === evt.data.tool && it.status === 'running');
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
    return { ...msg, toolActivity: updated };
  }
  if (evt.event === 'sources') {
    return { ...msg, sources: mergeUniqueSources(msg.sources, evt.data.sources) };
  }
  if (evt.event === 'token') {
    return { ...msg, content: `${msg.content}${evt.data.text}`, statusNote: null };
  }
  if (evt.event === 'map_action') {
    return { ...msg, mapActions: [...(msg.mapActions || []), evt.data] };
  }
  if (evt.event === 'error') {
    return {
      ...msg,
      streaming: false,
      statusNote: null,
      errorCode: evt.data.code,
      errorMessage: evt.data.message,
    };
  }
  if (evt.event === 'done') {
    return {
      ...msg,
      streaming: false,
      statusNote: null,
      model: evt.data.model || msg.model,
      content: msg.content || evt.data.answer || '',
      durationMs: evt.data.duration_ms,
      toolActivity:
        evt.data.tool_activity && evt.data.tool_activity.length > 0
          ? evt.data.tool_activity
          : msg.toolActivity,
      sources: mergeUniqueSources(msg.sources, evt.data.sources),
      mapActions:
        evt.data.map_actions && evt.data.map_actions.length > 0
          ? evt.data.map_actions
          : msg.mapActions,
    };
  }
  if (evt.event === 'cancelled') {
    return { ...msg, streaming: false, statusNote: 'Generation stopped by operator.' };
  }
  return msg;
}
