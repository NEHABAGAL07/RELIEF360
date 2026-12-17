import '@testing-library/jest-dom';
import { vi } from 'vitest';

if (typeof HTMLCanvasElement !== 'undefined') {
  HTMLCanvasElement.prototype.getContext = vi.fn(() => null) as unknown as typeof HTMLCanvasElement.prototype.getContext;
}

// Mock maplibre-gl in jsdom unit tests where WebGL context is absent
vi.mock('maplibre-gl', () => {
  class MockMap {
    on = vi.fn();
    off = vi.fn();
    remove = vi.fn();
    addControl = vi.fn();
    fitBounds = vi.fn();
    flyTo = vi.fn();
    jumpTo = vi.fn();
    easeTo = vi.fn();
    resize = vi.fn();
    setProjection = vi.fn();
    getCenter = vi.fn(() => ({ lng: 78.9629, lat: 22.5937 }));
    getZoom = vi.fn(() => 4.3);
    getBearing = vi.fn(() => 0);
    getPitch = vi.fn(() => 0);
    hasImage = vi.fn(() => false);
    addImage = vi.fn();
    getStyle = vi.fn(() => ({ version: 8, sources: {}, layers: [] }));
    setStyle = vi.fn();
    getLayer = vi.fn(() => undefined);
    getSource = vi.fn(() => undefined);
    addSource = vi.fn();
    addLayer = vi.fn();
    setLayoutProperty = vi.fn();
    setPaintProperty = vi.fn();
    getCanvas = vi.fn(() => ({ style: {} }));
  }
  return {
    default: {
      Map: MockMap,
      NavigationControl: vi.fn(),
      ScaleControl: vi.fn(),
      AttributionControl: vi.fn(),
    },
  };
});
