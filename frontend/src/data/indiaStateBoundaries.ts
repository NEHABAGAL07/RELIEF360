export interface IndiaStateBoundaryProperties {
  name: string;
  lgd_code?: string;
}

export interface IndiaStateBoundaryFeature {
  type: 'Feature';
  properties: IndiaStateBoundaryProperties;
  geometry: {
    type: 'Polygon';
    coordinates: [number, number][][];
  };
}

export interface IndiaStateBoundariesCollection {
  type: 'FeatureCollection';
  features: IndiaStateBoundaryFeature[];
}

export interface OperationalDistrictBoundary {
  name: string;
  state: string;
  coordinates: [number, number][]; // [lon, lat] ring
}

function rectRing(minLon: number, minLat: number, maxLon: number, maxLat: number): [number, number][] {
  return [
    [minLon, minLat],
    [maxLon, minLat],
    [maxLon, maxLat],
    [minLon, maxLat],
    [minLon, minLat],
  ];
}

export const INDIA_STATE_BOUNDARIES_GEOJSON: IndiaStateBoundariesCollection = {
  type: 'FeatureCollection',
  features: [
    {
      type: 'Feature',
      properties: { name: 'Assam', lgd_code: '18' },
      geometry: {
        type: 'Polygon',
        coordinates: [
          [
            [89.68, 25.95],
            [90.55, 24.45],
            [92.35, 24.13],
            [93.35, 25.15],
            [95.45, 26.85],
            [96.02, 27.98],
            [94.25, 27.62],
            [92.15, 26.88],
            [89.85, 26.72],
            [89.68, 25.95],
          ],
        ],
      },
    },
    {
      type: 'Feature',
      properties: { name: 'Kerala', lgd_code: '32' },
      geometry: {
        type: 'Polygon',
        coordinates: [
          [
            [74.85, 12.79],
            [75.65, 12.35],
            [76.45, 11.75],
            [76.85, 10.65],
            [77.35, 9.55],
            [77.41, 8.29],
            [76.85, 8.32],
            [76.15, 9.95],
            [75.55, 11.25],
            [74.85, 12.79],
          ],
        ],
      },
    },
    {
      type: 'Feature',
      properties: { name: 'Sikkim', lgd_code: '11' },
      geometry: {
        type: 'Polygon',
        coordinates: [rectRing(88.01, 27.08, 88.92, 28.13)],
      },
    },
    {
      type: 'Feature',
      properties: { name: 'Uttarakhand', lgd_code: '05' },
      geometry: {
        type: 'Polygon',
        coordinates: [
          [
            [77.57, 30.35],
            [78.25, 29.65],
            [79.95, 28.72],
            [81.02, 29.95],
            [80.32, 30.85],
            [79.05, 31.45],
            [77.82, 31.05],
            [77.57, 30.35],
          ],
        ],
      },
    },
    {
      type: 'Feature',
      properties: { name: 'Bihar', lgd_code: '10' },
      geometry: {
        type: 'Polygon',
        coordinates: [rectRing(83.32, 24.32, 88.29, 27.52)],
      },
    },
    {
      type: 'Feature',
      properties: { name: 'Maharashtra', lgd_code: '27' },
      geometry: {
        type: 'Polygon',
        coordinates: [rectRing(72.65, 15.61, 80.89, 22.03)],
      },
    },
    {
      type: 'Feature',
      properties: { name: 'Odisha', lgd_code: '21' },
      geometry: {
        type: 'Polygon',
        coordinates: [rectRing(81.37, 17.78, 87.48, 22.57)],
      },
    },
    {
      type: 'Feature',
      properties: { name: 'West Bengal', lgd_code: '19' },
      geometry: {
        type: 'Polygon',
        coordinates: [rectRing(85.82, 21.52, 89.88, 27.22)],
      },
    },
    {
      type: 'Feature',
      properties: { name: 'Himachal Pradesh', lgd_code: '02' },
      geometry: {
        type: 'Polygon',
        coordinates: [rectRing(75.59, 30.38, 79.01, 33.21)],
      },
    },
    {
      type: 'Feature',
      properties: { name: 'Gujarat', lgd_code: '24' },
      geometry: {
        type: 'Polygon',
        coordinates: [rectRing(68.16, 20.12, 74.48, 24.71)],
      },
    },
    {
      type: 'Feature',
      properties: { name: 'Tamil Nadu', lgd_code: '33' },
      geometry: {
        type: 'Polygon',
        coordinates: [rectRing(76.23, 8.08, 80.35, 13.56)],
      },
    },
  ],
};

export const OPERATIONAL_DISTRICTS: OperationalDistrictBoundary[] = [
  {
    name: 'Morigaon District',
    state: 'Assam',
    coordinates: rectRing(91.95, 26.05, 92.48, 26.42),
  },
  {
    name: 'Cachar District',
    state: 'Assam',
    coordinates: rectRing(92.4, 24.55, 93.15, 25.15),
  },
  {
    name: 'Kamrup Metro',
    state: 'Assam',
    coordinates: rectRing(91.55, 26.02, 92.05, 26.28),
  },
  {
    name: 'Wayanad District',
    state: 'Kerala',
    coordinates: rectRing(75.78, 11.4, 76.45, 11.98),
  },
  {
    name: 'Mangan District',
    state: 'Sikkim',
    coordinates: rectRing(88.2, 27.4, 88.85, 28.05),
  },
  {
    name: 'Chamoli District',
    state: 'Uttarakhand',
    coordinates: rectRing(79.1, 30.0, 80.05, 31.0),
  },
];
