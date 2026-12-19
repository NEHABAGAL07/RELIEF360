import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { AppShell } from '../components/AppShell';
import { Relief360Map } from '../components/Relief360Map';
import { CopilotPage } from '../pages/CopilotPage';
import { mockLeafletMapInstance } from './setup';
import { useIncident } from '../context/IncidentContext';
import { ThemeProvider } from '../context/ThemeContext';
import { useResizableSidebar } from '../components/copilot/useResizableSidebar';

vi.mock('../context/IncidentContext', () => ({
  useIncident: vi.fn(),
}));

function mockContext(overrides: Record<string, unknown> = {}) {
  vi.mocked(useIncident).mockReturnValue({
    health: {
      status: 'ok',
      service: 'RELIEF360',
      environment: 'test',
      timestamp: '2026-12-18T00:00:00Z',
      database: { connected: true, postgis: true, postgis_version: '3.7', pgvector: true, schema_ready: true },
      providers: { basemap: 'osm_dark', geocoding: 'nominatim', satellite: 'cdse', llm: 'none', population: 'none', dem: 'copernicus_dem_stac' },
    },
    mapConfig: null,
    incidents: [
      {
        id: 'inc_1',
        name: 'Assam Floods',
        hazard_type: 'flood',
        mode: 'demo',
        status: 'active',
        date_precision: 'day',
        country: 'India',
        state: 'Assam',
        is_demo: true,
        data_role: 'demo',
        analysis_status: 'completed',
        version: 1,
        created_at: '2026-12-18T00:00:00Z',
        updated_at: '2026-12-18T00:00:00Z',
        sources: [],
      },
    ],
    activeIncident: null,
    summary: null,
    availability: null,
    selectedFeature: null,
    featureLoading: false,
    loading: false,
    error: null,
    selectIncident: vi.fn(),
    refreshIncidents: vi.fn(),
    inspectFeature: vi.fn(),
    clearFeature: vi.fn(),
    copilotOpen: false,
    setCopilotOpen: vi.fn(),
    includeDemo: true,
    setIncludeDemo: vi.fn(),
    executeWorkspaceAction: vi.fn(),
    ...overrides,
  } as ReturnType<typeof useIncident>);
}

function SidebarClampHarness() {
  const sidebar = useResizableSidebar({
    widthStorageKey: 'test_responsive_sidebar_w',
    defaultWidth: 480,
    minWidth: 280,
    maxWidth: 600,
    side: 'right',
    cssVarName: '--test-w',
  });
  return <div data-testid="sidebar-width">{sidebar.width}</div>;
}

describe('Responsive UI, Map ResizeObserver & Adaptive Navigation', () => {
  const originalResizeObserver = globalThis.ResizeObserver;

  beforeEach(() => {
    vi.restoreAllMocks();
    window.localStorage.clear();
  });

  afterEach(() => {
    globalThis.ResizeObserver = originalResizeObserver;
  });

  it('renders dock taskbar navigation directly on screen without a redundant sidebar drawer', () => {
    const setCopilotOpen = vi.fn();
    mockContext({ setCopilotOpen });

    render(
      <ThemeProvider>
        <MemoryRouter initialEntries={['/command']}>
          <Routes>
            <Route element={<AppShell />}>
              <Route path="/command" element={<div>Command Body</div>} />
            </Route>
          </Routes>
        </MemoryRouter>
      </ThemeProvider>
    );

    expect(screen.queryByRole('button', { name: /Toggle navigation/i })).not.toBeInTheDocument();
    expect(screen.queryByLabelText('Sidebar navigation')).not.toBeInTheDocument();
    expect(screen.getByRole('navigation', { name: /Dock taskbar/i })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Command Center/i })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Disaster Mapping/i })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Sarthi/i })).toBeInTheDocument();
  });

  it('recalculates MapLibre dimensions via ResizeObserver when container resizes', () => {
    const callbacks: ResizeObserverCallback[] = [];
    const disconnectSpy = vi.fn();
    globalThis.ResizeObserver = vi.fn((cb: ResizeObserverCallback) => {
      callbacks.push(cb);
      return {
        observe: vi.fn(),
        unobserve: vi.fn(),
        disconnect: disconnectSpy,
      };
    }) as unknown as typeof ResizeObserver;

    const rafSpy = vi
      .spyOn(window, 'requestAnimationFrame')
      .mockImplementation((cb: FrameRequestCallback) => {
        cb(0);
        return 1;
      });

    mockLeafletMapInstance.invalidateSize.mockClear();

    mockContext();
    const { unmount } = render(<Relief360Map />);

    expect(callbacks.length).toBeGreaterThan(0);
    act(() => {
      callbacks.forEach((cb) => cb([], {} as ResizeObserver));
    });

    expect(mockLeafletMapInstance.invalidateSize).toHaveBeenCalled();

    unmount();
    expect(disconnectSpy).toHaveBeenCalled();
    rafSpy.mockRestore();
  });

  it('clamps resizable sidebar width dynamically when viewport narrows', () => {
    window.localStorage.setItem('test_responsive_sidebar_w', '580');
    Object.defineProperty(window, 'innerWidth', { writable: true, configurable: true, value: 1440 });

    const rafSpy = vi
      .spyOn(window, 'requestAnimationFrame')
      .mockImplementation((cb: FrameRequestCallback) => {
        cb(0);
        return 1;
      });

    render(<SidebarClampHarness />);
    expect(screen.getByTestId('sidebar-width')).toHaveTextContent('580');

    act(() => {
      Object.defineProperty(window, 'innerWidth', { writable: true, configurable: true, value: 780 });
      window.dispatchEvent(new Event('resize'));
    });

    expect(Number(screen.getByTestId('sidebar-width').textContent)).toBeLessThanOrEqual(500);
    rafSpy.mockRestore();
  });

  it('uses a non-overlapping collapsible toolbar on chat routes and floating contextual dock on map canvases', () => {
    mockContext();

    render(
      <ThemeProvider>
        <MemoryRouter initialEntries={['/copilot']}>
          <Routes>
            <Route element={<AppShell />}>
              <Route path="/copilot" element={<div>Copilot Body</div>} />
              <Route path="/explore" element={<div>Explore Body</div>} />
            </Route>
          </Routes>
        </MemoryRouter>
      </ThemeProvider>
    );

    const toolbar = screen.getByTestId('workspace-toolbar');
    expect(toolbar).toBeInTheDocument();
    expect(toolbar.className).not.toContain('absolute');
    expect(toolbar.className).not.toContain('fixed');
    expect(toolbar.className).toContain('shrink-0');

    // Expandable secondary tools menu exposes secondary modules
    const moreBtn = screen.getByRole('button', { name: /More workspace tools/i });
    expect(screen.queryByRole('menuitem', { name: /Resources & Teams/i })).not.toBeInTheDocument();
    fireEvent.click(moreBtn);
    expect(screen.getByRole('menuitem', { name: /Resources & Teams/i })).toBeInTheDocument();
    expect(screen.getByRole('menuitem', { name: /Reports & Intel/i })).toBeInTheDocument();
    expect(screen.getByRole('menuitem', { name: /Preparedness/i })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Explore Disasters/i })).toBeInTheDocument();

    // Collapse toolbar into compact strip and expand back
    fireEvent.click(screen.getByRole('button', { name: /Collapse navigation toolbar/i }));
    expect(screen.getByTestId('workspace-toolbar-collapsed')).toBeInTheDocument();
    expect(window.localStorage.getItem('r360_dock_collapsed')).toBe('true');

    fireEvent.click(screen.getByRole('button', { name: /Expand navigation toolbar/i }));
    expect(screen.getByTestId('workspace-toolbar')).toBeInTheDocument();
    expect(window.localStorage.getItem('r360_dock_collapsed')).toBe('false');

    // Clicking Explore Disasters switches to full-screen canvas with floating contextual dock
    fireEvent.click(screen.getByRole('link', { name: /Explore Disasters/i }));
    expect(screen.getByText('Explore Body')).toBeInTheDocument();
    expect(screen.getByTestId('workspace-toolbar').className).toContain('absolute');
  });

  it('keeps Sarthi chat stream, composer, and right sidebar non-overlapping inside AppShell', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation((input) => {
      const url = typeof input === 'string' ? input : input instanceof Request ? input.url : String(input);
      if (url.includes('/api/copilot/v2/status')) {
        return Promise.resolve(
          new Response(JSON.stringify({ available: true, configured: false, provider: 'none', model: null }), {
            status: 200,
            headers: { 'Content-Type': 'application/json' },
          })
        );
      }
      if (url.includes('/api/copilot/v2/history/')) {
        return Promise.resolve(
          new Response(JSON.stringify({ session_id: 's1', messages: [] }), {
            status: 200,
            headers: { 'Content-Type': 'application/json' },
          })
        );
      }
      return Promise.resolve(
        new Response(JSON.stringify({ items: [], status: 'unavailable' }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      );
    });

    mockContext();

    render(
      <ThemeProvider>
        <MemoryRouter initialEntries={['/copilot']}>
          <Routes>
            <Route element={<AppShell />}>
              <Route path="/copilot" element={<CopilotPage />} />
            </Route>
          </Routes>
        </MemoryRouter>
      </ThemeProvider>
    );

    const stream = await screen.findByTestId('sarthi-message-stream');
    expect(stream.className).toContain('overflow-y-auto');
    expect(stream.className).toContain('min-h-0');

    const composerInput = screen.getByLabelText(/Sarthi question/i);
    expect(composerInput).toBeVisible();
    expect(screen.getByRole('button', { name: /Ask Sarthi/i })).toBeVisible();
    expect(screen.getByTestId('workspace-toolbar')).toBeInTheDocument();

    // Right-side SOP / Actions / Risk / Field Intake panel operates independently
    const rightSidebar = screen.getByLabelText(/Sarthi operational sidebar/i);
    expect(rightSidebar).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Collapse Sarthi sidebar/i }));
    expect(screen.getByRole('button', { name: /Expand Sarthi sidebar/i })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Expand Sarthi sidebar/i }));
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Collapse Sarthi sidebar/i })).toBeInTheDocument();
    });
  });
});
