import { useEffect, useRef, useState } from 'react';
import maplibregl from 'maplibre-gl';
import { API_BASE } from '../../api/client';
import type { BasemapOption, Incident, MapConfig } from '../../types/relief360';
import {
  OPENFREEMAP_DIRECT_STYLES,
  applyEnglishLabelsToMapInstance,
  enforceEnglishVectorStyle,
  isValidMapStyle,
} from '../../utils/mapLanguage';
import {
  subscribeCopilotMapActions,
  updateMapViewportSnapshot,
} from '../copilot/copilotMapBridge';
import type { Relief360MapProps } from './mapConstants';
import { registerHazardIcons } from './mapLayerBuilders';

interface UseRelief360MapInstancesParams {
  activeBasemap: BasemapOption;
  basemapId: string;
  mapConfig: MapConfig | null;
  commandCenterMode: boolean;
  isGlobe: boolean;
  activeIncident: Incident | null;
  flyToTarget?: Relief360MapProps['flyToTarget'];
  floodOpacity: number;
  compareMode: boolean;
  setVisibleLayers: React.Dispatch<React.SetStateAction<Record<string, boolean>>>;
}

export function useRelief360MapInstances({
  activeBasemap,
  basemapId,
  mapConfig,
  commandCenterMode,
  isGlobe,
  activeIncident,
  flyToTarget,
  floodOpacity,
  compareMode,
  setVisibleLayers,
}: UseRelief360MapInstancesParams) {
  const basemapContainerRef = useRef<HTMLDivElement | null>(null);
  const basemapMapRef = useRef<maplibregl.Map | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);

  const [mapReady, setMapReady] = useState(false);
  const [mapError, setMapError] = useState<string | null>(null);
  const [tileWarning, setTileWarning] = useState<string | null>(null);
  const [hoverCoords, setHoverCoords] = useState<[number, number] | null>(null);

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
                  'background-color': activeBasemap.id === 'osm_dark' ? '#080909' : '#FFFFFF',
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

  // Respond to validated Copilot map actions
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
          [lid]:
            action.layer_visible !== undefined && action.layer_visible !== null
              ? action.layer_visible
              : !prev[lid],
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
  }, [setVisibleLayers]);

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

  return {
    basemapContainerRef,
    containerRef,
    mapRef,
    mapReady,
    mapError,
    tileWarning,
    hoverCoords,
    useRasterDarkFilter,
  };
}
