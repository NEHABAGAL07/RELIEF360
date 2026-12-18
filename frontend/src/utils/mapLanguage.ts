import type maplibregl from 'maplibre-gl';

/**
 * Deterministic MapLibre text-field expression prioritizing English (`name:en`)
 * and Latin transliterations (`name:latin`, `name:ja-Latn`, `name:ko-Latn`, `name:sr-Latn`),
 * falling back to `name` only when no English/Latin field is present in vector tiles.
 *
 * Intentionally avoids OpenMapTiles `name_en` / `name_int` prior to `name:latin` because
 * Planetiler populates those fields with raw native script whenever `name:en` is untagged.
 */
export const ENGLISH_NAME_TEXT_FIELD: maplibregl.ExpressionSpecification = [
  'coalesce',
  ['get', 'name:en'],
  ['get', 'name:latin'],
  ['get', 'name:ja-Latn'],
  ['get', 'name:ko-Latn'],
  ['get', 'name:sr-Latn'],
  ['get', 'name'],
];

export const OPENFREEMAP_DIRECT_STYLES: Record<string, string> = {
  osm_dark: 'https://tiles.openfreemap.org/styles/dark',
  dark: 'https://tiles.openfreemap.org/styles/dark',
  osm_standard: 'https://tiles.openfreemap.org/styles/liberty',
  liberty: 'https://tiles.openfreemap.org/styles/liberty',
  positron: 'https://tiles.openfreemap.org/styles/positron',
  fiord: 'https://tiles.openfreemap.org/styles/fiord',
};

export function isRouteShieldLayer(layerId: string, textField: unknown): boolean {
  const id = layerId.toLowerCase();
  if (id.includes('shield') || id.includes('highway_ref') || id.includes('highway_name_motorway')) {
    return true;
  }
  const serialized = JSON.stringify(textField ?? '');
  return serialized.includes('"ref"') && !serialized.includes('"name');
}

function applyDarkOperationalPalette(style: maplibregl.StyleSpecification): void {
  const layers = style.layers || [];
  for (const layer of layers) {
    const lid = layer.id || '';
    const rawPaint = ((layer as unknown as { paint?: Record<string, unknown> }).paint ??= {});
    if (lid === 'background') {
      rawPaint['background-color'] = '#080909';
    } else if (lid === 'water') {
      rawPaint['fill-color'] = '#0E2419';
    } else if (lid === 'waterway') {
      rawPaint['line-color'] = '#183D2B';
    } else if (lid === 'water_name' || lid === 'waterway_line_label') {
      rawPaint['text-color'] = '#FFFFFF';
      rawPaint['text-halo-color'] = '#0E2419';
      rawPaint['text-halo-width'] = 1.2;
    } else if (lid === 'boundary_country_z0-4' || lid === 'boundary_country_z5-') {
      rawPaint['line-color'] = '#A5AAA6';
    } else if (lid === 'boundary_state') {
      rawPaint['line-color'] = '#24563B';
    } else if (lid.startsWith('place_country_')) {
      rawPaint['text-color'] = '#FFFFFF';
      rawPaint['text-halo-color'] = '#080909';
    } else if (lid === 'place_state') {
      rawPaint['text-color'] = '#F5F5F2';
      rawPaint['text-halo-color'] = '#080909';
    } else if (lid === 'place_city_large' || lid === 'place_city') {
      rawPaint['text-color'] = '#FFFFFF';
      rawPaint['text-halo-color'] = '#080909';
    } else if (
      lid === 'place_town' ||
      lid === 'place_village' ||
      lid === 'place_suburb' ||
      lid === 'place_other' ||
      lid === 'highway_name_other'
    ) {
      rawPaint['text-color'] = '#A5AAA6';
      rawPaint['text-halo-color'] = '#080909';
    } else if (lid === 'highway_name_motorway') {
      rawPaint['text-color'] = '#F5F5F2';
    }
  }
}

export function isValidMapStyle(candidate: unknown): candidate is maplibregl.StyleSpecification {
  if (!candidate || typeof candidate !== 'object') return false;
  const obj = candidate as { layers?: unknown; version?: unknown };
  return Array.isArray(obj.layers) && obj.layers.length > 0 && typeof obj.version === 'number';
}

export function enforceEnglishVectorStyle(
  style: maplibregl.StyleSpecification,
  basemapId?: string
): maplibregl.StyleSpecification {
  const cloned = JSON.parse(JSON.stringify(style)) as maplibregl.StyleSpecification;
  for (const layer of cloned.layers || []) {
    if (layer.type !== 'symbol') continue;
    const layout = layer.layout as Record<string, unknown> | undefined;
    if (!layout || layout['text-field'] === undefined) continue;
    if (isRouteShieldLayer(layer.id, layout['text-field'])) continue;
    layout['text-field'] = JSON.parse(JSON.stringify(ENGLISH_NAME_TEXT_FIELD));
  }

  const meta = { ...((cloned.metadata as Record<string, unknown> | undefined) || {}) };
  if (basemapId === 'osm_dark' && meta['relief360:palette'] !== 'dark_operational') {
    applyDarkOperationalPalette(cloned);
    meta['relief360:palette'] = 'dark_operational';
  }
  meta['relief360:language'] = 'en';
  cloned.metadata = meta;
  return cloned;
}

export function applyEnglishLabelsToMapInstance(map: maplibregl.Map): void {
  const style = typeof map.getStyle === 'function' ? map.getStyle() : null;
  if (!style?.layers || typeof map.setLayoutProperty !== 'function') return;
  for (const layer of style.layers) {
    if (layer.type !== 'symbol') continue;
    const layout = layer.layout as Record<string, unknown> | undefined;
    if (!layout || layout['text-field'] === undefined) continue;
    if (isRouteShieldLayer(layer.id, layout['text-field'])) continue;
    try {
      map.setLayoutProperty(layer.id, 'text-field', ENGLISH_NAME_TEXT_FIELD);
    } catch {
      // Ignore transient style state while transitioning styles
    }
  }
}

export function formatCoordinatePair(lat: number, lon: number, decimals = 4): string {
  const latHem = lat >= 0 ? 'N' : 'S';
  const lonHem = lon >= 0 ? 'E' : 'W';
  return `${Math.abs(lat).toFixed(decimals)}° ${latHem}, ${Math.abs(lon).toFixed(decimals)}° ${lonHem}`;
}
