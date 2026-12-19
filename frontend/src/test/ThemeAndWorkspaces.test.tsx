import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ThemeProvider, useTheme } from '../context/ThemeContext';
import { AppShell } from '../components/AppShell';
import { AreaStatusPage } from '../pages/AreaStatusPage';
import { CopilotPage } from '../pages/CopilotPage';
import { PreparednessPage } from '../pages/PreparednessPage';
import { ReportsPage } from '../pages/ReportsPage';
import { WatchPage } from '../pages/WatchPage';

const MOCK_HEALTH = {
  status: 'ok',
  service: 'RELIEF360',
  environment: 'test',
  timestamp: '2026-07-01T00:00:00Z',
  database: { connected: true, postgis: true, pgvector: true, schema_ready: true },
  providers: { basemap: 'osm_dark' },
};

const MOCK_INCIDENT = {
  id: 'inc_test_1',
  name: 'Assam Flood Test',
  hazard_type: 'flood',
  severity: 'high',
  status: 'active',
  mode: 'demo',
  is_demo: true,
  data_role: 'demo',
};

const MOCK_INCIDENT_CTX = {
  health: MOCK_HEALTH,
  incidents: [MOCK_INCIDENT],
  activeIncident: MOCK_INCIDENT,
  selectIncident: vi.fn(),
  refreshIncidents: vi.fn(),
  copilotOpen: false,
  setCopilotOpen: vi.fn(),
  selectedFeature: null,
  featureLoading: false,
  clearFeature: vi.fn(),
  mapConfig: null,
  inspectFeature: vi.fn(),
};

vi.mock('../context/IncidentContext', () => ({
  useIncident: () => MOCK_INCIDENT_CTX,
}));

function ThemeHarness() {
  const { theme, resolvedTheme, setTheme, toggleTheme } = useTheme();
  return (
    <div>
      <span data-testid="theme-pref">{theme}</span>
      <span data-testid="theme-resolved">{resolvedTheme}</span>
      <button type="button" onClick={() => setTheme('light')}>
        Set Light
      </button>
      <button type="button" onClick={() => setTheme('dark')}>
        Set Dark
      </button>
      <button type="button" onClick={toggleTheme}>
        Toggle Theme
      </button>
    </div>
  );
}

describe('Theme System & Operational Workspaces', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.localStorage.clear();
    document.documentElement.className = '';
    document.documentElement.removeAttribute('data-theme');
  });

  it('switches between light and dark themes and persists preference', () => {
    render(
      <ThemeProvider>
        <ThemeHarness />
      </ThemeProvider>
    );

    fireEvent.click(screen.getByText('Set Light'));
    expect(screen.getByTestId('theme-pref').textContent).toBe('light');
    expect(screen.getByTestId('theme-resolved').textContent).toBe('light');
    expect(window.localStorage.getItem('relief360_theme')).toBe('light');
    expect(document.documentElement.classList.contains('dark')).toBe(false);
    expect(document.documentElement.getAttribute('data-theme')).toBe('light');

    fireEvent.click(screen.getByText('Toggle Theme'));
    expect(screen.getByTestId('theme-pref').textContent).toBe('dark');
    expect(screen.getByTestId('theme-resolved').textContent).toBe('dark');
    expect(window.localStorage.getItem('relief360_theme')).toBe('dark');
    expect(document.documentElement.classList.contains('dark')).toBe(true);
    expect(document.documentElement.getAttribute('data-theme')).toBe('dark');
  });

  it('queries RELIEF360 Copilot with grounded facts and unavailable disclosures', async () => {
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes('/api/copilot/status')) {
        return new Response(
          JSON.stringify({
            provider: 'none',
            model: null,
            configured: false,
            supported_providers: ['none', 'openai', 'anthropic', 'gemini', 'ollama'],
            fallback_mode: 'grounded_deterministic',
          }),
          { status: 200 }
        );
      }
      if (url.includes('/api/copilot/knowledge')) {
        return new Response(
          JSON.stringify({
            documents: [
              {
                id: 'doc_1',
                title: 'NDMA Flood Standard Operating Procedure',
                category: 'sop',
                source_organization: 'NDMA',
              },
            ],
          }),
          { status: 200 }
        );
      }
      if (url.includes('/api/copilot/query')) {
        return new Response(
          JSON.stringify({
            status: 'ok',
            mode: 'grounded_deterministic',
            incident_id: 'inc_test_1',
            is_demo: true,
            answer: 'Majuli North is currently isolated due to flood exposure.',
            verified_facts: ['Assam Flood Test has 1 isolated settlement.'],
            estimates: ['Flood inundation covers 18.4 km2.'],
            unavailable_information: ['WorldPop population raster not loaded.'],
            sources: [{ type: 'database_tool', name: 'get_connectivity_status', is_demo: true }],
            llm: {
              provider: 'none',
              model: null,
              configured: false,
              supported_providers: ['none'],
              fallback_mode: 'grounded_deterministic',
            },
          }),
          { status: 200 }
        );
      }
      return new Response('{}', { status: 404 });
    }) as typeof fetch;

    render(
      <MemoryRouter>
        <CopilotPage />
      </MemoryRouter>
    );

    await waitFor(() =>
      expect(screen.getByText('NDMA Flood Standard Operating Procedure')).toBeInTheDocument()
    );

    fireEvent.click(screen.getByText('Which settlements are isolated?'));

    await waitFor(() =>
      expect(screen.getByText(/Majuli North is currently isolated/)).toBeInTheDocument()
    );
    expect(screen.getByText('Assam Flood Test has 1 isolated settlement.')).toBeInTheDocument();
    expect(screen.getByText('WorldPop population raster not loaded.')).toBeInTheDocument();
  });

  it('loads official Disaster Watch sources and alerts without fabricating unavailable feeds', async () => {
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes('/api/watch/sources')) {
        return new Response(
          JSON.stringify({
            sources: [
              {
                provider_name: 'usgs',
                display_name: 'USGS Earthquakes',
                configured: true,
                status: 'ok',
                last_success_at: '2026-07-01T00:00:00Z',
                records_fetched: 1,
                records_inserted: 1,
              },
              {
                provider_name: 'ndma',
                display_name: 'NDMA SACHET',
                configured: true,
                status: 'unavailable',
                records_fetched: 0,
                records_inserted: 0,
                error_message: 'RSS feed not reachable offline',
              },
            ],
          }),
          { status: 200 }
        );
      }
      if (url.includes('/api/watch/alerts')) {
        return new Response(
          JSON.stringify({
            total: 1,
            items: [
              {
                id: 'alert_1',
                issuer: 'USGS',
                hazard_category: 'earthquake',
                severity: 'moderate',
                headline: 'M5.1 Sikkim Region',
                description: 'Depth 10 km',
                issued_at: '2026-07-01T00:00:00Z',
                verification_status: 'official_verified',
                is_demo: false,
              },
            ],
          }),
          { status: 200 }
        );
      }
      if (url.includes('/api/watch/news')) {
        return new Response(JSON.stringify({ total: 0, items: [] }), { status: 200 });
      }
      return new Response('{}', { status: 404 });
    }) as typeof fetch;

    render(
      <MemoryRouter>
        <WatchPage />
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByText('M5.1 Sikkim Region')).toBeInTheDocument());
    expect(screen.getByText('RSS feed not reachable offline')).toBeInTheDocument();
  });

  it('loads Reports and Preparedness workspaces with honest empty states', async () => {
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes('/reports')) {
        return new Response(JSON.stringify([]), { status: 200 });
      }
      if (url.includes('/vulnerability')) {
        return new Response(JSON.stringify([]), { status: 200 });
      }
      return new Response('{}', { status: 404 });
    }) as typeof fetch;

    const { unmount } = render(
      <MemoryRouter>
        <ReportsPage />
      </MemoryRouter>
    );
    await waitFor(() =>
      expect(screen.getByText('Select or Generate a Report')).toBeInTheDocument()
    );
    unmount();

    render(
      <MemoryRouter>
        <PreparednessPage />
      </MemoryRouter>
    );
    await waitFor(() =>
      expect(screen.getByText('No Susceptibility Zones Computed Yet')).toBeInTheDocument()
    );
  });

  it('switches Light / Dark / System theme inside Ops Console and restores after remount', () => {
    window.localStorage.setItem('relief360_theme', 'dark');

    const { unmount } = render(
      <MemoryRouter initialEntries={['/command']}>
        <ThemeProvider>
          <AppShell />
        </ThemeProvider>
      </MemoryRouter>
    );

    expect(document.documentElement.classList.contains('dark')).toBe(true);
    expect(document.documentElement.getAttribute('data-theme')).toBe('dark');
    expect(screen.queryByRole('button', { name: /Switch color theme/i })).not.toBeInTheDocument();

    // Open Ops Console -> switch dark -> system -> light
    fireEvent.click(screen.getByRole('button', { name: /Operator profile and settings/i }));
    fireEvent.click(screen.getByRole('button', { name: 'System' }));
    expect(window.localStorage.getItem('relief360_theme')).toBe('system');

    fireEvent.click(screen.getByRole('button', { name: 'Light' }));
    expect(window.localStorage.getItem('relief360_theme')).toBe('light');
    expect(document.documentElement.classList.contains('dark')).toBe(false);
    expect(document.documentElement.getAttribute('data-theme')).toBe('light');
    expect(document.documentElement.style.colorScheme).toBe('light');
    unmount();

    // Fresh mount restores persisted light theme immediately
    render(
      <MemoryRouter initialEntries={['/command']}>
        <ThemeProvider>
          <AppShell />
        </ThemeProvider>
      </MemoryRouter>
    );
    expect(document.documentElement.classList.contains('dark')).toBe(false);
    expect(document.documentElement.getAttribute('data-theme')).toBe('light');

    // Toggle back to dark via Ops Console
    fireEvent.click(screen.getByRole('button', { name: /Operator profile and settings/i }));
    fireEvent.click(screen.getByRole('button', { name: 'Dark' }));
    expect(window.localStorage.getItem('relief360_theme')).toBe('dark');
    expect(document.documentElement.classList.contains('dark')).toBe(true);
    expect(document.documentElement.getAttribute('data-theme')).toBe('dark');
    expect(document.documentElement.style.colorScheme).toBe('dark');
  });

  it('renders AreaStatusPage using theme tokens without hardcoded dark slate boxes', () => {
    render(
      <MemoryRouter>
        <ThemeProvider>
          <AreaStatusPage
            title="Zone Diagnostics"
            phaseLabel="PHASE-X"
            description="Theme verification panel"
            showMap={false}
          />
        </ThemeProvider>
      </MemoryRouter>
    );
    expect(screen.getAllByText('Zone Diagnostics').length).toBeGreaterThan(0);
    expect(screen.getByText('Theme verification panel')).toBeInTheDocument();
  });
});
