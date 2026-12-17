import React, { useEffect, useRef, useState } from 'react';
import maplibregl from 'maplibre-gl';
import { Compass, Globe, Layers, LocateFixed, Mountain } from 'lucide-react';
import { apiClient } from '../api/client';
import { useIncident } from '../context/IncidentContext';
import { LayerPanel } from './LayerPanel';

const DEFAULT_VISIBLE_LAYERS: Record<string, boolean> = {
  flood: true,
  roads: true,
  blocked_roads: true,
  bridges: true,
  settlements: true,
  isolated_settlements: true,
  hospitals: true,
  shelters: true,
  affected_buildings: true,
  buildings: false,
  rescue_teams: true,
  rescue_routes: true,
  alternate_routes: true,
  vulnerability: false,
};

interface ResqxMapProps {
  heightClass?: string;
  showLayerDrawerByDefault?: boolean;
}

export const ResqxMap: React.FC<ResqxMapProps> = ({
  heightClass = 'h-full',
  showLayerDrawerByDefault = false,
}) => {
  const { activeIncident, mapConfig, inspectFeature } = useIncident();
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const [mapReady, setMapReady] = useState(false);
  const [mapError, setMapError] = useState<string | null>(null);

  const [basemapId, setBasemapId] = useState<string>('carto_dark');
  const [isGlobe, setIsGlobe] = useState(false);
  const [terrainEnabled, setTerrainEnabled] = useState(false);
  const [layerDrawerOpen, setLayerDrawerOpen] = useState(showLayerDrawerByDefault);
  const [visibleLayers, setVisibleLayers] = useState<Record<string, boolean>>(DEFAULT_VISIBLE_LAYERS);
  const [floodOpacity, setFloodOpacity] = useState(0.5);
  const [layerCounts, setLayerCounts] = useState<Record<string, number>>({});
  const [layerStatus, setLayerStatus] = useState<Record<string, string>>({});

  useEffect(() => {
    if (mapConfig?.default_basemap) {
      setBasemapId(mapConfig.default_basemap);
    }
  }, [mapConfig?.default_basemap]);

  const activeBasemap =
    mapConfig?.basemaps.find((b) => b.id === basemapId) || {
      id: 'carto_dark',
      label: 'CARTO Dark Matter (Operational)',
      kind: 'raster',
      tiles: ['https://a.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}@2x.png'],
      attribution: '© OpenStreetMap contributors © CARTO',
      max_zoom: 19,
      is_satellite: false,
      notice: 'Basemap for geographic orientation only.',
    };

  // Initialize MapLibre instance
  useEffect(() => {
    if (!containerRef.current) return;
    try {
      const map = new maplibregl.Map({
        container: containerRef.current,
        style: {
          version: 8,
          sources: {
            basemap: {
              type: 'raster',
              tiles: activeBasemap.tiles,
              tileSize: 256,
              attribution: activeBasemap.attribution,
              maxzoom: activeBasemap.max_zoom,
            },
          },
          layers: [
            {
              id: 'basemap-layer',
              type: 'raster',
              source: 'basemap',
            },
          ],
        },
        center: mapConfig?.default_center || [78.9629, 22.5937],
        zoom: mapConfig?.default_zoom || 4.3,
        attributionControl: false,
      });

      map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), 'top-right');
      map.addControl(new maplibregl.ScaleControl({ unit: 'metric' }), 'bottom-left');
      map.addControl(new maplibregl.AttributionControl({ compact: true }), 'bottom-right');

      map.on('load', () => {
        setMapReady(true);
      });

      mapRef.current = map;
      return () => {
        setMapReady(false);
        map.remove();
        mapRef.current = null;
      };
    } catch (err) {
      setMapError(err instanceof Error ? err.message : 'Map renderer unavailable in this browser.');
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [basemapId]);

  // Projection toggle (2D mercator / globe)
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    try {
      (map as unknown as { setProjection?: (p: { type: string }) => void }).setProjection?.({
        type: isGlobe ? 'globe' : 'mercator',
      });
    } catch {
      // Graceful fallback if projection unsupported
    }
  }, [isGlobe, mapReady]);

  // Fly to active incident when changed
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady || !activeIncident) return;
    if (activeIncident.bbox && activeIncident.bbox.length === 4) {
      map.fitBounds(
        [
          [activeIncident.bbox[0], activeIncident.bbox[1]],
          [activeIncident.bbox[2], activeIncident.bbox[3]],
        ],
        { padding: 48, duration: 900, maxZoom: 13 }
      );
    } else if (activeIncident.centroid && activeIncident.centroid.length === 2) {
      map.flyTo({ center: activeIncident.centroid, zoom: 11.5, duration: 900 });
    }
  }, [activeIncident, mapReady]);

  // Sync flood opacity
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    if (map.getLayer('resqx-flood-fill')) {
      map.setPaintProperty('resqx-flood-fill', 'fill-opacity', floodOpacity);
    }
  }, [floodOpacity, mapReady]);

  // Load & render GeoJSON layers from backend
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady || !activeIncident) return;

    let cancelled = false;

    const loadLayers = async () => {
      const layerIds = Object.keys(visibleLayers);
      for (const lid of layerIds) {
        const isVisible = visibleLayers[lid];
        const sourceId = `src-${lid}`;
        const layerLayerIds = [`resqx-${lid}-fill`, `resqx-${lid}-line`, `resqx-${lid}-circle`];

        if (!isVisible) {
          layerLayerIds.forEach((mlid) => {
            if (map.getLayer(mlid)) map.setLayoutProperty(mlid, 'visibility', 'none');
          });
          continue;
        }

        setLayerStatus((prev) => ({ ...prev, [lid]: 'loading' }));
        try {
          const fc = await apiClient.getLayer(activeIncident.id, lid);
          if (cancelled) return;
          setLayerCounts((prev) => ({ ...prev, [lid]: fc.features.length }));
          setLayerStatus((prev) => ({ ...prev, [lid]: fc.status }));

          const geojsonData = { type: 'FeatureCollection' as const, features: fc.features };
          const existingSource = map.getSource(sourceId) as maplibregl.GeoJSONSource | undefined;
          if (existingSource) {
            existingSource.setData(geojsonData);
            layerLayerIds.forEach((mlid) => {
              if (map.getLayer(mlid)) map.setLayoutProperty(mlid, 'visibility', 'visible');
            });
          } else {
            map.addSource(sourceId, { type: 'geojson', data: geojsonData });
            addStyledMapLayer(map, lid, sourceId, floodOpacity, (featureType, featureId) => {
              void inspectFeature(featureType, featureId);
            });
          }
        } catch {
          if (!cancelled) {
            setLayerStatus((prev) => ({ ...prev, [lid]: 'error' }));
          }
        }
      }
    };

    void loadLayers();
    return () => {
      cancelled = true;
    };
  }, [activeIncident, visibleLayers, mapReady, inspectFeature, floodOpacity]);

  const handleFlyIndia = () => {
    mapRef.current?.flyTo({ center: [78.9629, 22.5937], zoom: 4.3, duration: 800 });
  };

  const handleFlyIncident = () => {
    if (!mapRef.current || !activeIncident) return;
    if (activeIncident.bbox) {
      mapRef.current.fitBounds(
        [
          [activeIncident.bbox[0], activeIncident.bbox[1]],
          [activeIncident.bbox[2], activeIncident.bbox[3]],
        ],
        { padding: 48, duration: 800, maxZoom: 13 }
      );
    } else if (activeIncident.centroid) {
      mapRef.current.flyTo({ center: activeIncident.centroid, zoom: 11.5, duration: 800 });
    }
  };

  return (
    <div className={`relative w-full overflow-hidden bg-[#060d18] ${heightClass}`}>
      <div ref={containerRef} className="h-full w-full" data-testid="resqx-map-canvas" />

      {mapError && (
        <div className="absolute inset-0 flex items-center justify-center bg-[#060d18]/90 p-6 text-center text-xs text-slate-300">
          <div>
            <div className="font-semibold text-amber-300">Interactive Map Fallback</div>
            <p className="mt-1 text-slate-400">{mapError}</p>
          </div>
        </div>
      )}

      {/* Top-Left Map Controls */}
      <div className="absolute top-3 left-3 z-10 flex flex-wrap items-center gap-1.5">
        <button
          type="button"
          onClick={() => setLayerDrawerOpen((v) => !v)}
          className={`flex items-center gap-1.5 rounded border px-2.5 py-1.5 text-xs font-medium shadow-md backdrop-blur-sm transition-colors ${
            layerDrawerOpen
              ? 'border-cyan-400/70 bg-cyan-950/80 text-cyan-200'
              : 'border-[#1d3250] bg-[#0b1526]/90 text-slate-200 hover:border-cyan-500/50'
          }`}
        >
          <Layers className="h-3.5 w-3.5 text-cyan-400" />
          Layers
        </button>

        <select
          aria-label="Basemap provider"
          value={basemapId}
          onChange={(e) => setBasemapId(e.target.value)}
          className="rounded border border-[#1d3250] bg-[#0b1526]/90 px-2 py-1.5 text-xs text-slate-200 shadow-md backdrop-blur-sm focus:border-cyan-400 focus:outline-none"
        >
          {(mapConfig?.basemaps || [activeBasemap]).map((b) => (
            <option key={b.id} value={b.id}>
              {b.label}
            </option>
          ))}
        </select>

        <button
          type="button"
          onClick={() => setIsGlobe((g) => !g)}
          aria-pressed={isGlobe}
          title="Toggle 2D / Globe projection"
          className={`flex items-center gap-1 rounded border px-2 py-1.5 text-xs shadow-md backdrop-blur-sm ${
            isGlobe
              ? 'border-cyan-400/70 bg-cyan-950/80 text-cyan-200'
              : 'border-[#1d3250] bg-[#0b1526]/90 text-slate-300 hover:text-white'
          }`}
        >
          <Globe className="h-3.5 w-3.5" />
          {isGlobe ? 'Globe' : '2D'}
        </button>

        <button
          type="button"
          onClick={() => setTerrainEnabled((t) => !t)}
          aria-pressed={terrainEnabled}
          title={mapConfig?.terrain.notice || 'Terrain elevation'}
          className={`flex items-center gap-1 rounded border px-2 py-1.5 text-xs shadow-md backdrop-blur-sm ${
            terrainEnabled
              ? 'border-amber-400/60 bg-amber-950/70 text-amber-200'
              : 'border-[#1d3250] bg-[#0b1526]/90 text-slate-300 hover:text-white'
          }`}
        >
          <Mountain className="h-3.5 w-3.5" />
          Terrain
        </button>

        <button
          type="button"
          onClick={handleFlyIndia}
          className="flex items-center gap-1 rounded border border-[#1d3250] bg-[#0b1526]/90 px-2 py-1.5 text-xs text-slate-300 shadow-md hover:text-white"
        >
          <Compass className="h-3.5 w-3.5 text-cyan-400" />
          India
        </button>

        {activeIncident && (
          <button
            type="button"
            onClick={handleFlyIncident}
            className="flex items-center gap-1 rounded border border-[#1d3250] bg-[#0b1526]/90 px-2 py-1.5 text-xs text-slate-200 shadow-md hover:border-cyan-500/50"
          >
            <LocateFixed className="h-3.5 w-3.5 text-cyan-400" />
            Zoom Incident
          </button>
        )}
      </div>

      {/* Terrain unavailable honest notice */}
      {terrainEnabled && !mapConfig?.terrain.enabled && (
        <div className="absolute top-14 left-3 z-10 max-w-xs rounded border border-amber-500/40 bg-[#0b1526]/95 px-2.5 py-1.5 text-[11px] text-amber-200 shadow-lg">
          {mapConfig?.terrain.notice || 'Terrain DEM tile source not configured; showing 2D elevation fallback.'}
        </div>
      )}

      {/* Layer Drawer */}
      {layerDrawerOpen && (
        <div className="absolute top-14 left-3 z-10 w-72 shadow-xl">
          <LayerPanel
            visibleLayers={visibleLayers}
            layerCounts={layerCounts}
            layerStatus={layerStatus}
            floodOpacity={floodOpacity}
            onToggleLayer={(id) =>
              setVisibleLayers((prev) => ({ ...prev, [id]: !prev[id] }))
            }
            onFloodOpacityChange={setFloodOpacity}
          />
        </div>
      )}

      {/* Visible Basemap Attribution & Non-Analysis Disclaimer */}
      <div className="pointer-events-none absolute bottom-2 left-1/2 z-10 -translate-x-1/2 rounded border border-[#1d3250] bg-[#060d18]/90 px-2.5 py-1 text-[10px] text-slate-300 shadow">
        <span className="font-medium text-slate-200">Basemap:</span> {activeBasemap.attribution} ·{' '}
        <span className="text-slate-400">{activeBasemap.notice}</span>
      </div>
    </div>
  );
};

function addStyledMapLayer(
  map: maplibregl.Map,
  lid: string,
  sourceId: string,
  floodOpacity: number,
  onClickFeature: (featureType: string, featureId: string) => void
) {
  const bindClick = (layerName: string) => {
    map.on('click', layerName, (e) => {
      const f = e.features?.[0];
      if (!f?.properties) return;
      const ft = String(f.properties.feature_type || '');
      const fid = String(f.properties.id || f.id || '');
      if (ft && fid) onClickFeature(ft, fid);
    });
    map.on('mouseenter', layerName, () => {
      map.getCanvas().style.cursor = 'pointer';
    });
    map.on('mouseleave', layerName, () => {
      map.getCanvas().style.cursor = '';
    });
  };

  if (lid === 'flood' || lid === 'vulnerability') {
    const fillLayer = `resqx-${lid}-fill`;
    const lineLayer = `resqx-${lid}-line`;
    map.addLayer({
      id: fillLayer,
      type: 'fill',
      source: sourceId,
      paint: {
        'fill-color':
          lid === 'flood'
            ? ['match', ['get', 'severity_class'], 'critical', '#1d4ed8', 'moderate', '#3b82f6', '#2563eb']
            : '#eab308',
        'fill-opacity': lid === 'flood' ? floodOpacity : 0.28,
      },
    });
    map.addLayer({
      id: lineLayer,
      type: 'line',
      source: sourceId,
      paint: {
        'line-color': lid === 'flood' ? '#60a5fa' : '#facc15',
        'line-width': 1.5,
      },
    });
    bindClick(fillLayer);
    return;
  }

  if (lid === 'roads' || lid === 'blocked_roads' || lid === 'rescue_routes' || lid === 'alternate_routes') {
    const lineLayer = `resqx-${lid}-line`;
    const colorMap: Record<string, unknown> = {
      roads: ['case', ['get', 'flood_exposed'], '#f59e0b', '#64748b'],
      blocked_roads: '#ef4444',
      rescue_routes: '#38bdf8',
      alternate_routes: '#a855f7',
    };
    map.addLayer({
      id: lineLayer,
      type: 'line',
      source: sourceId,
      paint: {
        'line-color': colorMap[lid] as maplibregl.ExpressionSpecification | string,
        'line-width': lid === 'blocked_roads' || lid === 'rescue_routes' ? 4 : 2.5,
        'line-dasharray': lid === 'alternate_routes' ? [2, 2] : [1, 0],
      },
    });
    bindClick(lineLayer);
    return;
  }

  const circleLayer = `resqx-${lid}-circle`;
  const circleColors: Record<string, string> = {
    buildings: '#94a3b8',
    affected_buildings: '#f59e0b',
    bridges: '#22d3ee',
    settlements: '#f8fafc',
    isolated_settlements: '#ef4444',
    hospitals: '#22c55e',
    shelters: '#10b981',
    rescue_teams: '#06b6d4',
  };
  map.addLayer({
    id: circleLayer,
    type: 'circle',
    source: sourceId,
    paint: {
      'circle-radius': lid === 'isolated_settlements' || lid === 'hospitals' ? 7 : 5.5,
      'circle-color': circleColors[lid] || '#38bdf8',
      'circle-stroke-width': 1.5,
      'circle-stroke-color': '#060d18',
    },
  });
  bindClick(circleLayer);
}
