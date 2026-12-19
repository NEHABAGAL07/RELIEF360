import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import App from '../App';

describe('RELIEF360 Phase 1 Application Shell', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.localStorage.clear();
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes('/api/health')) {
        return new Response(
          JSON.stringify({
            status: 'ok',
            service: 'RELIEF360',
            environment: 'test',
            timestamp: new Date().toISOString(),
            database: { connected: true, postgis: true, postgis_version: '3.4', pgvector: true },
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
                label: 'OSM Dark Mode (Operational)',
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
      if (url.includes('/summary')) {
        return new Response(
          JSON.stringify({
            incident_id: 'inc_demo_assam_2024',
            is_demo: true,
            data_role: 'demo',
            analysis_status: 'completed',
            flood_area_km2: 18.4,
            flood_status: 'completed',
            buildings_total: 6,
            buildings_exposed: 4,
            roads_total: 9,
            roads_exposed: 4,
            roads_blocked: 1,
            bridges_total: 2,
            bridges_blocked: 1,
            settlements_total: 6,
            settlements_isolated: 1,
            hospitals_total: 2,
            shelters_total: 2,
            population_exposed: null,
            population_status: 'unavailable',
            active_missions: 2,
            field_reports_count: 1,
          }),
          { status: 200 }
        );
      }
      if (url.includes('/data-availability')) {
        return new Response(
          JSON.stringify({
            incident_id: 'inc_demo_assam_2024',
            is_demo: true,
            incident_record: 'available',
            imagery_status: 'available',
            analysis_status: 'completed',
            infrastructure_status: 'available',
            population_status: 'unavailable',
            connectivity_status: 'available',
            report_status: 'not_generated',
            notes: [],
          }),
          { status: 200 }
        );
      }
      if (url.includes('/api/incidents')) {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: 'inc_demo_assam_2024',
                name: 'Assam Brahmaputra Flood Corridor — Mayong & Morigaon (DEMO)',
                hazard_type: 'flood',
                mode: 'demo',
                status: 'active',
                date_precision: 'day',
                country: 'India',
                state: 'Assam',
                district: 'Morigaon',
                is_demo: true,
                data_role: 'demo',
                analysis_status: 'completed',
                version: 1,
                created_at: new Date().toISOString(),
                updated_at: new Date().toISOString(),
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
            last_updated: new Date().toISOString(),
            data_scope: { total_incidents: 1, active_count: 1, demo_count: 1, historical_count: 0, has_demo_data: true, include_demo: true },
            kpis: [
              {
                id: 'active_disasters',
                label: 'Active Disasters',
                value: 1,
                display_value: '1',
                unit: 'incidents',
                description: '1 flood',
                trend: 'No prior baseline',
                trend_direction: 'unavailable',
                severity: 'high',
                status: 'available',
                is_demo: true,
                detail_route: '/explore',
                breakdown: {},
                last_updated: new Date().toISOString(),
              },
              {
                id: 'people_affected',
                label: 'People Affected',
                value: null,
                display_value: 'N/A',
                description: 'Unavailable — requires permitted WorldPop/GPW population raster',
                trend: 'Dataset unavailable',
                trend_direction: 'unavailable',
                severity: 'unavailable',
                status: 'unavailable',
                is_demo: true,
                detail_route: '/impact',
                breakdown: {},
              },
            ],
            severity_breakdown: { critical: 0, high: 1, moderate: 0, low: 0, unknown: 0 },
            last_satellite_observation: { available: false, is_demo: false, notice: 'No satellite scenes recorded.' },
          }),
          { status: 200 }
        );
      }
      if (url.includes('/api/command-center/map-layers')) {
        return new Response(
          JSON.stringify({
            generated_at: new Date().toISOString(),
            default_center: [78.9629, 22.5937],
            default_zoom: 4.3,
            boundaries_available: false,
            boundaries_notice: 'No boundaries loaded.',
            observation_summary: { available: false, is_demo: false, notice: 'No satellite scenes recorded.' },
            layers: {},
          }),
          { status: 200 }
        );
      }
      if (url.includes('/api/command-center/intelligence')) {
        return new Response(
          JSON.stringify({
            generated_at: new Date().toISOString(),
            methodology: 'Deterministic priority scoring',
            total_items: 0,
            epistemic_counts: {
              verified_observation: 0,
              model_prediction: 0,
              rule_based_recommendation: 0,
              unverified_report: 0,
            },
            items: [],
          }),
          { status: 200 }
        );
      }
      if (url.includes('/api/command-center/activity')) {
        return new Response(
          JSON.stringify({ generated_at: new Date().toISOString(), total: 0, events: [] }),
          { status: 200 }
        );
      }
      if (url.includes('/api/command-center/operations-status')) {
        return new Response(
          JSON.stringify({
            generated_at: new Date().toISOString(),
            has_demo_data: true,
            rescue_teams: { total_registered: 2, available: 1, deployed: 1, unavailable: 0, gps_notice: 'Last reported snapshot', teams: [] },
            hospitals: { total: 2, operational: 2, reported_unavailable: 0, capacity_total: null, capacity_status: 'unavailable', items: [] },
            relief_shelters: { total: 2, active_shelters: 2, total_capacity: null, occupancy: null, available_capacity: null, capacity_status: 'unavailable', items: [] },
            resources: {
              total_records: 0,
              requires_human_review: true,
              categories: {
                rescue_boats: { available: 0, allocated: 0, remaining: 0, items_count: 0 },
                ambulances: { available: 0, allocated: 0, remaining: 0, items_count: 0 },
                emergency_vehicles: { available: 0, allocated: 0, remaining: 0, items_count: 0 },
                medical_supplies: { available: 0, allocated: 0, remaining: 0, items_count: 0 },
                food_and_water: { available: 0, allocated: 0, remaining: 0, items_count: 0 },
              },
              items: [],
            },
            rescue_requests: { total: 2, pending: 1, high_priority: 2, assigned: 1, completed: 0, field_rescue_reports: 0 },
          }),
          { status: 200 }
        );
      }
      if (url.includes('/api/command-center/situation-report')) {
        return new Response(
          JSON.stringify({
            id: null,
            title: 'National Situation Report',
            report_status: 'SNAPSHOT',
            report_kind: 'demo',
            generated_at: new Date().toISOString(),
            generation_mode: 'deterministic_verified',
            is_demo: true,
            narrative_summary: 'DEMO situation summary.',
            sections: {
              overall_situation: { active_disasters: 1, severity_breakdown: {}, has_demo_data: true, isolated_settlements: 1, blocked_roads: 1, field_confirmations: 1 },
              active_incidents: [],
              highest_risk_locations: [],
              affected_population: { status: 'unavailable', display_value: 'N/A', note: 'Unavailable' },
              critical_alerts: [],
              rescue_operations: { teams_total: 2, teams_deployed: 1, teams_available: 1, missions_pending: 1, missions_assigned: 1, missions_completed: 0 },
              operational_resource_gaps: [],
              recommended_priorities: [],
            },
            epistemic_summary: {},
            limitations: ['DEMO DATA PRESENT'],
          }),
          { status: 200 }
        );
      }
      return new Response('{}', { status: 200 });
    }) as typeof fetch;
  });

  it('renders navigation areas, Live default mode, Archive / Ops DB switch, and basemap attribution', async () => {
    window.localStorage.setItem('relief360_data_mode', 'demo');
    window.history.pushState({}, '', '/command');
    render(<App />);

    expect(screen.getByText('RELIEF360')).toBeInTheDocument();
    expect(screen.getByText('Command Center')).toBeInTheDocument();
    expect(screen.getByText('Explore Disasters')).toBeInTheDocument();
    expect(screen.getByText('Disaster Mapping')).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getAllByText(/DEMO DATA/i).length).toBeGreaterThan(0);
    });

    expect(screen.getByLabelText('Basemap provider')).toBeInTheDocument();
    expect(screen.queryByTestId('basemap-watermark')).not.toBeInTheDocument();
    expect(screen.getAllByText(/Unavailable/i).length).toBeGreaterThan(0);

    // Top bar selector defaults to Live on initial load and exposes Live + Archive / Ops DB
    const modeSelect = screen.getByLabelText(/Intelligence mode/i) as HTMLSelectElement;
    const optionTexts = Array.from(modeSelect.options).map((o) => o.textContent);
    expect(optionTexts).toEqual(['Live', 'Archive / Ops DB']);
    expect(modeSelect.value).toBe('live');
    expect(screen.getByText('LIVE WEB & APIS')).toBeInTheDocument();

    // Switching to Archive / Ops DB triggers include_demo=true request, loads summary, and updates pill to POSTGIS ARCHIVE
    fireEvent.change(modeSelect, { target: { value: 'demo' } });
    await waitFor(() => {
      expect(screen.getByText('POSTGIS ARCHIVE')).toBeInTheDocument();
      expect(screen.getAllByText(/18.4 km²/).length).toBeGreaterThan(0);
    });
    const fetchCalls = vi.mocked(globalThis.fetch).mock.calls.map(([u]) => String(u));
    expect(fetchCalls.some((u) => u.includes('/api/incidents') && u.includes('include_demo=true'))).toBe(true);

    // Switching back to Live restores LIVE WEB & APIS pill and include_demo=false request
    fireEvent.change(modeSelect, { target: { value: 'live' } });
    await waitFor(() => {
      expect(screen.getByText('LIVE WEB & APIS')).toBeInTheDocument();
    });
    const afterCalls = vi.mocked(globalThis.fetch).mock.calls.map(([u]) => String(u));
    expect(afterCalls.some((u) => u.includes('/api/incidents') && u.includes('include_demo=false'))).toBe(true);
  });
});
