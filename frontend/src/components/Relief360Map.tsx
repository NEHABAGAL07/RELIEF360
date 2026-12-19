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
import { API_BASE, apiClient } from '../api/client';
import { useIncident } from '../context/IncidentContext';
import { useTheme } from '../context/ThemeContext';
import type {
  BasemapOption,
  CommandCenterMapLayersResponse,
  NationalIncidentMarkerDetail,
  NationalMapLayerCollection,
  PlaceSearchResult,
} from '../types/relief360';
import {
  OPENFREEMAP_DIRECT_STYLES,
  applyEnglishLabelsToMapInstance,
  enforceEnglishVectorStyle,
  formatCoordinatePair,
  isValidMapStyle,
} from '../utils/mapLanguage';
import { COMMAND_CENTER_LAYERS, LayerPanel, MAP_LAYERS } from './LayerPanel';
import { ProvenanceBadge, SeverityBadge } from './StatusBadges';
import {
  subscribeCopilotMapActions,
  updateMapViewportSnapshot,
} from './copilot/copilotMapBridge';

const FALLBACK_BASEMAP: BasemapOption = {
  id: 'osm_dark',
  label: 'OpenFreeMap Dark (English Vector)',
  kind: 'vector',
  style_url: '/api/map/styles/dark',
  tiles: ['https://tiles.openfreemap.org/planet'],
  attribution: '© OpenFreeMap · © OpenMapTiles · © OpenStreetMap contributors (ODbL)',
  max_zoom: 19,
  is_satellite: false,
  notice:
    'English vector basemap (name:en → name:latin fallback). Geographic context only.',
};

const FALLBACK_LIGHT_BASEMAP: BasemapOption = {
  id: 'osm_standard',
  label: 'OpenFreeMap Liberty (English Light)',
  kind: 'vector',
  style_url: '/api/map/styles/liberty',
  tiles: ['https://tiles.openfreemap.org/planet'],
  attribution: '© OpenFreeMap · © OpenMapTiles · © OpenStreetMap contributors (ODbL)',
  max_zoom: 19,
  is_satellite: false,
  notice:
    'English light vector basemap with terrain relief (name:en → name:latin fallback).',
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
  const { resolvedTheme } = useTheme();
  const basemapContainerRef = useRef<HTMLDivElement | null>(null);
  const basemapMapRef = useRef<maplibregl.Map | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const [mapReady, setMapReady] = useState(false);
  const [mapError, setMapError] = useState<string | null>(null);
  const [tileWarning, setTileWarning] = useState<string | null>(null);

  const [basemapId, setBasemapId] = useState<string>('osm_dark');
  const [isGlobe, setIsGlobe] = useState(false);
  const [terrainEnabled, setTerrainEnabled] = useState(false);
  const [layerDrawerOpen, setLayerDrawerOpen] = useState(
    () => showLayerDrawerByDefault && (typeof window === 'undefined' || window.innerWidth >= 640)
  );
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
  const [legendOpen, setLegendOpen] = useState(
    () => commandCenterMode && (typeof window === 'undefined' || window.innerWidth >= 640)
  );
  const [popupIncident, setPopupIncident] = useState<NationalIncidentMarkerDetail | null>(null);

  // AOI drawing state
  const [drawMode, setDrawMode] = useState<'none' | 'polygon' | 'rectangle'>('none');
  const [draftPoints, setDraftPoints] = useState<[number, number][]>([]);

  const pointsRef = useRef(draftPoints);
  pointsRef.current = draftPoints;
  const mapSearchSeqRef = useRef(0);

  // Before/After comparison state
  const [compareMode, setCompareMode] = useState(false);
  const [splitPct, setSplitPct] = useState(50);
  const [hoverCoords, setHoverCoords] = useState<[number, number] | null>(null);

  const onSelectIncidentRef = useRef(onSelectNationalIncident);
  const onSelectDetailRef = useRef(onSelectIncidentDetail);
  onSelectIncidentRef.current = onSelectNationalIncident;
  onSelectDetailRef.current = onSelectIncidentDetail;

  useEffect(() => {
    setVisibleLayers(commandCenterMode ? COMMAND_CENTER_DEFAULT_LAYERS : DEFAULT_VISIBLE_LAYERS);
  }, [commandCenterMode]);

  useEffect(() => {
    if (mapConfig?.default_basemap) {
      if (resolvedTheme === 'light' && mapConfig.default_basemap === 'osm_dark') {
        const hasLight = mapConfig.basemaps.some((b) => b.id === 'osm_standard');
        setBasemapId(hasLight ? 'osm_standard' : mapConfig.default_basemap);
      } else {
        setBasemapId(mapConfig.default_basemap);
      }
    } else if (resolvedTheme === 'light') {
      setBasemapId((prev) => (prev === 'osm_dark' ? 'osm_standard' : prev));
    }
  }, [mapConfig?.default_basemap, mapConfig?.basemaps, resolvedTheme]);

  useEffect(() => {
    setBasemapId((prev) => {
      if (resolvedTheme === 'light' && prev === 'osm_dark') return 'osm_standard';
      if (resolvedTheme === 'dark' && prev === 'osm_standard') return 'osm_dark';
      return prev;
    });
  }, [resolvedTheme]);

  const activeBasemap =
    mapConfig?.basemaps.find((b) => b.id === basemapId) ||
    (basemapId === 'osm_standard' ? FALLBACK_LIGHT_BASEMAP : FALLBACK_BASEMAP);
  const isVectorBasemap = activeBasemap.kind === 'vector' || Boolean(activeBasemap.style_url);
  const useRasterDarkFilter = activeBasemap.id === 'osm_dark' && !isVectorBasemap;
  const tilesKey = activeBasemap.style_url
    ? `${activeBasemap.kind}:${activeBasemap.style_url}`
    : `${activeBasemap.kind}:${activeBasemap.tiles.join('|')}`;
  const isGlobeRef = useRef(isGlobe);
  isGlobeRef.current = isGlobe;

  // Initialize synchronized basemap layer (English OpenFreeMap vector styles by
  // default, or isolated raster tiles for satellite/custom providers) and foreground
  // interactive GeoJSON overlay map.
  useEffect(() => {
    if (!containerRef.current || !basemapContainerRef.current) return;
    let disposed = false;
    const styleAbort = typeof AbortController !== 'undefined' ? new AbortController() : null;
    try {
      const initialCenter = mapConfig?.default_center || [78.9629, 22.5937];
      const initialZoom = mapConfig?.default_zoom || 4.3;

      const initialBasemapStyle: maplibregl.StyleSpecification = isVectorBasemap
        ? {
            version: 8,
            sources: {},
            layers: [
              {
                id: 'basemap-background',
                type: 'background',
                paint: {
                  'background-color': activeBasemap.id === 'osm_dark' ? '#0D0C16' : '#FFFFFF',
                },
              },
            ],
          }
        : {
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
          };

      const basemapMap = new maplibregl.Map({
        container: basemapContainerRef.current,
        interactive: false,
        attributionControl: false,
        style: initialBasemapStyle,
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

      const handleMouseMove = (e: maplibregl.MapMouseEvent) => {
        if (e?.lngLat) {
          setHoverCoords([e.lngLat.lng, e.lngLat.lat]);
        }
      };

      const syncViewportContext = () => {
        if (typeof map.getBounds !== 'function') return;
        const b = map.getBounds();
        updateMapViewportSnapshot({
          map_bounds: {
            min_lon: Number(b.getWest().toFixed(4)),
            min_lat: Number(b.getSouth().toFixed(4)),
            max_lon: Number(b.getEast().toFixed(4)),
            max_lat: Number(b.getNorth().toFixed(4)),
          },
        });
      };

      map.on('move', syncBasemap);
      map.on('moveend', syncViewportContext);
      map.on('resize', handleResize);
      map.on('mousemove', handleMouseMove);
      basemapMap.on('load', syncBasemap);
      if (typeof basemapMap.on === 'function') {
        if (isVectorBasemap) {
          basemapMap.on('style.load', () => {
            applyEnglishLabelsToMapInstance(basemapMap);
            try {
              (basemapMap as unknown as { setProjection?: (p: { type: string }) => void }).setProjection?.({
                type: isGlobeRef.current ? 'globe' : 'mercator',
              });
            } catch {
              // Ignore if setProjection is unavailable during style switch
            }
            syncBasemap();
          });
        }
        basemapMap.on('error', () => {
          setTileWarning(
            `Basemap tiles failed to load (${activeBasemap.label}). Check tile connectivity or switch provider.`
          );
        });
        basemapMap.on('sourcedata', (ev: { isSourceLoaded?: boolean }) => {
          if (ev?.isSourceLoaded) {
            setTileWarning(null);
          }
        });
      }

      if (isVectorBasemap && typeof fetch === 'function') {
        const styleCandidates: string[] = [];
        if (activeBasemap.style_url) {
          styleCandidates.push(
            activeBasemap.style_url.startsWith('/')
              ? `${API_BASE}${activeBasemap.style_url}`
              : activeBasemap.style_url
          );
        }
        const upstreamFallback =
          OPENFREEMAP_DIRECT_STYLES[activeBasemap.id] ||
          (activeBasemap.id === 'osm_standard'
            ? OPENFREEMAP_DIRECT_STYLES.liberty
            : OPENFREEMAP_DIRECT_STYLES.dark);
        if (upstreamFallback && !styleCandidates.includes(upstreamFallback)) {
          styleCandidates.push(upstreamFallback);
        }

        const loadVectorStyle = async () => {
          let networkOrHttpError = false;
          for (const candidateUrl of styleCandidates) {
            if (disposed) return;
            try {
              const resp = await fetch(candidateUrl, { signal: styleAbort?.signal });
              if (!resp.ok) {
                networkOrHttpError = true;
                continue;
              }
              const parsed = await resp.json();
              if (!isValidMapStyle(parsed)) {
                continue;
              }
              const englishStyle = enforceEnglishVectorStyle(parsed, activeBasemap.id);
              if (!disposed && typeof basemapMap.setStyle === 'function') {
                basemapMap.setStyle(englishStyle);
                setTileWarning(null);
              }
              return;
            } catch (err) {
              if (err instanceof DOMException && err.name === 'AbortError') return;
              networkOrHttpError = true;
            }
          }
          if (!disposed && networkOrHttpError) {
            setTileWarning(
              `Unable to load English vector basemap style (${activeBasemap.label}). Check connectivity or switch basemap provider.`
            );
          }
        };

        void loadVectorStyle();
      }
      map.on('load', () => {
        if (commandCenterMode) {
          registerHazardIcons(map);
        }
        setMapReady(true);
        handleResize();
      });

      let ro: ResizeObserver | null = null;
      let resizeRaf: number | null = null;
      const scheduleMapResize = () => {
        if (resizeRaf !== null) return;
        resizeRaf = window.requestAnimationFrame(() => {
          resizeRaf = null;
          if (disposed) return;
          if (typeof map.resize === 'function') map.resize();
          handleResize();
        });
      };
      if (typeof ResizeObserver !== 'undefined' && containerRef.current) {
        ro = new ResizeObserver(scheduleMapResize);
        ro.observe(containerRef.current);
      }
      window.addEventListener('orientationchange', scheduleMapResize);

      basemapMapRef.current = basemapMap;
      mapRef.current = map;
      return () => {
        disposed = true;
        styleAbort?.abort();
        setMapReady(false);
        setTileWarning(null);
        ro?.disconnect();
        window.removeEventListener('orientationchange', scheduleMapResize);
        if (resizeRaf !== null) window.cancelAnimationFrame(resizeRaf);
        if (typeof map.off === 'function') {
          map.off('move', syncBasemap);
          map.off('moveend', syncViewportContext);
          map.off('resize', handleResize);
          map.off('mousemove', handleMouseMove);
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

  // Sync active visible layers and respond to validated Copilot map actions
  useEffect(() => {
    const activeLayerIds = Object.entries(visibleLayers)
      .filter(([, on]) => Boolean(on))
      .map(([id]) => id);
    updateMapViewportSnapshot({ active_layers: activeLayerIds });
  }, [visibleLayers]);

  useEffect(() => {
    return subscribeCopilotMapActions((action) => {
      const map = mapRef.current;
      if (action.action_type === 'focus_location' && map) {
        if (action.bbox && action.bbox.length === 4) {
          map.fitBounds(
            [
              [action.bbox[0], action.bbox[1]],
              [action.bbox[2], action.bbox[3]],
            ],
            { padding: 48, duration: 750, maxZoom: 13 }
          );
        } else if (action.center && action.center.length === 2) {
          map.flyTo({ center: action.center, zoom: action.zoom || 10.5, duration: 750 });
        }
      } else if (action.action_type === 'toggle_layer' && action.layer_id) {
        const lid = action.layer_id;
        setVisibleLayers((prev) => ({
          ...prev,
          [lid]: action.layer_visible !== undefined && action.layer_visible !== null ? action.layer_visible : !prev[lid],
        }));
      } else if (action.action_type === 'show_rescue_route') {
        setVisibleLayers((prev) => ({
          ...prev,
          rescue_routes: true,
          alternate_routes: true,
          rescue_locations: true,
        }));
        if (map && action.center && action.center.length === 2) {
          map.flyTo({ center: action.center, zoom: action.zoom || 11.5, duration: 750 });
        }
      }
    });
  }, []);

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
    ['relief360-flood-fill', 'resqx-flood-fill', 'cc-flood_risk-fill'].forEach((lid) => {
      if (map.getLayer(lid)) {
        map.setPaintProperty(lid, 'fill-opacity', compareMode ? floodOpacity : floodOpacity);
      }
    });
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
        paint: { 'fill-color': resolvedTheme === 'dark' ? '#6866FF' : '#183D2B', 'fill-opacity': 0.24 },
      });
      map.addLayer({
        id: 'relief360-aoi-draft-line',
        type: 'line',
        source: srcId,
        paint: {
          'line-color': resolvedTheme === 'dark' ? '#B8B8FF' : '#24563B',
          'line-width': 2,
          'line-dasharray': [2, 2],
        },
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
          addClusteredDisastersLayer(
            map,
            sourceId,
            (detail) => {
              setPopupIncident(detail);
              onSelectDetailRef.current?.(detail);
              onSelectIncidentRef.current?.(detail.id);
            },
            resolvedTheme === 'dark'
          );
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
            },
            resolvedTheme === 'dark'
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
            addStyledMapLayer(
              map,
              lid,
              sourceId,
              floodOpacity,
              (featureType, featureId) => {
                void inspectFeature(featureType, featureId);
              },
              resolvedTheme === 'dark'
            );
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
      mapSearchSeqRef.current += 1;
      setPlaceResults([]);
      setSearchOpen(false);
      return;
    }
    const seq = ++mapSearchSeqRef.current;
    setSearchingPlaces(true);
    setSearchNotice(null);
    setSearchOpen(true);
    try {
      const resp = await apiClient.searchPlaces(q, 5, {
        state: activeIncident?.state,
        district: activeIncident?.district,
        lat: activeIncident?.centroid?.[1],
        lon: activeIncident?.centroid?.[0],
      });
      if (seq !== mapSearchSeqRef.current) return;
      setPlaceResults(resp.results || []);
      if (resp.error) {
        setSearchNotice(resp.error);
      }
    } catch (err) {
      if (seq !== mapSearchSeqRef.current) return;
      setPlaceResults([]);
      setSearchNotice(err instanceof Error ? err.message : 'Location search unavailable');
    } finally {
      if (seq === mapSearchSeqRef.current) {
        setSearchingPlaces(false);
      }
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
    <div className={`relative w-full overflow-hidden bg-[var(--bg-canvas)] ${heightClass}`}>
      <div
        aria-hidden="true"
        data-testid="resqx-basemap-tiles"
        className={`pointer-events-none absolute inset-0 z-0 h-full w-full ${
          useRasterDarkFilter ? 'resqx-dark-tile-layer' : ''
        }`}
      >
        <div ref={basemapContainerRef} className="h-full w-full" />
      </div>
      <div ref={containerRef} className="relative z-0 h-full w-full" data-testid="resqx-map-canvas" />

      {/* Before/After Swipe Comparison Overlay */}
      {compareMode && (
        <div className="pointer-events-none absolute inset-0 z-10 flex">
          <div
            style={{ width: `${splitPct}%` }}
            className="relative h-full border-r-2 border-[#24563B] bg-[#080909]/25 backdrop-grayscale-[0.4] dark:border-[#6866FF] dark:bg-[#0D0C16]/45"
          >
            <span className="r360-panel absolute top-24 left-2.5 max-w-[44vw] truncate rounded-md px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-[var(--text-primary)] sm:top-16 sm:left-4 sm:max-w-none">
              Pre-Event Baseline (No Flood Mask)
            </span>
          </div>
          <div className="relative flex-1">
            <span className="r360-panel absolute top-24 right-12 max-w-[42vw] truncate rounded-md px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-[var(--accent-text)] sm:top-16 sm:right-14 sm:max-w-none">
              Post-Event Flood Extent
            </span>
          </div>
          <div className="r360-panel pointer-events-auto absolute bottom-10 left-1/2 flex w-[calc(100%-1.5rem)] max-w-xs -translate-x-1/2 items-center gap-2 rounded-lg px-3 py-1.5 text-[11px] sm:bottom-12 sm:w-auto sm:max-w-none">
            <span className="shrink-0 text-[var(--text-secondary)]">Swipe:</span>
            <input
              type="range"
              min={10}
              max={90}
              value={splitPct}
              onChange={(e) => setSplitPct(Number(e.target.value))}
              aria-label="Before and after comparison swipe"
              className="min-w-0 flex-1 accent-[var(--accent-primary)] sm:w-36 sm:flex-none"
            />
            <span className="shrink-0 font-mono-data text-[var(--accent-text)]">{splitPct}%</span>
          </div>
        </div>
      )}

      {mapError && (
        <div className="absolute inset-0 z-20 flex items-center justify-center bg-[var(--bg-canvas)]/92 p-6 text-center text-xs text-[var(--text-secondary)]">
          <div>
            <div className="font-semibold text-[var(--status-critical-text)]">
              Interactive Map Fallback
            </div>
            <p className="mt-1 text-[var(--text-muted)]">{mapError}</p>
          </div>
        </div>
      )}

      {/* Top-Left Map Controls + Flowing Drawers (never overlap wrapped toolbar) */}
      <div className="pointer-events-none absolute top-2.5 left-2.5 right-12 z-20 flex flex-col items-start gap-2 sm:top-3 sm:left-3 sm:right-14">
      <div className="maptools flex w-full flex-wrap items-center gap-1.5 [&>*]:pointer-events-auto">
        <button
          type="button"
          onClick={() => setLayerDrawerOpen((v) => !v)}
          className={`flex items-center gap-1.5 rounded-md border px-2.5 py-1.5 text-xs font-medium shadow-sm backdrop-blur-md transition-colors ${
            layerDrawerOpen
              ? 'border-[var(--accent-primary)] bg-[var(--accent-surface)] text-[var(--accent-text)]'
              : 'border-[var(--border-subtle)] bg-[var(--bg-panel)]/92 text-[var(--text-primary)] hover:border-[var(--border-strong)]'
          }`}
        >
          <Layers className="h-3.5 w-3.5 text-[var(--accent-text)]" />
          Layers
        </button>

        <select
          aria-label="Basemap provider"
          value={basemapId}
          onChange={(e) => setBasemapId(e.target.value)}
          className="r360-input max-w-[130px] truncate rounded-md px-2 py-1.5 text-xs shadow-sm backdrop-blur-md min-[375px]:max-w-[165px] sm:max-w-[215px]"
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
          className={`flex items-center gap-1 rounded-md border px-2 py-1.5 text-xs font-medium shadow-sm backdrop-blur-md transition-colors ${
            isGlobe
              ? 'border-[var(--accent-primary)] bg-[var(--accent-surface)] text-[var(--accent-text)]'
              : 'border-[var(--border-subtle)] bg-[var(--bg-panel)]/92 text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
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
          className={`flex items-center gap-1 rounded-md border px-2 py-1.5 text-xs font-medium shadow-sm backdrop-blur-md transition-colors ${
            terrainEnabled
              ? 'r360-badge-warning'
              : 'border-[var(--border-subtle)] bg-[var(--bg-panel)]/92 text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
          }`}
        >
          <Mountain className="h-3.5 w-3.5" />
          Terrain
        </button>

        <button
          type="button"
          onClick={handleFlyIndia}
          className="flex items-center gap-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-panel)]/92 px-2 py-1.5 text-xs font-medium text-[var(--text-secondary)] shadow-sm backdrop-blur-md transition-colors hover:text-[var(--text-primary)]"
        >
          <Compass className="h-3.5 w-3.5 text-[var(--accent-text)]" />
          India
        </button>

        {activeIncident && (
          <button
            type="button"
            onClick={handleFlyIncident}
            className="flex items-center gap-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-panel)]/92 px-2 py-1.5 text-xs font-medium text-[var(--text-primary)] shadow-sm backdrop-blur-md transition-colors hover:border-[var(--accent-primary)]"
          >
            <LocateFixed className="h-3.5 w-3.5 text-[var(--accent-text)]" />
            Zoom Incident
          </button>
        )}

        {commandCenterMode && (
          <>
            <button
              type="button"
              onClick={() => setLegendOpen((v) => !v)}
              aria-pressed={legendOpen}
              className={`rounded-md border px-2 py-1.5 text-xs font-medium shadow-sm backdrop-blur-md transition-colors ${
                legendOpen
                  ? 'border-[var(--accent-primary)] bg-[var(--accent-surface)] text-[var(--accent-text)]'
                  : 'border-[var(--border-subtle)] bg-[var(--bg-panel)]/92 text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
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
                className="flex items-center gap-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-panel)]/92 px-2 py-1.5 text-xs font-medium text-[var(--text-primary)] shadow-sm backdrop-blur-md transition-colors hover:border-[var(--accent-primary)]"
              >
                <RefreshCw
                  className={`h-3.5 w-3.5 text-[var(--accent-text)] ${
                    mapLoading ? 'animate-spin' : ''
                  }`}
                />
                Refresh
              </button>
            )}

            <div className="relative w-full sm:w-auto">
              <form onSubmit={handlePlaceSearch} className="flex w-full items-center shadow-sm sm:w-auto">
                <div className="relative min-w-0 flex-1 sm:flex-none">
                  <Search className="pointer-events-none absolute left-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-muted)]" />
                  <input
                    type="text"
                    value={searchInput}
                    onChange={(e) => {
                      setSearchInput(e.target.value);
                      if (e.target.value.trim().length >= 2) setSearchOpen(true);
                    }}
                    placeholder="Search city, state, country..."
                    aria-label="Search state, district, or location"
                    className="r360-input w-full min-w-0 rounded-l-md py-1.5 pl-7 pr-6 text-xs sm:w-48 md:w-56"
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
                      className="absolute right-1.5 top-1/2 -translate-y-1/2 text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  )}
                </div>
                <button
                  type="submit"
                  className="r360-btn-primary rounded-r-md border border-l-0 border-[var(--accent-fill)] px-2.5 py-1.5 text-xs font-medium"
                >
                  Go
                </button>
              </form>

              {searchOpen &&
                (matchingIncidents.length > 0 ||
                  placeResults.length > 0 ||
                  searchingPlaces ||
                  searchNotice) && (
                  <div className="r360-panel absolute left-0 top-9 z-30 max-h-60 w-full max-w-[calc(100vw-2rem)] overflow-y-auto rounded-lg p-1.5 text-xs backdrop-blur-md sm:w-72">
                    {matchingIncidents.length > 0 && (
                      <div className="mb-1 border-b border-[var(--border-subtle)] pb-1">
                        <div className="px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-[var(--accent-text)]">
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
                                  [
                                    [inc.bbox[0], inc.bbox[1]],
                                    [inc.bbox[2], inc.bbox[3]],
                                  ],
                                  { padding: 48, duration: 500, maxZoom: 12 }
                                );
                              } else {
                                mapRef.current?.flyTo({
                                  center: inc.coordinates,
                                  zoom: 10.5,
                                  duration: 500,
                                });
                              }
                              setSearchOpen(false);
                            }}
                            className="flex w-full items-center justify-between rounded-md px-2 py-1 text-left hover:bg-[var(--bg-hover)]"
                          >
                            <span className="truncate text-[var(--text-primary)]">{inc.name}</span>
                            <SeverityBadge severity={inc.severity} />
                          </button>
                        ))}
                      </div>
                    )}

                    {searchingPlaces && (
                      <div className="px-2 py-1 text-[11px] text-[var(--text-muted)]">
                        Querying geocoder...
                      </div>
                    )}
                    {searchNotice && !searchingPlaces && (
                      <div className="px-2 py-1 text-[11px] text-[var(--status-warning-text)]">
                        {searchNotice}
                      </div>
                    )}
                    {placeResults.map((p) => (
                      <button
                        key={p.id}
                        type="button"
                        onClick={() => {
                          if (p.bbox && p.bbox.length === 4) {
                            mapRef.current?.fitBounds(
                              [
                                [p.bbox[0], p.bbox[1]],
                                [p.bbox[2], p.bbox[3]],
                              ],
                              { padding: 40, duration: 500, maxZoom: 12 }
                            );
                          } else {
                            mapRef.current?.flyTo({
                              center: [p.lon, p.lat],
                              zoom: 10.5,
                              duration: 500,
                            });
                          }
                          setSearchOpen(false);
                        }}
                        className="flex w-full items-start gap-1.5 rounded-md px-2 py-1 text-left hover:bg-[var(--bg-hover)]"
                      >
                        <MapPin className="mt-0.5 h-3 w-3 shrink-0 text-[var(--accent-text)]" />
                        <div className="min-w-0">
                          <div className="flex items-center gap-1.5">
                            <span className="truncate font-medium text-[var(--text-primary)]">
                              {p.name}
                            </span>
                            <span className="shrink-0 rounded bg-[var(--bg-muted)] px-1 text-[9px] uppercase text-[var(--text-muted)]">
                              {p.feature_type}
                            </span>
                          </div>
                          <div className="truncate text-[10px] text-[var(--text-muted)]">
                            {[p.subdistrict, p.district, p.state, p.country]
                              .filter(Boolean)
                              .join(' · ') || p.display_name}
                          </div>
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
              className={`flex items-center gap-1 rounded-md border px-2 py-1.5 text-xs font-medium shadow-sm backdrop-blur-md transition-colors ${
                drawMode === 'rectangle'
                  ? 'border-[var(--accent-primary)] bg-[var(--accent-surface)] text-[var(--accent-text)]'
                  : 'border-[var(--border-subtle)] bg-[var(--bg-panel)]/92 text-[var(--text-primary)] hover:border-[var(--border-strong)]'
              }`}
            >
              <Square className="h-3.5 w-3.5 text-[var(--accent-text)]" />
              Draw Box AOI
            </button>
            <button
              type="button"
              onClick={() => {
                setDraftPoints([]);
                setDrawMode(drawMode === 'polygon' ? 'none' : 'polygon');
              }}
              className={`flex items-center gap-1 rounded-md border px-2 py-1.5 text-xs font-medium shadow-sm backdrop-blur-md transition-colors ${
                drawMode === 'polygon'
                  ? 'border-[var(--accent-primary)] bg-[var(--accent-surface)] text-[var(--accent-text)]'
                  : 'border-[var(--border-subtle)] bg-[var(--bg-panel)]/92 text-[var(--text-primary)] hover:border-[var(--border-strong)]'
              }`}
            >
              <PenTool className="h-3.5 w-3.5 text-[var(--accent-text)]" />
              Draw Polygon AOI
            </button>
          </>
        )}

        {allowCompare && (
          <button
            type="button"
            onClick={() => setCompareMode((c) => !c)}
            aria-pressed={compareMode}
            className={`flex items-center gap-1 rounded-md border px-2 py-1.5 text-xs font-medium shadow-sm backdrop-blur-md transition-colors ${
              compareMode
                ? 'border-[var(--accent-primary)] bg-[var(--accent-surface)] text-[var(--accent-text)]'
                : 'border-[var(--border-subtle)] bg-[var(--bg-panel)]/92 text-[var(--text-primary)] hover:border-[var(--border-strong)]'
            }`}
          >
            <SplitSquareHorizontal className="h-3.5 w-3.5 text-[var(--accent-text)]" />
            Before/After
          </button>
        )}
      </div>

      {/* AOI Drawing Instructions Bar */}
      {drawMode !== 'none' && (
        <div className="r360-panel pointer-events-auto flex flex-wrap items-center gap-2 rounded-lg px-3 py-1.5 text-xs text-[var(--text-primary)]">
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
              className="r360-btn-primary flex items-center gap-1 rounded-md px-2 py-0.5 text-[11px] font-medium"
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
            className="flex items-center gap-1 rounded-md border border-[var(--border-subtle)] px-2 py-0.5 text-[11px] text-[var(--text-secondary)]"
          >
            <X className="h-3 w-3" /> Cancel
          </button>
        </div>
      )}

      {tileWarning && !mapError && (
        <div className="r360-badge-warning pointer-events-auto max-w-sm rounded px-2.5 py-1.5 text-[11px] shadow-lg backdrop-blur-md">
          {tileWarning}
        </div>
      )}

      {/* Layer Drawer */}
      {layerDrawerOpen && (
        <div className="layerbox r360-drawer-enter pointer-events-auto max-h-[45vh] w-[calc(100vw-2rem)] max-w-64 overflow-y-auto rounded-lg shadow-xl sm:max-h-[65vh] sm:w-64">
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
            <div className="r360-panel mt-1.5 rounded-lg px-2.5 py-1.5 text-[10px] text-[var(--text-muted)]">
              {nationalMapData.boundaries_notice}
            </div>
          )}
        </div>
      )}
      </div>

      {/* Terrain unavailable honest notice */}
      {terrainEnabled && !mapConfig?.terrain.enabled && (
        <div className="r360-badge-warning absolute bottom-24 left-3 z-10 max-w-[calc(100%-1.5rem)] rounded-lg px-2.5 py-1.5 text-[11px] shadow-lg backdrop-blur-md sm:bottom-20 sm:left-16 sm:max-w-xs">
          {mapConfig?.terrain.notice ||
            'Terrain DEM tile source not configured; showing 2D elevation fallback.'}
        </div>
      )}

      {/* Command Center Satellite Observation & Map Legend */}
      {commandCenterMode && (
        <>
          <div className="pointer-events-none absolute inset-x-2.5 bottom-8 z-10 flex flex-col items-start gap-1.5 sm:inset-x-3 sm:bottom-11 sm:flex-row sm:items-end sm:justify-between">
            {legendOpen ? (
              <div className="r360-panel pointer-events-auto w-full max-w-xs space-y-1.5 rounded-lg p-2.5 text-[10px] text-[var(--text-secondary)] backdrop-blur-md">
                <div className="flex items-center justify-between gap-4 border-b border-[var(--border-subtle)] pb-1">
                  <span className="font-semibold uppercase tracking-wider text-[var(--text-primary)]">
                    Map Legend
                  </span>
                  <button
                    type="button"
                    onClick={() => setLegendOpen(false)}
                    aria-label="Close legend"
                    className="text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="flex items-center gap-1">
                    <span className="h-2.5 w-2.5 rounded-full bg-[#8F252D] dark:bg-[#FF7A85] ring-1 ring-[#FFFFFF]/40" />
                    Critical
                  </span>
                  <span className="flex items-center gap-1">
                    <span className="h-2.5 w-2.5 rounded-full bg-[#183D2B] dark:bg-[#6866FF] ring-1 ring-[#FFFFFF]/35" />
                    High
                  </span>
                  <span className="flex items-center gap-1">
                    <span className="h-2.5 w-2.5 rounded-full bg-[#24563B] dark:bg-[#B8B8FF]" />
                    Moderate
                  </span>
                  <span className="flex items-center gap-1">
                    <span className="h-2.5 w-2.5 rounded-full bg-[#A5AAA6] dark:bg-[#B9F0D7]" />
                    Low
                  </span>
                </div>
                <div className="flex flex-wrap items-center gap-2.5 text-[var(--text-secondary)]">
                  <span className="flex items-center gap-1">
                    <Waves className="h-3 w-3 text-[#24563B] dark:text-[#C9E8FF]" />
                    Flood
                  </span>
                  <span className="flex items-center gap-1">
                    <Wind className="h-3 w-3 text-[#183D2B] dark:text-[#B8B8FF]" />
                    Cyclone
                  </span>
                  <span className="flex items-center gap-1">
                    <Zap className="h-3 w-3 text-[#8F252D] dark:text-[#FF7A85]" />
                    Quake
                  </span>
                  <span className="flex items-center gap-1">
                    <Mountain className="h-3 w-3 text-[#A5AAA6] dark:text-[#B9F0D7]" />
                    Landslide
                  </span>
                  <span className="flex items-center gap-1">
                    <Flame className="h-3 w-3 text-[#8F252D] dark:text-[#FF7A85]" />
                    Fire
                  </span>
                </div>
              </div>
            ) : (
              <div />
            )}

            <div className="r360-panel pointer-events-auto hidden max-w-xs rounded-lg px-2.5 py-1.5 text-[10px] text-[var(--text-secondary)] backdrop-blur-md sm:block">
              <div className="flex items-center gap-1.5 font-semibold text-[var(--accent-text)]">
                <Satellite className="h-3 w-3 shrink-0" />
                <span>Last Satellite Observation</span>
                {nationalMapData?.observation_summary.is_demo && <ProvenanceBadge isDemo />}
              </div>
              <div className="mt-0.5 font-mono-data text-[var(--text-primary)]">
                {nationalMapData?.observation_summary.last_observation_time
                  ? new Date(
                      nationalMapData.observation_summary.last_observation_time
                    ).toLocaleString()
                  : 'Not recorded'}
                {nationalMapData?.observation_summary.sensor
                  ? ` · ${nationalMapData.observation_summary.sensor}`
                  : ''}
              </div>
              <div className="text-[var(--text-muted)]">
                {nationalMapData?.observation_summary.notice || 'Awaiting observation metadata'}
              </div>
            </div>
          </div>

          {popupIncident && (
            <div
              role="dialog"
              aria-label="Selected incident popup"
              className="r360-panel r360-modal-enter pointer-events-auto absolute inset-x-2.5 bottom-10 z-20 max-h-[60%] space-y-2 overflow-y-auto rounded-lg border-[var(--accent-primary)]/40 p-3 text-xs text-[var(--text-secondary)] backdrop-blur-md sm:inset-x-auto sm:bottom-auto sm:top-14 sm:right-12 sm:w-72"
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
                  <div className="mt-1 font-semibold leading-snug text-[var(--text-primary)]">
                    {popupIncident.name}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setPopupIncident(null)}
                  aria-label="Close incident popup"
                  className="rounded-md p-0.5 text-[var(--text-muted)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
              <div className="grid grid-cols-2 gap-1.5 text-[11px]">
                <div className="r360-surface rounded-md px-2 py-1">
                  <div className="text-[10px] text-[var(--text-muted)]">Location</div>
                  <div className="truncate text-[var(--text-primary)]">{popupIncident.location}</div>
                </div>
                <div className="r360-surface rounded-md px-2 py-1">
                  <div className="text-[10px] text-[var(--text-muted)]">Affected Pop.</div>
                  <div className="font-mono-data text-[var(--text-primary)]">
                    {popupIncident.affected_population !== null &&
                    popupIncident.affected_population !== undefined
                      ? popupIncident.affected_population.toLocaleString()
                      : 'Unavailable'}
                  </div>
                </div>
              </div>
              <div className="flex items-center justify-between font-mono-data text-[10px] text-[var(--text-muted)]">
                <span>
                  Coords: {popupIncident.coordinates[1].toFixed(3)},{' '}
                  {popupIncident.coordinates[0].toFixed(3)}
                </span>
                <span>Missions: {popupIncident.active_missions_count}</span>
              </div>
            </div>
          )}
        </>
      )}

      {/* Live Cursor Coordinate Readout */}
      {hoverCoords && (
        <div className="r360-panel pointer-events-none absolute bottom-2 left-28 z-10 hidden rounded-md px-2 py-0.5 font-mono-data text-[10px] text-[var(--text-secondary)] backdrop-blur-md sm:block">
          {formatCoordinatePair(hoverCoords[1], hoverCoords[0])}
        </div>
      )}

      {/* Visible Basemap Attribution & Non-Analysis Disclaimer */}
      <div className="r360-panel pointer-events-none absolute bottom-2 left-1/2 z-10 hidden max-w-[55%] -translate-x-1/2 truncate rounded-md px-2.5 py-1 text-[10px] text-[var(--text-muted)] backdrop-blur-md sm:block">
        <span className="font-medium text-[var(--text-primary)]">Basemap:</span>{' '}
        {activeBasemap.attribution} · <span>{activeBasemap.notice}</span>
      </div>
    </div>
  );
};

function addStyledMapLayer(
  map: maplibregl.Map,
  lid: string,
  sourceId: string,
  floodOpacity: number,
  onClickFeature: (featureType: string, featureId: string) => void,
  isDark = false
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
            ? isDark
              ? ['match', ['get', 'severity_class'], 'critical', '#FF7A85', 'moderate', '#B8B8FF', '#6866FF']
              : ['match', ['get', 'severity_class'], 'critical', '#8F252D', 'moderate', '#183D2B', '#24563B']
            : isDark
            ? '#6866FF'
            : '#24563B',
        'fill-opacity': lid === 'flood' ? floodOpacity : 0.28,
      },
    });
    map.addLayer({
      id: lineLayer,
      type: 'line',
      source: sourceId,
      paint: {
        'line-color': lid === 'flood' ? (isDark ? '#C9E8FF' : '#FFFFFF') : isDark ? '#B8B8FF' : '#183D2B',
        'line-width': 1.5,
      },
    });
    bindClick(fillLayer);
    return;
  }

  if (lid === 'roads' || lid === 'blocked_roads' || lid === 'rescue_routes' || lid === 'alternate_routes') {
    const lineLayer = `relief360-${lid}-line`;
    const colorMap: Record<string, unknown> = isDark
      ? {
          roads: ['case', ['get', 'flood_exposed'], '#FF7A85', '#9699C2'],
          blocked_roads: '#FF7A85',
          rescue_routes: '#6866FF',
          alternate_routes: '#B8B8FF',
        }
      : {
          roads: ['case', ['get', 'flood_exposed'], '#8F252D', '#A5AAA6'],
          blocked_roads: '#8F252D',
          rescue_routes: '#24563B',
          alternate_routes: '#183D2B',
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
  const circleColors: Record<string, string> = isDark
    ? {
        buildings: '#9699C2',
        affected_buildings: '#FF7A85',
        bridges: '#B8B8FF',
        settlements: '#C9E8FF',
        isolated_settlements: '#FF7A85',
        hospitals: '#C9E8FF',
        schools: '#B8B8FF',
        shelters: '#B9F0D7',
        government: '#B8B8FF',
        critical_infra: '#FF7A85',
        rescue_teams: '#B9F0D7',
      }
    : {
        buildings: '#A5AAA6',
        affected_buildings: '#8F252D',
        bridges: '#202321',
        settlements: '#F5F5F2',
        isolated_settlements: '#8F252D',
        hospitals: '#FFFFFF',
        schools: '#A5AAA6',
        shelters: '#24563B',
        government: '#202321',
        critical_infra: '#8F252D',
        rescue_teams: '#183D2B',
      };
  map.addLayer({
    id: circleLayer,
    type: 'circle',
    source: sourceId,
    paint: {
      'circle-radius': lid === 'isolated_settlements' || lid === 'hospitals' ? 7 : 5.5,
      'circle-color': circleColors[lid] || (isDark ? '#C9E8FF' : '#FFFFFF'),
      'circle-stroke-width': 1.5,
      'circle-stroke-color': isDark ? '#0D0C16' : '#FFFFFF',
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
  onSelectIncident: (detail: NationalIncidentMarkerDetail) => void,
  isDark = false
) {
  map.addLayer({
    id: 'cc-active_disasters-clusters',
    type: 'circle',
    source: sourceId,
    filter: ['has', 'point_count'],
    paint: {
      'circle-color': isDark
        ? ['step', ['get', 'point_count'], '#6866FF', 5, '#5250D6', 15, '#D94854']
        : ['step', ['get', 'point_count'], '#183D2B', 5, '#24563B', 15, '#8F252D'],
      'circle-radius': ['step', ['get', 'point_count'], 16, 5, 21, 15, 26],
      'circle-stroke-width': 2,
      'circle-stroke-color': isDark ? '#C9E8FF' : '#FFFFFF',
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
      'circle-color': isDark
        ? [
            'match',
            ['get', 'severity'],
            'critical',
            '#FF7A85',
            'high',
            '#6866FF',
            'moderate',
            '#B8B8FF',
            'low',
            '#B9F0D7',
            '#9699C2',
          ]
        : [
            'match',
            ['get', 'severity'],
            'critical',
            '#8F252D',
            'high',
            '#183D2B',
            'moderate',
            '#24563B',
            'low',
            '#A5AAA6',
            '#202321',
          ],
      'circle-stroke-width': 2,
      'circle-stroke-color': isDark ? '#C9E8FF' : '#FFFFFF',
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
  onClickAsset: (featureType: string, featureId: string, incidentId?: string) => void,
  isDark = false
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
          'fill-color':
            lid === 'flood_risk'
              ? isDark
                ? '#6866FF'
                : '#24563B'
              : isDark
              ? '#9699C2'
              : '#A5AAA6',
          'fill-opacity': lid === 'flood_risk' ? floodOpacity : 0.06,
        },
      });
    }
    map.addLayer({
      id: lineId,
      type: 'line',
      source: sourceId,
      paint: {
        'line-color':
          lid === 'flood_risk'
            ? isDark
              ? '#C9E8FF'
              : '#FFFFFF'
            : lid === 'admin_boundaries'
            ? isDark
              ? '#B8B8FF'
              : '#24563B'
            : isDark
            ? '#9699C2'
            : '#A5AAA6',
        'line-width': lid === 'admin_boundaries' ? 1.5 : 1.2,
        'line-dasharray': lid === 'flood_risk' ? [1, 0] : [3, 2],
      },
    });
    if (lid === 'flood_risk') bindClick(fillId);
    return;
  }

  const circleColors: Record<string, string> = isDark
    ? {
        cyclone_alerts: '#FF7A85',
        earthquake_activity: '#FF7A85',
        landslide_risk: '#F2C97D',
        fire_incidents: '#FF7A85',
        rescue_locations: '#B9F0D7',
        relief_shelters: '#B9F0D7',
        hospitals: '#C9E8FF',
        population_exposure: '#9699C2',
      }
    : {
        cyclone_alerts: '#8F252D',
        earthquake_activity: '#8F252D',
        landslide_risk: '#202321',
        fire_incidents: '#8F252D',
        rescue_locations: '#183D2B',
        relief_shelters: '#F5F5F2',
        hospitals: '#FFFFFF',
        population_exposure: '#A5AAA6',
      };
  const circleId = `cc-${lid}-circle`;
  map.addLayer({
    id: circleId,
    type: 'circle',
    source: sourceId,
    paint: {
      'circle-radius': lid === 'hospitals' || lid === 'relief_shelters' ? 6 : 7,
      'circle-color': circleColors[lid] || (isDark ? '#C9E8FF' : '#FFFFFF'),
      'circle-stroke-width': 1.5,
      'circle-stroke-color': isDark ? '#0D0C16' : '#080909',
      'circle-opacity': 0.9,
    },
  });
  bindClick(circleId);
}
