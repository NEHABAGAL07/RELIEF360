import '@testing-library/jest-dom';
import React from 'react';
import { vi } from 'vitest';

if (typeof HTMLCanvasElement !== 'undefined') {
  HTMLCanvasElement.prototype.getContext = vi.fn(() => null) as unknown as typeof HTMLCanvasElement.prototype.getContext;
}

export const mockLeafletMapInstance = {
  flyTo: vi.fn(),
  fitBounds: vi.fn(),
  panTo: vi.fn(),
  zoomIn: vi.fn(),
  zoomOut: vi.fn(),
  invalidateSize: vi.fn(),
  on: vi.fn(),
  off: vi.fn(),
  getContainer: vi.fn(() => document.createElement('div')),
  getBounds: vi.fn(() => ({
    getWest: () => 70.0,
    getSouth: () => 18.0,
    getEast: () => 95.0,
    getNorth: () => 32.0,
  })),
};

vi.mock('leaflet', () => ({
  default: {
    divIcon: vi.fn((opts: Record<string, unknown>) => ({ _divIcon: opts })),
    DomEvent: {
      stopPropagation: vi.fn(),
    },
  },
}));

vi.mock('react-leaflet', () => {
  return {
    MapContainer: ({
      children,
      center,
      zoom,
      attributionControl,
    }: {
      children?: React.ReactNode;
      center?: [number, number];
      zoom?: number;
      attributionControl?: boolean;
    }) =>
      React.createElement(
        'div',
        {
          'data-testid': 'leaflet-map-container',
          'data-center': JSON.stringify(center),
          'data-zoom': String(zoom),
          'data-attribution-control':
            attributionControl !== undefined ? String(attributionControl) : '',
        },
        children
      ),
    TileLayer: ({
      url,
      className,
      zIndex,
      eventHandlers,
    }: {
      url: string;
      className?: string;
      zIndex?: number;
      eventHandlers?: Record<string, (...args: unknown[]) => void>;
    }) => {
      if (eventHandlers?.load) {
        const g = globalThis as Record<string, unknown>;
        const byUrl = (g.__tileHandlersByUrl as Record<string, Record<string, (...args: unknown[]) => void>>) || {};
        byUrl[url] = eventHandlers;
        g.__tileHandlersByUrl = byUrl;
        if (!g.__lastPendingTileHandlers) {
          g.__lastPendingTileHandlers = eventHandlers;
        }
      }
      return React.createElement('div', {
        'data-testid': 'leaflet-tile-layer',
        'data-url': url,
        'data-classname': className || '',
        'data-zindex': zIndex !== undefined ? String(zIndex) : '',
      });
    },
    Polygon: ({
      children,
      positions,
      eventHandlers,
    }: {
      children?: React.ReactNode;
      positions?: unknown;
      eventHandlers?: { click?: () => void };
    }) =>
      React.createElement(
        'div',
        {
          'data-testid': 'leaflet-polygon',
          'data-positions': JSON.stringify(positions),
          onClick: eventHandlers?.click,
        },
        children
      ),
    Polyline: ({
      children,
      positions,
      eventHandlers,
    }: {
      children?: React.ReactNode;
      positions?: unknown;
      eventHandlers?: { click?: () => void };
    }) =>
      React.createElement(
        'div',
        {
          'data-testid': 'leaflet-polyline',
          'data-positions': JSON.stringify(positions),
          onClick: eventHandlers?.click,
        },
        children
      ),
    Marker: React.forwardRef(
      (
        {
          children,
          position,
          eventHandlers,
        }: {
          children?: React.ReactNode;
          position?: [number, number];
          eventHandlers?: { click?: () => void };
        },
        ref: React.ForwardedRef<{ openPopup: () => void }>
      ) => {
        React.useImperativeHandle(ref, () => ({ openPopup: vi.fn() }));
        return React.createElement(
          'div',
          {
            'data-testid': 'leaflet-marker',
            'data-position': JSON.stringify(position),
            onClick: eventHandlers?.click,
          },
          children
        );
      }
    ),
    Popup: ({ children }: { children?: React.ReactNode }) =>
      React.createElement('div', { 'data-testid': 'leaflet-popup' }, children),
    Tooltip: ({ children }: { children?: React.ReactNode }) =>
      React.createElement('div', { 'data-testid': 'leaflet-tooltip' }, children),
    GeoJSON: () => React.createElement('div', { 'data-testid': 'leaflet-geojson' }),
    useMap: () => mockLeafletMapInstance,
    useMapEvents: (handlers: Record<string, (...args: unknown[]) => void>) => {
      (globalThis as Record<string, unknown>).__lastMapEventHandlers = handlers;
      return mockLeafletMapInstance;
    },
  };
});
