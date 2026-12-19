import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { Relief360Map } from '../components/Relief360Map';
import { useIncident } from '../context/IncidentContext';
import type { CommandCenterMapLayersResponse } from '../types/relief360';
import {
  BASEMAP_DEFINITIONS,
  normalizeBasemapId,
} from '../services/basemapConfig';

vi.mock('../context/IncidentContext', () => ({
  useIncident: vi.fn(),
}));

function mockIncidentContext() {
  vi.mocked(useIncident).mockReturnValue({
    health: null,
    mapConfig: null,
    incidents: [],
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
  });
}

describe('RESQ-X-1 Leaflet InteractiveMap Port', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    (globalThis as Record<string, unknown>).__lastPendingTileHandlers = undefined;
    (globalThis as Record<string, unknown>).__tileHandlersByUrl = undefined;
    (globalThis as Record<string, unknown>).__lastMapEventHandlers = undefined;
  });

  it('renders Google Satellite Hybrid cleanly without watermark, attribution, state pills, or overview polygons', () => {
    mockIncidentContext();

    render(<Relief360Map />);

    const mapEl = screen.getByTestId('leaflet-map-container');
    expect(mapEl).toBeInTheDocument();
    expect(mapEl).toHaveAttribute('data-attribution-control', 'false');
    expect(screen.getByTestId('map-top-toolbar')).toBeInTheDocument();

    const tileLayers = screen.getAllByTestId('leaflet-tile-layer');
    expect(tileLayers[0]).toHaveAttribute(
      'data-url',
      BASEMAP_DEFINITIONS.satellite.layers[0].url
    );
    expect(tileLayers[0]).toHaveAttribute('data-classname', 'google-satellite-tiles');

    expect(screen.getByText('MAP LAYERS')).toBeInTheDocument();
    expect(screen.getByLabelText('Basemap provider')).toHaveTextContent('Satellite');
    expect(screen.getByLabelText('Theater quick jump')).toBeInTheDocument();
    expect(screen.queryByTestId('basemap-watermark')).not.toBeInTheDocument();
    expect(screen.queryByTestId('leaflet-geojson')).not.toBeInTheDocument();
    expect(screen.queryByTestId('leaflet-polygon')).not.toBeInTheDocument();
    expect(screen.queryAllByTestId('leaflet-marker')).toHaveLength(0);
    expect(screen.queryByTestId('map-legend-panel')).not.toBeInTheDocument();

    fireEvent.click(screen.getByLabelText('Toggle map legend'));
    expect(screen.getByTestId('map-legend-panel')).toBeInTheDocument();
    expect(screen.getByText('Flood SAR')).toBeInTheDocument();
    expect(screen.getByText('State Border')).toBeInTheDocument();
    expect(screen.getByLabelText('Zoom in')).toBeInTheDocument();
    expect(screen.getByLabelText('Zoom out')).toBeInTheDocument();
    expect(screen.getByLabelText('National overview')).toBeInTheDocument();
  });

  it('opens SatelliteBasemapPopover and promotes Dark Mode ESRI dual tiles on tile load', async () => {
    mockIncidentContext();
    render(<Relief360Map />);

    fireEvent.click(screen.getByLabelText('Basemap provider'));

    expect(screen.getByText('Map Style Selector')).toBeInTheDocument();
    expect(screen.getByText('GOOGLE SATELLITE')).toBeInTheDocument();
    expect(screen.getByText('TOPOGRAPHIC 3D')).toBeInTheDocument();
    expect(screen.getByText('DARK CANVAS')).toBeInTheDocument();

    fireEvent.click(screen.getByText('Dark Mode'));

    const layersWhileLoading = screen.getAllByTestId('leaflet-tile-layer');
    const pendingDark = layersWhileLoading.find(
      (el) => el.getAttribute('data-url') === BASEMAP_DEFINITIONS.dark.layers[0].url
    );
    expect(pendingDark).toBeDefined();

    const byUrl = (globalThis as Record<string, unknown>).__tileHandlersByUrl as
      | Record<string, { tileload?: () => void; load?: () => void }>
      | undefined;
    const handlers = byUrl?.[BASEMAP_DEFINITIONS.dark.layers[0].url];

    act(() => {
      handlers?.tileload?.();
      handlers?.load?.();
    });

    await waitFor(() => {
      const activeLayers = screen.getAllByTestId('leaflet-tile-layer');
      expect(
        activeLayers.some(
          (el) => el.getAttribute('data-url') === BASEMAP_DEFINITIONS.dark.layers[0].url
        )
      ).toBe(true);
      expect(
        activeLayers.some(
          (el) => el.getAttribute('data-url') === BASEMAP_DEFINITIONS.dark.layers[1].url
        )
      ).toBe(true);
    });

    expect(screen.getByLabelText('Basemap provider')).toHaveTextContent('Dark Mode');
  });

  it('opens Tactical Map Layers control and full categorized drawer', () => {
    mockIncidentContext();
    render(<Relief360Map />);

    fireEvent.click(screen.getByText('MAP LAYERS'));
    expect(screen.getByText('Tactical Map Layers')).toBeInTheDocument();
    expect(screen.getByText('India State Borders & Labels')).toBeInTheDocument();

    fireEvent.click(screen.getByText('Full Categorized Drawer'));
    expect(screen.getByText('Flood analysis')).toBeInTheDocument();
    expect(screen.getByText('Survey of India state boundaries')).toBeInTheDocument();
  });

  it('adapts RELIEF360 Command Center GeoJSON incidents into Leaflet markers with selection callbacks', () => {
    mockIncidentContext();
    const onSelectNationalIncident = vi.fn();
    const onSelectIncidentDetail = vi.fn();

    const nationalMapData: CommandCenterMapLayersResponse = {
      generated_at: '2026-12-17T06:00:00Z',
      default_center: [78.9629, 22.5937],
      default_zoom: 4.3,
      boundaries_available: false,
      boundaries_notice: 'Survey of India boundaries active.',
      observation_summary: {
        available: true,
        last_observation_time: '2026-12-17T05:00:00Z',
        sensor: 'Sentinel-1',
        provider: 'demo_sample',
        is_demo: true,
        notice: 'DEMO sample satellite observation.',
      },
      layers: {
        active_disasters: {
          type: 'FeatureCollection',
          layer: 'active_disasters',
          status: 'available',
          source_attribution: 'RELIEF360',
          features: [
            {
              type: 'Feature',
              id: 'inc_1',
              geometry: { type: 'Point', coordinates: [92.12, 26.2] },
              properties: {
                id: 'inc_1',
                name: 'Assam Floods',
                hazard_type: 'flood',
                severity: 'high',
                coordinates: [92.12, 26.2],
              },
            },
          ],
        },
      },
    };

    render(
      <Relief360Map
        commandCenterMode
        nationalMapData={nationalMapData}
        onRefreshMap={vi.fn()}
        onSelectNationalIncident={onSelectNationalIncident}
        onSelectIncidentDetail={onSelectIncidentDetail}
      />
    );

    const markers = screen.getAllByTestId('leaflet-marker');
    const incMarker = markers.find(
      (m) => m.getAttribute('data-position') === JSON.stringify([26.2, 92.12])
    );
    expect(incMarker).toBeDefined();

    fireEvent.click(incMarker!);
    expect(onSelectNationalIncident).toHaveBeenCalledWith('inc_1');
    expect(onSelectIncidentDetail).toHaveBeenCalledWith(
      expect.objectContaining({ id: 'inc_1', name: 'Assam Floods' })
    );
    expect(screen.getByLabelText('Search state, district, or location')).toBeInTheDocument();
    expect(screen.getByLabelText('Refresh map')).toBeInTheDocument();
  });

  it('centers on India in commandCenterMode even with an active incident and toggles Theater quick jumps', () => {
    vi.mocked(useIncident).mockReturnValue({
      health: null,
      mapConfig: null,
      incidents: [],
      activeIncident: {
        id: 'inc_1',
        name: 'Assam Floods',
        hazard_type: 'flood',
        severity: 'high',
        status: 'active',
        state: 'Assam',
        district: 'Cachar',
        centroid: [92.7789, 24.8333],
      } as never,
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
    });

    render(<Relief360Map commandCenterMode onRefreshMap={vi.fn()} />);

    const mapEl = screen.getByTestId('leaflet-map-container');
    expect(mapEl).toHaveAttribute('data-center', JSON.stringify([22.5937, 78.9629]));
    expect(mapEl).toHaveAttribute('data-zoom', '5');

    fireEvent.click(screen.getByLabelText('Theater quick jump'));
    expect(screen.getByText('THEATER')).toBeInTheDocument();
    expect(screen.getByText('⚡ Silchar')).toBeInTheDocument();
    expect(screen.getByText('Guwahati')).toBeInTheDocument();
    expect(screen.getByText('Chamoli')).toBeInTheDocument();

    fireEvent.click(screen.getByText('⚡ Silchar'));
    expect(screen.getByTestId('leaflet-map-container')).toHaveAttribute(
      'data-center',
      JSON.stringify([24.8333, 92.7789])
    );
    expect(screen.getByTestId('leaflet-map-container')).toHaveAttribute('data-zoom', '12');
  });

  it('hides flood polygons and region highlights in India Overview and shows them only when an incident is selected', () => {
    vi.mocked(useIncident).mockReturnValue({
      health: null,
      mapConfig: null,
      incidents: [],
      activeIncident: {
        id: 'inc_1',
        name: 'Assam Floods',
        hazard_type: 'flood',
        severity: 'high',
        status: 'active',
        state: 'Assam',
        district: 'Cachar',
        centroid: [92.7789, 24.8333],
      } as never,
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
    });

    const nationalMapData: CommandCenterMapLayersResponse = {
      generated_at: '2026-12-17T06:00:00Z',
      default_center: [78.9629, 22.5937],
      default_zoom: 4.3,
      boundaries_available: false,
      boundaries_notice: 'Clean overview',
      observation_summary: {
        available: false,
        is_demo: false,
        notice: 'None',
      },
      layers: {
        active_disasters: {
          type: 'FeatureCollection',
          layer: 'active_disasters',
          status: 'available',
          source_attribution: 'RELIEF360',
          features: [
            {
              type: 'Feature',
              id: 'inc_1',
              geometry: { type: 'Point', coordinates: [92.7789, 24.8333] },
              properties: {
                id: 'inc_1',
                name: 'Assam Floods',
                hazard_type: 'flood',
                severity: 'high',
                coordinates: [92.7789, 24.8333],
              },
            },
          ],
        },
        flood_risk: {
          type: 'FeatureCollection',
          layer: 'flood_risk',
          status: 'available',
          source_attribution: 'RELIEF360',
          features: [
            {
              type: 'Feature',
              id: 'fp_1',
              geometry: {
                type: 'Polygon',
                coordinates: [
                  [
                    [92.7, 24.8],
                    [92.8, 24.8],
                    [92.8, 24.9],
                    [92.7, 24.8],
                  ],
                ],
              },
              properties: { id: 'fp_1', incident_id: 'inc_1', severity: 'high', depth_estimate_m: 1.8 },
            },
          ],
        },
      },
    };

    const { rerender } = render(
      <Relief360Map
        commandCenterMode
        hasSelectedIncident={false}
        nationalMapData={nationalMapData}
      />
    );

    // Overview hides polygons and shaded state/district overlays; only clickable incident marker shows
    expect(screen.queryByTestId('leaflet-polygon')).not.toBeInTheDocument();
    expect(screen.queryByTestId('leaflet-geojson')).not.toBeInTheDocument();
    expect(screen.getAllByTestId('leaflet-marker')).toHaveLength(1);

    // Selecting an incident reveals its flood polygon and selected-state overlay (without state label pills)
    rerender(
      <Relief360Map
        commandCenterMode
        hasSelectedIncident
        nationalMapData={nationalMapData}
      />
    );
    expect(screen.getAllByTestId('leaflet-polygon').length).toBeGreaterThanOrEqual(1);
    expect(screen.getByTestId('leaflet-geojson')).toBeInTheDocument();
    expect(screen.getAllByTestId('leaflet-marker')).toHaveLength(1);
  });

  it('drops tactical Inspect Pin on double-click and normalizes basemap aliases', () => {
    mockIncidentContext();
    render(<Relief360Map />);

    const mapHandlers = (globalThis as Record<string, unknown>).__lastMapEventHandlers as
      | { dblclick?: (e: { latlng: { lat: number; lng: number }; originalEvent: unknown }) => void }
      | undefined;
    expect(mapHandlers?.dblclick).toBeDefined();

    act(() => {
      mapHandlers?.dblclick?.({
        latlng: { lat: 24.8333, lng: 92.7789 },
        originalEvent: {},
      });
    });

    expect(screen.getByTestId('leaflet-popup')).toBeInTheDocument();
    expect(screen.getByText(/Pinned Point \[24\.8333, 92\.7789\]/)).toBeInTheDocument();

    expect(normalizeBasemapId('topo')).toBe('terrain');
    expect(normalizeBasemapId('tactical-dark')).toBe('dark');
    expect(normalizeBasemapId('unknown')).toBe('satellite');
  });

  it('renders realistic landslide affected footprint, CROWN/TOE annotations, scale HUD, and opens detail on click', () => {
    const inspectFeature = vi.fn();
    vi.mocked(useIncident).mockReturnValue({
      health: null,
      mapConfig: null,
      incidents: [],
      activeIncident: null,
      summary: null,
      availability: null,
      selectedFeature: null,
      featureLoading: false,
      loading: false,
      error: null,
      selectIncident: vi.fn(),
      refreshIncidents: vi.fn(),
      inspectFeature,
      clearFeature: vi.fn(),
      copilotOpen: false,
      setCopilotOpen: vi.fn(),
    });

    const landslideMapData: CommandCenterMapLayersResponse = {
      generated_at: '2026-03-01T00:00:00Z',
      default_center: [78.9629, 22.5937],
      default_zoom: 4.3,
      boundaries_available: true,
      boundaries_notice: 'Reference footprint loaded',
      observation_summary: {
        available: true,
        is_demo: false,
        notice: 'NRSC reference interpretation',
      },
      layers: {
        active_disasters: {
          type: 'FeatureCollection',
          layer: 'active_disasters',
          status: 'available',
          source_attribution: 'RELIEF360',
          features: [
            {
              type: 'Feature',
              id: 'inc_hist_wayanad_2024',
              geometry: { type: 'Point', coordinates: [76.15, 11.486] },
              properties: {
                id: 'inc_hist_wayanad_2024',
                feature_type: 'incident_marker',
                name: 'Wayanad Mundakkai–Chooralmala Landslides (July 2024)',
                hazard_type: 'landslide',
                severity: 'critical',
                status: 'archived',
                is_demo: false,
              },
            },
          ],
        },
        admin_boundaries: {
          type: 'FeatureCollection',
          layer: 'admin_boundaries',
          status: 'available',
          source_attribution: 'NRSC / NDMA',
          features: [
            {
              type: 'Feature',
              id: 'area_inc_hist_wayanad_2024',
              geometry: {
                type: 'Polygon',
                coordinates: [
                  [
                    [76.1332, 11.4646],
                    [76.1462, 11.4788],
                    [76.1618, 11.4981],
                    [76.1548, 11.4954],
                    [76.1332, 11.4646],
                  ],
                ],
              },
              properties: {
                id: 'inc_hist_wayanad_2024',
                incident_id: 'inc_hist_wayanad_2024',
                feature_type: 'incident_boundary',
                name: 'Wayanad Mundakkai–Chooralmala Landslides (July 2024)',
                hazard_type: 'landslide',
                severity: 'critical',
                status: 'archived',
                data_role: 'historical_reference',
                is_estimated_boundary: false,
                boundary_precision: 'historical_reference_trace',
                area_km2: 1.84,
                confidence: 0.92,
                source_data: 'NRSC / ISRO & NDMA',
                annotations: {
                  crown: { label: 'CROWN', subtitle: '~1,550 m', lat: 11.4654, lon: 76.1354 },
                  toe: { label: 'TOE', subtitle: '~850 m', lat: 11.5032, lon: 76.162 },
                  flow_path: [
                    [11.4682, 76.1372],
                    [11.4856, 76.1544],
                    [11.5015, 76.1618],
                  ],
                },
              },
            },
          ],
        },
      },
    };

    render(
      <Relief360Map
        commandCenterMode
        hasSelectedIncident
        nationalMapData={landslideMapData}
      />
    );

    const hud = screen.getByTestId('map-scale-north-hud');
    expect(hud).toBeInTheDocument();
    expect(screen.getByLabelText('North arrow')).toBeInTheDocument();

    const polygons = screen.getAllByTestId('leaflet-polygon');
    expect(polygons.length).toBeGreaterThanOrEqual(1);
    expect(screen.getByTestId('leaflet-polyline')).toBeInTheDocument();

    fireEvent.click(polygons[0]);
    expect(inspectFeature).toHaveBeenCalledWith('incident_boundary', 'inc_hist_wayanad_2024');
  });
});
