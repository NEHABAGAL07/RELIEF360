import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AppShell } from '../components/AppShell';
import { IncidentProvider } from '../context/IncidentContext';
import { ThemeProvider } from '../context/ThemeContext';
import { CommandCenterPage } from '../pages/CommandCenterPage';

vi.mock('maplibre-gl', () => {
  class MockMap {
    addControl = vi.fn();
    on = vi.fn();
    off = vi.fn();
    remove = vi.fn();
    getCanvas = () => ({ style: {} });
    getCenter = () => ({ lng: 78.96, lat: 22.59 });
    getZoom = () => 4.3;
    getBearing = () => 0;
    getPitch = () => 0;
    jumpTo = vi.fn();
    resize = vi.fn();
    flyTo = vi.fn();
    fitBounds = vi.fn();
    hasImage = vi.fn(() => true);
    addImage = vi.fn();
    getSource = vi.fn(() => null);
    getLayer = vi.fn(() => null);
    addSource = vi.fn();
    addLayer = vi.fn();
    removeLayer = vi.fn();
    removeSource = vi.fn();
  }
  return {
    default: {
      Map: MockMap,
      NavigationControl: vi.fn(),
      ScaleControl: vi.fn(),
      AttributionControl: vi.fn(),
    },
  };
});

describe('Command Center Failure & Recovery', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('recovers health status, incidents, and KPI overview after a temporary backend outage', async () => {
    let healthy = false;

    globalThis.fetch = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (!healthy) {
        return new Response(JSON.stringify({ detail: 'Backend API server unreachable' }), {
          status: 503,
        });
      }
      if (url.includes('/api/health')) {
        return new Response(
          JSON.stringify({
            status: 'ok',
            service: 'RELIEF360',
            environment: 'test',
            timestamp: '2026-07-01T00:00:00Z',
            database: { connected: true, postgis: true, pgvector: true, schema_ready: true },
            providers: { basemap: 'osm_dark' },
          }),
          { status: 200 }
        );
      }
      if (url.includes('/api/map/config')) {
        return new Response(
          JSON.stringify({
            default_basemap: 'osm_dark',
            basemaps: [
              {
                id: 'osm_dark',
                label: 'OSM Dark Mode',
                kind: 'raster',
                tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],
                attribution: '© OpenStreetMap contributors',
                max_zoom: 19,
                is_satellite: false,
                notice: 'Basemap only.',
              },
            ],
            terrain: { enabled: false, tile_url: null, notice: 'Terrain not configured' },
            default_center: [78.9629, 22.5937],
            default_zoom: 4.3,
          }),
          { status: 200 }
        );
      }
      if (url.includes('/api/incidents')) {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: 'inc_rec_1',
                name: 'Brahmaputra Flood Recovery',
                hazard_type: 'flood',
                mode: 'active',
                status: 'active',
                severity: 'high',
                is_demo: false,
                data_role: 'official_reported',
                analysis_status: 'not_started',
                data_availability: {},
                version: 1,
                created_at: '2026-07-01T00:00:00Z',
                updated_at: '2026-07-01T00:00:00Z',
                sources: [],
              },
            ],
            total: 1,
            page: 1,
            page_size: 50,
          }),
          { status: 200 }
        );
      }
      if (url.includes('/api/command-center/overview')) {
        return new Response(
          JSON.stringify({
            last_updated: '2026-07-01T00:00:00Z',
            data_scope: {
              total_incidents: 1,
              active_count: 1,
              demo_count: 0,
              historical_count: 0,
              has_demo_data: false,
              include_demo: true,
            },
            kpis: [
              {
                id: 'active_disasters',
                label: 'Active Disasters',
                value: 1,
                display_value: '1',
                unit: 'incidents',
                description: '1 flood',
                trend: '+1 in last 24h',
                trend_direction: 'up',
                severity: 'high',
                status: 'available',
                is_demo: false,
                detail_route: '/explore',
                breakdown: {},
              },
            ],
            severity_breakdown: { critical: 0, high: 1, moderate: 0, low: 0, unknown: 0 },
            last_satellite_observation: { available: false, notice: 'None' },
          }),
          { status: 200 }
        );
      }
      if (url.includes('/api/command-center/intelligence')) {
        return new Response(
          JSON.stringify({
            generated_at: '2026-07-01T00:00:00Z',
            methodology: 'Deterministic',
            total_items: 0,
            epistemic_counts: {},
            items: [],
          }),
          { status: 200 }
        );
      }
      if (url.includes('/api/command-center/operations-status')) {
        return new Response(
          JSON.stringify({
            generated_at: '2026-07-01T00:00:00Z',
            has_demo_data: false,
            rescue_teams: { total_registered: 0, available: 0, deployed: 0, unavailable: 0, teams: [] },
            hospitals: { total: 0, operational: 0, reported_unavailable: 0, capacity_summary: 'Unavailable', capacity_status: 'unavailable' },
            relief_shelters: { total: 0, active: 0, total_capacity: null, occupancy: null, available_capacity: null, status: 'unavailable' },
            resources: { buckets: {}, total_items: 0 },
            rescue_requests: { pending: 0, high_priority: 0, assigned: 0, completed: 0 },
          }),
          { status: 200 }
        );
      }
      if (url.includes('/api/command-center/situation-report')) {
        return new Response(
          JSON.stringify({
            id: 'rep_1',
            title: 'National Report',
            report_status: 'SNAPSHOT',
            report_kind: 'operational',
            generated_at: '2026-07-01T00:00:00Z',
            generation_mode: 'deterministic',
            is_demo: false,
            narrative_summary: '1 active flood incident.',
            sections: {},
            epistemic_summary: {},
            limitations: [],
          }),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify({ events: [], total: 0, layers: {} }), { status: 200 });
    }) as typeof fetch;

    render(
      <ThemeProvider>
        <IncidentProvider>
          <MemoryRouter initialEntries={['/command']}>
            <Routes>
              <Route element={<AppShell />}>
                <Route path="/command" element={<CommandCenterPage />} />
              </Route>
            </Routes>
          </MemoryRouter>
        </IncidentProvider>
      </ThemeProvider>
    );

    // Initially displays outage / API Offline in Ops Console System Health + National Overview error + Retry
    await waitFor(() =>
      expect(screen.getByText('National Situation Overview Unavailable')).toBeInTheDocument()
    );
    fireEvent.click(screen.getByRole('button', { name: /Operator profile and settings/i }));
    expect(screen.getByText('System Health')).toBeInTheDocument();
    expect(screen.getByText('API Offline')).toBeInTheDocument();

    // Backend recovers -> click Retry
    healthy = true;
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));

    await waitFor(() => expect(screen.getByText('PostGIS Connected')).toBeInTheDocument());
    expect(screen.getByText('Active Disasters')).toBeInTheDocument();
    expect(screen.getAllByText('Brahmaputra Flood Recovery').length).toBeGreaterThan(0);
  });
});
