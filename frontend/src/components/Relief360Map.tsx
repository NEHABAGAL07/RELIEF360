import React, { useEffect, useRef, useState } from 'react';
import maplibregl from 'maplibre-gl';
import type { Geometry, Polygon } from 'geojson';
import {
  Check,
  Compass,
  Globe,
  Layers,
  LocateFixed,
  Mountain,
  PenTool,
  SplitSquareHorizontal,
  Square,
  X,
} from 'lucide-react';
import { apiClient } from '../api/client';
import { useIncident } from '../context/IncidentContext';
import type { BasemapOption } from '../types/relief360';
import { LayerPanel } from './LayerPanel';

const FALLBACK_BASEMAP: BasemapOption = {
  id: 'carto_dark',
  label: 'Dark basemap',
  kind: 'raster',
  tiles: ['https://a.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}@2x.png'],
  attribution: '© OpenStreetMap contributors © CARTO',
  max_zoom: 19,
  is_satellite: false,
  notice: 'Basemap for geographic orientation only.',
};

/**
 * Append CARTO's `key` query parameter to CARTO tile/style URLs without
 * percent-encoding `{z}/{x}/{y}` template placeholders.
 */
export function applyCartoApiKey(tileUrl: string, apiKey?: string): string {
  const key = apiKey?.trim();
  if (!key || !/^https?:\/\//i.test(tileUrl)) {
    return tileUrl;
  }

  let parsed: URL;
  try {
    parsed = new URL(tileUrl);
  } catch {
    return tileUrl;
  }

  const host = parsed.hostname.toLowerCase();
  const isCartoHost =
    host === 'cartocdn.com' ||
    host.endsWith('.cartocdn.com') ||
    host === 'carto.com' ||
    host.endsWith('.carto.com');
  if (!isCartoHost || parsed.searchParams.has('key')) {
    return tileUrl;
  }

  const [base, hash] = tileUrl.split('#', 2);
  const separator = base.includes('?') ? '&' : '?';
  const withKey = `${base}${separator}key=${encodeURIComponent(key)}`;
  return hash !== undefined ? `${withKey}#${hash}` : withKey;
}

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

interface Relief360MapProps {
  heightClass?: string;
  showLayerDrawerByDefault?: boolean;
  allowAoiDraw?: boolean;
  allowCompare?: boolean;
  onAoiDrawn?: (geometry: Geometry) => void;
  flyToTarget?: {
    center?: [number, number];
    zoom?: number;
    bbox?: [number, number, number, number];
    key?: string | number;
  } | null;
}

export const Relief360Map: React.FC<Relief360MapProps> = ({
  heightClass = 'h-full',
  showLayerDrawerByDefault = false,
  allowAoiDraw = false,
  allowCompare = false,
  onAoiDrawn,
  flyToTarget,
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

  // AOI drawing state
  const [drawMode, setDrawMode] = useState<'none' | 'polygon' | 'rectangle'>('none');
  const [draftPoints, setDraftPoints] = useState<[number, number][]>([]);

  const pointsRef = useRef(draftPoints);
  pointsRef.current = draftPoints;

  // Before/After comparison state
  const [compareMode, setCompareMode] = useState(false);
  const [splitPct, setSplitPct] = useState(50);

  useEffect(() => {
    if (mapConfig?.default_basemap) {
      setBasemapId(mapConfig.default_basemap);
    }
  }, [mapConfig?.default_basemap]);

  const selectedBasemap = mapConfig?.basemaps.find((b) => b.id === basemapId) || FALLBACK_BASEMAP;
  const cartoWithoutKey =
    !import.meta.env.VITE_CARTO_API_KEY?.trim() && !!selectedBasemap.tiles[0]?.includes('cartocdn');
  const activeBasemap: BasemapOption = cartoWithoutKey
    ? {
        ...selectedBasemap,
        tiles: ['https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}'],
        attribution: 'Tiles © Esri',
        max_zoom: 16,
      }
    : {
        ...selectedBasemap,
        tiles: selectedBasemap.tiles.map((url) => applyCartoApiKey(url, import.meta.env.VITE_CARTO_API_KEY)),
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
      // Graceful fallback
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

  // External fly-to target (e.g. from Geocoding search or Disaster Mapping region presets)
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady || !flyToTarget) return;
    if (flyToTarget.bbox && flyToTarget.bbox.length === 4) {
      map.fitBounds(
        [
          [flyToTarget.bbox[0], flyToTarget.bbox[1]],
          [flyToTarget.bbox[2], flyToTarget.bbox[3]],
        ],
        { padding: 48, duration: 900, maxZoom: 13 }
      );
    } else if (flyToTarget.center) {
      map.flyTo({ center: flyToTarget.center, zoom: flyToTarget.zoom || 10.5, duration: 900 });
    }
  }, [flyToTarget, mapReady]);

  // Sync flood opacity (and before/after split visibility)
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    if (map.getLayer('relief360-flood-fill')) {
      map.setPaintProperty('relief360-flood-fill', 'fill-opacity', compareMode ? floodOpacity : floodOpacity);
    }
  }, [floodOpacity, compareMode, mapReady]);

  // Handle AOI click drawing
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady || drawMode === 'none') return;

    const handleClick = (e: maplibregl.MapMouseEvent) => {
      const pt: [number, number] = [Number(e.lngLat.lng.toFixed(6)), Number(e.lngLat.lat.toFixed(6))];
      const prev = pointsRef.current;
      if (drawMode === 'rectangle' && prev.length === 1) {
        const [x1, y1] = prev[0];
        const [x2, y2] = pt;
        pointsRef.current = [];
        setDraftPoints([]);
        setDrawMode('none');
        onAoiDrawn?.({ type: 'Polygon', coordinates: [[[x1, y1], [x2, y1], [x2, y2], [x1, y2], [x1, y1]]] });
        return;
      }
      pointsRef.current = [...prev, pt];
      setDraftPoints(pointsRef.current);
    };

    map.getCanvas().style.cursor = 'crosshair';
    map.on('click', handleClick);
    return () => {
      map.off('click', handleClick);
      map.getCanvas().style.cursor = '';
    };
  }, [drawMode, mapReady, onAoiDrawn]);

  // Render draft AOI preview on map
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    const srcId = 'src-aoi-draft';
    const features: GeoJSON.Feature[] = [];
    if (draftPoints.length >= 2) {
      const ring = [...draftPoints, draftPoints[0]];
      features.push({
        type: 'Feature',
        properties: {},
        geometry:
          draftPoints.length >= 3
            ? { type: 'Polygon', coordinates: [ring] }
            : { type: 'LineString', coordinates: draftPoints },
      });
    }
    const fc: GeoJSON.FeatureCollection = { type: 'FeatureCollection', features };
    const existing = map.getSource(srcId) as maplibregl.GeoJSONSource | undefined;
    if (existing) {
      existing.setData(fc);
    } else {
      map.addSource(srcId, { type: 'geojson', data: fc });
      map.addLayer({
        id: 'relief360-aoi-draft-fill',
        type: 'fill',
        source: srcId,
        paint: { 'fill-color': '#22d3ee', 'fill-opacity': 0.18 },
      });
      map.addLayer({
        id: 'relief360-aoi-draft-line',
        type: 'line',
        source: srcId,
        paint: { 'line-color': '#22d3ee', 'line-width': 2, 'line-dasharray': [2, 2] },
      });
    }
  }, [draftPoints, mapReady]);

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
        const layerLayerIds = [`relief360-${lid}-fill`, `relief360-${lid}-line`, `relief360-${lid}-circle`];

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

  const handleFinishPolygon = () => {
    if (draftPoints.length >= 3) {
      const poly: Polygon = {
        type: 'Polygon',
        coordinates: [[...draftPoints, draftPoints[0]]],
      };
      onAoiDrawn?.(poly);
    }
    setDraftPoints([]);
    setDrawMode('none');
  };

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
    <div className={`relative w-full overflow-hidden bg-[#02060f] ${heightClass}`}>
      <div ref={containerRef} className="h-full w-full" data-testid="relief360-map-canvas" />

      {/* Before/After Swipe Comparison Overlay */}
      {compareMode && (
        <div className="pointer-events-none absolute inset-0 z-10 flex">
          <div
            style={{ width: `${splitPct}%` }}
            className="h-full border-r-2 border-cyan-400 bg-slate-950/25 backdrop-grayscale-[0.4] relative"
          >
            <span className="absolute top-16 left-4 rounded border border-slate-500/60 bg-[#02060f]/90 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-slate-200">
              Pre-Event Baseline (No Flood Mask)
            </span>
          </div>
          <div className="flex-1 relative">
            <span className="absolute top-16 right-14 rounded border border-blue-500/60 bg-[#02060f]/90 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-blue-200">
              Post-Event Flood Extent
            </span>
          </div>
          <div className="pointer-events-auto absolute bottom-12 left-1/2 -translate-x-1/2 flex items-center gap-2 rounded border border-[#1c2c5c] bg-[#081126]/95 px-3 py-1.5 text-[11px] shadow-xl">
            <span className="text-slate-300">Swipe Compare:</span>
            <input
              type="range"
              min={10}
              max={90}
              value={splitPct}
              onChange={(e) => setSplitPct(Number(e.target.value))}
              aria-label="Before and after comparison swipe"
              className="w-36 accent-cyan-400"
            />
            <span className="font-mono text-cyan-300">{splitPct}%</span>
          </div>
        </div>
      )}

      {mapError && (
        <div className="absolute inset-0 flex items-center justify-center bg-[#02060f]/90 p-6 text-center text-xs text-slate-300">
          <div>
            <div className="font-semibold text-amber-300">Interactive Map Fallback</div>
            <p className="mt-1 text-slate-400">{mapError}</p>
          </div>
        </div>
      )}

      {/* Top-Left Map Controls */}
      <div className="maptools absolute top-3 left-3 z-20 flex flex-col items-start gap-1.5">
        <button
          type="button"
          onClick={() => setLayerDrawerOpen((v) => !v)}
          className={`flex items-center gap-1.5 rounded border px-2.5 py-1.5 text-xs font-medium shadow-md backdrop-blur-sm transition-colors ${
            layerDrawerOpen
              ? 'border-cyan-400/70 bg-cyan-950/80 text-cyan-200'
              : 'border-[#1c2c5c] bg-[#081126]/90 text-slate-200 hover:border-cyan-500/50'
          }`}
        >
          <Layers className="h-3.5 w-3.5 text-cyan-400" />
          Layers
        </button>

        <select
          aria-label="Basemap provider"
          value={basemapId}
          onChange={(e) => setBasemapId(e.target.value)}
          className="rounded border border-[#1c2c5c] bg-[#081126]/90 px-2 py-1.5 text-xs text-slate-200 shadow-md backdrop-blur-sm focus:border-cyan-400 focus:outline-none"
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
              : 'border-[#1c2c5c] bg-[#081126]/90 text-slate-300 hover:text-white'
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
              : 'border-[#1c2c5c] bg-[#081126]/90 text-slate-300 hover:text-white'
          }`}
        >
          <Mountain className="h-3.5 w-3.5" />
          Terrain
        </button>

        <button
          type="button"
          onClick={handleFlyIndia}
          className="flex items-center gap-1 rounded border border-[#1c2c5c] bg-[#081126]/90 px-2 py-1.5 text-xs text-slate-300 shadow-md hover:text-white"
        >
          <Compass className="h-3.5 w-3.5 text-cyan-400" />
          India
        </button>

        {activeIncident && (
          <button
            type="button"
            onClick={handleFlyIncident}
            className="flex items-center gap-1 rounded border border-[#1c2c5c] bg-[#081126]/90 px-2 py-1.5 text-xs text-slate-200 shadow-md hover:border-cyan-500/50"
          >
            <LocateFixed className="h-3.5 w-3.5 text-cyan-400" />
            Zoom Incident
          </button>
        )}

        {allowAoiDraw && (
          <>
            <button
              type="button"
              onClick={() => {
                setDraftPoints([]);
                setDrawMode(drawMode === 'rectangle' ? 'none' : 'rectangle');
              }}
              className={`flex items-center gap-1 rounded border px-2 py-1.5 text-xs shadow-md ${
                drawMode === 'rectangle'
                  ? 'border-cyan-400 bg-cyan-950/80 text-cyan-200'
                  : 'border-[#1c2c5c] bg-[#081126]/90 text-slate-200 hover:border-cyan-500/50'
              }`}
            >
              <Square className="h-3.5 w-3.5 text-cyan-400" />
              Draw Box AOI
            </button>
            <button
              type="button"
              onClick={() => {
                setDraftPoints([]);
                setDrawMode(drawMode === 'polygon' ? 'none' : 'polygon');
              }}
              className={`flex items-center gap-1 rounded border px-2 py-1.5 text-xs shadow-md ${
                drawMode === 'polygon'
                  ? 'border-cyan-400 bg-cyan-950/80 text-cyan-200'
                  : 'border-[#1c2c5c] bg-[#081126]/90 text-slate-200 hover:border-cyan-500/50'
              }`}
            >
              <PenTool className="h-3.5 w-3.5 text-cyan-400" />
              Draw Polygon AOI
            </button>
          </>
        )}

        {allowCompare && (
          <button
            type="button"
            onClick={() => setCompareMode((c) => !c)}
            aria-pressed={compareMode}
            className={`flex items-center gap-1 rounded border px-2 py-1.5 text-xs shadow-md ${
              compareMode
                ? 'border-cyan-400 bg-cyan-950/80 text-cyan-200'
                : 'border-[#1c2c5c] bg-[#081126]/90 text-slate-200 hover:border-cyan-500/50'
            }`}
          >
            <SplitSquareHorizontal className="h-3.5 w-3.5 text-cyan-400" />
            Before/After
          </button>
        )}
      </div>

      {/* AOI Drawing Instructions Bar */}
      {drawMode !== 'none' && (
        <div className="absolute top-14 left-1/2 -translate-x-1/2 z-20 flex items-center gap-2 rounded border border-cyan-400/60 bg-[#081126]/95 px-3 py-1.5 text-xs text-cyan-100 shadow-xl">
          <span>
            {drawMode === 'rectangle'
              ? draftPoints.length === 0
                ? 'Click first corner of AOI box on map'
                : 'Click opposite corner to finish AOI box'
              : `Click polygon vertices (${draftPoints.length} placed)`}
          </span>
          {drawMode === 'polygon' && draftPoints.length >= 3 && (
            <button
              type="button"
              onClick={handleFinishPolygon}
              className="flex items-center gap-1 rounded bg-cyan-600 px-2 py-0.5 text-[11px] font-medium text-white"
            >
              <Check className="h-3 w-3" /> Save AOI
            </button>
          )}
          <button
            type="button"
            onClick={() => {
              setDraftPoints([]);
              setDrawMode('none');
            }}
            className="flex items-center gap-1 rounded border border-[#1c2c5c] px-2 py-0.5 text-[11px] text-slate-300"
          >
            <X className="h-3 w-3" /> Cancel
          </button>
        </div>
      )}

      {/* Terrain unavailable honest notice */}
      {terrainEnabled && !mapConfig?.terrain.enabled && (
        <div className="absolute bottom-20 left-16 z-10 max-w-xs rounded border border-amber-500/40 bg-[#081126]/95 px-2.5 py-1.5 text-[11px] text-amber-200 shadow-lg">
          {mapConfig?.terrain.notice || 'Terrain DEM tile source not configured; showing 2D elevation fallback.'}
        </div>
      )}

      {/* Layer Drawer */}
      {layerDrawerOpen && (
        <div className="absolute top-3 left-32 z-20 w-64 shadow-xl layerbox">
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
      <div className="pointer-events-none absolute bottom-2 left-1/2 z-10 -translate-x-1/2 rounded border border-[#1c2c5c] bg-[#02060f]/90 px-2.5 py-1 text-[10px] text-slate-300 shadow">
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
    const fillLayer = `relief360-${lid}-fill`;
    const lineLayer = `relief360-${lid}-line`;
    map.addLayer({
      id: fillLayer,
      type: 'fill',
      source: sourceId,
      paint: {
        'fill-color':
          lid === 'flood'
            ? ['match', ['get', 'severity_class'], 'critical', '#1d4ed8', 'moderate', '#3b82f6', '#2563eb']
            : '#a78bfa',
        'fill-opacity': lid === 'flood' ? floodOpacity : 0.28,
      },
    });
    map.addLayer({
      id: lineLayer,
      type: 'line',
      source: sourceId,
      paint: {
        'line-color': lid === 'flood' ? '#60a5fa' : '#a78bfa',
        'line-width': 1.5,
      },
    });
    bindClick(fillLayer);
    return;
  }

  if (lid === 'roads' || lid === 'blocked_roads' || lid === 'rescue_routes' || lid === 'alternate_routes') {
    const lineLayer = `relief360-${lid}-line`;
    const colorMap: Record<string, unknown> = {
      roads: ['case', ['get', 'flood_exposed'], '#a78bfa', '#64748b'],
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

  const circleLayer = `relief360-${lid}-circle`;
  const circleColors: Record<string, string> = {
    buildings: '#94a3b8',
    affected_buildings: '#a78bfa',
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
      'circle-stroke-color': '#02060f',
    },
  });
  bindClick(circleLayer);
}
