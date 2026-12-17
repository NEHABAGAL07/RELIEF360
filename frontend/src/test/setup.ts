import '@testing-library/jest-dom';
import { vi } from 'vitest';

// Mock maplibre-gl in jsdom unit tests where WebGL context is absent
vi.mock('maplibre-gl', () => {
  class MockMap {
    on = vi.fn();
    remove = vi.fn();
    addControl = vi.fn();
    fitBounds = vi.fn();
    flyTo = vi.fn();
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
