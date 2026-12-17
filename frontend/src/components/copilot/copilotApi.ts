import { API_BASE } from '../../api/client';
import type {
  CopilotSSEEvent,
  CopilotUIContext,
  CopilotV2Status,
} from './copilotTypes';

export async function getCopilotV2Status(signal?: AbortSignal): Promise<CopilotV2Status> {
  const res = await fetch(`${API_BASE}/api/copilot/v2/status`, { signal });
  if (!res.ok) {
    throw new Error(`HTTP ${res.status}`);
  }
  return res.json() as Promise<CopilotV2Status>;
}

export async function clearCopilotV2Session(
  sessionId: string,
  clearCache = false
): Promise<{ session_id: string; cleared: boolean }> {
  const res = await fetch(`${API_BASE}/api/copilot/v2/session/clear`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ session_id: sessionId, clear_cache: clearCache }),
  });
  if (!res.ok) {
    throw new Error(`HTTP ${res.status}`);
  }
  return res.json() as Promise<{ session_id: string; cleared: boolean }>;
}

function parseSSEBlock(rawBlock: string): CopilotSSEEvent | null {
  const lines = rawBlock.split(/\r?\n/);
  let eventName = 'message';
  const dataLines: string[] = [];

  for (const line of lines) {
    if (!line || line.startsWith(':')) continue;
    if (line.startsWith('event:')) {
      eventName = line.slice(6).trim();
    } else if (line.startsWith('data:')) {
      dataLines.push(line.slice(5).trim());
    }
  }

  if (dataLines.length === 0) return null;
  const payloadText = dataLines.join('\n');
  try {
    const parsed = JSON.parse(payloadText) as Record<string, unknown>;
    return { event: eventName, data: parsed } as CopilotSSEEvent;
  } catch {
    return null;
  }
}

async function readHttpErrorDetail(res: Response): Promise<string> {
  const errText = await res.text().catch(() => '');
  if (!errText) return `HTTP ${res.status}`;
  try {
    const parsed = JSON.parse(errText) as { detail?: unknown };
    if (typeof parsed.detail === 'string' && parsed.detail.trim()) {
      return parsed.detail;
    }
  } catch {
    // Plain text error body
  }
  return errText;
}

async function consumeSseResponse(
  res: Response,
  onEvent: (evt: CopilotSSEEvent) => void
): Promise<void> {
  if (!res.ok) {
    const detail = await readHttpErrorDetail(res);
    const err = new Error(detail) as Error & { status?: number };
    err.status = res.status;
    throw err;
  }

  const reader = res.body?.getReader();
  if (!reader) {
    const fallbackText = await res.text();
    for (const block of fallbackText.split(/\r?\n\r?\n/)) {
      const parsed = parseSSEBlock(block);
      if (parsed) onEvent(parsed);
    }
    return;
  }

  const decoder = new TextDecoder('utf-8');
  let buffer = '';

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split(/\r?\n\r?\n/);
      buffer = blocks.pop() ?? '';
      for (const block of blocks) {
        const parsed = parseSSEBlock(block);
        if (parsed) onEvent(parsed);
      }
    }
    if (buffer.trim()) {
      const tail = parseSSEBlock(buffer);
      if (tail) onEvent(tail);
    }
  } finally {
    try {
      await reader.cancel();
    } catch {
      // Ignore already closed stream
    }
  }
}

export async function streamCopilotChat(
  params: {
    message: string;
    sessionId: string;
    context: CopilotUIContext;
    signal?: AbortSignal;
  },
  onEvent: (evt: CopilotSSEEvent) => void
): Promise<void> {
  const res = await fetch(`${API_BASE}/api/copilot/v2/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      message: params.message,
      session_id: params.sessionId,
      context: params.context,
    }),
    signal: params.signal,
  });
  await consumeSseResponse(res, onEvent);
}

export async function streamCopilotChatWithFiles(
  params: {
    message: string;
    sessionId: string;
    context: CopilotUIContext;
    files: File[];
    signal?: AbortSignal;
  },
  onEvent: (evt: CopilotSSEEvent) => void
): Promise<void> {
  const form = new FormData();
  form.append('message', params.message);
  form.append('session_id', params.sessionId);
  form.append('context_json', JSON.stringify(params.context));
  for (const file of params.files) {
    form.append('files', file, file.name);
  }

  const res = await fetch(`${API_BASE}/api/copilot/v2/chat-with-files`, {
    method: 'POST',
    body: form,
    signal: params.signal,
  });
  await consumeSseResponse(res, onEvent);
}
