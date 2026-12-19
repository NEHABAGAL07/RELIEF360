import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { Polygon } from 'geojson';
import { apiClient } from '../api/client';
import { useIncident } from '../context/IncidentContext';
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
} from '../types/mapTypes';
import type {
  GeoJSONLayerResponse,
  NationalIncidentMarkerDetail,
  PlaceSearchResult,
} from '../types/relief360';
import { InteractiveMap } from './map/InteractiveMap';
import { DEFAULT_TACTICAL_LAYERS } from './map/MapLayersPanel';
import {
  adaptAffectedAreaFeatures,
  adaptAssetFeatures,
  adaptFloodFeatures,
  adaptNationalPolygonLayer,
  adaptSettlementFeatures,
  adaptTeamFeatures,
  buildLocalLocationAssessment,
  extractIncidentFeatureCollections,
  parseIncidentProps,
} from './map/relief360MapAdapters';

export type { Relief360MapProps };

const DEFAULT_INDIA_CENTER: [number, number] = [22.5937, 78.9629];

export const Relief360Map: React.FC<Relief360MapProps> = ({
  heightClass = 'h-full',
  allowAoiDraw = false,
  allowCompare = false,
  onAoiDrawn,
  flyToTarget,
  commandCenterMode = false,
  hasSelectedIncident,
  nationalMapData = null,
  mapLoading = false,
  onRefreshMap,
  onSelectNationalIncident,
  onSelectIncidentDetail,
  onReturnToOverview,
}) => {
  const { activeIncident, inspectFeature } = useIncident();
  const isIncidentSelected =
    hasSelectedIncident !== undefined
      ? hasSelectedIncident
      : commandCenterMode
      ? false
      : Boolean(activeIncident);

  const [layers, setLayers] = useState<LayerVisibility>(DEFAULT_TACTICAL_LAYERS);
  const [incidentLayers, setIncidentLayers] = useState<Record<string, GeoJSONLayerResponse>>({});

  // Inspect Pin State
  const [isInspectMode, setIsInspectMode] = useState(false);
  const [inspectedPoint, setInspectedPoint] = useState<{
    lat: number;
    lng: number;
    label: string;
  } | null>(null);
  const [currentAssessment, setCurrentAssessment] = useState<LocationAssessment | null>(null);

  // AOI Draw & Compare State
  const [drawMode, setDrawMode] = useState<'none' | 'polygon' | 'rectangle'>('none');
  const [aoiDraftPoints, setAoiDraftPoints] = useState<[number, number][]>([]);
  const [compareMode, setCompareMode] = useState(false);
  const [splitPct, setSplitPct] = useState(50);

  // Search State (Command Center Mode)
  const [searchInput, setSearchInput] = useState('');
  const [searchOpen, setSearchOpen] = useState(false);
  const [placeResults, setPlaceResults] = useState<PlaceSearchResult[]>([]);
  const [searchingPlaces, setSearchingPlaces] = useState(false);
  const [searchNotice, setSearchNotice] = useState<string | null>(null);
  const [internalFlyTarget, setInternalFlyTarget] = useState<Relief360MapProps['flyToTarget']>(null);
  const searchSeqRef = useRef(0);

  // Fetch focused incident GeoJSON overlays from RELIEF360 backend only when a specific incident is selected
  useEffect(() => {
    if (!isIncidentSelected || !activeIncident?.id) {
      setIncidentLayers({});
      return;
    }

    let cancelled = false;
    const requestedLayerKeys: string[] = [];
    if (layers.floodExtent) {
      requestedLayerKeys.push('flood', 'affected_area');
    }
    if (layers.roads) requestedLayerKeys.push('roads');
    if (layers.blockedRoads) requestedLayerKeys.push('blocked_roads');
    if (layers.bridges) requestedLayerKeys.push('bridges');
    if (layers.settlements) requestedLayerKeys.push('settlements');
    if (layers.isolatedOnly) requestedLayerKeys.push('isolated_settlements');
    if (layers.hospitals) requestedLayerKeys.push('hospitals');
    if (layers.shelters) requestedLayerKeys.push('shelters');
    if (layers.buildings) requestedLayerKeys.push('affected_buildings', 'buildings');
    if (layers.rescueTeams) requestedLayerKeys.push('rescue_teams');
    if (layers.routes) requestedLayerKeys.push('rescue_routes');
    if (layers.alternateRoutes) requestedLayerKeys.push('alternate_routes');

    const loadAll = async () => {
      const entries = await Promise.all(
        requestedLayerKeys.map(async (lid) => {
          try {
            const fc = await apiClient.getLayer(activeIncident.id, lid);
            return [lid, fc] as const;
          } catch {
            return null;
          }
        })
      );
      if (cancelled) return;
      const next: Record<string, GeoJSONLayerResponse> = {};
      for (const entry of entries) {
        if (entry) next[entry[0]] = entry[1];
      }
      setIncidentLayers(next);
    };

    void loadAll();
    return () => {
      cancelled = true;
    };
  }, [
    activeIncident?.id,
    isIncidentSelected,
    layers.floodExtent,
    layers.roads,
    layers.blockedRoads,
    layers.bridges,
    layers.settlements,
    layers.isolatedOnly,
    layers.hospitals,
    layers.shelters,
    layers.buildings,
    layers.rescueTeams,
    layers.routes,
    layers.alternateRoutes,
  ]);

  // Adapt either national Command Center layers or focused incident layers to RESQ-X-1 InteractiveMap props
  const adapted = useMemo(() => {
    if (commandCenterMode && nationalMapData) {
      const l = nationalMapData.layers || {};
      const q = searchInput.trim().toLowerCase();
      const rawIncidents = (l.active_disasters?.features || []).map((f) =>
        parseIncidentProps((f.properties || {}) as Record<string, unknown>)
      );
      const nationalIncidents = q
        ? rawIncidents.filter((d) =>
            `${d.name} ${d.location} ${d.state || ''} ${d.district || ''} ${d.hazard_type}`
              .toLowerCase()
              .includes(q)
          )
        : rawIncidents;

      // In India Overview (no specific incident selected), keep the map completely clean except clickable incident pins
      if (!isIncidentSelected) {
        return {
          floodPolygons: [] as FloodPolygon[],
          affectedAreas: [] as AffectedAreaPolygon[],
          settlements: [] as Settlement[],
          bridges: [] as Bridge[],
          roads: [] as RoadSegment[],
          teams: [] as RescueTeam[],
          routes: [] as Route[],
          assets: [] as InfrastructureAsset[],
          nationalIncidents,
          nationalPolygons: [] as NationalPolygonFeature[],
        };
      }

      const incData = extractIncidentFeatureCollections(incidentLayers);
      const natFloodPolygons = adaptFloodFeatures(l.flood_risk?.features || []).filter(
        (fp) => !fp.incident_id || !activeIncident?.id || fp.incident_id === activeIncident.id
      );
      const natAffectedAreas = adaptAffectedAreaFeatures(
        (l.admin_boundaries?.features || []).filter(
          (f) => f.properties?.feature_type === 'incident_boundary'
        )
      ).filter((a) => !a.incidentId || !activeIncident?.id || a.incidentId === activeIncident.id);
      const nationalPolygons: NationalPolygonFeature[] = [
        ...adaptNationalPolygonLayer(
          (l.admin_boundaries?.features || []).filter(
            (f) => f.properties?.feature_type !== 'incident_boundary'
          ),
          'admin_boundaries'
        ),
        ...adaptNationalPolygonLayer(
          l.satellite_footprints?.features || [],
          'satellite_footprints'
        ),
      ].filter((p) => !p.incidentId || !activeIncident?.id || p.incidentId === activeIncident.id);

      const settlements =
        incData.settlements.length > 0
          ? incData.settlements
          : adaptSettlementFeatures(l.population_exposure?.features || []);
      const teams =
        incData.teams.length > 0
          ? incData.teams
          : adaptTeamFeatures(l.rescue_locations?.features || []);
      const assets: InfrastructureAsset[] =
        incData.assets.length > 0
          ? incData.assets
          : [
              ...adaptAssetFeatures(l.hospitals?.features || [], 'hospital'),
              ...adaptAssetFeatures(l.relief_shelters?.features || [], 'shelter'),
            ];

      return {
        floodPolygons:
          incData.floodPolygons.length > 0 ? incData.floodPolygons : natFloodPolygons,
        affectedAreas:
          incData.affectedAreas.length > 0 ? incData.affectedAreas : natAffectedAreas,
        settlements,
        bridges: incData.bridges,
        roads: incData.roads,
        teams,
        routes: incData.routes,
        assets,
        nationalIncidents,
        nationalPolygons,
      };
    }

    if (!isIncidentSelected) {
      return {
        floodPolygons: [] as FloodPolygon[],
        affectedAreas: [] as AffectedAreaPolygon[],
        settlements: [] as Settlement[],
        bridges: [] as Bridge[],
        roads: [] as RoadSegment[],
        teams: [] as RescueTeam[],
        routes: [] as Route[],
        assets: [] as InfrastructureAsset[],
        nationalIncidents: [] as NationalIncidentMarkerDetail[],
        nationalPolygons: [] as NationalPolygonFeature[],
      };
    }

    const incData = extractIncidentFeatureCollections(incidentLayers);
    return {
      ...incData,
      nationalIncidents: [] as NationalIncidentMarkerDetail[],
      nationalPolygons: [] as NationalPolygonFeature[],
    };
  }, [
    commandCenterMode,
    isIncidentSelected,
    activeIncident?.id,
    nationalMapData,
    incidentLayers,
    searchInput,
  ]);

  const mapIncidentProp: MapDisasterEvent | null = useMemo(() => {
    if (!activeIncident) return null;
    const lon = activeIncident.centroid?.[0] ?? 92.7789;
    const lat = activeIncident.centroid?.[1] ?? 24.8333;
    return {
      id: activeIncident.id,
      name: activeIncident.name,
      disaster_type: activeIncident.hazard_type,
      status: activeIncident.status,
      state: activeIncident.state || undefined,
      district: activeIncident.district || undefined,
      severity: activeIncident.severity || undefined,
      center_lat: lat,
      center_lon: lon,
    };
  }, [activeIncident]);

  const effectiveFlyTarget = flyToTarget || internalFlyTarget;

  const initialCenter = useMemo<[number, number]>(() => {
    if (commandCenterMode) {
      const dc = nationalMapData?.default_center;
      if (dc && dc.length === 2 && Number.isFinite(dc[0]) && Number.isFinite(dc[1])) {
        // Backend default_center uses GeoJSON [lon, lat]; Leaflet expects [lat, lon]
        return Math.abs(dc[0]) > 45 ? [dc[1], dc[0]] : [dc[0], dc[1]];
      }
      return DEFAULT_INDIA_CENTER;
    }
    return mapIncidentProp
      ? [mapIncidentProp.center_lat, mapIncidentProp.center_lon]
      : DEFAULT_INDIA_CENTER;
  }, [commandCenterMode, nationalMapData?.default_center, mapIncidentProp]);

  const initialZoom = useMemo(() => {
    if (commandCenterMode) {
      return 5;
    }
    return mapIncidentProp ? 11 : 5;
  }, [commandCenterMode, mapIncidentProp]);

  const handleSelectItem = useCallback(
    (item: { type: string; data: unknown }) => {
      const rec = (item.data || {}) as Record<string, unknown>;
      const rawId =
        item.type === 'affected_area'
          ? String(rec.incidentId || rec.id || '')
          : String(rec.id || '').replace(/_\d+$/, '');
      if (!rawId) return;
      const ftMap: Record<string, string> = {
        polygon: 'flood_polygon',
        affected_area: 'incident_boundary',
        road: 'road',
        bridge: 'bridge',
        settlement: 'settlement',
        hospital: 'hospital',
        shelter: 'shelter',
        building: 'building',
        rescue_team: 'rescue_team',
        route: 'rescue_route',
      };
      const featureType = ftMap[item.type] || item.type;
      if (rec.incident_id) {
        onSelectNationalIncident?.(String(rec.incident_id));
      }
      void inspectFeature(featureType, rawId);
    },
    [inspectFeature, onSelectNationalIncident]
  );

  const handleSelectNationalMarker = useCallback(
    (detail: NationalIncidentMarkerDetail) => {
      onSelectIncidentDetail?.(detail);
      onSelectNationalIncident?.(detail.id);
    },
    [onSelectIncidentDetail, onSelectNationalIncident]
  );

  const handleMapClickOrDblClick = useCallback(
    (lat: number, lng: number) => {
      if (drawMode === 'rectangle') {
        if (aoiDraftPoints.length === 1) {
          const [lat1, lon1] = aoiDraftPoints[0];
          const ring: [number, number][] = [
            [lon1, lat1],
            [lng, lat1],
            [lng, lat],
            [lon1, lat],
            [lon1, lat1],
          ];
          setAoiDraftPoints([]);
          setDrawMode('none');
          onAoiDrawn?.({ type: 'Polygon', coordinates: [ring] });
          return;
        }
        setAoiDraftPoints([[lat, lng]]);
        return;
      }

      if (drawMode === 'polygon') {
        setAoiDraftPoints((prev) => [...prev, [lat, lng]]);
        return;
      }

      const label = `Pinned Point [${lat.toFixed(4)}, ${lng.toFixed(4)}]`;
      setInspectedPoint({ lat, lng, label });
      setCurrentAssessment(
        buildLocalLocationAssessment(
          lat,
          lng,
          label,
          adapted.floodPolygons,
          adapted.settlements,
          adapted.assets,
          adapted.bridges,
          adapted.roads
        )
      );
    },
    [
      drawMode,
      aoiDraftPoints,
      onAoiDrawn,
      adapted.floodPolygons,
      adapted.settlements,
      adapted.assets,
      adapted.bridges,
      adapted.roads,
    ]
  );

  const handleFinishPolygon = () => {
    if (aoiDraftPoints.length >= 3) {
      const coords = aoiDraftPoints.map(([lat, lon]) => [lon, lat] as [number, number]);
      coords.push(coords[0]);
      const poly: Polygon = { type: 'Polygon', coordinates: [coords] };
      onAoiDrawn?.(poly);
    }
    setAoiDraftPoints([]);
    setDrawMode('none');
  };

  const handlePlaceSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    const q = searchInput.trim();
    if (q.length < 2) {
      searchSeqRef.current += 1;
      setPlaceResults([]);
      setSearchOpen(false);
      return;
    }
    const seq = ++searchSeqRef.current;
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
      if (seq !== searchSeqRef.current) return;
      setPlaceResults(resp.results || []);
      if (resp.error) setSearchNotice(resp.error);
    } catch (err) {
      if (seq !== searchSeqRef.current) return;
      setPlaceResults([]);
      setSearchNotice(err instanceof Error ? err.message : 'Location search unavailable');
    } finally {
      if (seq === searchSeqRef.current) setSearchingPlaces(false);
    }
  };

  return (
    <div className={`relative isolate min-w-0 min-h-0 w-full overflow-hidden bg-[#070b14] ${heightClass}`}>
      <InteractiveMap
        floodPolygons={adapted.floodPolygons}
        affectedAreas={adapted.affectedAreas}
        settlements={adapted.settlements}
        bridges={adapted.bridges}
        roads={adapted.roads}
        teams={adapted.teams}
        routes={adapted.routes}
        assets={adapted.assets}
        layers={layers}
        setLayers={setLayers}
        onSelectItem={handleSelectItem}
        center={initialCenter}
        zoom={initialZoom}
        activeIncident={mapIncidentProp}
        flyToTarget={effectiveFlyTarget}
        inspectedPoint={inspectedPoint}
        setInspectedPoint={(pt) => {
          setInspectedPoint(pt);
          if (!pt) setCurrentAssessment(null);
        }}
        currentAssessment={currentAssessment}
        onMapClick={handleMapClickOrDblClick}
        onMapDoubleClick={handleMapClickOrDblClick}
        isInspectMode={isInspectMode}
        onToggleInspectMode={() => setIsInspectMode((v) => !v)}
        nationalIncidents={adapted.nationalIncidents}
        nationalPolygons={adapted.nationalPolygons}
        onSelectNationalIncident={handleSelectNationalMarker}
        commandCenterMode={commandCenterMode}
        hasSelectedIncident={isIncidentSelected}
        onReturnToOverview={onReturnToOverview}
        mapLoading={mapLoading}
        onRefreshMap={onRefreshMap}
        searchInput={searchInput}
        setSearchInput={setSearchInput}
        onSearchSubmit={handlePlaceSearch}
        searchOpen={searchOpen}
        setSearchOpen={setSearchOpen}
        placeResults={placeResults}
        matchingIncidents={commandCenterMode ? adapted.nationalIncidents.slice(0, 4) : []}
        searchingPlaces={searchingPlaces}
        searchNotice={searchNotice}
        onSelectSearchIncident={(inc) => {
          handleSelectNationalMarker(inc);
          setInternalFlyTarget({
            center: inc.coordinates,
            bbox: inc.bbox ?? undefined,
            zoom: 10.5,
            key: Date.now(),
          });
          setSearchOpen(false);
        }}
        onSelectSearchPlace={(p) => {
          setInternalFlyTarget({
            center: [p.lon, p.lat],
            bbox: p.bbox && p.bbox.length === 4 ? p.bbox : undefined,
            zoom: 10.5,
            key: Date.now(),
          });
          setSearchOpen(false);
        }}
        allowAoiDraw={allowAoiDraw}
        drawMode={drawMode}
        onSetDrawMode={(m) => {
          setAoiDraftPoints([]);
          setDrawMode(m);
        }}
        aoiDraftPoints={aoiDraftPoints}
        onFinishPolygon={handleFinishPolygon}
        allowCompare={allowCompare}
        compareMode={compareMode}
        onToggleCompare={() => setCompareMode((v) => !v)}
        splitPct={splitPct}
        setSplitPct={setSplitPct}
      />
    </div>
  );
};
