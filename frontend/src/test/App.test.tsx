import { render, screen, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import App from '../App';

describe('RELIEF360 Phase 1 Application Shell', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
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
            providers: { basemap: 'carto_dark' },
          }),
          { status: 200 }
        );
      }
      if (url.includes('/api/map/config')) {
        return new Response(
          JSON.stringify({
            default_basemap: 'carto_dark',
            basemaps: [
              {
                id: 'carto_dark',
                label: 'CARTO Dark Matter (Operational)',
                kind: 'raster',
                tiles: ['https://a.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}@2x.png'],
                attribution: '© OpenStreetMap contributors © CARTO',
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
      return new Response('{}', { status: 200 });
    }) as typeof fetch;
  });

  it('renders navigation areas, demo badge, basemap attribution, and honest unavailable population', async () => {
    window.history.pushState({}, '', '/command');
    render(<App />);

    expect(screen.getByText('RELIEF360')).toBeInTheDocument();
    expect(screen.getByText('Command Center')).toBeInTheDocument();
    expect(screen.getByText('Explore Disasters')).toBeInTheDocument();
    expect(screen.getByText('Disaster Mapping')).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getAllByText(/DEMO DATA/i).length).toBeGreaterThan(0);
    });

    expect(screen.getByText(/Tiles © Esri|© CARTO/i)).toBeInTheDocument();
    expect(screen.getAllByText(/Unavailable/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/18.4 km²/).length).toBeGreaterThan(0);
  });
});
