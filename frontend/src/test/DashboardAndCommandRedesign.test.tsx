import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AppShell } from '../components/AppShell';
import { CreateIncidentModal } from '../components/command-center/CreateIncidentModal';
import { IncidentProvider } from '../context/IncidentContext';
import { ThemeProvider } from '../context/ThemeContext';
import { CommandCenterPage } from '../pages/CommandCenterPage';
import { DashboardPage } from '../pages/DashboardPage';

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

function installApiMock() {
  globalThis.fetch = vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    if (url.includes('/api/health')) {
      return new Response(
        JSON.stringify({
          status: 'ok',
          service: 'RELIEF360',
          environment: 'production',
          timestamp: '2026-12-19T08:00:00Z',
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
          terrain: { enabled: false, tile_url: null, notice: 'Terrain N/A' },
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
              id: 'inc_live_1',
              name: 'Kosi Basin River Surge',
              hazard_type: 'flood',
              mode: 'active',
              status: 'active',
              severity: 'critical',
              country: 'India',
              state: 'Bihar',
              district: 'Supaul',
              centroid: [86.6, 26.12],
              is_demo: false,
              data_role: 'official_reported',
              analysis_status: 'completed',
              version: 1,
              created_at: '2026-12-19T06:00:00Z',
              updated_at: '2026-12-19T08:00:00Z',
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
          last_updated: '2026-12-19T08:00:00Z',
          data_scope: {
            total_incidents: 1,
            active_count: 1,
            demo_count: 0,
            historical_count: 0,
            has_demo_data: false,
            include_demo: false,
          },
          kpis: [
            {
              id: 'active_disasters',
              label: 'Active Disasters',
              value: 1,
              display_value: '1',
              description: '1 flood',
              trend_direction: 'up',
              severity: 'critical',
              status: 'available',
              is_demo: false,
              detail_route: '/explore',
              breakdown: {},
            },
            {
              id: 'people_affected',
              label: 'People Affected',
              value: 14200,
              display_value: '14,200',
              description: 'Gridded raster exposure',
              trend_direction: 'neutral',
              severity: 'critical',
              status: 'available',
              is_demo: false,
              detail_route: '/impact',
              breakdown: {},
            },
            {
              id: 'active_rescue_teams',
              label: 'Active Rescue Teams',
              value: 4,
              display_value: '4',
              description: '3 deployed · 1 standby',
              trend_direction: 'neutral',
              severity: 'normal',
              status: 'available',
              is_demo: false,
              detail_route: '/rescue',
              breakdown: {},
            },
          ],
          severity_breakdown: { critical: 1, high: 0, moderate: 0, low: 0, unknown: 0 },
          last_satellite_observation: {
            available: true,
            last_observation_time: '2026-12-19T05:30:00Z',
            sensor: 'Sentinel-1 SAR',
            provider: 'CDSE',
            is_demo: false,
            notice: 'Latest Sentinel-1 flood acquisition verified.',
          },
        }),
        { status: 200 }
      );
    }
    if (url.includes('/api/command-center/intelligence')) {
      return new Response(
        JSON.stringify({
          generated_at: '2026-12-19T08:00:00Z',
          methodology: 'Deterministic priority scoring',
          total_items: 1,
          epistemic_counts: {
            verified_observation: 1,
            model_prediction: 0,
            rule_based_recommendation: 0,
            unverified_report: 0,
          },
          items: [
            {
              id: 'intel_kosi_1',
              category: 'high_risk_area',
              title: 'Supaul Embankment Breach Risk',
              location: 'Supaul, Bihar, India',
              incident_id: 'inc_live_1',
              coordinates: [86.6, 26.12],
              disaster_type: 'flood',
              severity: 'critical',
              risk_score: 91,
              reason: 'Rising Kosi discharge above danger mark.',
              data_source: 'CWC + SAR',
              last_updated: '2026-12-19T07:45:00Z',
              suggested_action: 'Deploy NDRF boat unit to Sector 4',
              epistemic_class: 'verified_observation',
              is_demo: false,
            },
          ],
        }),
        { status: 200 }
      );
    }
    if (url.includes('/api/command-center/operations-status')) {
      return new Response(
        JSON.stringify({
          generated_at: '2026-12-19T08:00:00Z',
          has_demo_data: false,
          rescue_teams: {
            total_registered: 4,
            available: 1,
            deployed: 3,
            unavailable: 0,
            gps_notice: 'Last reported snapshot',
            teams: [
              {
                id: 'team_kosi_1',
                incident_id: 'inc_live_1',
                name: 'NDRF Kosi Boat Unit',
                team_type: 'Boats',
                status: 'deployed',
                last_reported_coords: [86.61, 26.13],
                last_reported_at: '2026-12-19T07:50:00Z',
                gps_mode: 'snapshot',
                is_demo: false,
              },
            ],
          },
          hospitals: {
            total: 3,
            operational: 3,
            reported_unavailable: 0,
            capacity_total: 420,
            capacity_status: 'available',
            items: [],
          },
          relief_shelters: {
            total: 5,
            active_shelters: 5,
            total_capacity: 1500,
            occupancy: 640,
            available_capacity: 860,
            capacity_status: 'available',
            items: [],
          },
          resources: {
            total_records: 1,
            requires_human_review: true,
            categories: {
              rescue_boats: { available: 8, allocated: 5, remaining: 3, items_count: 1 },
              ambulances: { available: 4, allocated: 2, remaining: 2, items_count: 1 },
              emergency_vehicles: { available: 0, allocated: 0, remaining: 0, items_count: 0 },
              medical_supplies: { available: 20, allocated: 5, remaining: 15, items_count: 1 },
              food_and_water: { available: 0, allocated: 0, remaining: 0, items_count: 0 },
            },
            items: [],
          },
          rescue_requests: {
            total: 6,
            pending: 2,
            high_priority: 1,
            assigned: 3,
            completed: 1,
            field_rescue_reports: 2,
          },
        }),
        { status: 200 }
      );
    }
    if (url.includes('/api/command-center/situation-report')) {
      return new Response(
        JSON.stringify({
          id: 'rpt_kosi_1',
          title: 'Kosi Basin Situation Report',
          report_status: 'DRAFT',
          report_kind: 'operational',
          generated_at: '2026-12-19T08:00:00Z',
          generation_mode: 'deterministic_verified',
          is_demo: false,
          narrative_summary: 'Critical flood surge tracked along Kosi Supaul corridor; 3 teams deployed.',
          sections: {
            overall_situation: {
              active_disasters: 1,
              severity_breakdown: { critical: 1 },
              has_demo_data: false,
              isolated_settlements: 2,
              blocked_roads: 1,
              field_confirmations: 2,
            },
            active_incidents: [],
            highest_risk_locations: [],
            affected_population: { status: 'available', display_value: '14,200', note: 'SAR overlay' },
            critical_alerts: [],
            rescue_operations: {
              teams_total: 4,
              teams_deployed: 3,
              teams_available: 1,
              missions_pending: 2,
              missions_assigned: 3,
              missions_completed: 1,
            },
            operational_resource_gaps: ['Food & water stock not logged for Supaul North.'],
            recommended_priorities: [],
          },
          epistemic_summary: {},
          limitations: [],
        }),
        { status: 200 }
      );
    }
    if (url.includes('/api/command-center/map-layers')) {
      return new Response(
        JSON.stringify({
          generated_at: '2026-12-19T08:00:00Z',
          default_center: [78.9629, 22.5937],
          default_zoom: 4.3,
          boundaries_available: false,
          boundaries_notice: 'Unavailable',
          observation_summary: {
            available: true,
            last_observation_time: '2026-12-19T05:30:00Z',
            sensor: 'Sentinel-1 SAR',
            is_demo: false,
            notice: 'Latest Sentinel-1 flood acquisition verified.',
          },
          layers: {},
        }),
        { status: 200 }
      );
    }
    if (url.includes('/api/command-center/activity')) {
      return new Response(
        JSON.stringify({
          generated_at: '2026-12-19T08:00:00Z',
          total: 1,
          events: [
            {
              id: 'act_kosi_1',
              activity_type: 'rescue_started',
              description: 'NDRF Kosi Boat Unit dispatched to Supaul Sector 4',
              timestamp: '2026-12-19T07:55:00Z',
              location: 'Supaul, Bihar',
              category: 'rescue',
              severity: 'high',
              source: 'Ops Desk',
              verification_status: 'verified',
              is_demo: false,
            },
          ],
        }),
        { status: 200 }
      );
    }
    return new Response('{}', { status: 200 });
  }) as typeof fetch;
}

describe('Redesigned Dashboard, Command Center & Top Navigation', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.localStorage.clear();
  });

  it('renders Dashboard emergency KPIs, priority alerts, response overview, activity feed, and top bar popovers', async () => {
    installApiMock();

    render(
      <ThemeProvider>
        <IncidentProvider>
          <MemoryRouter initialEntries={['/dashboard']}>
            <Routes>
              <Route element={<AppShell />}>
                <Route path="/dashboard" element={<DashboardPage />} />
                <Route path="/command" element={<CommandCenterPage />} />
              </Route>
            </Routes>
          </MemoryRouter>
        </IncidentProvider>
      </ThemeProvider>
    );

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Operations Dashboard' })).toBeInTheDocument();
    });

    // 5 Emergency Overview KPIs
    expect(screen.getByText('Active Emergencies')).toBeInTheDocument();
    expect(screen.getByText('Critical Risk Zones')).toBeInTheDocument();
    expect(screen.getByText('People Affected')).toBeInTheDocument();
    expect(screen.getByText('Active Response Teams')).toBeInTheDocument();
    expect(screen.getByText('Open Rescue Requests')).toBeInTheDocument();

    // Priority Alerts + Response Overview + Recent Activity
    await waitFor(() => {
      expect(screen.getByText('Supaul Embankment Breach Risk')).toBeInTheDocument();
      expect(screen.getByText('NDRF Kosi Boat Unit')).toBeInTheDocument();
      expect(
        screen.getByText('NDRF Kosi Boat Unit dispatched to Supaul Sector 4')
      ).toBeInTheDocument();
    });

    // Standalone Sarthi, standalone Theme, and standalone top-bar PostGIS pill are removed from header
    expect(screen.queryByRole('button', { name: /Toggle Sarthi assistant/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Switch color theme/i })).not.toBeInTheDocument();
    expect(screen.queryByText('PostGIS Connected')).not.toBeInTheDocument();
    // Sarthi remains accessible in primary navigation
    expect(screen.getByRole('link', { name: 'Sarthi' })).toBeInTheDocument();

    // Notifications popover in Top Navigation
    const notifBtn = screen.getByRole('button', { name: /Notifications/i });
    fireEvent.click(notifBtn);
    expect(screen.getByText('Priority Notifications')).toBeInTheDocument();
    expect(screen.getAllByText('Kosi Basin River Surge').length).toBeGreaterThan(0);

    // Ops Console popover houses System Health (live PostGIS status) and Theme switcher
    fireEvent.click(screen.getByRole('button', { name: /Operator profile and settings/i }));
    expect(screen.getByText('Nodal Ops Console')).toBeInTheDocument();
    expect(screen.getByText('System Health')).toBeInTheDocument();
    expect(screen.getByText('PostGIS Connected')).toBeInTheDocument();
    expect(screen.getByText('Connected')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Light' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Dark' })).toBeInTheDocument();
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(screen.queryByText('Nodal Ops Console')).not.toBeInTheDocument();
  });

  it('renders Command Center Critical Incident Panel, Response Operations, and AI Intelligence Panel', async () => {
    installApiMock();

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

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Emergency Command Center' })).toBeInTheDocument();
    });

    await waitFor(() => {
      expect(screen.getByLabelText('Main Intelligence Map')).toBeInTheDocument();
      expect(screen.getByLabelText('National Situation Overview')).toBeInTheDocument();
      expect(screen.getByText('Key Situation Indicators')).toBeInTheDocument();
      expect(screen.getByText('Critical Incident Focus')).toBeInTheDocument();
      expect(
        screen.getByRole('heading', { name: 'Kosi Basin River Surge' })
      ).toBeInTheDocument();
      expect(
        screen.getAllByText('Deploy NDRF boat unit to Sector 4').length
      ).toBeGreaterThan(0);
      expect(
        screen.getByText('AI Risk & Early Warning Intelligence')
      ).toBeInTheDocument();
      expect(
        screen.getByText('Critical flood surge tracked along Kosi Supaul corridor; 3 teams deployed.')
      ).toBeInTheDocument();
      expect(screen.getByText('Response Operations')).toBeInTheDocument();
      expect(screen.getByText('3 free')).toBeInTheDocument();
    });
  });

  it('opens native CreateIncidentModal with labeled inputs and submits cleanly', async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    const onClose = vi.fn();

    render(<CreateIncidentModal open onClose={onClose} onSubmitIncident={onSubmit} />);

    const nameInput = screen.getByLabelText('Incident Name');
    fireEvent.change(nameInput, { target: { value: 'Teesta Glacial Surge' } });
    fireEvent.click(screen.getByRole('button', { name: 'Create Incident' }));

    await waitFor(() => {
      expect(onSubmit).toHaveBeenCalledWith(
        expect.objectContaining({
          name: 'Teesta Glacial Surge',
          hazard_type: 'flood',
        })
      );
    });
  });
});
