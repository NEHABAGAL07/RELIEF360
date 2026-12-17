import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import maplibregl from 'maplibre-gl';
import { Relief360Map } from '../components/Relief360Map';
import { useIncident } from '../context/IncidentContext';
import type { CommandCenterMapLayersResponse, MapConfig } from '../types/relief360';
import {
  ENGLISH_NAME_TEXT_FIELD,
  enforceEnglishVectorStyle,
  formatCoordinatePair,
} from '../utils/mapLanguage';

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

describe('English vector basemap rendering & label enforcement', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('loads OpenFreeMap vector style with English-only symbol expressions and no CSS invert on dark vector', async () => {
    const OriginalMap = maplibregl.Map;
    const basemapInstances: maplibregl.Map[] = [];
    const mapSpy = vi
      .spyOn(maplibregl, 'Map')
      .mockImplementation(function (this: maplibregl.Map, opts: maplibregl.MapOptions): maplibregl.Map {
        const inst = new OriginalMap(opts);
        if (opts.interactive === false) {
          basemapInstances.push(inst);
        }
        return inst;
      });

    const sampleUpstreamStyle = {
      version: 8,
      sources: {
        openmaptiles: { type: 'vector', url: 'https://tiles.openfreemap.org/planet' },
      },
      layers: [
        { id: 'background', type: 'background', paint: { 'background-color': 'rgb(12,12,12)' } },
        {
          id: 'place_country_major',
          type: 'symbol',
          source: 'openmaptiles',
          'source-layer': 'place',
          layout: {
            'text-field': [
              'case',
              ['has', 'name:nonlatin'],
              ['concat', ['get', 'name:latin'], '\n', ['get', 'name:nonlatin']],
              ['coalesce', ['get', 'name_en'], ['get', 'name']],
            ],
          },
        },
        {
          id: 'highway_name_motorway',
          type: 'symbol',
          source: 'openmaptiles',
          'source-layer': 'transportation_name',
          layout: { 'text-field': ['to-string', ['get', 'ref']] },
        },
      ],
    };

    globalThis.fetch = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes('/api/map/styles/dark')) {
        return new Response(JSON.stringify(sampleUpstreamStyle), { status: 200 });
      }
      return new Response('{}', { status: 404 });
    }) as typeof fetch;

    mockIncidentContext(null);

    render(<Relief360Map />);

    expect(screen.queryByText('Interactive Map Fallback')).not.toBeInTheDocument();
    expect(mapSpy).toHaveBeenCalledTimes(2);

    const basemapOptions = mapSpy.mock.calls[0]?.[0];
    expect(basemapOptions?.interactive).toBe(false);

    const overlayStyle = mapSpy.mock.calls[1]?.[0]?.style as maplibregl.StyleSpecification;
    expect(overlayStyle.sources).toEqual({});
    expect(overlayStyle.layers).toEqual([]);

    await waitFor(() => {
      expect(basemapInstances[0]?.setStyle).toHaveBeenCalledTimes(1);
    });

    const appliedStyle = (
      basemapInstances[0].setStyle as unknown as ReturnType<typeof vi.fn>
    ).mock.calls[0][0] as maplibregl.StyleSpecification;
    const countryLayer = appliedStyle.layers.find((l) => l.id === 'place_country_major') as
      | { layout?: Record<string, unknown> }
      | undefined;
    const shieldLayer = appliedStyle.layers.find((l) => l.id === 'highway_name_motorway') as
      | { layout?: Record<string, unknown> }
      | undefined;

    expect(countryLayer?.layout?.['text-field']).toEqual(ENGLISH_NAME_TEXT_FIELD);
    expect(JSON.stringify(countryLayer?.layout?.['text-field'])).not.toContain('name:nonlatin');
    expect(shieldLayer?.layout?.['text-field']).toEqual(['to-string', ['get', 'ref']]);

    const tileWrapper = screen.getByTestId('resqx-basemap-tiles');
    expect(tileWrapper).not.toHaveClass('resqx-dark-tile-layer');
    expect(screen.getByText(/© OpenFreeMap/i)).toBeInTheDocument();
  });

  it('isolates dark raster filter strictly to raster osm_dark basemaps and removes it on satellite switch', () => {
    mockIncidentContext({
      default_basemap: 'osm_dark',
      basemaps: [
        {
          id: 'osm_dark',
          label: 'Legacy Raster Dark Mode',
          kind: 'raster',
          tiles: ['https://tiles.example.org/{z}/{x}/{y}.png'],
          attribution: '© OpenStreetMap contributors',
          max_zoom: 19,
          is_satellite: false,
          notice: 'Raster fallback.',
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
      ],
      terrain: { enabled: false, tile_url: null, notice: 'Terrain not configured' },
      default_center: [78.9629, 22.5937],
      default_zoom: 4.3,
    });

    render(<Relief360Map />);

    const tileWrapper = screen.getByTestId('resqx-basemap-tiles');
    expect(tileWrapper).toHaveClass('resqx-dark-tile-layer');

    fireEvent.change(screen.getByLabelText('Basemap provider'), {
      target: { value: 'esri_world_imagery' },
    });

    expect(tileWrapper).not.toHaveClass('resqx-dark-tile-layer');
  });

  it('rewrites all non-shield style layers to English-first and formats global hemisphere coordinates', () => {
    const rewritten = enforceEnglishVectorStyle(
      {
        version: 8,
        sources: {},
        layers: [
          {
            id: 'water_name',
            type: 'symbol',
            source: 'openmaptiles',
            layout: { 'text-field': ['concat', ['get', 'name:latin'], '\n', ['get', 'name:nonlatin']] },
          },
          {
            id: 'highway-shield-non-us',
            type: 'symbol',
            source: 'openmaptiles',
            layout: { 'text-field': ['to-string', ['get', 'ref']] },
          },
        ],
      } as maplibregl.StyleSpecification,
      'osm_standard'
    );
    const waterLayer = rewritten.layers[0] as { layout?: Record<string, unknown> };
    const shieldLayer = rewritten.layers[1] as { layout?: Record<string, unknown> };
    expect(waterLayer.layout?.['text-field']).toEqual(ENGLISH_NAME_TEXT_FIELD);
    expect(shieldLayer.layout?.['text-field']).toEqual(['to-string', ['get', 'ref']]);

    expect(formatCoordinatePair(18.5204, 73.8567)).toBe('18.5204° N, 73.8567° E');
    expect(formatCoordinatePair(-23.5505, -46.6333)).toBe('23.5505° S, 46.6333° W');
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
          source_attribution: 'RELIEF360',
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
      <Relief360Map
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
  });

  it('surfaces a non-blocking basemap warning on tile error and clears once loaded', async () => {
    const OriginalMap = maplibregl.Map;
    const listeners: Record<string, Array<(ev?: unknown) => void>> = {};
    vi.spyOn(maplibregl, 'Map').mockImplementation(function (
      this: maplibregl.Map,
      opts: maplibregl.MapOptions
    ): maplibregl.Map {
      const inst = new OriginalMap(opts);
      const isBasemap = opts.interactive === false;
      if (isBasemap) {
        inst.on = vi.fn((event: string, cb: (ev?: unknown) => void) => {
          listeners[event] = listeners[event] || [];
          listeners[event].push(cb);
          return inst;
        }) as unknown as typeof inst.on;
      }
      return inst;
    });
    mockIncidentContext(null);

    render(<Relief360Map />);

    expect(listeners.error?.length).toBeGreaterThan(0);
    act(() => {
      listeners.error.forEach((cb) => cb());
    });

    await waitFor(() => {
      expect(screen.getByText(/Basemap tiles failed to load/i)).toBeInTheDocument();
    });

    act(() => {
      listeners.sourcedata.forEach((cb) => cb({ isSourceLoaded: true }));
    });

    await waitFor(() => {
      expect(screen.queryByText(/Basemap tiles failed to load/i)).not.toBeInTheDocument();
    });
  });
});
