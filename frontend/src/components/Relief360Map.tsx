import React, { useEffect, useMemo, useRef, useState } from 'react';
import type { Polygon } from 'geojson';
import { apiClient } from '../api/client';
import { useIncident } from '../context/IncidentContext';
import { useTheme } from '../context/ThemeContext';
import type { NationalIncidentMarkerDetail, PlaceSearchResult } from '../types/relief360';
import { MapOverlays } from './map/MapOverlays';
import { MapToolbar } from './map/MapToolbar';
import {
  COMMAND_CENTER_DEFAULT_LAYERS,
  DEFAULT_VISIBLE_LAYERS,
  FALLBACK_BASEMAP,
  FALLBACK_LIGHT_BASEMAP,
  type Relief360MapProps,
  parseIncidentProps,
} from './map/mapConstants';
import { useRelief360MapInstances } from './map/useRelief360MapInstances';
import { useRelief360MapLayers } from './map/useRelief360MapLayers';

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

  const [searchInput, setSearchInput] = useState('');
  const [placeResults, setPlaceResults] = useState<PlaceSearchResult[]>([]);
  const [searchingPlaces, setSearchingPlaces] = useState(false);
  const [searchNotice, setSearchNotice] = useState<string | null>(null);
  const [searchOpen, setSearchOpen] = useState(false);
  const [legendOpen, setLegendOpen] = useState(
    () => commandCenterMode && (typeof window === 'undefined' || window.innerWidth >= 640)
  );
  const [popupIncident, setPopupIncident] = useState<NationalIncidentMarkerDetail | null>(null);

  const [drawMode, setDrawMode] = useState<'none' | 'polygon' | 'rectangle'>('none');
  const [draftPoints, setDraftPoints] = useState<[number, number][]>([]);
  const mapSearchSeqRef = useRef(0);

  const [compareMode, setCompareMode] = useState(false);
  const [splitPct, setSplitPct] = useState(50);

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

  const {
    basemapContainerRef,
    containerRef,
    mapRef,
    mapReady,
    mapError,
    tileWarning,
    hoverCoords,
    useRasterDarkFilter,
  } = useRelief360MapInstances({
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
  });

  const { layerCounts, layerStatus, onSelectIncidentRef, onSelectDetailRef } =
    useRelief360MapLayers({
      mapRef,
      mapReady,
      commandCenterMode,
      nationalMapData,
      searchInput,
      visibleLayers,
      floodOpacity,
      activeIncident,
      inspectFeature,
      drawMode,
      setDrawMode,
      draftPoints,
      setDraftPoints,
      onAoiDrawn,
      setPopupIncident,
      onSelectNationalIncident,
      onSelectIncidentDetail,
    });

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

  const handleSelectSearchIncident = (inc: NationalIncidentMarkerDetail) => {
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
      mapRef.current?.flyTo({ center: inc.coordinates, zoom: 10.5, duration: 500 });
    }
    setSearchOpen(false);
  };

  const handleSelectSearchPlace = (p: PlaceSearchResult) => {
    if (p.bbox && p.bbox.length === 4) {
      mapRef.current?.fitBounds(
        [
          [p.bbox[0], p.bbox[1]],
          [p.bbox[2], p.bbox[3]],
        ],
        { padding: 40, duration: 500, maxZoom: 12 }
      );
    } else {
      mapRef.current?.flyTo({ center: [p.lon, p.lat], zoom: 10.5, duration: 500 });
    }
    setSearchOpen(false);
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

      <MapToolbar
        commandCenterMode={commandCenterMode}
        layerDrawerOpen={layerDrawerOpen}
        setLayerDrawerOpen={setLayerDrawerOpen}
        basemapId={basemapId}
        setBasemapId={setBasemapId}
        mapConfig={mapConfig}
        activeBasemap={activeBasemap}
        isGlobe={isGlobe}
        setIsGlobe={setIsGlobe}
        terrainEnabled={terrainEnabled}
        setTerrainEnabled={setTerrainEnabled}
        handleFlyIndia={handleFlyIndia}
        activeIncident={activeIncident}
        handleFlyIncident={handleFlyIncident}
        legendOpen={legendOpen}
        setLegendOpen={setLegendOpen}
        onRefreshMap={onRefreshMap}
        mapLoading={mapLoading}
        searchInput={searchInput}
        setSearchInput={setSearchInput}
        searchOpen={searchOpen}
        setSearchOpen={setSearchOpen}
        placeResults={placeResults}
        setPlaceResults={setPlaceResults}
        searchingPlaces={searchingPlaces}
        searchNotice={searchNotice}
        matchingIncidents={matchingIncidents}
        handlePlaceSearch={handlePlaceSearch}
        onSelectSearchIncident={handleSelectSearchIncident}
        onSelectSearchPlace={handleSelectSearchPlace}
        allowAoiDraw={allowAoiDraw}
        drawMode={drawMode}
        setDrawMode={setDrawMode}
        draftPoints={draftPoints}
        setDraftPoints={setDraftPoints}
        handleFinishPolygon={handleFinishPolygon}
        allowCompare={allowCompare}
        compareMode={compareMode}
        setCompareMode={setCompareMode}
        tileWarning={tileWarning}
        mapError={mapError}
        visibleLayers={visibleLayers}
        setVisibleLayers={setVisibleLayers}
        layerCounts={layerCounts}
        layerStatus={layerStatus}
        floodOpacity={floodOpacity}
        setFloodOpacity={setFloodOpacity}
        nationalMapData={nationalMapData}
      />

      <MapOverlays
        compareMode={compareMode}
        splitPct={splitPct}
        setSplitPct={setSplitPct}
        mapError={mapError}
        terrainEnabled={terrainEnabled}
        mapConfig={mapConfig}
        commandCenterMode={commandCenterMode}
        legendOpen={legendOpen}
        setLegendOpen={setLegendOpen}
        nationalMapData={nationalMapData}
        popupIncident={popupIncident}
        setPopupIncident={setPopupIncident}
        hoverCoords={hoverCoords}
        activeBasemap={activeBasemap}
      />
    </div>
  );
};
