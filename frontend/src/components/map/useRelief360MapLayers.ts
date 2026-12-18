import { useEffect, useMemo, useRef, useState } from 'react';
import type maplibregl from 'maplibre-gl';
import type { Geometry } from 'geojson';
import { apiClient } from '../../api/client';
import type {
  CommandCenterMapLayersResponse,
  Incident,
  NationalIncidentMarkerDetail,
  NationalMapLayerCollection,
} from '../../types/relief360';
import { COMMAND_CENTER_LAYERS } from '../LayerPanel';
import { updateMapViewportSnapshot } from '../copilot/copilotMapBridge';
import {
  addClusteredDisastersLayer,
  addCommandCenterSecondaryLayer,
  addStyledMapLayer,
} from './mapLayerBuilders';

interface UseRelief360MapLayersParams {
  mapRef: React.RefObject<maplibregl.Map | null>;
  mapReady: boolean;
  commandCenterMode: boolean;
  nationalMapData: CommandCenterMapLayersResponse | null;
  searchInput: string;
  visibleLayers: Record<string, boolean>;
  floodOpacity: number;
  activeIncident: Incident | null;
  inspectFeature: (featureType: string, featureId: string) => Promise<void>;
  drawMode: 'none' | 'polygon' | 'rectangle';
  setDrawMode: React.Dispatch<React.SetStateAction<'none' | 'polygon' | 'rectangle'>>;
  draftPoints: [number, number][];
  setDraftPoints: React.Dispatch<React.SetStateAction<[number, number][]>>;
  onAoiDrawn?: (geometry: Geometry) => void;
  setPopupIncident: React.Dispatch<React.SetStateAction<NationalIncidentMarkerDetail | null>>;
  onSelectNationalIncident?: (incidentId: string) => void;
  onSelectIncidentDetail?: (detail: NationalIncidentMarkerDetail | null) => void;
}

export function useRelief360MapLayers({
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
}: UseRelief360MapLayersParams) {
  const [layerCounts, setLayerCounts] = useState<Record<string, number>>({});
  const [layerStatus, setLayerStatus] = useState<Record<string, string>>({});

  const pointsRef = useRef(draftPoints);
  pointsRef.current = draftPoints;

  const onSelectIncidentRef = useRef(onSelectNationalIncident);
  const onSelectDetailRef = useRef(onSelectIncidentDetail);
  onSelectIncidentRef.current = onSelectNationalIncident;
  onSelectDetailRef.current = onSelectIncidentDetail;

  // Sync active visible layers snapshot to Copilot bridge
  useEffect(() => {
    const activeLayerIds = Object.entries(visibleLayers)
      .filter(([, on]) => Boolean(on))
      .map(([id]) => id);
    updateMapViewportSnapshot({ active_layers: activeLayerIds });
  }, [visibleLayers]);

  // Handle AOI click drawing
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady || drawMode === 'none') return;

    const handleClick = (e: maplibregl.MapMouseEvent) => {
      const pt: [number, number] = [
        Number(e.lngLat.lng.toFixed(6)),
        Number(e.lngLat.lat.toFixed(6)),
      ];
      const prev = pointsRef.current;
      if (drawMode === 'rectangle' && prev.length === 1) {
        const [x1, y1] = prev[0];
        const [x2, y2] = pt;
        pointsRef.current = [];
        setDraftPoints([]);
        setDrawMode('none');
        onAoiDrawn?.({
          type: 'Polygon',
          coordinates: [
            [
              [x1, y1],
              [x2, y1],
              [x2, y2],
              [x1, y2],
              [x1, y1],
            ],
          ],
        });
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
  }, [drawMode, mapReady, onAoiDrawn, mapRef, setDraftPoints, setDrawMode]);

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
        paint: { 'fill-color': '#183D2B', 'fill-opacity': 0.24 },
      });
      map.addLayer({
        id: 'relief360-aoi-draft-line',
        type: 'line',
        source: srcId,
        paint: { 'line-color': '#24563B', 'line-width': 2, 'line-dasharray': [2, 2] },
      });
    }
  }, [draftPoints, mapReady, mapRef]);

  // Filter National GeoJSON layers using current search text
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
    [
      'active_disasters',
      'cyclone_alerts',
      'earthquake_activity',
      'landslide_risk',
      'fire_incidents',
    ].forEach((key) => {
      if (out[key]) out[key] = filterFc(out[key]);
    });
    return out;
  }, [commandCenterMode, nationalMapData, searchInput]);

  // Render Command Center national GeoJSON layers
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
  }, [
    commandCenterMode,
    filteredNationalLayers,
    visibleLayers,
    mapReady,
    floodOpacity,
    inspectFeature,
    mapRef,
    setPopupIncident,
  ]);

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
        const layerLayerIds = [
          `relief360-${lid}-fill`,
          `relief360-${lid}-line`,
          `relief360-${lid}-circle`,
        ];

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
  }, [activeIncident, visibleLayers, mapReady, inspectFeature, floodOpacity, commandCenterMode, mapRef]);

  return {
    layerCounts,
    layerStatus,
    onSelectIncidentRef,
    onSelectDetailRef,
  };
}
