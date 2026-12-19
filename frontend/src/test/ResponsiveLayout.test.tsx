import { act, render, screen } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { AppShell } from '../components/AppShell';
import { Relief360Map } from '../components/Relief360Map';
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
});
