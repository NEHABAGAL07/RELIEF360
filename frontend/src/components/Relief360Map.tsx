import React, { useEffect, useMemo, useRef, useState } from 'react';
import maplibregl from 'maplibre-gl';
import type { Geometry, Polygon } from 'geojson';
import {
  Check,
  Compass,
  Flame,
  Globe,
  Layers,
  LocateFixed,
  MapPin,
  Mountain,
  PenTool,
  RefreshCw,
  Satellite,
  Search,
  SplitSquareHorizontal,
  Square,
  Waves,
  Wind,
  X,
  Zap,
} from 'lucide-react';
import { apiClient } from '../api/client';
import { useIncident } from '../context/IncidentContext';
<<<<<<< HEAD:frontend/src/components/Relief360Map.tsx
import type { BasemapOption } from '../types/relief360';
import { LayerPanel } from './LayerPanel';

const FALLBACK_BASEMAP: BasemapOption = {
  id: 'carto_dark',
  label: 'Dark basemap',
=======
import type {
  BasemapOption,
  CommandCenterMapLayersResponse,
  NationalIncidentMarkerDetail,
  NationalMapLayerCollection,
  PlaceSearchResult,
} from '../types/resqx';
import { COMMAND_CENTER_LAYERS, LayerPanel, MAP_LAYERS } from './LayerPanel';
import { ProvenanceBadge, SeverityBadge } from './StatusBadges';

const FALLBACK_BASEMAP: BasemapOption = {
  id: 'osm_dark',
  label: 'OSM Dark Mode (Operational)',
>>>>>>> 050708e (command center):frontend/src/components/ResqxMap.tsx
  kind: 'raster',
  tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],
  attribution: '© OpenStreetMap contributors',
  max_zoom: 19,
  is_satellite: false,
  notice: 'Basemap for geographic orientation only.',
};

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

<<<<<<< HEAD:frontend/src/components/Relief360Map.tsx
interface Relief360MapProps {
=======
const COMMAND_CENTER_DEFAULT_LAYERS: Record<string, boolean> = {
  active_disasters: true,
  flood_risk: true,
  cyclone_alerts: true,
  earthquake_activity: true,
  landslide_risk: true,
  fire_incidents: true,
  rescue_locations: true,
  relief_shelters: true,
  hospitals: true,
  population_exposure: true,
  admin_boundaries: true,
  satellite_footprints: false,
};

interface ResqxMapProps {
>>>>>>> 050708e (command center):frontend/src/components/ResqxMap.tsx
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
  commandCenterMode?: boolean;
  nationalMapData?: CommandCenterMapLayersResponse | null;
  mapLoading?: boolean;
  onRefreshMap?: () => void;
  onSelectNationalIncident?: (incidentId: string) => void;
  onSelectIncidentDetail?: (detail: NationalIncidentMarkerDetail | null) => void;
}

export const Relief360Map: React.FC<Relief360MapProps> = ({
  heightClass = 'h-full',
  showLayerDrawerByDefault = false,
  allowAoiDraw = false,
  allowCompare = false,
  onAoiDrawn,
  flyToTarget,
  commandCenterMode = false,
  nationalMapData = null,
  mapLoading = false,
  onRefreshMap,
  onSelectNationalIncident,
  onSelectIncidentDetail,
}) => {
  const { activeIncident, mapConfig, inspectFeature } = useIncident();
  const basemapContainerRef = useRef<HTMLDivElement | null>(null);
  const basemapMapRef = useRef<maplibregl.Map | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const [mapReady, setMapReady] = useState(false);
  const [mapError, setMapError] = useState<string | null>(null);

  const [basemapId, setBasemapId] = useState<string>('osm_dark');
  const [isGlobe, setIsGlobe] = useState(false);
  const [terrainEnabled, setTerrainEnabled] = useState(false);
  const [layerDrawerOpen, setLayerDrawerOpen] = useState(showLayerDrawerByDefault);
  const [visibleLayers, setVisibleLayers] = useState<Record<string, boolean>>(
    commandCenterMode ? COMMAND_CENTER_DEFAULT_LAYERS : DEFAULT_VISIBLE_LAYERS
  );
  const [floodOpacity, setFloodOpacity] = useState(0.5);
  const [layerCounts, setLayerCounts] = useState<Record<string, number>>({});
  const [layerStatus, setLayerStatus] = useState<Record<string, string>>({});

  // Command Center search, popup, and legend state
  const [searchInput, setSearchInput] = useState('');
  const [placeResults, setPlaceResults] = useState<PlaceSearchResult[]>([]);
  const [searchingPlaces, setSearchingPlaces] = useState(false);
  const [searchNotice, setSearchNotice] = useState<string | null>(null);
  const [searchOpen, setSearchOpen] = useState(false);
  const [legendOpen, setLegendOpen] = useState(commandCenterMode);
  const [popupIncident, setPopupIncident] = useState<NationalIncidentMarkerDetail | null>(null);

  // AOI drawing state
  const [drawMode, setDrawMode] = useState<'none' | 'polygon' | 'rectangle'>('none');
  const [draftPoints, setDraftPoints] = useState<[number, number][]>([]);

  const pointsRef = useRef(draftPoints);
  pointsRef.current = draftPoints;

  // Before/After comparison state
  const [compareMode, setCompareMode] = useState(false);
  const [splitPct, setSplitPct] = useState(50);

  const onSelectIncidentRef = useRef(onSelectNationalIncident);
  const onSelectDetailRef = useRef(onSelectIncidentDetail);
  onSelectIncidentRef.current = onSelectNationalIncident;
  onSelectDetailRef.current = onSelectIncidentDetail;

  useEffect(() => {
    setVisibleLayers(commandCenterMode ? COMMAND_CENTER_DEFAULT_LAYERS : DEFAULT_VISIBLE_LAYERS);
  }, [commandCenterMode]);

  useEffect(() => {
    if (mapConfig?.default_basemap) {
      setBasemapId(mapConfig.default_basemap);
    }
  }, [mapConfig?.default_basemap]);

<<<<<<< HEAD:frontend/src/components/Relief360Map.tsx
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
=======
  const activeBasemap = mapConfig?.basemaps.find((b) => b.id === basemapId) || FALLBACK_BASEMAP;
  const isDarkBasemap = activeBasemap.id === 'osm_dark';
  const tilesKey = activeBasemap.tiles.join('|');
>>>>>>> 050708e (command center):frontend/src/components/ResqxMap.tsx

  // Initialize synchronized basemap tile layer (for isolated CSS dark-mode filter)
  // and foreground interactive vector/GeoJSON overlay map.
  useEffect(() => {
    if (!containerRef.current || !basemapContainerRef.current) return;
    try {
      const initialCenter = mapConfig?.default_center || [78.9629, 22.5937];
      const initialZoom = mapConfig?.default_zoom || 4.3;

      const basemapMap = new maplibregl.Map({
        container: basemapContainerRef.current,
        interactive: false,
        attributionControl: false,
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
        center: initialCenter,
        zoom: initialZoom,
      });

      const map = new maplibregl.Map({
        container: containerRef.current,
        style: {
          version: 8,
          sources: {},
          layers: [],
        },
        center: initialCenter,
        zoom: initialZoom,
        attributionControl: false,
      });

      const syncBasemap = () => {
        if (typeof basemapMap.jumpTo !== 'function' || typeof map.getCenter !== 'function') return;
        basemapMap.jumpTo({
          center: map.getCenter(),
          zoom: map.getZoom(),
          bearing: map.getBearing(),
          pitch: map.getPitch(),
        });
      };

      const handleResize = () => {
        if (typeof basemapMap.resize === 'function') {
          basemapMap.resize();
        }
        syncBasemap();
      };

      map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), 'top-right');
      map.addControl(new maplibregl.ScaleControl({ unit: 'metric' }), 'bottom-left');
      map.addControl(
        new maplibregl.AttributionControl({
          compact: true,
          customAttribution: activeBasemap.attribution,
        }),
        'bottom-right'
      );

      map.on('move', syncBasemap);
      map.on('resize', handleResize);
      basemapMap.on('load', syncBasemap);
      map.on('load', () => {
        if (commandCenterMode) {
          registerHazardIcons(map);
        }
        setMapReady(true);
      });

      basemapMapRef.current = basemapMap;
      mapRef.current = map;
      return () => {
        setMapReady(false);
        if (typeof map.off === 'function') {
          map.off('move', syncBasemap);
          map.off('resize', handleResize);
        }
        map.remove();
        mapRef.current = null;
        basemapMap.remove();
        basemapMapRef.current = null;
      };
    } catch (err) {
      setMapError(err instanceof Error ? err.message : 'Map renderer unavailable in this browser.');
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [basemapId, tilesKey]);

  // Projection toggle (2D mercator / globe)
  useEffect(() => {
    if (!mapReady) return;
    [mapRef.current, basemapMapRef.current].forEach((instance) => {
      if (!instance) return;
      try {
        (instance as unknown as { setProjection?: (p: { type: string }) => void }).setProjection?.({
          type: isGlobe ? 'globe' : 'mercator',
        });
      } catch {
        // Graceful fallback
      }
    });
  }, [isGlobe, mapReady]);

  // Fly to active incident automatically in focused workspace pages (not National overview mode)
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady || !activeIncident || commandCenterMode) return;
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
  }, [activeIncident, mapReady, commandCenterMode]);

  // External fly-to target (e.g. from Intelligence items, Search, or Mapping presets)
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
<<<<<<< HEAD:frontend/src/components/Relief360Map.tsx
    if (map.getLayer('relief360-flood-fill')) {
      map.setPaintProperty('relief360-flood-fill', 'fill-opacity', compareMode ? floodOpacity : floodOpacity);
    }
=======
    ['resqx-flood-fill', 'cc-flood_risk-fill'].forEach((lid) => {
      if (map.getLayer(lid)) {
        map.setPaintProperty(lid, 'fill-opacity', compareMode ? floodOpacity : floodOpacity);
      }
    });
>>>>>>> 050708e (command center):frontend/src/components/ResqxMap.tsx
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

  // Load & render GeoJSON layers (Command Center national mode vs focused incident mode)
  const filteredNationalLayers = useMemo<Record<string, NationalMapLayerCollection> | null>(() => {
    if (!commandCenterMode || !nationalMapData) return null;
    const q = searchInput.trim().toLowerCase();
    const layers = nationalMapData.layers;
    if (!q) return layers;

    const filterFc = (fc: NationalMapLayerCollection): NationalMapLayerCollection => ({
      ...fc,
      features: fc.features.filter((f) => {
        const props = (f.properties || {}) as Record<string, unknown>;
        const hay = [
          props.name,
          props.state,
          props.district,
          props.location,
          props.hazard_type,
        ]
          .filter(Boolean)
          .join(' ')
          .toLowerCase();
        return hay.includes(q);
      }),
    });

    const out: Record<string, NationalMapLayerCollection> = { ...layers };
    ['active_disasters', 'cyclone_alerts', 'earthquake_activity', 'landslide_risk', 'fire_incidents'].forEach(
      (key) => {
        if (out[key]) out[key] = filterFc(out[key]);
      }
    );
    return out;
  }, [commandCenterMode, nationalMapData, searchInput]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady || !commandCenterMode || !filteredNationalLayers) return;

    const layerDefs = COMMAND_CENTER_LAYERS.map((l) => l.id);
    for (const lid of layerDefs) {
      const fc = filteredNationalLayers[lid];
      const isVisible = !!visibleLayers[lid];
      const sourceId = `src-cc-${lid}`;
      const mlIds =
        lid === 'active_disasters'
          ? [
              'cc-active_disasters-clusters',
              'cc-active_disasters-cluster-count',
              'cc-active_disasters-unclustered-circle',
              'cc-active_disasters-unclustered-icon',
            ]
          : [`cc-${lid}-fill`, `cc-${lid}-line`, `cc-${lid}-circle`];

      if (fc) {
        setLayerCounts((prev) => ({ ...prev, [lid]: fc.features.length }));
        setLayerStatus((prev) => ({ ...prev, [lid]: fc.status }));
      }

      if (!isVisible) {
        mlIds.forEach((mlid) => {
          if (map.getLayer(mlid)) map.setLayoutProperty(mlid, 'visibility', 'none');
        });
        continue;
      }

      const geojsonData = {
        type: 'FeatureCollection' as const,
        features: fc?.features || [],
      };
      const existingSource = map.getSource(sourceId) as maplibregl.GeoJSONSource | undefined;
      if (existingSource) {
        existingSource.setData(geojsonData);
        mlIds.forEach((mlid) => {
          if (map.getLayer(mlid)) map.setLayoutProperty(mlid, 'visibility', 'visible');
        });
      } else {
        if (lid === 'active_disasters') {
          map.addSource(sourceId, {
            type: 'geojson',
            data: geojsonData,
            cluster: true,
            clusterMaxZoom: 9,
            clusterRadius: 42,
          });
          addClusteredDisastersLayer(map, sourceId, (detail) => {
            setPopupIncident(detail);
            onSelectDetailRef.current?.(detail);
            onSelectIncidentRef.current?.(detail.id);
          });
        } else {
          map.addSource(sourceId, { type: 'geojson', data: geojsonData });
          addCommandCenterSecondaryLayer(
            map,
            lid,
            sourceId,
            floodOpacity,
            (featureType, featureId, incidentId) => {
              if (incidentId && onSelectIncidentRef.current) {
                onSelectIncidentRef.current(incidentId);
              }
              void inspectFeature(featureType, featureId);
            }
          );
        }
      }
    }
  }, [commandCenterMode, filteredNationalLayers, visibleLayers, mapReady, floodOpacity, inspectFeature]);

  // Focused incident GeoJSON layers for non-command-center workspaces
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady || !activeIncident || commandCenterMode) return;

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
  }, [activeIncident, visibleLayers, mapReady, inspectFeature, floodOpacity, commandCenterMode]);

  const handlePlaceSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    const q = searchInput.trim();
    if (q.length < 2) {
      setPlaceResults([]);
      setSearchOpen(false);
      return;
    }
    setSearchingPlaces(true);
    setSearchNotice(null);
    setSearchOpen(true);
    try {
      const resp = await apiClient.searchPlaces(q, 5);
      setPlaceResults(resp.results || []);
      if (resp.error) {
        setSearchNotice(resp.error);
      }
    } catch (err) {
      setPlaceResults([]);
      setSearchNotice(err instanceof Error ? err.message : 'Location search unavailable');
    } finally {
      setSearchingPlaces(false);
    }
  };

  const matchingIncidents = useMemo(() => {
    if (!commandCenterMode || !nationalMapData) return [];
    const q = searchInput.trim().toLowerCase();
    if (q.length < 2) return [];
    const features = nationalMapData.layers.active_disasters?.features || [];
    return features
      .map((f) => parseIncidentProps(f.properties as Record<string, unknown>))
      .filter((d) =>
        `${d.name} ${d.location} ${d.state || ''} ${d.district || ''} ${d.hazard_type}`
          .toLowerCase()
          .includes(q)
      )
      .slice(0, 4);
  }, [commandCenterMode, nationalMapData, searchInput]);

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
<<<<<<< HEAD:frontend/src/components/Relief360Map.tsx
    <div className={`relative w-full overflow-hidden bg-[#02060f] ${heightClass}`}>
      <div ref={containerRef} className="h-full w-full" data-testid="relief360-map-canvas" />
=======
    <div className={`relative w-full overflow-hidden bg-[#060d18] ${heightClass}`}>
      <div
        aria-hidden="true"
        data-testid="resqx-basemap-tiles"
        className={`pointer-events-none absolute inset-0 z-0 h-full w-full ${
          isDarkBasemap ? 'resqx-dark-tile-layer' : ''
        }`}
      >
        <div ref={basemapContainerRef} className="h-full w-full" />
      </div>
      <div ref={containerRef} className="relative z-0 h-full w-full" data-testid="resqx-map-canvas" />
>>>>>>> 050708e (command center):frontend/src/components/ResqxMap.tsx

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

        {commandCenterMode && (
          <>
            <button
              type="button"
              onClick={() => setLegendOpen((v) => !v)}
              aria-pressed={legendOpen}
              className={`rounded border px-2 py-1.5 text-xs shadow-md backdrop-blur-sm ${
                legendOpen
                  ? 'border-cyan-400/70 bg-cyan-950/80 text-cyan-200'
                  : 'border-[#1d3250] bg-[#0b1526]/90 text-slate-300 hover:text-white'
              }`}
            >
              Legend
            </button>

            {onRefreshMap && (
              <button
                type="button"
                onClick={onRefreshMap}
                title="Refresh national map layers"
                aria-label="Refresh map"
                className="flex items-center gap-1 rounded border border-[#1d3250] bg-[#0b1526]/90 px-2 py-1.5 text-xs text-slate-200 shadow-md hover:border-cyan-500/50"
              >
                <RefreshCw className={`h-3.5 w-3.5 text-cyan-400 ${mapLoading ? 'animate-spin' : ''}`} />
                Refresh
              </button>
            )}

            <div className="relative">
              <form onSubmit={handlePlaceSearch} className="flex items-center">
                <div className="relative">
                  <Search className="pointer-events-none absolute left-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
                  <input
                    type="text"
                    value={searchInput}
                    onChange={(e) => {
                      setSearchInput(e.target.value);
                      if (e.target.value.trim().length >= 2) setSearchOpen(true);
                    }}
                    placeholder="Search state, district, place..."
                    aria-label="Search state, district, or location"
                    className="w-48 sm:w-56 rounded-l border border-[#1d3250] bg-[#0b1526]/95 pl-7 pr-6 py-1.5 text-xs text-slate-100 placeholder:text-slate-500 focus:border-cyan-400 focus:outline-none"
                  />
                  {searchInput && (
                    <button
                      type="button"
                      onClick={() => {
                        setSearchInput('');
                        setPlaceResults([]);
                        setSearchOpen(false);
                      }}
                      aria-label="Clear map search"
                      className="absolute right-1.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-white"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  )}
                </div>
                <button
                  type="submit"
                  className="rounded-r border border-l-0 border-[#1d3250] bg-cyan-600/80 px-2.5 py-1.5 text-xs font-medium text-white hover:bg-cyan-500"
                >
                  Go
                </button>
              </form>

              {searchOpen && (matchingIncidents.length > 0 || placeResults.length > 0 || searchingPlaces || searchNotice) && (
                <div className="absolute left-0 top-9 z-30 w-72 rounded border border-[#1d3250] bg-[#0b1526]/95 p-1.5 text-xs shadow-2xl backdrop-blur-md">
                  {matchingIncidents.length > 0 && (
                    <div className="mb-1 border-b border-[#1d3250] pb-1">
                      <div className="px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-cyan-400">
                        Matching Incidents
                      </div>
                      {matchingIncidents.map((inc) => (
                        <button
                          key={inc.id}
                          type="button"
                          onClick={() => {
                            setPopupIncident(inc);
                            onSelectDetailRef.current?.(inc);
                            onSelectIncidentRef.current?.(inc.id);
                            if (inc.bbox) {
                              mapRef.current?.fitBounds(
                                [[inc.bbox[0], inc.bbox[1]], [inc.bbox[2], inc.bbox[3]]],
                                { padding: 48, duration: 800, maxZoom: 12 }
                              );
                            } else {
                              mapRef.current?.flyTo({ center: inc.coordinates, zoom: 10.5, duration: 800 });
                            }
                            setSearchOpen(false);
                          }}
                          className="flex w-full items-center justify-between rounded px-2 py-1 text-left hover:bg-[#132542]"
                        >
                          <span className="truncate text-slate-100">{inc.name}</span>
                          <SeverityBadge severity={inc.severity} />
                        </button>
                      ))}
                    </div>
                  )}

                  {searchingPlaces && (
                    <div className="px-2 py-1 text-[11px] text-slate-400">Querying geocoder...</div>
                  )}
                  {searchNotice && !searchingPlaces && (
                    <div className="px-2 py-1 text-[11px] text-amber-300">{searchNotice}</div>
                  )}
                  {placeResults.map((p) => (
                    <button
                      key={p.id}
                      type="button"
                      onClick={() => {
                        if (p.bbox && p.bbox.length === 4) {
                          mapRef.current?.fitBounds(
                            [[p.bbox[0], p.bbox[1]], [p.bbox[2], p.bbox[3]]],
                            { padding: 40, duration: 800, maxZoom: 12 }
                          );
                        } else {
                          mapRef.current?.flyTo({ center: [p.lon, p.lat], zoom: 10.5, duration: 800 });
                        }
                        setSearchOpen(false);
                      }}
                      className="flex w-full items-start gap-1.5 rounded px-2 py-1 text-left hover:bg-[#132542]"
                    >
                      <MapPin className="mt-0.5 h-3 w-3 shrink-0 text-cyan-400" />
                      <div className="min-w-0">
                        <div className="truncate font-medium text-slate-100">{p.name}</div>
                        <div className="truncate text-[10px] text-slate-400">{p.display_name}</div>
                      </div>
                    </button>
                  ))}
                </div>
              )}
            </div>
          </>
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
            layers={commandCenterMode ? COMMAND_CENTER_LAYERS : MAP_LAYERS}
            visibleLayers={visibleLayers}
            layerCounts={layerCounts}
            layerStatus={layerStatus}
            floodOpacity={floodOpacity}
            onToggleLayer={(id) =>
              setVisibleLayers((prev) => ({ ...prev, [id]: !prev[id] }))
            }
            onFloodOpacityChange={setFloodOpacity}
          />
          {commandCenterMode && nationalMapData && (
            <div className="mt-1.5 rounded border border-[#1d3250] bg-[#0b1526]/95 px-2.5 py-1.5 text-[10px] text-slate-300 shadow">
              {nationalMapData.boundaries_notice}
            </div>
          )}
        </div>
      )}

      {/* Command Center Satellite Observation & Map Legend */}
      {commandCenterMode && (
        <>
          <div className="pointer-events-auto absolute bottom-12 right-3 z-10 max-w-xs rounded border border-[#1d3250] bg-[#0b1526]/92 px-2.5 py-1.5 text-[10px] text-slate-300 shadow-lg backdrop-blur-sm">
            <div className="flex items-center gap-1.5 font-semibold text-cyan-300">
              <Satellite className="h-3 w-3 shrink-0" />
              <span>Last Satellite Observation</span>
              {nationalMapData?.observation_summary.is_demo && <ProvenanceBadge isDemo />}
            </div>
            <div className="mt-0.5 text-slate-200 font-mono">
              {nationalMapData?.observation_summary.last_observation_time
                ? new Date(nationalMapData.observation_summary.last_observation_time).toLocaleString()
                : 'Not recorded'}
              {nationalMapData?.observation_summary.sensor
                ? ` · ${nationalMapData.observation_summary.sensor}`
                : ''}
            </div>
            <div className="text-slate-400">
              {nationalMapData?.observation_summary.notice || 'Awaiting observation metadata'}
            </div>
          </div>

          {legendOpen && (
            <div className="pointer-events-auto absolute bottom-12 left-3 z-10 rounded border border-[#1d3250] bg-[#0b1526]/92 p-2.5 text-[10px] text-slate-200 shadow-xl backdrop-blur-sm space-y-1.5 max-w-xs">
              <div className="flex items-center justify-between gap-4 border-b border-[#1d3250] pb-1">
                <span className="font-semibold uppercase tracking-wider text-slate-300">Map Legend</span>
                <button
                  type="button"
                  onClick={() => setLegendOpen(false)}
                  aria-label="Close legend"
                  className="text-slate-400 hover:text-white"
                >
                  <X className="h-3 w-3" />
                </button>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-full bg-[#ef4444]" />Critical</span>
                <span className="flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-full bg-[#f97316]" />High</span>
                <span className="flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-full bg-[#f59e0b]" />Moderate</span>
                <span className="flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-full bg-[#38bdf8]" />Low</span>
              </div>
              <div className="flex flex-wrap items-center gap-2.5 text-slate-300">
                <span className="flex items-center gap-1"><Waves className="h-3 w-3 text-blue-400" />Flood</span>
                <span className="flex items-center gap-1"><Wind className="h-3 w-3 text-cyan-300" />Cyclone</span>
                <span className="flex items-center gap-1"><Zap className="h-3 w-3 text-orange-400" />Quake</span>
                <span className="flex items-center gap-1"><Mountain className="h-3 w-3 text-yellow-400" />Landslide</span>
                <span className="flex items-center gap-1"><Flame className="h-3 w-3 text-rose-400" />Fire</span>
              </div>
            </div>
          )}

          {popupIncident && (
            <div
              role="dialog"
              aria-label="Selected incident popup"
              className="pointer-events-auto absolute top-14 right-12 z-20 w-72 rounded border border-cyan-500/50 bg-[#0b1526]/95 p-3 text-xs text-slate-200 shadow-2xl backdrop-blur-md space-y-2"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-1">
                    <SeverityBadge severity={popupIncident.severity} />
                    <ProvenanceBadge
                      isDemo={popupIncident.is_demo}
                      mode={popupIncident.mode}
                      dataRole={popupIncident.data_role}
                      verificationStatus={popupIncident.verification_status}
                    />
                  </div>
                  <div className="mt-1 font-semibold text-white leading-snug">{popupIncident.name}</div>
                </div>
                <button
                  type="button"
                  onClick={() => setPopupIncident(null)}
                  aria-label="Close incident popup"
                  className="rounded p-0.5 text-slate-400 hover:bg-[#132542] hover:text-white"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
              <div className="grid grid-cols-2 gap-1.5 text-[11px]">
                <div className="rounded bg-[#101e34] px-2 py-1">
                  <div className="text-[10px] text-slate-400">Location</div>
                  <div className="truncate text-slate-100">{popupIncident.location}</div>
                </div>
                <div className="rounded bg-[#101e34] px-2 py-1">
                  <div className="text-[10px] text-slate-400">Affected Pop.</div>
                  <div className="font-mono text-slate-100">
                    {popupIncident.affected_population !== null && popupIncident.affected_population !== undefined
                      ? popupIncident.affected_population.toLocaleString()
                      : 'Unavailable'}
                  </div>
                </div>
              </div>
              <div className="flex items-center justify-between text-[10px] text-slate-400">
                <span>
                  Coords: {popupIncident.coordinates[1].toFixed(3)}, {popupIncident.coordinates[0].toFixed(3)}
                </span>
                <span>Missions: {popupIncident.active_missions_count}</span>
              </div>
            </div>
          )}
        </>
      )}

      {/* Visible Basemap Attribution & Non-Analysis Disclaimer */}
<<<<<<< HEAD:frontend/src/components/Relief360Map.tsx
      <div className="pointer-events-none absolute bottom-2 left-1/2 z-10 -translate-x-1/2 rounded border border-[#1c2c5c] bg-[#02060f]/90 px-2.5 py-1 text-[10px] text-slate-300 shadow">
=======
      <div className="pointer-events-none absolute bottom-2 left-1/2 z-10 -translate-x-1/2 max-w-[55%] truncate rounded border border-[#1d3250] bg-[#060d18]/90 px-2.5 py-1 text-[10px] text-slate-300 shadow">
>>>>>>> 050708e (command center):frontend/src/components/ResqxMap.tsx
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

function parseIncidentProps(raw: Record<string, unknown>): NationalIncidentMarkerDetail {
  const parseJson = <T,>(val: unknown, fallback: T): T => {
    if (typeof val === 'string') {
      try {
        return JSON.parse(val) as T;
      } catch {
        return fallback;
      }
    }
    return (val as T) ?? fallback;
  };
  return {
    id: String(raw.id || ''),
    name: String(raw.name || 'Disaster Incident'),
    hazard_type: String(raw.hazard_type || 'unknown'),
    severity: String(raw.severity || 'unknown'),
    status: String(raw.status || 'monitoring'),
    mode: String(raw.mode || 'active'),
    state: raw.state ? String(raw.state) : null,
    district: raw.district ? String(raw.district) : null,
    location: String(raw.location || 'India'),
    reported_at: String(raw.reported_at || ''),
    updated_at: String(raw.updated_at || ''),
    source_data: String(raw.source_data || 'RESQ-X Registry'),
    verification_status: String(raw.verification_status || 'unverified'),
    affected_population:
      typeof raw.affected_population === 'number' ? raw.affected_population : null,
    population_status: String(raw.population_status || 'unavailable'),
    coordinates: parseJson<[number, number]>(raw.coordinates, [78.9629, 22.5937]),
    bbox: parseJson<[number, number, number, number] | null>(raw.bbox, null),
    flood_area_km2: typeof raw.flood_area_km2 === 'number' ? raw.flood_area_km2 : null,
    active_missions_count: Number(raw.active_missions_count || 0),
    rescue_teams_count: Number(raw.rescue_teams_count || 0),
    missions_summary: parseJson<Array<{ id: string; title: string; status: string; priority: string }>>(
      raw.missions_summary,
      []
    ),
    is_demo: raw.is_demo === true || raw.is_demo === 'true',
    data_role: String(raw.data_role || 'official_reported'),
  };
}

function registerHazardIcons(map: maplibregl.Map) {
  if (
    typeof document === 'undefined' ||
    typeof map.hasImage !== 'function' ||
    typeof map.addImage !== 'function'
  ) {
    return;
  }

  const icons: Array<{ id: string; symbol: string }> = [
    { id: 'hazard-flood', symbol: 'F' },
    { id: 'hazard-cyclone', symbol: 'C' },
    { id: 'hazard-earthquake', symbol: 'E' },
    { id: 'hazard-landslide', symbol: 'L' },
    { id: 'hazard-wildfire', symbol: 'W' },
    { id: 'hazard-fire', symbol: 'W' },
    { id: 'hazard-default', symbol: '!' },
  ];

  for (const ic of icons) {
    if (map.hasImage(ic.id)) continue;
    const canvas = document.createElement('canvas');
    canvas.width = 24;
    canvas.height = 24;
    const ctx = canvas.getContext('2d');
    if (!ctx) continue;
    ctx.fillStyle = '#ffffff';
    ctx.font = 'bold 13px sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(ic.symbol, 12, 12);
    const imgData = ctx.getImageData(0, 0, 24, 24);
    map.addImage(ic.id, imgData);
  }

  // Register cluster count canvas badges so symbol layer never requires external font glyphs
  const clusterBadges: Array<{ id: string; text: string }> = [
    ...Array.from({ length: 8 }, (_, idx) => ({
      id: `cluster-badge-${idx + 2}`,
      text: String(idx + 2),
    })),
    { id: 'cluster-badge-10plus', text: '10+' },
  ];
  for (const badge of clusterBadges) {
    if (map.hasImage(badge.id)) continue;
    const canvas = document.createElement('canvas');
    canvas.width = 28;
    canvas.height = 28;
    const ctx = canvas.getContext('2d');
    if (!ctx) continue;
    ctx.fillStyle = '#ffffff';
    ctx.font = 'bold 12px sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(badge.text, 14, 14);
    map.addImage(badge.id, ctx.getImageData(0, 0, 28, 28));
  }
}

function addClusteredDisastersLayer(
  map: maplibregl.Map,
  sourceId: string,
  onSelectIncident: (detail: NationalIncidentMarkerDetail) => void
) {
  map.addLayer({
    id: 'cc-active_disasters-clusters',
    type: 'circle',
    source: sourceId,
    filter: ['has', 'point_count'],
    paint: {
      'circle-color': ['step', ['get', 'point_count'], '#0891b2', 5, '#f59e0b', 15, '#ef4444'],
      'circle-radius': ['step', ['get', 'point_count'], 16, 5, 21, 15, 26],
      'circle-stroke-width': 2,
      'circle-stroke-color': '#060d18',
    },
  });

  map.addLayer({
    id: 'cc-active_disasters-cluster-count',
    type: 'symbol',
    source: sourceId,
    filter: ['has', 'point_count'],
    layout: {
      'icon-image': [
        'step',
        ['get', 'point_count'],
        'cluster-badge-2',
        3,
        'cluster-badge-3',
        4,
        'cluster-badge-4',
        5,
        'cluster-badge-5',
        6,
        'cluster-badge-6',
        7,
        'cluster-badge-7',
        8,
        'cluster-badge-8',
        9,
        'cluster-badge-9',
        10,
        'cluster-badge-10plus',
      ],
      'icon-size': 0.95,
      'icon-allow-overlap': true,
    },
  });

  map.addLayer({
    id: 'cc-active_disasters-unclustered-circle',
    type: 'circle',
    source: sourceId,
    filter: ['!', ['has', 'point_count']],
    paint: {
      'circle-radius': 11,
      'circle-color': [
        'match',
        ['get', 'severity'],
        'critical',
        '#ef4444',
        'high',
        '#f97316',
        'moderate',
        '#f59e0b',
        'low',
        '#38bdf8',
        '#64748b',
      ],
      'circle-stroke-width': 2,
      'circle-stroke-color': '#f8fafc',
    },
  });

  map.addLayer({
    id: 'cc-active_disasters-unclustered-icon',
    type: 'symbol',
    source: sourceId,
    filter: ['!', ['has', 'point_count']],
    layout: {
      'icon-image': [
        'match',
        ['get', 'hazard_type'],
        'flood',
        'hazard-flood',
        'cyclone',
        'hazard-cyclone',
        'earthquake',
        'hazard-earthquake',
        'landslide',
        'hazard-landslide',
        'wildfire',
        'hazard-wildfire',
        'fire',
        'hazard-fire',
        'hazard-default',
      ],
      'icon-size': 0.9,
      'icon-allow-overlap': true,
    },
  });

  map.on('click', 'cc-active_disasters-clusters', async (e) => {
    const features = e.features;
    const clusterId = features?.[0]?.properties?.cluster_id;
    const src = map.getSource(sourceId) as maplibregl.GeoJSONSource | undefined;
    const geom = features?.[0]?.geometry as GeoJSON.Point | undefined;
    if (!src || clusterId === undefined || !geom) return;
    try {
      const zoom = await src.getClusterExpansionZoom(Number(clusterId));
      map.easeTo({ center: geom.coordinates as [number, number], zoom });
    } catch {
      // Ignore cluster zoom failure
    }
  });

  const handleMarkerClick = (e: maplibregl.MapLayerMouseEvent) => {
    const feat = e.features?.[0];
    if (!feat?.properties) return;
    onSelectIncident(parseIncidentProps(feat.properties as Record<string, unknown>));
  };

  map.on('click', 'cc-active_disasters-unclustered-circle', handleMarkerClick);
  map.on('click', 'cc-active_disasters-unclustered-icon', handleMarkerClick);

  [
    'cc-active_disasters-clusters',
    'cc-active_disasters-unclustered-circle',
    'cc-active_disasters-unclustered-icon',
  ].forEach((lid) => {
    map.on('mouseenter', lid, () => {
      map.getCanvas().style.cursor = 'pointer';
    });
    map.on('mouseleave', lid, () => {
      map.getCanvas().style.cursor = '';
    });
  });
}

function addCommandCenterSecondaryLayer(
  map: maplibregl.Map,
  lid: string,
  sourceId: string,
  floodOpacity: number,
  onClickAsset: (featureType: string, featureId: string, incidentId?: string) => void
) {
  const bindClick = (layerName: string) => {
    map.on('click', layerName, (e) => {
      const f = e.features?.[0];
      if (!f?.properties) return;
      const ft = String(f.properties.feature_type || '');
      const fid = String(f.properties.id || f.id || '');
      const incId = f.properties.incident_id ? String(f.properties.incident_id) : undefined;
      if (ft && fid && ft !== 'admin_boundary' && ft !== 'satellite_scene' && ft !== 'vulnerability_zone') {
        onClickAsset(ft, fid, incId);
      }
    });
    map.on('mouseenter', layerName, () => {
      map.getCanvas().style.cursor = 'pointer';
    });
    map.on('mouseleave', layerName, () => {
      map.getCanvas().style.cursor = '';
    });
  };

  if (lid === 'flood_risk' || lid === 'admin_boundaries' || lid === 'satellite_footprints') {
    const fillId = `cc-${lid}-fill`;
    const lineId = `cc-${lid}-line`;
    if (lid !== 'satellite_footprints') {
      map.addLayer({
        id: fillId,
        type: 'fill',
        source: sourceId,
        paint: {
          'fill-color': lid === 'flood_risk' ? '#2563eb' : '#38bdf8',
          'fill-opacity': lid === 'flood_risk' ? floodOpacity : 0.05,
        },
      });
    }
    map.addLayer({
      id: lineId,
      type: 'line',
      source: sourceId,
      paint: {
        'line-color':
          lid === 'flood_risk' ? '#60a5fa' : lid === 'admin_boundaries' ? '#38bdf8' : '#94a3b8',
        'line-width': lid === 'admin_boundaries' ? 1.5 : 1.2,
        'line-dasharray': lid === 'flood_risk' ? [1, 0] : [3, 2],
      },
    });
    if (lid === 'flood_risk') bindClick(fillId);
    return;
  }

  const circleColors: Record<string, string> = {
    cyclone_alerts: '#06b6d4',
    earthquake_activity: '#f97316',
    landslide_risk: '#eab308',
    fire_incidents: '#fb7185',
    rescue_locations: '#22d3ee',
    relief_shelters: '#10b981',
    hospitals: '#22c55e',
    population_exposure: '#c084fc',
  };
  const circleId = `cc-${lid}-circle`;
  map.addLayer({
    id: circleId,
    type: 'circle',
    source: sourceId,
    paint: {
      'circle-radius': lid === 'hospitals' || lid === 'relief_shelters' ? 6 : 7,
      'circle-color': circleColors[lid] || '#38bdf8',
      'circle-stroke-width': 1.5,
      'circle-stroke-color': '#060d18',
      'circle-opacity': 0.9,
    },
  });
  bindClick(circleId);
}
