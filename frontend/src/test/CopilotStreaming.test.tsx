import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { CopilotAssistantPanel } from '../components/copilot/CopilotAssistantPanel';
import { subscribeCopilotMapActions } from '../components/copilot/copilotMapBridge';
import { CopilotPage } from '../pages/CopilotPage';

const selectIncidentMock = vi.fn();
const activeMockIncident = {
  id: 'inc_assam_demo',
  name: 'Assam Brahmaputra Flood Corridor',
  hazard_type: 'flood',
  mode: 'demo',
  status: 'active',
  state: 'Assam',
  district: 'Morigaon',
  country: 'India',
  is_demo: true,
  data_role: 'demo',
};

vi.mock('../context/IncidentContext', () => ({
  useIncident: () => ({
    incidents: [activeMockIncident],
    activeIncident: activeMockIncident,
    selectIncident: selectIncidentMock,
    executeWorkspaceAction: vi.fn(),
    includeDemo: true,
  }),
}));

function makeSseStreamResponse(blocks: Array<{ event: string; data: unknown }>) {
  const payload = blocks
    .map((b) => `event: ${b.event}\ndata: ${JSON.stringify(b.data)}\n\n`)
    .join('');
  const encoder = new TextEncoder();
  const stream = new ReadableStream({
    start(controller) {
      controller.enqueue(encoder.encode(payload));
      controller.close();
    },
  });
  return new Response(stream, {
    status: 200,
    headers: { 'Content-Type': 'text/event-stream' },
  });
}

describe('CopilotAssistantPanel (Sarthi Streaming UI)', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    selectIncidentMock.mockReset();
  });

  it('streams tokens, tool activity, map actions, and supports copy / new chat / clear context', async () => {
    const dispatchedActions: unknown[] = [];
    const unsubscribe = subscribeCopilotMapActions((act) => dispatchedActions.push(act));

    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes('/api/copilot/v2/status')) {
        return new Response(
          JSON.stringify({
            provider: 'google_gemini',
            sdk: 'google-genai',
            model: 'gemini-2.5-flash',
            configured: true,
            read_only: true,
            tool_count: 17,
            tools: [],
          }),
          { status: 200 }
        );
      }
      if (url.includes('/api/copilot/v2/stream')) {
        return makeSseStreamResponse([
          { event: 'status', data: { stage: 'thinking', model: 'gemini-2.5-flash' } },
          {
            event: 'tool_start',
            data: { tool: 'get_isolated_settlements', label: 'Checking isolated settlements...', round: 1 },
          },
          {
            event: 'tool_result',
            data: {
              tool: 'get_isolated_settlements',
              status: 'ok',
              cached: false,
              duration_ms: 14.2,
              summary: 'get_isolated_settlements: 2 isolated / 5 settlements',
            },
          },
          {
            event: 'map_action',
            data: {
              action_type: 'toggle_layer',
              label: 'Highlight Isolated Settlements',
              layer_id: 'isolated_settlements',
              layer_visible: true,
            },
          },
          { event: 'token', data: { text: '### Situation Summary\n' } },
          { event: 'token', data: { text: '- **2 settlements** isolated in Assam.' } },
          {
            event: 'done',
            data: {
              session_id: 'sess_1',
              model: 'gemini-2.5-flash',
              answer: '### Situation Summary\n- **2 settlements** isolated in Assam.',
              tools_used: ['get_isolated_settlements'],
              duration_ms: 142.5,
            },
          },
        ]);
      }
      if (url.includes('/api/copilot/v2/session/clear')) {
        return new Response(JSON.stringify({ cleared: true }), { status: 200 });
      }
      return new Response('{}', { status: 404 });
    });

    globalThis.fetch = fetchMock as typeof fetch;

    Object.assign(navigator, {
      clipboard: { writeText: vi.fn().mockResolvedValue(undefined) },
    });

    render(
      <MemoryRouter initialEntries={['/command']}>
        <CopilotAssistantPanel variant="page" />
      </MemoryRouter>
    );

    await waitFor(() =>
      expect(screen.getByTestId('copilot-provider-badge')).toHaveTextContent('Sarthi AI')
    );
    expect(document.body.textContent).not.toMatch(/gemini/i);

    fireEvent.change(screen.getByLabelText('Sarthi question'), {
      target: { value: 'Which settlements are isolated?' },
    });
    fireEvent.click(screen.getByLabelText('Ask Sarthi'));

    await waitFor(() => {
      expect(screen.getByText(/2 settlements/i)).toBeInTheDocument();
    });
    expect(document.body.textContent).not.toMatch(/gemini/i);

    // Sources & Tool Activity collapsible section present with summary
    expect(screen.getByText(/Sources & Tool Activity/i)).toBeInTheDocument();
    expect(screen.getByText(/get_isolated_settlements: 2 isolated \/ 5 settlements/i)).toBeInTheDocument();

    // Map Action execution button dispatches validated action
    fireEvent.click(screen.getByText('Highlight Isolated Settlements'));
    expect(dispatchedActions).toHaveLength(1);

    // Copy response works
    fireEvent.click(screen.getByLabelText('Copy response'));
    expect(navigator.clipboard.writeText).toHaveBeenCalledWith(
      '### Situation Summary\n- **2 settlements** isolated in Assam.'
    );

    // Clear Context unpins active incident
    fireEvent.click(screen.getByLabelText('Clear context'));
    expect(screen.getByText(/National \/ Global Overview \(Unpinned\)/i)).toBeInTheDocument();

    // New Chat resets conversation
    fireEvent.click(screen.getByLabelText('New chat'));
    expect(screen.getByText('Evidence-Grounded Disaster Intelligence')).toBeInTheDocument();

    unsubscribe();
  });

  it('supports AbortController stream cancellation via Stop button and handles rate limit error', async () => {
    let abortObserved = false;
    let attempt = 0;

    globalThis.fetch = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes('/api/copilot/v2/status')) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              provider: 'google_gemini',
              sdk: 'google-genai',
              model: 'gemini-2.5-flash',
              configured: true,
              read_only: true,
              tool_count: 17,
              tools: [],
            }),
            { status: 200 }
          )
        );
      }
      if (url.includes('/api/copilot/v2/stream')) {
        attempt += 1;
        if (attempt === 1) {
          return new Promise<Response>((_resolve, reject) => {
            init?.signal?.addEventListener('abort', () => {
              abortObserved = true;
              reject(new DOMException('Aborted', 'AbortError'));
            });
          });
        }
        return Promise.resolve(
          makeSseStreamResponse([
            {
              event: 'error',
              data: { code: 'rate_limited', message: 'Gemini API rate limit reached (HTTP 429).' },
            },
          ])
        );
      }
      return Promise.resolve(new Response('{}', { status: 404 }));
    }) as typeof fetch;

    render(
      <MemoryRouter initialEntries={['/command']}>
        <CopilotAssistantPanel variant="drawer" />
      </MemoryRouter>
    );

    const input = screen.getByLabelText('Sarthi question');
    fireEvent.change(input, { target: { value: 'Check flood route' } });
    fireEvent.click(screen.getByLabelText('Ask Sarthi'));

    const stopBtn = await screen.findByLabelText('Stop streaming');
    fireEvent.click(stopBtn);

    await waitFor(() => expect(abortObserved).toBe(true));
    await waitFor(() => expect(screen.getByText(/Generation cancelled/i)).toBeInTheDocument());

    // Retry second turn hits friendly non-provider error banner
    fireEvent.click(screen.getByLabelText('Retry prompt'));
    await waitFor(() =>
      expect(
        screen.getByText(/Sarthi is temporarily unavailable due to high demand\. Please try again\./i)
      ).toBeInTheDocument()
    );
    expect(document.body.textContent).not.toMatch(/gemini|rate_limited|429/i);
  });

  it('attaches image and PDF files, allows removal, and streams multipart upload via Sarthi', async () => {
    let uploadedForm: FormData | null = null;
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes('/api/copilot/v2/status')) {
        return new Response(
          JSON.stringify({
            provider: 'google_gemini',
            sdk: 'google-genai',
            model: 'gemini-2.5-flash',
            configured: true,
            read_only: true,
            tool_count: 17,
            tools: [],
          }),
          { status: 200 }
        );
      }
      if (url.includes('/api/copilot/v2/chat-with-files')) {
        uploadedForm = init?.body instanceof FormData ? init.body : null;
        return makeSseStreamResponse([
          { event: 'status', data: { stage: 'uploading', message: 'Processing 1 attached file(s)...' } },
          { event: 'token', data: { text: 'Aerial image shows road inundation near embankment.' } },
          {
            event: 'done',
            data: {
              answer: 'Aerial image shows road inundation near embankment.',
              tools_used: [],
              tool_activity: [],
              map_actions: [],
              duration_ms: 85,
            },
          },
        ]);
      }
      return new Response('{}', { status: 404 });
    }) as typeof fetch;

    render(
      <MemoryRouter initialEntries={['/command']}>
        <CopilotAssistantPanel variant="page" />
      </MemoryRouter>
    );

    const fileInput = screen.getByLabelText('Upload photos, PDFs, or videos') as HTMLInputElement;
    const imgFile = new File(['png-bytes'], 'bridge_flood.png', { type: 'image/png' });
    const pdfFile = new File(['%PDF-1.4'], 'district_report.pdf', { type: 'application/pdf' });

    fireEvent.change(fileInput, { target: { files: [imgFile, pdfFile] } });

    const tray = await screen.findByTestId('sarthi-attachment-tray');
    expect(tray.textContent).toContain('bridge_flood.png');
    expect(tray.textContent).toContain('district_report.pdf');

    // Remove the PDF before submitting
    fireEvent.click(screen.getByLabelText('Remove district_report.pdf'));
    expect(screen.getByTestId('sarthi-attachment-tray').textContent).not.toContain('district_report.pdf');

    // Ask button enabled with file attached even if input is blank
    const submitBtn = screen.getByLabelText('Ask Sarthi') as HTMLButtonElement;
    expect(submitBtn.disabled).toBe(false);
    fireEvent.click(submitBtn);

    await waitFor(() =>
      expect(screen.getByText(/Aerial image shows road inundation near embankment\./i)).toBeInTheDocument()
    );
    expect(uploadedForm).not.toBeNull();
    const sentFiles = uploadedForm!.getAll('files') as File[];
    expect(sentFiles.map((f) => f.name)).toEqual(['bridge_flood.png']);
    expect(document.body.textContent).toContain('bridge_flood.png');
    expect(document.body.textContent).not.toMatch(/gemini|2\.5-flash/i);
  });

  it('rejects unsupported file extensions inline without calling the API', async () => {
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes('/api/copilot/v2/status')) {
        return new Response(
          JSON.stringify({
            provider: 'google_gemini',
            sdk: 'google-genai',
            model: 'gemini-2.5-flash',
            configured: true,
            read_only: true,
            tool_count: 17,
            tools: [],
          }),
          { status: 200 }
        );
      }
      return new Response('{}', { status: 404 });
    }) as typeof fetch;

    render(
      <MemoryRouter initialEntries={['/command']}>
        <CopilotAssistantPanel variant="drawer" />
      </MemoryRouter>
    );

    const fileInput = screen.getByLabelText('Upload photos, PDFs, or videos') as HTMLInputElement;
    const badFile = new File(['plain text'], 'notes.txt', { type: 'text/plain' });
    fireEvent.change(fileInput, { target: { files: [badFile] } });

    const alert = await screen.findByRole('alert');
    expect(alert.textContent).toMatch(/Unsupported file "notes\.txt"/i);
    expect(screen.queryByTestId('sarthi-attachment-tray')).toBeNull();
  });

  it('supports drag-resizing, min/max clamping, double-click reset, and collapsible sidebar persistence in Sarthi', async () => {
    window.localStorage.clear();
    Object.defineProperty(window, 'innerWidth', { value: 1440, configurable: true });

    globalThis.fetch = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes('/api/copilot/v2/status')) {
        return new Response(
          JSON.stringify({
            provider: 'google_gemini',
            sdk: 'google-genai',
            model: 'gemini-2.5-flash',
            configured: true,
            read_only: true,
            tool_count: 17,
            tools: [],
          }),
          { status: 200 }
        );
      }
      if (url.includes('/api/copilot/knowledge')) {
        return new Response(JSON.stringify({ documents: [] }), { status: 200 });
      }
      if (url.includes('/api/copilot/conversations')) {
        return new Response(JSON.stringify({ conversations: [] }), { status: 200 });
      }
      if (url.includes('/api/copilot/actions')) {
        return new Response(JSON.stringify({ actions: [] }), { status: 200 });
      }
      return new Response('{}', { status: 404 });
    }) as typeof fetch;

    const { unmount } = render(
      <MemoryRouter initialEntries={['/copilot']}>
        <CopilotPage />
      </MemoryRouter>
    );

    const separator = await screen.findByRole('separator', { name: 'Resize Sarthi sidebar' });
    expect(separator).toHaveAttribute('aria-orientation', 'vertical');
    expect(separator).toHaveAttribute('aria-valuemin', '240');
    expect(separator).toHaveAttribute('aria-valuemax', '520');
    expect(separator).toHaveAttribute('aria-valuenow', '340');

    // Pointer drag left (+120px) widens sidebar from 340 -> 460
    fireEvent(separator, new MouseEvent('pointerdown', { bubbles: true, button: 0, clientX: 900 }));
    fireEvent(window, new MouseEvent('pointermove', { bubbles: true, clientX: 780 }));
    fireEvent(window, new MouseEvent('pointerup', { bubbles: true, clientX: 780 }));

    expect(window.localStorage.getItem('sarthi_ops_sidebar_width')).toBe('460');
    const sidebar = screen.getByLabelText('Sarthi operational sidebar');
    expect(sidebar.style.getPropertyValue('--sarthi-sidebar-w')).toBe('460px');

    // Clamp at max 520 and min 240 via drag
    fireEvent(separator, new MouseEvent('pointerdown', { bubbles: true, button: 0, clientX: 780 }));
    fireEvent(window, new MouseEvent('pointermove', { bubbles: true, clientX: 300 }));
    fireEvent(window, new MouseEvent('pointerup', { bubbles: true, clientX: 300 }));
    expect(window.localStorage.getItem('sarthi_ops_sidebar_width')).toBe('520');

    fireEvent(separator, new MouseEvent('pointerdown', { bubbles: true, button: 0, clientX: 500 }));
    fireEvent(window, new MouseEvent('pointermove', { bubbles: true, clientX: 950 }));
    fireEvent(window, new MouseEvent('pointerup', { bubbles: true, clientX: 950 }));
    expect(window.localStorage.getItem('sarthi_ops_sidebar_width')).toBe('240');

    // Double-click resets back to default 340
    fireEvent.doubleClick(separator);
    expect(window.localStorage.getItem('sarthi_ops_sidebar_width')).toBe('340');

    // Collapse & persist across remount
    fireEvent.click(screen.getByLabelText('Collapse Sarthi sidebar'));
    expect(window.localStorage.getItem('sarthi_ops_sidebar_collapsed')).toBe('true');
    expect(screen.queryByRole('separator', { name: 'Resize Sarthi sidebar' })).toBeNull();
    expect(screen.getByLabelText('Expand Sarthi sidebar')).toHaveAttribute('aria-expanded', 'false');
    unmount();

    render(
      <MemoryRouter initialEntries={['/copilot']}>
        <CopilotPage />
      </MemoryRouter>
    );
    const expandBtn = await screen.findByLabelText('Expand Sarthi sidebar');
    fireEvent.click(expandBtn);
    expect(window.localStorage.getItem('sarthi_ops_sidebar_collapsed')).toBe('false');
    expect(await screen.findByRole('separator', { name: 'Resize Sarthi sidebar' })).toBeInTheDocument();
  });

  it('renders live web grounding URLs and live API sources cleanly in Sources & Tool Activity without provider leaks', async () => {
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes('/api/copilot/v2/status')) {
        return new Response(
          JSON.stringify({
            provider: 'google_gemini',
            sdk: 'google-genai',
            model: 'gemini-3.5-flash-lite',
            configured: true,
            read_only: true,
            tool_count: 19,
            tools: [],
          }),
          { status: 200 }
        );
      }
      if (url.includes('/api/copilot/v2/stream')) {
        return makeSseStreamResponse([
          { event: 'status', data: { stage: 'thinking', model: 'gemini-3.5-flash-lite' } },
          {
            event: 'tool_start',
            data: { tool: 'live_web_search', label: 'Searching live web disaster sources...', round: 1 },
          },
          {
            event: 'sources',
            data: {
              sources: [
                {
                  name: 'IMD Cyclone Warning Update',
                  type: 'LIVE WEB',
                  url: 'https://mausam.imd.gov.in/cyclone-update',
                  domain: 'mausam.imd.gov.in',
                },
              ],
            },
          },
          {
            event: 'tool_result',
            data: {
              tool: 'live_web_search',
              status: 'ok',
              cached: false,
              duration_ms: 82.0,
              summary: 'live_web_search: 1 web source(s)',
            },
          },
          { event: 'token', data: { text: '### LIVE WEB / API\nCoastal alert active.' } },
          {
            event: 'done',
            data: {
              session_id: 'sess_web',
              model: 'gemini-3.5-flash-lite',
              answer: '### LIVE WEB / API\nCoastal alert active.',
              tools_used: ['live_web_search'],
              sources: [
                {
                  name: 'IMD Cyclone Warning Update',
                  type: 'LIVE WEB',
                  url: 'https://mausam.imd.gov.in/cyclone-update',
                  domain: 'mausam.imd.gov.in',
                },
                {
                  name: 'Open-Meteo (get_live_weather)',
                  type: 'LIVE WEB / API',
                  url: 'https://open-meteo.com/',
                },
              ],
              duration_ms: 95.0,
            },
          },
        ]);
      }
      return new Response('{}', { status: 404 });
    }) as typeof fetch;

    render(
      <MemoryRouter initialEntries={['/command']}>
        <CopilotAssistantPanel variant="drawer" />
      </MemoryRouter>
    );

    await waitFor(() =>
      expect(screen.getByTestId('copilot-provider-badge')).toHaveTextContent('Sarthi AI')
    );

    fireEvent.change(screen.getByLabelText('Sarthi question'), {
      target: { value: 'Latest breaking news on cyclones and live weather' },
    });
    fireEvent.click(screen.getByLabelText('Ask Sarthi'));

    await waitFor(() => {
      expect(screen.getByText(/Coastal alert active/i)).toBeInTheDocument();
    });

    const imdLink = screen.getByRole('link', { name: /IMD Cyclone Warning Update/i });
    expect(imdLink).toHaveAttribute('href', 'https://mausam.imd.gov.in/cyclone-update');
    const meteoLink = screen.getByRole('link', { name: /Open-Meteo/i });
    expect(meteoLink).toHaveAttribute('href', 'https://open-meteo.com/');
    expect(document.body.textContent).not.toMatch(/gemini/i);
  });
});
