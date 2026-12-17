import { render } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import maplibregl from 'maplibre-gl';
import { ResqxMap, applyCartoApiKey } from '../components/ResqxMap';
import { useIncident } from '../context/IncidentContext';

vi.mock('../context/IncidentContext', () => ({
  useIncident: vi.fn(),
}));

describe('CARTO basemap API key handling', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllEnvs();
  });

  it('appends key query param to CARTO URLs without encoding tile placeholders', () => {
    expect(
      applyCartoApiKey('https://a.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}@2x.png', 'test-key+1')
    ).toBe('https://a.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}@2x.png?key=test-key%2B1');

    expect(
      applyCartoApiKey(
        'https://b.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}@2x.png?scale=2',
        'test-key'
      )
    ).toBe('https://b.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}@2x.png?scale=2&key=test-key');
  });

  it('preserves original URL when key is missing, key already exists, or host is non-CARTO', () => {
    const cartoUrl = 'https://a.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}@2x.png';
    expect(applyCartoApiKey(cartoUrl, '')).toBe(cartoUrl);
    expect(applyCartoApiKey(cartoUrl, undefined)).toBe(cartoUrl);
    expect(applyCartoApiKey(`${cartoUrl}?key=existing`, 'new-key')).toBe(`${cartoUrl}?key=existing`);
    expect(applyCartoApiKey('https://tile.openstreetmap.org/{z}/{x}/{y}.png', 'test-key')).toBe(
      'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
    );
    expect(applyCartoApiKey('/api/map/tiles/{z}/{x}/{y}', 'test-key')).toBe('/api/map/tiles/{z}/{x}/{y}');
  });

  it('passes VITE_CARTO_API_KEY in MapLibre basemap tiles while preserving layer options', () => {
    vi.stubEnv('VITE_CARTO_API_KEY', 'carto_live_test_key');
    const mapSpy = vi.spyOn(maplibregl, 'Map');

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

    render(<ResqxMap />);

    expect(mapSpy).toHaveBeenCalledTimes(1);
    const mapOptions = mapSpy.mock.calls[0]?.[0];
    const style = mapOptions?.style as maplibregl.StyleSpecification;

    expect(style.sources.basemap).toEqual({
      type: 'raster',
      tiles: ['https://a.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}@2x.png?key=carto_live_test_key'],
      tileSize: 256,
      attribution: '© OpenStreetMap contributors © CARTO',
      maxzoom: 19,
    });
    expect(style.layers).toEqual([
      { id: 'basemap-layer', type: 'raster', source: 'basemap' },
    ]);
  });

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

    const { unmount } = render(<ResqxMap />);
    const withKeyStyle = mapSpy.mock.calls[0]?.[0]?.style as maplibregl.StyleSpecification;
    expect(withKeyStyle.sources.basemap).toMatchObject({
      tiles: [
        'https://a.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}@2x.png?key=carto_cfg_key',
        'https://b.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}@2x.png?key=carto_cfg_key',
      ],
    });
    unmount();

    mapSpy.mockClear();
    vi.stubEnv('VITE_CARTO_API_KEY', '');
    render(<ResqxMap />);
    const withoutKeyStyle = mapSpy.mock.calls[0]?.[0]?.style as maplibregl.StyleSpecification;
    expect(withoutKeyStyle.sources.basemap).toMatchObject({
      tiles: [
        'https://a.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}@2x.png',
        'https://b.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}@2x.png',
      ],
    });
  });
});
