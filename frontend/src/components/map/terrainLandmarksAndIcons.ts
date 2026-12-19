import L from 'leaflet';

export interface TerrainLandmark {
  name: string;
  elevation_m: number;
  type: 'summit' | 'ridge' | 'gorge' | 'plateau' | 'basin';
  coordinates: [number, number]; // [lat, lon]
  description: string;
  hazard_or_refuge: string;
}

export const TERRAIN_LANDMARKS: TerrainLandmark[] = [
  // Uttarakhand / Chamoli Theater
  {
    name: 'Nanda Devi Summit',
    elevation_m: 7816,
    type: 'summit',
    coordinates: [30.3753, 79.9708],
    description: 'Highest peak in Uttarakhand • Glacial boundary crest',
    hazard_or_refuge: 'Glacial origin ridge',
  },
  {
    name: 'Kamet Peak',
    elevation_m: 7756,
    type: 'summit',
    coordinates: [30.9222, 79.5708],
    description: 'Second highest summit in Garhwal Himalayas',
    hazard_or_refuge: 'High altitude glacial headwaters',
  },
  {
    name: 'Trishul I Summit',
    elevation_m: 7120,
    type: 'summit',
    coordinates: [30.3167, 79.7744],
    description: 'Rishi Ganga glacier boundary crest',
    hazard_or_refuge: 'Steep avalanche-prone slope',
  },
  {
    name: 'Joshimath Ridge Hub',
    elevation_m: 1890,
    type: 'ridge',
    coordinates: [30.5564, 79.5644],
    description: 'Strategic disaster staging high ground plateau',
    hazard_or_refuge: 'CRITICAL HIGH GROUND REFUGE • Above flood crest',
  },
  {
    name: 'Raini Glacial Gorge',
    elevation_m: 2050,
    type: 'gorge',
    coordinates: [30.4912, 79.6841],
    description: 'Narrow V-shaped confluence of Rishiganga & Dhauliganga',
    hazard_or_refuge: 'FLASH FLOOD / DEBRIS INGRESS DANGER ZONE',
  },
  {
    name: 'Tapovan Hydro Basin',
    elevation_m: 1800,
    type: 'basin',
    coordinates: [30.4945, 79.6278],
    description: 'Dhauliganga riverbed alluvial plain & barrage site',
    hazard_or_refuge: 'HIGH INUNDATION SINK • Evacuate to northern slope',
  },
  {
    name: 'Helang High Terrace',
    elevation_m: 1450,
    type: 'ridge',
    coordinates: [30.518, 79.51],
    description: 'Alaknanda riverbank terrace & suspension span access',
    hazard_or_refuge: 'SECONDARY REFUGE POINT',
  },
  {
    name: 'Pipalkoti River Basin',
    elevation_m: 1260,
    type: 'basin',
    coordinates: [30.428, 79.432],
    description: 'Alaknanda valley commercial settlement',
    hazard_or_refuge: 'Low terrace subject to river swells',
  },

  // Assam / Northeast Theater
  {
    name: 'Barail Range Ridge',
    elevation_m: 1850,
    type: 'ridge',
    coordinates: [25.15, 92.95],
    description: 'High watershed barrier between Brahmaputra & Barak basins',
    hazard_or_refuge: 'SAFE WATERSHED HIGH GROUND',
  },
  {
    name: 'Shillong Plateau Rim',
    elevation_m: 1520,
    type: 'plateau',
    coordinates: [25.57, 91.88],
    description: 'Prominent tableland overlooking southern floodplains',
    hazard_or_refuge: 'SAFE REFUGE ELEVATION',
  },
  {
    name: 'Silchar Urban Lowland',
    elevation_m: 25,
    type: 'basin',
    coordinates: [24.8333, 92.7789],
    description: 'Alluvial plain basin surrounded by dykes',
    hazard_or_refuge: 'SEVERE FLOOD ACCUMULATION BASIN • Dykes vulnerable',
  },
  {
    name: 'Kopili River Alluvial Sink',
    elevation_m: 65,
    type: 'basin',
    coordinates: [26.15, 92.65],
    description: 'Kampung & Nagaon flat agricultural depression',
    hazard_or_refuge: 'HIGH RISK INUNDATION PLAIN',
  },
];

export const createCustomIcon = (
  bgColor: string,
  borderColor: string,
  label: string,
  isPulsing: boolean = false
) => {
  return L.divIcon({
    className: 'custom-map-marker',
    html: `
      <div style="position: relative; display: flex; align-items: center; justify-content: center;">
        ${
          isPulsing
            ? `<div style="position: absolute; width: 28px; height: 28px; border-radius: 50%; background-color: ${bgColor}; opacity: 0.4; animation: ping 1.5s cubic-bezier(0, 0, 0.2, 1) infinite;"></div>`
            : ''
        }
        <div style="
          width: 20px; 
          height: 20px; 
          border-radius: 50%; 
          background-color: ${bgColor}; 
          border: 2px solid ${borderColor}; 
          box-shadow: 0 0 10px ${borderColor};
          display: flex;
          align-items: center;
          justify-content: center;
          font-family: monospace;
          font-size: 9px;
          font-weight: bold;
          color: white;
        ">
          ${label}
        </div>
      </div>
    `,
    iconSize: [28, 28],
    iconAnchor: [14, 14],
  });
};

export const createStateLabelIcon = (stateName: string, isCurrentState: boolean) => {
  return L.divIcon({
    className: 'state-label-marker',
    html: `
      <div style="
        background: ${isCurrentState ? 'rgba(6, 182, 212, 0.85)' : 'rgba(15, 23, 42, 0.85)'};
        border: 1px solid ${isCurrentState ? '#22d3ee' : '#64748b'};
        border-radius: 4px;
        padding: 2px 6px;
        font-family: ui-monospace, monospace;
        font-size: 10px;
        color: ${isCurrentState ? '#ffffff' : '#94a3b8'};
        font-weight: bold;
        letter-spacing: 0.05em;
        white-space: nowrap;
        box-shadow: 0 0 10px ${isCurrentState ? 'rgba(6, 182, 212, 0.5)' : 'rgba(0,0,0,0.5)'};
        pointer-events: none;
        text-transform: uppercase;
      ">
        ${stateName} ${isCurrentState ? '★' : ''}
      </div>
    `,
    iconSize: [80, 20],
    iconAnchor: [40, 10],
  });
};

export const createTerrainIcon = (landmark: TerrainLandmark) => {
  const isHigh =
    landmark.type === 'summit' || landmark.type === 'ridge' || landmark.type === 'plateau';
  const color = isHigh ? '#10b981' : '#f59e0b';
  const symbol = landmark.type === 'summit' ? '▲' : '⌂';

  return L.divIcon({
    className: 'terrain-landmark-marker',
    html: `
      <div style="
        background: rgba(255, 255, 255, 0.94);
        border: 1px solid rgba(0, 0, 0, 0.16);
        border-radius: 12px;
        padding: 1px 6px;
        font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Google Sans', sans-serif;
        font-size: 10px;
        color: #202124;
        font-weight: 600;
        white-space: nowrap;
        box-shadow: 0 1px 4px rgba(0,0,0,0.24);
        cursor: pointer;
        display: flex;
        align-items: center;
        gap: 3px;
      ">
        <span style="color: ${color}; font-size: 9px;">${symbol}</span>
        <span>${landmark.name.split(' ')[0]}</span>
        <span style="color: #5f6368; font-size: 9px; font-weight: 500;">${landmark.elevation_m}m</span>
      </div>
    `,
    iconSize: [75, 18],
    iconAnchor: [37, 9],
  });
};

export const createIncidentMarkerIcon = (severity: string, hazardType: string) => {
  const sev = severity.toLowerCase();
  const bgColor =
    sev === 'critical'
      ? '#dc2626'
      : sev === 'high'
      ? '#ea580c'
      : sev === 'moderate'
      ? '#ca8a04'
      : '#0284c7';
  const borderColor =
    sev === 'critical'
      ? '#fca5a5'
      : sev === 'high'
      ? '#fdba74'
      : sev === 'moderate'
      ? '#fde047'
      : '#7dd3fc';
  const glyphMap: Record<string, string> = {
    flood: 'F',
    cyclone: 'C',
    earthquake: 'E',
    landslide: 'L',
    wildfire: 'W',
    fire: 'W',
  };
  const glyph = glyphMap[hazardType.toLowerCase()] || '!';
  return createCustomIcon(bgColor, borderColor, glyph, sev === 'critical' || sev === 'high');
};
