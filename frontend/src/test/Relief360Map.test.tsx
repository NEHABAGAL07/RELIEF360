import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import maplibregl from 'maplibre-gl';
<<<<<<< HEAD:frontend/src/test/Relief360Map.test.tsx
import { Relief360Map, applyCartoApiKey } from '../components/Relief360Map';
=======
import { ResqxMap } from '../components/ResqxMap';
>>>>>>> 050708e (command center):frontend/src/test/ResqxMap.test.tsx
import { useIncident } from '../context/IncidentContext';
import type { CommandCenterMapLayersResponse, MapConfig } from '../types/resqx';

vi.mock('../context/IncidentContext', () => ({
  useIncident: vi.fn(),
}));

function mockIncidentContext(mapConfig: MapConfig | null) {
  vi.mocked(useIncident).mockReturnValue({
    health: null,
    mapConfig,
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

describe('OSM Dark Mode basemap rendering', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('uses free OSM tiles and attribution by default with dark filter isolated to tile container', () => {
    const OriginalMap = maplibregl.Map;
    const mapSpy = vi
      .spyOn(maplibregl, 'Map')
      .mockImplementation(function (this: maplibregl.Map, opts: maplibregl.MapOptions): maplibregl.Map {
        return new OriginalMap(opts);
      });
    mockIncidentContext(null);

    render(<Relief360Map />);

    expect(screen.queryByText('Interactive Map Fallback')).not.toBeInTheDocument();
    expect(mapSpy).toHaveBeenCalledTimes(2);

    const basemapOptions = mapSpy.mock.calls[0]?.[0];
    const basemapStyle = basemapOptions?.style as maplibregl.StyleSpecification;
    expect(basemapOptions?.interactive).toBe(false);
    expect(basemapStyle.sources.basemap).toEqual({
      type: 'raster',
      tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],
      tileSize: 256,
      attribution: '© OpenStreetMap contributors',
      maxzoom: 19,
    });
    expect(basemapStyle.layers).toEqual([
      { id: 'basemap-layer', type: 'raster', source: 'basemap' },
    ]);

    const overlayStyle = mapSpy.mock.calls[1]?.[0]?.style as maplibregl.StyleSpecification;
    expect(overlayStyle.sources).toEqual({});
    expect(overlayStyle.layers).toEqual([]);

    const tileWrapper = screen.getByTestId('resqx-basemap-tiles');
    const overlayCanvas = screen.getByTestId('resqx-map-canvas');
    expect(tileWrapper).toHaveClass('resqx-dark-tile-layer');
    expect(overlayCanvas).not.toHaveClass('resqx-dark-tile-layer');
    expect(screen.getByText(/© OpenStreetMap contributors/i)).toBeInTheDocument();
  });

<<<<<<< HEAD:frontend/src/test/Relief360Map.test.tsx
  it('appends VITE_CARTO_API_KEY to backend mapConfig CARTO tiles and preserves fallback when empty', () => {
    const mapSpy = vi.spyOn(maplibregl, 'Map');
    vi.stubEnv('VITE_CARTO_API_KEY', 'carto_cfg_key');

    vi.mocked(useIncident).mockReturnValue({
      health: null,
      mapConfig: {
        default_basemap: 'carto_dark',
        basemaps: [
          {
            id: 'carto_dark',
            label: 'CARTO Dark Matter (Operational)',
            kind: 'raster',
            tiles: [
              'https://a.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}@2x.png',
              'https://b.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}@2x.png',
            ],
            attribution: '© OpenStreetMap contributors © CARTO',
            max_zoom: 19,
            is_satellite: false,
            notice: 'Basemap only.',
          },
        ],
        terrain: { enabled: false, tile_url: null, notice: 'Terrain not configured' },
        default_center: [78.9629, 22.5937],
        default_zoom: 4.3,
      },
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

    const { unmount } = render(<Relief360Map />);
    const withKeyStyle = mapSpy.mock.calls[0]?.[0]?.style as maplibregl.StyleSpecification;
    expect(withKeyStyle.sources.basemap).toMatchObject({
      tiles: [
        'https://a.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}@2x.png?key=carto_cfg_key',
        'https://b.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}@2x.png?key=carto_cfg_key',
=======
  it('disables dark tile filter when switching to satellite or light OSM basemap', () => {
    mockIncidentContext({
      default_basemap: 'osm_dark',
      basemaps: [
        {
          id: 'osm_dark',
          label: 'OSM Dark Mode (Operational)',
          kind: 'raster',
          tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],
          attribution: '© OpenStreetMap contributors (ODbL)',
          max_zoom: 19,
          is_satellite: false,
          notice: 'Basemap only.',
        },
        {
          id: 'esri_world_imagery',
          label: 'Esri World Imagery',
          kind: 'satellite',
          tiles: ['https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'],
          attribution: 'Tiles © Esri',
          max_zoom: 18,
          is_satellite: true,
          notice: 'Reference satellite.',
        },
>>>>>>> 050708e (command center):frontend/src/test/ResqxMap.test.tsx
      ],
      terrain: { enabled: false, tile_url: null, notice: 'Terrain not configured' },
      default_center: [78.9629, 22.5937],
      default_zoom: 4.3,
    });

<<<<<<< HEAD:frontend/src/test/Relief360Map.test.tsx
    mapSpy.mockClear();
    vi.stubEnv('VITE_CARTO_API_KEY', '');
    render(<Relief360Map />);
    const withoutKeyStyle = mapSpy.mock.calls[0]?.[0]?.style as maplibregl.StyleSpecification;
    expect(withoutKeyStyle.sources.basemap).toMatchObject({ attribution: 'Tiles © Esri' });
=======
    render(<ResqxMap />);

    const tileWrapper = screen.getByTestId('resqx-basemap-tiles');
    expect(tileWrapper).toHaveClass('resqx-dark-tile-layer');

    fireEvent.change(screen.getByLabelText('Basemap provider'), {
      target: { value: 'esri_world_imagery' },
    });

    expect(tileWrapper).not.toHaveClass('resqx-dark-tile-layer');
  });

  it('registers clustered Command Center layers without text-field glyph dependency', async () => {
    const OriginalMap = maplibregl.Map;
    const instances: maplibregl.Map[] = [];
    vi.spyOn(maplibregl, 'Map').mockImplementation(function (
      this: maplibregl.Map,
      opts: maplibregl.MapOptions
    ): maplibregl.Map {
      const inst = new OriginalMap(opts);
      const originalOn = inst.on.bind(inst);
      inst.on = vi.fn((event: string, ...args: unknown[]) => {
        if (event === 'load' && typeof args[0] === 'function') {
          (args[0] as () => void)();
        }
        return originalOn(event as never, ...(args as [never]));
      }) as unknown as typeof inst.on;
      instances.push(inst);
      return inst;
    });

    mockIncidentContext(null);

    const nationalMapData: CommandCenterMapLayersResponse = {
      generated_at: '2026-12-17T06:00:00Z',
      default_center: [78.9629, 22.5937],
      default_zoom: 4.3,
      boundaries_available: false,
      boundaries_notice: 'No boundaries loaded.',
      observation_summary: {
        available: true,
        last_observation_time: '2026-12-17T05:00:00Z',
        sensor: 'Sentinel-1',
        provider: 'demo_sample',
        is_demo: true,
        notice: 'DEMO sample satellite observation (not live feed).',
      },
      layers: {
        active_disasters: {
          type: 'FeatureCollection',
          layer: 'active_disasters',
          status: 'available',
          source_attribution: 'RESQ-X',
          features: [
            {
              type: 'Feature',
              id: 'inc_1',
              geometry: { type: 'Point', coordinates: [92.12, 26.2] },
              properties: { id: 'inc_1', name: 'Assam Floods', hazard_type: 'flood', severity: 'high' },
            },
          ],
        },
      },
    };

    render(
      <ResqxMap
        commandCenterMode
        nationalMapData={nationalMapData}
        onRefreshMap={vi.fn()}
      />
    );

    const overlayInstance = instances[1];
    expect(overlayInstance).toBeDefined();

    await waitFor(() => {
      expect(overlayInstance.addSource).toHaveBeenCalledWith(
        'src-cc-active_disasters',
        expect.objectContaining({ cluster: true, clusterMaxZoom: 9 })
      );
    });

    const addedLayers = (overlayInstance.addLayer as unknown as ReturnType<typeof vi.fn>).mock.calls.map(
      (c) => c[0] as { id: string; layout?: Record<string, unknown> }
    );
    const clusterCountLayer = addedLayers.find((l) => l.id === 'cc-active_disasters-cluster-count');
    expect(clusterCountLayer).toBeDefined();
    expect(clusterCountLayer?.layout?.['text-field']).toBeUndefined();
    expect(clusterCountLayer?.layout?.['icon-image']).toBeDefined();

    expect(screen.getByLabelText('Search state, district, or location')).toBeInTheDocument();
    expect(screen.getByText('Map Legend')).toBeInTheDocument();
    expect(screen.getByText(/Last Satellite Observation/i)).toBeInTheDocument();
>>>>>>> 050708e (command center):frontend/src/test/ResqxMap.test.tsx
  });
});
