import type { ComponentType } from 'react';
import {
  Building,
  Globe,
  Mountain,
  ShieldCheck,
  Users,
  Waves,
} from 'lucide-react';
import type { BasemapType, LayerVisibility } from '../../types/mapTypes';

export type LayerCategoryKey =
  | 'basemaps'
  | 'flood'
  | 'infrastructure'
  | 'settlements'
  | 'rescue'
  | 'terrain';

export interface TacticalLayerDefinition {
  id: string;
  key?: keyof LayerVisibility;
  label: string;
  description: string;
  category: LayerCategoryKey;
  color: string;
  symbolType: 'polygon' | 'gradient' | 'line' | 'pin';
  source: string;
  updated: string;
  confidence?: string;
  available: boolean;
  unavailableReason?: string;
  status: 'live' | 'computed' | 'static' | 'unavailable';
  isBasemap?: boolean;
  basemapValue?: BasemapType;
}

export interface LayerCategoryConfig {
  id: LayerCategoryKey;
  label: string;
  icon: ComponentType<{ className?: string }>;
  description: string;
  isExclusive?: boolean;
}

export const LAYER_CATEGORIES: LayerCategoryConfig[] = [
  {
    id: 'basemaps',
    label: 'Base maps',
    icon: Globe,
    description: 'Geospatial satellite imagery & topographic basemaps',
    isExclusive: true,
  },
  {
    id: 'flood',
    label: 'Flood analysis',
    icon: Waves,
    description: 'SAR water extent, severity & satellite observations',
  },
  {
    id: 'infrastructure',
    label: 'Infrastructure',
    icon: Building,
    description: 'Road networks, blocked corridors, bridges & buildings',
  },
  {
    id: 'settlements',
    label: 'Settlements and exposure',
    icon: Users,
    description: 'Revenue villages, cut-off hamlets & demographics',
  },
  {
    id: 'rescue',
    label: 'Rescue operations',
    icon: ShieldCheck,
    description: 'Hospitals, relief shelters, rescue teams & routes',
  },
  {
    id: 'terrain',
    label: 'Terrain and preparedness',
    icon: Mountain,
    description: 'Administrative borders, DEM drainage & elevations',
  },
];

export const TACTICAL_LAYERS: TacticalLayerDefinition[] = [
  // 1. BASE MAPS (Mutually exclusive background raster styles)
  {
    id: 'bm-satellite',
    label: 'Satellite imagery',
    description:
      'Official Google Maps Satellite Hybrid with high-resolution aerial imagery, road networks, and typography.',
    category: 'basemaps',
    color: '#4285F4',
    symbolType: 'polygon',
    source: 'Google Maps Satellite Hybrid (256x256 tiles)',
    updated: 'Operational Global 2026',
    available: true,
    status: 'live',
    isBasemap: true,
    basemapValue: 'satellite',
  },
  {
    id: 'bm-terrain',
    label: 'Terrain / topographic basemap',
    description:
      'ESRI World Topo with elevation contours, 3D shaded relief, mountain ridgelines, and topographic features.',
    category: 'basemaps',
    color: '#10b981',
    symbolType: 'polygon',
    source: 'ESRI World Topo Map (USGS, FAO)',
    updated: 'Operational Global 2026',
    available: true,
    status: 'live',
    isBasemap: true,
    basemapValue: 'terrain',
  },
  {
    id: 'bm-dark',
    label: 'Dark basemap',
    description:
      'ESRI World Dark Gray Canvas with dark navy terrain, illuminated road networks, place labels, and borders.',
    category: 'basemaps',
    color: '#f59e0b',
    symbolType: 'polygon',
    source: 'ESRI World Dark Gray Base + Reference',
    updated: 'Operational Global 2026',
    available: true,
    status: 'live',
    isBasemap: true,
    basemapValue: 'dark',
  },

  // 2. FLOOD ANALYSIS
  {
    id: 'flood-extent',
    key: 'floodExtent',
    label: 'Detected flood extent',
    description: 'Active open-water inundation mask segmented from Sentinel-1 SAR backscatter.',
    category: 'flood',
    color: '#06b6d4',
    symbolType: 'polygon',
    source: 'Sentinel-1 C-SAR IW (VV+VH Dual Pol)',
    updated: '2026-02-07 17:30 UTC',
    confidence: 'RESQ-Net IoU: 0.854 • F1: 0.918 (EMSR927)',
    available: true,
    status: 'live',
  },
  {
    id: 'flood-severity',
    key: 'floodSeverity',
    label: 'Flood severity',
    description:
      'Neural depth triage zones: Critical (>3m, red), High (1.5-3m, amber), Moderate (<1.5m, blue).',
    category: 'flood',
    color: '#2563eb',
    symbolType: 'gradient',
    source: 'RESQ-Net-SARv2 Neural Depth Pipeline',
    updated: '2026-02-07 18:00 UTC',
    confidence: 'Calibrated with Copernicus EMS Field Triage',
    available: true,
    status: 'computed',
  },
  {
    id: 'flood-sar-post',
    key: 'satellite',
    label: 'Post-event SAR imagery',
    description: 'Sentinel-1 calibrated ground range detected (GRD) footprint bounds & SAR metadata.',
    category: 'flood',
    color: '#818cf8',
    symbolType: 'polygon',
    source: 'Copernicus Open Access Hub',
    updated: '2026-02-08 10:15 UTC',
    confidence: 'Cloud-penetrating C-band active microwave',
    available: true,
    status: 'live',
  },
  {
    id: 'flood-optical-pre',
    label: 'Pre-event optical imagery',
    description: 'Historical cloud-free multispectral archive for baseline land cover comparison.',
    category: 'flood',
    color: '#64748b',
    symbolType: 'polygon',
    source: 'Sentinel-2 MSI 10m L2A Archive',
    updated: 'Historical Baseline Archive',
    available: false,
    unavailableReason: 'Data unavailable (Awaiting pre-monsoon cloudless mosaic)',
    status: 'unavailable',
  },

  // 3. INFRASTRUCTURE
  {
    id: 'infra-buildings',
    key: 'buildings',
    label: 'Exposed buildings',
    description: 'Municipal structures, power stations, and residential dwellings in flood zone.',
    category: 'infrastructure',
    color: '#f43f5e',
    symbolType: 'pin',
    source: 'OpenStreetMap Building Footprints & PWD GIS',
    updated: '2026 Q1 Geometry',
    confidence: 'Damage probability assessment indexed',
    available: true,
    status: 'computed',
  },
  {
    id: 'infra-roads',
    key: 'roads',
    label: 'Road network',
    description: 'National highways (NH-58, NH-306), state highways, and municipal access routes.',
    category: 'infrastructure',
    color: '#fb923c',
    symbolType: 'line',
    source: 'OpenStreetMap Hydro-Road Grid',
    updated: '2026 Q1 Geometry',
    confidence: 'Complete topological route connectivity',
    available: true,
    status: 'static',
  },
  {
    id: 'infra-blocked-roads',
    key: 'blockedRoads',
    label: 'Blocked roads / debris',
    description: 'Impassable road segments exceeding vehicle water-depth clearance (0.3m).',
    category: 'infrastructure',
    color: '#ef4444',
    symbolType: 'line',
    source: 'NetworkX Graph Road Severance Engine',
    updated: 'Live Graph Sync',
    confidence: 'Water depth > 0.3m vehicle threshold',
    available: true,
    status: 'computed',
  },
  {
    id: 'infra-bridges',
    key: 'bridges',
    label: 'Bridges & river spans',
    description: 'Critical hydraulic crossings monitored for structural washouts and clearance.',
    category: 'infrastructure',
    color: '#f59e0b',
    symbolType: 'pin',
    source: 'Central Water Commission / State PWD',
    updated: 'Live 15m Gauge Sync',
    confidence: 'Hydraulic clearance telemetry confirmed',
    available: true,
    status: 'live',
  },

  // 4. SETTLEMENTS AND EXPOSURE
  {
    id: 'settlements-all',
    key: 'settlements',
    label: 'Settlements & villages',
    description: 'Revenue villages, municipal clusters, and civilian dwellings with population exposure.',
    category: 'settlements',
    color: '#10b981',
    symbolType: 'pin',
    source: 'Census GIS & LandScan Population Grid',
    updated: '2026 Resident Projection',
    confidence: 'Census enumeration block accuracy',
    available: true,
    status: 'static',
  },
  {
    id: 'settlements-isolated',
    key: 'isolatedOnly',
    label: 'Isolated cut-off settlements',
    description: 'Hamlets having zero navigable dry-ground road egress (requiring airdrops/boats).',
    category: 'settlements',
    color: '#ef4444',
    symbolType: 'pin',
    source: 'Dijkstra Islanding & Ingress Cutoff Engine',
    updated: 'Recomputed on road severance',
    confidence: 'Zero vehicular path graph verification',
    available: true,
    status: 'computed',
  },
  {
    id: 'settlements-pop-grid',
    label: 'Population exposure grid',
    description: 'High-resolution ambient demographic density raster grid overlay (1km).',
    category: 'settlements',
    color: '#64748b',
    symbolType: 'polygon',
    source: 'Census GIS & LandScan Global Grid',
    updated: 'Awaiting Census GeoPackage',
    available: false,
    unavailableReason: 'Data unavailable (Awaiting State Census GeoPackage)',
    status: 'unavailable',
  },

  // 5. RESCUE OPERATIONS
  {
    id: 'rescue-hospitals',
    key: 'hospitals',
    label: 'Hospitals & medical triage',
    description: 'Civil hospitals, community health centers, and emergency heli-evac landing zones.',
    category: 'rescue',
    color: '#2dd4bf',
    symbolType: 'pin',
    source: 'National Health Mission GIS Registry',
    updated: 'Operational Status Active',
    confidence: 'Emergency casualty capability verified',
    available: true,
    status: 'static',
  },
  {
    id: 'rescue-shelters',
    key: 'shelters',
    label: 'Relief shelters & camps',
    description: 'High-elevation disaster refuge camps and designated government school shelters.',
    category: 'rescue',
    color: '#34d399',
    symbolType: 'pin',
    source: 'State Disaster Management Authority (SDMA)',
    updated: 'Live Capacity Telemetry',
    confidence: 'Elevation verified above 100-yr flood line',
    available: true,
    status: 'live',
  },
  {
    id: 'rescue-teams',
    key: 'rescueTeams',
    label: 'Rescue teams (AIS GPS)',
    description: 'Active deployed NDRF, SDRF, and military disaster response task forces.',
    category: 'rescue',
    color: '#c084fc',
    symbolType: 'pin',
    source: 'NDRF AIS Live GPS Telemetry Stream',
    updated: 'Live 10s GPS ping',
    confidence: 'Accurate to ±3m horizontal CEP',
    available: true,
    status: 'live',
  },
  {
    id: 'rescue-routes',
    key: 'routes',
    label: 'Rescue routes (Primary A*)',
    description: 'Dijkstra-optimized dry-ground egress paths connecting staging bases to hamlets.',
    category: 'rescue',
    color: '#60a5fa',
    symbolType: 'line',
    source: 'A* Topological Routing Engine',
    updated: 'Real-time recalculated',
    confidence: 'Lowest water risk obstacle routing',
    available: true,
    status: 'computed',
  },
  {
    id: 'rescue-alt-routes',
    key: 'alternateRoutes',
    label: 'Alternate detour routes',
    description: 'Secondary ridgeline and flood embankment bypasses when primary arteries fail.',
    category: 'rescue',
    color: '#059669',
    symbolType: 'line',
    source: 'Topographic Rerouting Engine',
    updated: 'Dynamic standby routes',
    confidence: 'Verified impassable obstacle bypasses',
    available: true,
    status: 'computed',
  },

  // 6. TERRAIN AND PREPAREDNESS
  {
    id: 'terrain-boundaries',
    key: 'stateBoundaries',
    label: 'Survey of India state boundaries',
    description: 'Official administrative state boundary outlines and labeled centroid reference pins.',
    category: 'terrain',
    color: '#38bdf8',
    symbolType: 'line',
    source: 'Survey of India Administrative GIS',
    updated: '2026 Sovereign Datum',
    confidence: '1:50,000 Scale Cadastral Precision',
    available: true,
    status: 'static',
  },
  {
    id: 'terrain-drainage',
    key: 'floodPath',
    label: 'Drainage corridor / vulnerability',
    description: 'Hydrological drainage pathways and low-elevation flood velocity vector simulations.',
    category: 'terrain',
    color: '#eab308',
    symbolType: 'line',
    source: 'Copernicus 30m DEM (GLO-30) Hydro Engine',
    updated: 'Hydraulic flow baseline',
    confidence: 'Derived via D8 runoff accumulation',
    available: true,
    status: 'computed',
  },
  {
    id: 'terrain-contours',
    key: 'elevationContours',
    label: 'Elevation contours & relief',
    description: 'Topographic summit landmarks, high-ground ridgelines, and safe refuge elevations.',
    category: 'terrain',
    color: '#10b981',
    symbolType: 'line',
    source: 'Copernicus GLO-30 Topography',
    updated: 'Real-time Topo Engine',
    confidence: 'Elevation verified above 100-yr flood datum',
    available: true,
    status: 'computed',
  },
  {
    id: 'terrain-slope',
    label: 'Slope hazard & landslide risk',
    description: 'Copernicus DEM slope angle raster classifying unstable mountain gradients (>35°).',
    category: 'terrain',
    color: '#64748b',
    symbolType: 'gradient',
    source: 'Copernicus DEM Slope Derivative',
    updated: 'Pipeline Ingestion Queue',
    available: false,
    unavailableReason: 'Coming soon (DEM gradient derivative pending)',
    status: 'unavailable',
  },
];

export const DEFAULT_TACTICAL_LAYERS: LayerVisibility = {
  basemap: 'satellite',
  satellite: true,
  stateBoundaries: true,
  floodExtent: true,
  floodSeverity: true,
  settlements: true,
  isolatedOnly: false,
  bridges: true,
  roads: true,
  blockedRoads: true,
  buildings: true,
  hospitals: true,
  shelters: true,
  rescueTeams: true,
  routes: true,
  alternateRoutes: false,
  floodPath: true,
  elevationContours: false,
};
