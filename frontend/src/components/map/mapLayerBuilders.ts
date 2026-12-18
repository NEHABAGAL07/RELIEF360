import maplibregl from 'maplibre-gl';
import type { NationalIncidentMarkerDetail } from '../../types/relief360';
import { parseIncidentProps } from './mapConstants';

export function registerHazardIcons(map: maplibregl.Map) {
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

function bindLayerPointerAndClick(
  map: maplibregl.Map,
  layerName: string,
  onClick: (e: maplibregl.MapLayerMouseEvent) => void
) {
  map.on('click', layerName, onClick);
  map.on('mouseenter', layerName, () => {
    map.getCanvas().style.cursor = 'pointer';
  });
  map.on('mouseleave', layerName, () => {
    map.getCanvas().style.cursor = '';
  });
}

export function addStyledMapLayer(
  map: maplibregl.Map,
  lid: string,
  sourceId: string,
  floodOpacity: number,
  onClickFeature: (featureType: string, featureId: string) => void
) {
  const bindClick = (layerName: string) =>
    bindLayerPointerAndClick(map, layerName, (e) => {
      const f = e.features?.[0];
      if (!f?.properties) return;
      const ft = String(f.properties.feature_type || '');
      const fid = String(f.properties.id || f.id || '');
      if (ft && fid) onClickFeature(ft, fid);
    });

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
            ? ['match', ['get', 'severity_class'], 'critical', '#8F252D', 'moderate', '#183D2B', '#24563B']
            : '#24563B',
        'fill-opacity': lid === 'flood' ? floodOpacity : 0.28,
      },
    });
    map.addLayer({
      id: lineLayer,
      type: 'line',
      source: sourceId,
      paint: {
        'line-color': lid === 'flood' ? '#FFFFFF' : '#183D2B',
        'line-width': 1.5,
      },
    });
    bindClick(fillLayer);
    return;
  }

  if (lid === 'roads' || lid === 'blocked_roads' || lid === 'rescue_routes' || lid === 'alternate_routes') {
    const lineLayer = `relief360-${lid}-line`;
    const colorMap: Record<string, unknown> = {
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
  const circleColors: Record<string, string> = {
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
      'circle-color': circleColors[lid] || '#FFFFFF',
      'circle-stroke-width': 1.5,
      'circle-stroke-color': '#FFFFFF',
    },
  });
  bindClick(circleLayer);
}

export function addClusteredDisastersLayer(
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
      'circle-color': ['step', ['get', 'point_count'], '#183D2B', 5, '#24563B', 15, '#8F252D'],
      'circle-radius': ['step', ['get', 'point_count'], 16, 5, 21, 15, 26],
      'circle-stroke-width': 2,
      'circle-stroke-color': '#FFFFFF',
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
      'circle-stroke-color': '#FFFFFF',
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

export function addCommandCenterSecondaryLayer(
  map: maplibregl.Map,
  lid: string,
  sourceId: string,
  floodOpacity: number,
  onClickAsset: (featureType: string, featureId: string, incidentId?: string) => void
) {
  const bindClick = (layerName: string) =>
    bindLayerPointerAndClick(map, layerName, (e) => {
      const f = e.features?.[0];
      if (!f?.properties) return;
      const ft = String(f.properties.feature_type || '');
      const fid = String(f.properties.id || f.id || '');
      const incId = f.properties.incident_id ? String(f.properties.incident_id) : undefined;
      if (ft && fid && ft !== 'admin_boundary' && ft !== 'satellite_scene' && ft !== 'vulnerability_zone') {
        onClickAsset(ft, fid, incId);
      }
    });

  if (lid === 'flood_risk' || lid === 'admin_boundaries' || lid === 'satellite_footprints') {
    const fillId = `cc-${lid}-fill`;
    const lineId = `cc-${lid}-line`;
    if (lid !== 'satellite_footprints') {
      map.addLayer({
        id: fillId,
        type: 'fill',
        source: sourceId,
        paint: {
          'fill-color': lid === 'flood_risk' ? '#24563B' : '#A5AAA6',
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
          lid === 'flood_risk' ? '#FFFFFF' : lid === 'admin_boundaries' ? '#24563B' : '#A5AAA6',
        'line-width': lid === 'admin_boundaries' ? 1.5 : 1.2,
        'line-dasharray': lid === 'flood_risk' ? [1, 0] : [3, 2],
      },
    });
    if (lid === 'flood_risk') bindClick(fillId);
    return;
  }

  const circleColors: Record<string, string> = {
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
      'circle-color': circleColors[lid] || '#FFFFFF',
      'circle-stroke-width': 1.5,
      'circle-stroke-color': '#080909',
      'circle-opacity': 0.9,
    },
  });
  bindClick(circleId);
}
