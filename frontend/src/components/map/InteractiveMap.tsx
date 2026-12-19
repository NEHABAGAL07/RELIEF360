import React, { useEffect, useRef, useState } from 'react';
import {
  MapContainer,
  TileLayer,
  useMap,
  useMapEvents,
} from 'react-leaflet';
import L from 'leaflet';
import { AlertTriangle, Crosshair, Globe, X } from 'lucide-react';
import type {
  AffectedAreaPolygon,
  Bridge,
  FloodPolygon,
  InfrastructureAsset,
  LayerVisibility,
  LocationAssessment,
  MapDisasterEvent,
  NationalPolygonFeature,
  Relief360MapProps,
  RescueTeam,
  RoadSegment,
  Route,
  Settlement,
} from '../../types/mapTypes';
import type {
  NationalIncidentMarkerDetail,
  PlaceSearchResult,
} from '../../types/relief360';
import { getBasemapDefinition, normalizeBasemapId } from '../../services/basemapConfig';
import {
  subscribeCopilotMapActions,
  updateMapViewportSnapshot,
} from '../copilot/copilotMapBridge';
import { InspectPinMarker } from './InspectPinMarker';
import { MapOverlayLayers } from './MapOverlayLayers';
import { InteractiveMapChrome } from './InteractiveMapChrome';
import { MapScaleAndNorthHud } from './AffectedAreaLayers';

export interface InteractiveMapProps {
  floodPolygons: FloodPolygon[];
  affectedAreas?: AffectedAreaPolygon[];
  settlements: Settlement[];
  bridges: Bridge[];
  roads: RoadSegment[];
  teams: RescueTeam[];
  routes: Route[];
  assets: InfrastructureAsset[];
  floodPathCoordinates?: number[][];
  layers: LayerVisibility;
  setLayers?: React.Dispatch<React.SetStateAction<LayerVisibility>>;
  onSelectItem: (item: { type: string; data: unknown }) => void;
  center?: [number, number];
  zoom?: number;
  activeIncident?: MapDisasterEvent | null;
  flyToTarget?: Relief360MapProps['flyToTarget'];
  inspectedPoint?: { lat: number; lng: number; label?: string } | null;
  setInspectedPoint?: (point: { lat: number; lng: number; label: string } | null) => void;
  currentAssessment?: LocationAssessment | null;
  onMapClick?: (lat: number, lng: number) => void;
  onMapDoubleClick?: (lat: number, lng: number) => void;
  isInspectMode?: boolean;
  onToggleInspectMode?: () => void;
  nationalIncidents?: NationalIncidentMarkerDetail[];
  nationalPolygons?: NationalPolygonFeature[];
  onSelectNationalIncident?: (detail: NationalIncidentMarkerDetail) => void;
  commandCenterMode?: boolean;
  hasSelectedIncident?: boolean;
  onReturnToOverview?: () => void;
  mapLoading?: boolean;
  onRefreshMap?: () => void;
  searchInput?: string;
  setSearchInput?: (val: string) => void;
  onSearchSubmit?: (e: React.FormEvent) => void;
  searchOpen?: boolean;
  setSearchOpen?: (open: boolean) => void;
  placeResults?: PlaceSearchResult[];
  matchingIncidents?: NationalIncidentMarkerDetail[];
  searchingPlaces?: boolean;
  searchNotice?: string | null;
  onSelectSearchIncident?: (inc: NationalIncidentMarkerDetail) => void;
  onSelectSearchPlace?: (p: PlaceSearchResult) => void;
  allowAoiDraw?: boolean;
  drawMode?: 'none' | 'polygon' | 'rectangle';
  onSetDrawMode?: (mode: 'none' | 'polygon' | 'rectangle') => void;
  aoiDraftPoints?: [number, number][];
  onFinishPolygon?: () => void;
  allowCompare?: boolean;
  compareMode?: boolean;
  onToggleCompare?: () => void;
  splitPct?: number;
  setSplitPct?: (pct: number) => void;
}

const COPILOT_LAYER_KEY_MAP: Record<string, keyof LayerVisibility> = {
  flood: 'floodExtent',
  flood_risk: 'floodExtent',
  floodExtent: 'floodExtent',
  floodSeverity: 'floodSeverity',
  settlements: 'settlements',
  isolated_settlements: 'isolatedOnly',
  isolatedOnly: 'isolatedOnly',
  roads: 'roads',
  blocked_roads: 'blockedRoads',
  blockedRoads: 'blockedRoads',
  bridges: 'bridges',
  buildings: 'buildings',
  affected_buildings: 'buildings',
  hospitals: 'hospitals',
  shelters: 'shelters',
  relief_shelters: 'shelters',
  rescue_teams: 'rescueTeams',
  rescue_locations: 'rescueTeams',
  rescueTeams: 'rescueTeams',
  rescue_routes: 'routes',
  routes: 'routes',
  alternate_routes: 'alternateRoutes',
  alternateRoutes: 'alternateRoutes',
  vulnerability: 'floodPath',
  floodPath: 'floodPath',
  admin_boundaries: 'stateBoundaries',
  stateBoundaries: 'stateBoundaries',
  satellite_footprints: 'satellite',
  satellite: 'satellite',
  elevationContours: 'elevationContours',
};

const MapController: React.FC<{
  center: [number, number];
  zoom?: number;
  jumpSeq?: number;
  activeIncidentId?: string | number;
  commandCenterMode?: boolean;
  flyToTarget?: Relief360MapProps['flyToTarget'];
  setLayers?: React.Dispatch<React.SetStateAction<LayerVisibility>>;
}> = ({ center, zoom, jumpSeq = 0, activeIncidentId, commandCenterMode = false, flyToTarget, setLayers }) => {
  const map = useMap();
  const prevIncidentRef = useRef<string | number | undefined>(undefined);
  const prevViewRef = useRef<{ lat: number; lon: number; zoom: number; jumpSeq: number } | null>(null);

  useEffect(() => {
    const targetZoom = zoom ?? 5;
    const prev = prevViewRef.current;

    if (!prev) {
      prevViewRef.current = { lat: center[0], lon: center[1], zoom: targetZoom, jumpSeq };
      if (!commandCenterMode && activeIncidentId !== undefined) {
        prevIncidentRef.current = activeIncidentId;
      }
      if (typeof map.setView === 'function') {
        map.setView(center, targetZoom, { animate: false });
      }
      return;
    }

    const jumped = prev.jumpSeq !== jumpSeq;
    const viewChanged =
      jumped ||
      Math.abs(prev.lat - center[0]) > 0.0001 ||
      Math.abs(prev.lon - center[1]) > 0.0001 ||
      prev.zoom !== targetZoom;

    if (!viewChanged) return;
    prevViewRef.current = { lat: center[0], lon: center[1], zoom: targetZoom, jumpSeq };

    if (!jumped && !commandCenterMode && activeIncidentId !== undefined && prevIncidentRef.current !== activeIncidentId) {
      prevIncidentRef.current = activeIncidentId;
      if (typeof map.flyTo === 'function') {
        map.flyTo(center, zoom || 11, { duration: 1.2 });
      }
      return;
    }

    if (typeof map.setView === 'function') {
      map.setView(center, targetZoom, { animate: true });
    } else if (typeof map.flyTo === 'function') {
      map.flyTo(center, targetZoom, { duration: 0.8 });
    } else if (typeof map.panTo === 'function') {
      map.panTo(center);
    }
  }, [center, zoom, jumpSeq, activeIncidentId, commandCenterMode, map]);

  useEffect(() => {
    if (!flyToTarget) return;
    if (flyToTarget.bbox && flyToTarget.bbox.length === 4 && typeof map.fitBounds === 'function') {
      const [minLon, minLat, maxLon, maxLat] = flyToTarget.bbox;
      map.fitBounds(
        [
          [minLat, minLon],
          [maxLat, maxLon],
        ],
        { padding: [48, 48], maxZoom: 13 }
      );
    } else if (flyToTarget.center && flyToTarget.center.length === 2 && typeof map.flyTo === 'function') {
      map.flyTo([flyToTarget.center[1], flyToTarget.center[0]], flyToTarget.zoom || 10.5, {
        duration: 0.9,
      });
    }
  }, [flyToTarget, map]);

  useEffect(() => {
    if (!setLayers) return;
    return subscribeCopilotMapActions((action) => {
      if (action.action_type === 'focus_location') {
        if (action.bbox && action.bbox.length === 4 && typeof map.fitBounds === 'function') {
          const [minLon, minLat, maxLon, maxLat] = action.bbox;
          map.fitBounds(
            [
              [minLat, minLon],
              [maxLat, maxLon],
            ],
            { padding: [48, 48], maxZoom: 13 }
          );
        } else if (action.center && action.center.length === 2 && typeof map.flyTo === 'function') {
          map.flyTo([action.center[1], action.center[0]], action.zoom || 10.5, {
            duration: 0.75,
          });
        }
      } else if (action.action_type === 'toggle_layer' && action.layer_id) {
        const mappedKey = COPILOT_LAYER_KEY_MAP[action.layer_id];
        if (mappedKey && mappedKey !== 'basemap') {
          setLayers((prev) => ({
            ...prev,
            [mappedKey]:
              action.layer_visible !== undefined && action.layer_visible !== null
                ? Boolean(action.layer_visible)
                : !prev[mappedKey],
          }));
        }
      } else if (action.action_type === 'show_rescue_route') {
        setLayers((prev) => ({
          ...prev,
          routes: true,
          alternateRoutes: true,
          rescueTeams: true,
        }));
        if (action.center && action.center.length === 2 && typeof map.flyTo === 'function') {
          map.flyTo([action.center[1], action.center[0]], action.zoom || 11.5, {
            duration: 0.75,
          });
        }
      }
    });
  }, [map, setLayers]);

  useEffect(() => {
    if (typeof map.getBounds !== 'function') return;
    const syncBounds = () => {
      try {
        const b = map.getBounds();
        if (!b || typeof b.getWest !== 'function') return;
        updateMapViewportSnapshot({
          map_bounds: {
            min_lon: Number(b.getWest().toFixed(4)),
            min_lat: Number(b.getSouth().toFixed(4)),
            max_lon: Number(b.getEast().toFixed(4)),
            max_lat: Number(b.getNorth().toFixed(4)),
          },
        });
      } catch {
        // Ignore transient map init state
      }
    };
    map.on('moveend', syncBounds);
    syncBounds();

    let ro: ResizeObserver | null = null;
    let rafId: number | null = null;
    const container = typeof map.getContainer === 'function' ? map.getContainer() : null;
    if (typeof ResizeObserver !== 'undefined' && container) {
      ro = new ResizeObserver(() => {
        if (typeof map.invalidateSize === 'function') {
          map.invalidateSize({ animate: false });
          if (typeof requestAnimationFrame === 'function') {
            if (rafId !== null) cancelAnimationFrame(rafId);
            rafId = requestAnimationFrame(() => {
              map.invalidateSize({ animate: false });
            });
          }
        }
      });
      ro.observe(container);
    }

    return () => {
      map.off('moveend', syncBounds);
      if (rafId !== null && typeof cancelAnimationFrame === 'function') {
        cancelAnimationFrame(rafId);
      }
      ro?.disconnect();
    };
  }, [map]);

  return null;
};

const MapEventsHandler: React.FC<{
  onMapDoubleClick?: (lat: number, lng: number) => void;
  onMapClick?: (lat: number, lng: number) => void;
  isInspectMode?: boolean;
  drawMode?: 'none' | 'polygon' | 'rectangle';
}> = ({ onMapDoubleClick, onMapClick, isInspectMode, drawMode = 'none' }) => {
  useMapEvents({
    dblclick(e) {
      if (drawMode !== 'none') return;
      L.DomEvent.stopPropagation(e.originalEvent);
      if (onMapDoubleClick) {
        onMapDoubleClick(e.latlng.lat, e.latlng.lng);
      } else if (onMapClick) {
        onMapClick(e.latlng.lat, e.latlng.lng);
      }
    },
    click(e) {
      if ((isInspectMode || drawMode !== 'none') && onMapClick) {
        onMapClick(e.latlng.lat, e.latlng.lng);
      }
    },
  });
  return null;
};

const CustomZoomControls: React.FC<{
  onRecenter: () => void;
  onJumpIndia: () => void;
}> = ({ onRecenter, onJumpIndia }) => {
  const map = useMap();

  return (
    <div className="absolute bottom-16 right-4 z-[1000] flex flex-col space-y-2 select-none">
      <div className="flex flex-col space-y-1.5">
        <button
          type="button"
          onClick={onRecenter}
          className="w-10 h-10 rounded-lg bg-white/95 hover:bg-white text-slate-700 hover:text-[#1a73e8] shadow-[0_1px_4px_rgba(0,0,0,0.3)] border border-slate-200/80 flex items-center justify-center transition-all cursor-pointer active:scale-95 group"
          title="Re-center on Operational Incident Theater"
          aria-label="Re-center"
        >
          <Crosshair className="w-5 h-5 text-slate-600 group-hover:text-[#1a73e8] transition-colors" />
        </button>

        <button
          type="button"
          onClick={onJumpIndia}
          className="w-10 h-10 rounded-lg bg-white/95 hover:bg-white text-slate-700 hover:text-[#1a73e8] shadow-[0_1px_4px_rgba(0,0,0,0.3)] border border-slate-200/80 flex items-center justify-center transition-all cursor-pointer active:scale-95 group"
          title="Overview: National Boundary"
          aria-label="National overview"
        >
          <Globe className="w-5 h-5 text-slate-600 group-hover:text-[#1a73e8] transition-colors" />
        </button>
      </div>

      <div className="flex flex-col rounded-lg bg-white/95 shadow-[0_1px_4px_rgba(0,0,0,0.3)] border border-slate-200/80 overflow-hidden">
        <button
          type="button"
          onClick={() => map.zoomIn()}
          className="w-10 h-10 hover:bg-[#f1f3f4] text-slate-700 hover:text-[#1a73e8] font-normal text-2xl flex items-center justify-center transition-colors cursor-pointer active:bg-slate-200 leading-none pb-0.5"
          title="Zoom in"
          aria-label="Zoom in"
        >
          +
        </button>
        <div className="h-px bg-slate-200 w-full" />
        <button
          type="button"
          onClick={() => map.zoomOut()}
          className="w-10 h-10 hover:bg-[#f1f3f4] text-slate-700 hover:text-[#1a73e8] font-normal text-2xl flex items-center justify-center transition-colors cursor-pointer active:bg-slate-200 leading-none pb-1"
          title="Zoom out"
          aria-label="Zoom out"
        >
          −
        </button>
      </div>
    </div>
  );
};

export const InteractiveMap: React.FC<InteractiveMapProps> = ({
  floodPolygons,
  affectedAreas = [],
  settlements,
  bridges,
  roads,
  teams,
  routes,
  assets,
  floodPathCoordinates,
  layers,
  setLayers,
  onSelectItem,
  center = [22.5937, 78.9629],
  zoom = 5,
  activeIncident,
  flyToTarget,
  inspectedPoint,
  setInspectedPoint,
  currentAssessment,
  onMapClick,
  onMapDoubleClick,
  isInspectMode = false,
  onToggleInspectMode,
  nationalIncidents = [],
  nationalPolygons = [],
  onSelectNationalIncident,
  commandCenterMode = false,
  hasSelectedIncident = false,
  onReturnToOverview,
  mapLoading = false,
  onRefreshMap,
  searchInput,
  setSearchInput,
  onSearchSubmit,
  searchOpen,
  setSearchOpen,
  placeResults,
  matchingIncidents,
  searchingPlaces,
  searchNotice,
  onSelectSearchIncident,
  onSelectSearchPlace,
  allowAoiDraw,
  drawMode = 'none',
  onSetDrawMode,
  aoiDraftPoints = [],
  onFinishPolygon,
  allowCompare,
  compareMode = false,
  onToggleCompare,
  splitPct = 50,
  setSplitPct,
}) => {
  const [mapCenter, setMapCenter] = useState<[number, number]>(center);
  const [mapZoom, setMapZoom] = useState<number>(zoom);
  const [jumpSeq, setJumpSeq] = useState(0);
  const requestedBasemap = normalizeBasemapId(layers.basemap);
  const [renderedBasemap, setRenderedBasemap] = useState<'satellite' | 'terrain' | 'dark'>(
    requestedBasemap
  );
  const [pendingBasemap, setPendingBasemap] = useState<'satellite' | 'terrain' | 'dark' | null>(null);
  const lastWorkingBasemapRef = useRef<'satellite' | 'terrain' | 'dark'>(requestedBasemap);
  const [isBasemapLoading, setIsBasemapLoading] = useState(false);
  const [basemapError, setBasemapError] = useState<string | null>(null);

  const initialTilesLoadedRef = useRef<boolean>(true);
  const failedTilesCountRef = useRef<number>(0);
  const transitionTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Sync active visible layers snapshot to Sarthi Copilot bridge
  useEffect(() => {
    const activeLayerIds = Object.entries(layers)
      .filter(([k, on]) => k !== 'basemap' && Boolean(on))
      .map(([id]) => id);
    updateMapViewportSnapshot({ active_layers: activeLayerIds });
  }, [layers]);

  // Multi-stage safe basemap transitions
  useEffect(() => {
    const target = normalizeBasemapId(layers.basemap);
    if (target === renderedBasemap) {
      setPendingBasemap(null);
      setIsBasemapLoading(false);
      return;
    }

    setPendingBasemap(target);
    setIsBasemapLoading(true);
    setBasemapError(null);
    initialTilesLoadedRef.current = false;
    failedTilesCountRef.current = 0;

    if (transitionTimeoutRef.current) clearTimeout(transitionTimeoutRef.current);
    transitionTimeoutRef.current = setTimeout(() => {
      if (!initialTilesLoadedRef.current) {
        const failedDef = getBasemapDefinition(target);
        const fallbackDef = getBasemapDefinition(lastWorkingBasemapRef.current);
        setIsBasemapLoading(false);
        setPendingBasemap(null);
        setBasemapError(`Could not load ${failedDef.label} tiles. Retaining ${fallbackDef.label}.`);
        if (setLayers) {
          setLayers((prev) => ({ ...prev, basemap: lastWorkingBasemapRef.current }));
        }
      }
    }, 8000);

    return () => {
      if (transitionTimeoutRef.current) clearTimeout(transitionTimeoutRef.current);
    };
  }, [layers.basemap, renderedBasemap, setLayers]);

  const handlePendingTileLoad = () => {
    initialTilesLoadedRef.current = true;
    failedTilesCountRef.current = 0;
  };

  const handlePendingLayerLoad = (styleId: 'satellite' | 'terrain' | 'dark') => {
    if (transitionTimeoutRef.current) clearTimeout(transitionTimeoutRef.current);
    initialTilesLoadedRef.current = true;
    setRenderedBasemap(styleId);
    lastWorkingBasemapRef.current = styleId;
    setPendingBasemap(null);
    setIsBasemapLoading(false);
    setBasemapError(null);
  };

  const handlePendingTileError = (styleId: 'satellite' | 'terrain' | 'dark') => {
    if (!initialTilesLoadedRef.current) {
      failedTilesCountRef.current += 1;
      if (failedTilesCountRef.current >= 6) {
        if (transitionTimeoutRef.current) clearTimeout(transitionTimeoutRef.current);
        const failedDef = getBasemapDefinition(styleId);
        const fallbackDef = getBasemapDefinition(lastWorkingBasemapRef.current);
        setIsBasemapLoading(false);
        setPendingBasemap(null);
        setBasemapError(`Persistent tile error for ${failedDef.label}. Retaining ${fallbackDef.label}.`);
        if (setLayers) {
          setLayers((prev) => ({ ...prev, basemap: lastWorkingBasemapRef.current }));
        }
      }
    }
  };

  const handleRetryPending = (styleId: 'satellite' | 'terrain' | 'dark') => {
    setBasemapError(null);
    if (setLayers) {
      setLayers((prev) => ({ ...prev, basemap: styleId }));
    }
  };

  useEffect(() => {
    if (inspectedPoint) {
      setMapCenter([inspectedPoint.lat, inspectedPoint.lng]);
      setMapZoom(13);
    } else if (!commandCenterMode && activeIncident) {
      setMapCenter([activeIncident.center_lat, activeIncident.center_lon]);
      setMapZoom(11);
    } else {
      setMapCenter([center[0], center[1]]);
      setMapZoom(zoom);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [commandCenterMode, activeIncident?.id, activeIncident?.center_lat, activeIncident?.center_lon, inspectedPoint, center[0], center[1], zoom]);

  const handleJumpToTheater = (targetCenter: [number, number], targetZoom: number = 11) => {
    setMapCenter([targetCenter[0], targetCenter[1]]);
    setMapZoom(targetZoom);
    setJumpSeq((s) => s + 1);
  };

  return (
    <div
      data-testid="resqx-map-canvas"
      className={`relative isolate w-full h-full min-w-0 min-h-0 overflow-hidden ${isInspectMode || drawMode !== 'none' ? 'cursor-crosshair' : ''
        }`}
    >
      {/* Basemap Loading Status Indicator */}
      {isBasemapLoading && pendingBasemap && (
        <div className="absolute top-14 left-1/2 -translate-x-1/2 z-[1000] flex items-center space-x-2 bg-[#090e1a]/95 backdrop-blur-md px-3.5 py-1.5 rounded-full border border-cyan-500/60 shadow-2xl text-xs font-mono select-none animate-fadeIn">
          <span className="w-3.5 h-3.5 border-2 border-cyan-400 border-t-transparent rounded-full animate-spin" />
          <span className="text-cyan-300 font-bold uppercase tracking-wider">
            Loading {getBasemapDefinition(pendingBasemap).label}...
          </span>
        </div>
      )}

      {/* Basemap Error Toast with Non-Blocking Dismiss & Retry */}
      {basemapError && (
        <div className="absolute top-14 left-1/2 -translate-x-1/2 z-[1000] flex items-center space-x-2.5 bg-red-950/95 backdrop-blur-md px-3.5 py-1.5 rounded-xl border border-red-500/70 shadow-2xl text-xs font-mono select-none animate-fadeIn">
          <AlertTriangle className="w-3.5 h-3.5 text-red-400 shrink-0" />
          <span className="text-red-200 text-[11px]">{basemapError}</span>
          <button
            type="button"
            onClick={() => handleRetryPending(normalizeBasemapId(layers.basemap))}
            className="px-2 py-0.5 rounded bg-red-900 hover:bg-red-800 text-red-100 text-[10px] font-bold border border-red-700 cursor-pointer ml-1"
          >
            Retry
          </button>
          <button
            type="button"
            onClick={() => setBasemapError(null)}
            className="p-0.5 text-slate-400 hover:text-white cursor-pointer ml-1"
            title="Dismiss"
          >
            <X className="w-3 h-3" />
          </button>
        </div>
      )}

      {/* Before/After Swipe Comparison Overlay */}
      {compareMode && (
        <div className="pointer-events-none absolute inset-0 z-[950] flex">
          <div
            style={{ width: `${splitPct}%` }}
            className="relative h-full border-r-2 border-cyan-400 bg-[#080909]/35 backdrop-grayscale-[0.4]"
          >
            <span className="absolute top-20 left-4 rounded-md bg-[#0e1629]/90 px-2 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-slate-100 border border-cyan-500/40">
              Pre-Event Baseline (No Flood Mask)
            </span>
          </div>
          <div className="relative flex-1">
            <span className="absolute top-20 right-14 rounded-md bg-[#0e1629]/90 px-2 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-cyan-300 border border-cyan-500/40">
              Post-Event Flood Extent
            </span>
          </div>
          {setSplitPct && (
            <div className="pointer-events-auto absolute bottom-12 left-1/2 -translate-x-1/2 flex items-center gap-2 rounded-lg bg-[#0e1629]/95 border border-cyan-500/40 px-3 py-1.5 text-[11px] font-mono shadow-xl">
              <span className="text-slate-300">Swipe:</span>
              <input
                type="range"
                min={10}
                max={90}
                value={splitPct}
                onChange={(e) => setSplitPct(Number(e.target.value))}
                aria-label="Before and after comparison swipe"
                className="w-36 accent-cyan-400"
              />
              <span className="text-cyan-300">{splitPct}%</span>
            </div>
          )}
        </div>
      )}

      <InteractiveMapChrome
        layers={layers}
        setLayers={setLayers || (() => { })}
        mapCenter={mapCenter}
        activeIncident={activeIncident}
        onJumpToTheater={handleJumpToTheater}
        onReturnToOverview={onReturnToOverview}
        isInspectMode={isInspectMode}
        onToggleInspectMode={onToggleInspectMode}
        commandCenterMode={commandCenterMode}
        mapLoading={mapLoading}
        onRefreshMap={onRefreshMap}
        searchInput={searchInput}
        setSearchInput={setSearchInput}
        onSearchSubmit={onSearchSubmit}
        searchOpen={searchOpen}
        setSearchOpen={setSearchOpen}
        placeResults={placeResults}
        matchingIncidents={matchingIncidents}
        searchingPlaces={searchingPlaces}
        searchNotice={searchNotice}
        onSelectSearchIncident={onSelectSearchIncident}
        onSelectSearchPlace={onSelectSearchPlace}
        allowAoiDraw={allowAoiDraw}
        drawMode={drawMode}
        onSetDrawMode={onSetDrawMode}
        draftCount={aoiDraftPoints.length}
        onFinishPolygon={onFinishPolygon}
        allowCompare={allowCompare}
        compareMode={compareMode}
        onToggleCompare={onToggleCompare}
      />

      {/* Main Leaflet Map Container */}
      <MapContainer
        center={mapCenter}
        zoom={mapZoom}
        attributionControl={false}
        className="w-full h-full min-w-0 min-h-0 bg-[#070b14] z-0"
        zoomControl={false}
        doubleClickZoom={false}
      >
        <MapController
          center={mapCenter}
          zoom={mapZoom}
          jumpSeq={jumpSeq}
          activeIncidentId={activeIncident?.id}
          commandCenterMode={commandCenterMode}
          flyToTarget={flyToTarget}
          setLayers={setLayers}
        />
        <MapEventsHandler
          onMapDoubleClick={onMapDoubleClick}
          onMapClick={onMapClick}
          isInspectMode={isInspectMode}
          drawMode={drawMode}
        />
        <CustomZoomControls
          onRecenter={() => {
            if (activeIncident) {
              handleJumpToTheater([activeIncident.center_lat, activeIncident.center_lon], commandCenterMode ? 10 : 11);
            } else {
              handleJumpToTheater(center, zoom);
            }
          }}
          onJumpIndia={() => {
            handleJumpToTheater([22.5937, 78.9629], 5);
            onReturnToOverview?.();
          }}
        />

        {/* Confirmed Rendered Base Layer */}
        {getBasemapDefinition(renderedBasemap).layers.map((layerDef, idx) => (
          <TileLayer
            key={`rendered-${renderedBasemap}-${idx}-${layerDef.url}`}
            url={layerDef.url}
            {...layerDef.options}
          />
        ))}

        {/* Pending Style Layer */}
        {pendingBasemap &&
          pendingBasemap !== renderedBasemap &&
          getBasemapDefinition(pendingBasemap).layers.map((layerDef, idx) => (
            <TileLayer
              key={`pending-${pendingBasemap}-${idx}-${layerDef.url}`}
              url={layerDef.url}
              {...layerDef.options}
              zIndex={idx === 0 ? 150 : 260}
              eventHandlers={{
                tileload: () => {
                  if (idx === 0) handlePendingTileLoad();
                },
                load: () => {
                  if (idx === 0) handlePendingLayerLoad(pendingBasemap);
                },
                tileerror: () => {
                  if (idx === 0) handlePendingTileError(pendingBasemap);
                },
              }}
            />
          ))}

        <MapOverlayLayers
          layers={layers}
          hasSelectedIncident={hasSelectedIncident}
          activeIncident={activeIncident}
          floodPolygons={floodPolygons}
          affectedAreas={affectedAreas}
          floodPathCoordinates={floodPathCoordinates}
          roads={roads}
          routes={routes}
          bridges={bridges}
          settlements={settlements}
          teams={teams}
          assets={assets}
          nationalIncidents={nationalIncidents}
          nationalPolygons={nationalPolygons}
          aoiDraftPoints={aoiDraftPoints}
          onSelectItem={onSelectItem}
          onSelectNationalIncident={onSelectNationalIncident}
        />

        <MapScaleAndNorthHud />

        {inspectedPoint && (
          <InspectPinMarker
            point={inspectedPoint}
            assessment={currentAssessment}
            onClear={setInspectedPoint ? () => setInspectedPoint(null) : undefined}
          />
        )}
      </MapContainer>
    </div>
  );
};
