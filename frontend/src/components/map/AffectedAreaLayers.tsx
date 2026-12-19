import React, { useEffect, useMemo, useState } from 'react';
import { Polygon, Polyline, Marker, Popup, useMap } from 'react-leaflet';
import L, { type PathOptions } from 'leaflet';
import type {
  AffectedAreaAnnotationPoint,
  AffectedAreaPolygon,
} from '../../types/mapTypes';

export interface HazardPolygonTheme {
  fillColor: string;
  fillOpacity: number;
  borderColor: string;
  weight: number;
  opacity: number;
  dashArray?: string;
  label: string;
}

/**
 * Resolve realistic GIS cartographic polygon styles per hazard type.
 * Avoids neon glows or thick cartoon borders so satellite terrain remains legible.
 */
export function getHazardPolygonStyle(
  hazardType: string,
  severity: string,
  isEstimatedBoundary: boolean
): HazardPolygonTheme {
  const h = (hazardType || 'flood').toLowerCase();
  const s = (severity || 'unknown').toLowerCase();

  if (h.includes('landslide') || h.includes('debris') || h.includes('mud')) {
    return {
      fillColor: '#8B1A1A',
      fillOpacity: s === 'critical' ? 0.44 : 0.36,
      borderColor: '#F1F5F9',
      weight: 1.65,
      opacity: 0.92,
      dashArray: isEstimatedBoundary ? '5 4' : undefined,
      label: 'Landslide Scar / Runout',
    };
  }

  if (h.includes('wildfire') || h.includes('fire')) {
    return {
      fillColor: '#7F1D1D',
      fillOpacity: 0.4,
      borderColor: '#FDE68A',
      weight: 1.5,
      opacity: 0.88,
      dashArray: isEstimatedBoundary ? '5 4' : undefined,
      label: 'Burned Area Perimeter',
    };
  }

  if (h.includes('cyclone') || h.includes('storm')) {
    return {
      fillColor: '#92400E',
      fillOpacity: 0.26,
      borderColor: '#F5E6CA',
      weight: 1.6,
      opacity: 0.88,
      dashArray: '6 4',
      label: 'Cyclone Impact Swath',
    };
  }

  if (h.includes('earthquake') || h.includes('seismic')) {
    return {
      fillColor: '#7C2D12',
      fillOpacity: 0.28,
      borderColor: '#FECDD3',
      weight: 1.5,
      opacity: 0.85,
      dashArray: '5 4',
      label: 'Seismic Intensity Zone',
    };
  }

  // Default: Flood / Flash Flood / GLOF terrain-following inundation
  const floodFill =
    s === 'critical' ? '#8B1A1A' : s === 'high' ? '#9A3412' : '#0369A1';
  return {
    fillColor: floodFill,
    fillOpacity: s === 'critical' ? 0.4 : 0.34,
    borderColor: '#E2E8F0',
    weight: 1.4,
    opacity: 0.88,
    dashArray: isEstimatedBoundary ? '5 4' : undefined,
    label: 'Inundation / Flood Corridor',
  };
}

function createTextCalloutIcon(
  title: string,
  subtitle?: string,
  variant: 'crown_toe' | 'area_callout' | 'settlement' = 'crown_toe'
) {
  const safeTitle = title.replace(/[<>&"]/g, '');
  const safeSub = subtitle ? subtitle.replace(/[<>&"]/g, '') : '';

  if (variant === 'area_callout') {
    return L.divIcon({
      className: 'gis-area-callout-icon',
      iconSize: [148, 22],
      iconAnchor: [74, 11],
      html: `<div style="font-family: ui-sans-serif, system-ui, sans-serif; font-size: 10.5px; font-style: italic; font-weight: 600; color: #FDE047; text-shadow: 0 1px 3px rgba(0,0,0,0.95), 0 0 6px rgba(0,0,0,0.85); white-space: nowrap; pointer-events: none;">${safeTitle}</div>`,
    });
  }

  if (variant === 'settlement') {
    return L.divIcon({
      className: 'gis-settlement-callout-icon',
      iconSize: [110, 20],
      iconAnchor: [55, 10],
      html: `<div style="display:inline-flex;align-items:center;gap:4px;font-family:ui-sans-serif,system-ui,sans-serif;font-size:10.5px;font-weight:700;color:#F8FAFC;text-shadow:0 1px 3px rgba(0,0,0,0.98),0 0 5px rgba(0,0,0,0.9);white-space:nowrap;pointer-events:none;"><span style="width:5px;height:5px;border-radius:9999px;background:#F8FAFC;border:1px solid #0F172A;display:inline-block;"></span>${safeTitle}</div>`,
    });
  }

  return L.divIcon({
    className: 'gis-crown-toe-icon',
    iconSize: [170, 34],
    iconAnchor: [28, 12],
    html: `<div style="display:flex;flex-direction:column;align-items:flex-start;pointer-events:none;">
      <span style="font-family:ui-monospace,monospace;font-size:11px;font-weight:800;letter-spacing:0.08em;color:#F8FAFC;background:rgba(15,23,42,0.78);border:1px solid rgba(248,250,252,0.38);padding:1px 6px;border-radius:3px;box-shadow:0 1px 4px rgba(0,0,0,0.65);">${safeTitle}</span>
      ${safeSub ? `<span style="margin-top:2px;font-family:ui-sans-serif,system-ui,sans-serif;font-size:9.5px;font-weight:500;color:#E2E8F0;text-shadow:0 1px 3px rgba(0,0,0,0.95);white-space:nowrap;">${safeSub}</span>` : ''}
    </div>`,
  });
}

function createFlowArrowIcon(bearingDeg: number) {
  return L.divIcon({
    className: 'gis-flow-arrow-icon',
    iconSize: [16, 16],
    iconAnchor: [8, 8],
    html: `<svg width="16" height="16" viewBox="0 0 16 16" style="transform: rotate(${bearingDeg}deg); filter: drop-shadow(0 1px 2px rgba(0,0,0,0.85)); pointer-events: none;">
      <path d="M8 1 L13 12 L8 9.2 L3 12 Z" fill="#FACC15" stroke="#1E293B" stroke-width="0.8" />
    </svg>`,
  });
}

function computeBearingDeg(from: [number, number], to: [number, number]): number {
  const dLat = to[0] - from[0];
  const dLon = (to[1] - from[1]) * Math.cos((from[0] * Math.PI) / 180);
  const rad = Math.atan2(dLon, dLat);
  return (rad * 180) / Math.PI;
}

export const AffectedAreaLayers: React.FC<{
  affectedAreas: AffectedAreaPolygon[];
  onSelectItem: (item: { type: string; data: unknown }) => void;
}> = ({ affectedAreas, onSelectItem }) => {
  const map = useMap();
  const [zoomLevel, setZoomLevel] = useState<number>(() =>
    typeof (map as unknown as { getZoom?: () => number }).getZoom === 'function'
      ? (map as unknown as { getZoom: () => number }).getZoom()
      : 10
  );

  useEffect(() => {
    const m = map as unknown as {
      getZoom?: () => number;
      on?: (ev: string, fn: () => void) => void;
      off?: (ev: string, fn: () => void) => void;
    };
    const onZoomEnd = () => {
      if (typeof m.getZoom === 'function') {
        setZoomLevel(m.getZoom());
      }
    };
    m.on?.('zoomend', onZoomEnd);
    return () => {
      m.off?.('zoomend', onZoomEnd);
    };
  }, [map]);

  if (!affectedAreas.length) return null;

  return (
    <>
      {affectedAreas.map((area) => {
        const theme = getHazardPolygonStyle(
          area.hazardType,
          area.severity,
          area.isEstimatedBoundary
        );
        const pathOpts: PathOptions = {
          color: theme.borderColor,
          fillColor: theme.fillColor,
          fillOpacity: theme.fillOpacity,
          weight: theme.weight,
          opacity: theme.opacity,
          dashArray: theme.dashArray,
          lineJoin: 'round',
        };

        const ann = area.annotations;
        const showDetailedAnnotations = Boolean(ann) && zoomLevel >= 10;
        const flowPath = ann?.flow_path || [];
        const flowArrowPos =
          flowPath.length >= 2 ? flowPath[Math.floor(flowPath.length / 2)] : null;
        const flowBearing =
          flowPath.length >= 2
            ? computeBearingDeg(flowPath[0], flowPath[flowPath.length - 1])
            : 180;

        const calloutMarkers: Array<{
          key: string;
          pt: AffectedAreaAnnotationPoint;
          variant: 'crown_toe' | 'area_callout' | 'settlement';
        }> = [];

        if (showDetailedAnnotations && ann) {
          if (ann.crown) {
            calloutMarkers.push({
              key: `${area.id}-crown`,
              pt: ann.crown,
              variant: 'crown_toe',
            });
          }
          if (ann.toe) {
            calloutMarkers.push({
              key: `${area.id}-toe`,
              pt: ann.toe,
              variant: 'crown_toe',
            });
          }
          (ann.area_callouts || []).forEach((pt, idx) => {
            calloutMarkers.push({
              key: `${area.id}-area-${idx}`,
              pt,
              variant: 'area_callout',
            });
          });
          if (zoomLevel >= 11.5) {
            (ann.settlements || []).forEach((pt, idx) => {
              calloutMarkers.push({
                key: `${area.id}-set-${idx}`,
                pt,
                variant: 'settlement',
              });
            });
          }
        }

        return (
          <React.Fragment key={`affected-area-wrap-${area.id}`}>
            {area.positions.map((ring, ringIdx) => (
              <Polygon
                key={`affected-area-${area.id}-${ringIdx}`}
                positions={ring}
                pathOptions={pathOpts}
                eventHandlers={{
                  click: () => onSelectItem({ type: 'affected_area', data: area }),
                }}
              >
                <Popup className="dark-popup">
                  <div className="p-1 min-w-[230px] max-w-[290px] text-slate-900">
                    <div className="flex items-center justify-between gap-2 pb-1.5 mb-1.5 border-b border-slate-200">
                      <span className="text-[11px] font-bold uppercase tracking-wider text-[#8B1A1A]">
                        {area.hazardType}
                      </span>
                      <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 uppercase">
                        {area.severity}
                      </span>
                    </div>
                    <div className="text-xs font-bold leading-snug text-slate-900 mb-1.5">
                      {area.name}
                    </div>
                    <div className="space-y-1 text-[11px] text-slate-700">
                      <div>
                        <span className="font-semibold">Footprint Area:</span>{' '}
                        {typeof area.areaKm2 === 'number'
                          ? `${area.areaKm2.toFixed(2)} km²`
                          : 'Unavailable'}
                      </div>
                      <div>
                        <span className="font-semibold">Classification:</span>{' '}
                        {area.isEstimatedBoundary
                          ? 'Bounding Box Estimate'
                          : area.dataRole === 'historical_reference'
                          ? 'Historical Reference Trace'
                          : area.dataRole}
                      </div>
                      <div>
                        <span className="font-semibold">Confidence:</span>{' '}
                        {typeof area.confidence === 'number'
                          ? `${Math.round(area.confidence * 100)}%`
                          : 'Not quantified'}
                      </div>
                      <div>
                        <span className="font-semibold">Source:</span> {area.sourceData}
                      </div>
                      {area.processingTimestamp && (
                        <div>
                          <span className="font-semibold">Date:</span>{' '}
                          {new Date(area.processingTimestamp).toISOString().slice(0, 10)}
                        </div>
                      )}
                      {area.limitations && (
                        <div className="pt-1 mt-1 border-t border-slate-200 text-[10px] text-slate-500">
                          {area.limitations}
                        </div>
                      )}
                    </div>
                  </div>
                </Popup>
              </Polygon>
            ))}

            {showDetailedAnnotations && flowPath.length >= 2 && (
              <Polyline
                positions={flowPath}
                pathOptions={{
                  color: '#FACC15',
                  weight: 2,
                  opacity: 0.9,
                  dashArray: '4 3',
                }}
                interactive={false}
              />
            )}

            {showDetailedAnnotations && flowArrowPos && (
              <Marker
                position={flowArrowPos}
                icon={createFlowArrowIcon(flowBearing)}
                interactive={false}
              />
            )}

            {calloutMarkers.map((item) => (
              <Marker
                key={item.key}
                position={[item.pt.lat, item.pt.lon]}
                icon={createTextCalloutIcon(
                  item.pt.label,
                  item.pt.subtitle,
                  item.variant
                )}
                interactive={false}
              />
            ))}
          </React.Fragment>
        );
      })}
    </>
  );
};

function pickScaleDistanceMeters(metersPerPx: number, targetPx = 84): number {
  const rawMeters = metersPerPx * targetPx;
  const steps = [50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000, 50000, 100000, 200000, 500000];
  for (const step of steps) {
    if (step >= rawMeters) return step;
  }
  return 500000;
}

export const MapScaleAndNorthHud: React.FC = () => {
  const map = useMap();
  const [viewState, setViewState] = useState<{ zoom: number; lat: number }>(() => {
    const m = map as unknown as {
      getZoom?: () => number;
      getCenter?: () => { lat: number };
    };
    return {
      zoom: typeof m.getZoom === 'function' ? m.getZoom() : 5,
      lat: typeof m.getCenter === 'function' ? m.getCenter().lat : 22.6,
    };
  });

  useEffect(() => {
    const m = map as unknown as {
      getZoom?: () => number;
      getCenter?: () => { lat: number };
      on?: (ev: string, fn: () => void) => void;
      off?: (ev: string, fn: () => void) => void;
    };
    const syncView = () => {
      setViewState({
        zoom: typeof m.getZoom === 'function' ? m.getZoom() : 5,
        lat: typeof m.getCenter === 'function' ? m.getCenter().lat : 22.6,
      });
    };
    m.on?.('zoomend', syncView);
    m.on?.('moveend', syncView);
    return () => {
      m.off?.('zoomend', syncView);
      m.off?.('moveend', syncView);
    };
  }, [map]);

  const { label, widthPx } = useMemo(() => {
    const latRad = (viewState.lat * Math.PI) / 180;
    const metersPerPx = (156543.03392 * Math.cos(latRad)) / Math.pow(2, viewState.zoom);
    const safeMetersPerPx = Math.max(0.1, metersPerPx);
    const distM = pickScaleDistanceMeters(safeMetersPerPx);
    const px = Math.min(130, Math.max(44, Math.round(distM / safeMetersPerPx)));
    const text = distM >= 1000 ? `${distM / 1000} km` : `${distM} m`;
    return { label: text, widthPx: px };
  }, [viewState.lat, viewState.zoom]);

  return (
    <div
      data-testid="map-scale-north-hud"
      className="pointer-events-none absolute bottom-3 right-4 z-[1000] flex items-end gap-3 select-none"
    >
      {/* Cartographic Scale Bracket */}
      <div className="flex flex-col items-center bg-[#090d16]/75 backdrop-blur-sm px-2 py-1 rounded border border-slate-700/60 shadow-lg">
        <span className="text-[10px] font-mono font-semibold text-slate-100 leading-none mb-1">
          {label}
        </span>
        <div
          style={{ width: `${widthPx}px` }}
          className="h-1.5 border-b-2 border-l-2 border-r-2 border-slate-100"
        />
      </div>

      {/* True North Arrow */}
      <div
        aria-label="North arrow"
        className="flex flex-col items-center justify-center bg-[#090d16]/75 backdrop-blur-sm px-1.5 py-1 rounded border border-slate-700/60 shadow-lg"
        title="True North"
      >
        <span className="text-[9px] font-mono font-bold text-slate-100 leading-none mb-0.5">
          N
        </span>
        <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true">
          <path d="M8 1 L12 14 L8 11 L4 14 Z" fill="#F8FAFC" />
          <path d="M8 1 L12 14 L8 11 Z" fill="#94A3B8" />
        </svg>
      </div>
    </div>
  );
};
