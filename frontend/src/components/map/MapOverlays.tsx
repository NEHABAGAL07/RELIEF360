import React from 'react';
import { Flame, Mountain, Satellite, Waves, Wind, X, Zap } from 'lucide-react';
import type {
  BasemapOption,
  CommandCenterMapLayersResponse,
  MapConfig,
  NationalIncidentMarkerDetail,
} from '../../types/relief360';
import { formatCoordinatePair } from '../../utils/mapLanguage';
import { ProvenanceBadge, SeverityBadge } from '../StatusBadges';

interface MapOverlaysProps {
  compareMode: boolean;
  splitPct: number;
  setSplitPct: React.Dispatch<React.SetStateAction<number>>;
  mapError: string | null;
  terrainEnabled: boolean;
  mapConfig: MapConfig | null;
  commandCenterMode: boolean;
  legendOpen: boolean;
  setLegendOpen: React.Dispatch<React.SetStateAction<boolean>>;
  nationalMapData: CommandCenterMapLayersResponse | null;
  popupIncident: NationalIncidentMarkerDetail | null;
  setPopupIncident: React.Dispatch<React.SetStateAction<NationalIncidentMarkerDetail | null>>;
  hoverCoords: [number, number] | null;
  activeBasemap: BasemapOption;
}

export const MapOverlays: React.FC<MapOverlaysProps> = ({
  compareMode,
  splitPct,
  setSplitPct,
  mapError,
  terrainEnabled,
  mapConfig,
  commandCenterMode,
  legendOpen,
  setLegendOpen,
  nationalMapData,
  popupIncident,
  setPopupIncident,
  hoverCoords,
  activeBasemap,
}) => {
  return (
    <>
      {/* Before/After Swipe Comparison Overlay */}
      {compareMode && (
        <div className="pointer-events-none absolute inset-0 z-10 flex">
          <div
            style={{ width: `${splitPct}%` }}
            className="relative h-full border-r-2 border-[#24563B] bg-[#080909]/25 backdrop-grayscale-[0.4] dark:bg-[#080909]/45"
          >
            <span className="r360-panel absolute top-24 left-2.5 max-w-[44vw] truncate rounded-md px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-[var(--text-primary)] sm:top-16 sm:left-4 sm:max-w-none">
              Pre-Event Baseline (No Flood Mask)
            </span>
          </div>
          <div className="relative flex-1">
            <span className="r360-panel absolute top-24 right-12 max-w-[42vw] truncate rounded-md px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-[var(--accent-text)] sm:top-16 sm:right-14 sm:max-w-none">
              Post-Event Flood Extent
            </span>
          </div>
          <div className="r360-panel pointer-events-auto absolute bottom-10 left-1/2 flex w-[calc(100%-1.5rem)] max-w-xs -translate-x-1/2 items-center gap-2 rounded-lg px-3 py-1.5 text-[11px] sm:bottom-12 sm:w-auto sm:max-w-none">
            <span className="shrink-0 text-[var(--text-secondary)]">Swipe:</span>
            <input
              type="range"
              min={10}
              max={90}
              value={splitPct}
              onChange={(e) => setSplitPct(Number(e.target.value))}
              aria-label="Before and after comparison swipe"
              className="min-w-0 flex-1 accent-[var(--accent-primary)] sm:w-36 sm:flex-none"
            />
            <span className="shrink-0 font-mono-data text-[var(--accent-text)]">{splitPct}%</span>
          </div>
        </div>
      )}

      {mapError && (
        <div className="absolute inset-0 z-20 flex items-center justify-center bg-[var(--bg-canvas)]/92 p-6 text-center text-xs text-[var(--text-secondary)]">
          <div>
            <div className="font-semibold text-[var(--status-critical-text)]">
              Interactive Map Fallback
            </div>
            <p className="mt-1 text-[var(--text-muted)]">{mapError}</p>
          </div>
        </div>
      )}

      {/* Terrain unavailable honest notice */}
      {terrainEnabled && !mapConfig?.terrain.enabled && (
        <div className="r360-badge-warning absolute bottom-24 left-3 z-10 max-w-[calc(100%-1.5rem)] rounded-lg px-2.5 py-1.5 text-[11px] shadow-lg backdrop-blur-md sm:bottom-20 sm:left-16 sm:max-w-xs">
          {mapConfig?.terrain.notice ||
            'Terrain DEM tile source not configured; showing 2D elevation fallback.'}
        </div>
      )}

      {/* Command Center Satellite Observation & Map Legend */}
      {commandCenterMode && (
        <>
          <div className="pointer-events-none absolute inset-x-2.5 bottom-8 z-10 flex flex-col items-start gap-1.5 sm:inset-x-3 sm:bottom-11 sm:flex-row sm:items-end sm:justify-between">
            {legendOpen ? (
              <div className="r360-panel pointer-events-auto w-full max-w-xs space-y-1.5 rounded-lg p-2.5 text-[10px] text-[var(--text-secondary)] backdrop-blur-md">
                <div className="flex items-center justify-between gap-4 border-b border-[var(--border-subtle)] pb-1">
                  <span className="font-semibold uppercase tracking-wider text-[var(--text-primary)]">
                    Map Legend
                  </span>
                  <button
                    type="button"
                    onClick={() => setLegendOpen(false)}
                    aria-label="Close legend"
                    className="text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="flex items-center gap-1">
                    <span className="h-2.5 w-2.5 rounded-full bg-[#8F252D] ring-1 ring-[#FFFFFF]/40" />
                    Critical
                  </span>
                  <span className="flex items-center gap-1">
                    <span className="h-2.5 w-2.5 rounded-full bg-[#183D2B] ring-1 ring-[#FFFFFF]/35" />
                    High
                  </span>
                  <span className="flex items-center gap-1">
                    <span className="h-2.5 w-2.5 rounded-full bg-[#24563B]" />
                    Moderate
                  </span>
                  <span className="flex items-center gap-1">
                    <span className="h-2.5 w-2.5 rounded-full bg-[#A5AAA6]" />
                    Low
                  </span>
                </div>
                <div className="flex flex-wrap items-center gap-2.5 text-[var(--text-secondary)]">
                  <span className="flex items-center gap-1">
                    <Waves className="h-3 w-3 text-[#24563B] dark:text-[#FFFFFF]" />
                    Flood
                  </span>
                  <span className="flex items-center gap-1">
                    <Wind className="h-3 w-3 text-[#183D2B] dark:text-[#A5AAA6]" />
                    Cyclone
                  </span>
                  <span className="flex items-center gap-1">
                    <Zap className="h-3 w-3 text-[#8F252D]" />
                    Quake
                  </span>
                  <span className="flex items-center gap-1">
                    <Mountain className="h-3 w-3 text-[#A5AAA6]" />
                    Landslide
                  </span>
                  <span className="flex items-center gap-1">
                    <Flame className="h-3 w-3 text-[#8F252D]" />
                    Fire
                  </span>
                </div>
              </div>
            ) : (
              <div />
            )}

            <div className="r360-panel pointer-events-auto hidden max-w-xs rounded-lg px-2.5 py-1.5 text-[10px] text-[var(--text-secondary)] backdrop-blur-md sm:block">
              <div className="flex items-center gap-1.5 font-semibold text-[var(--accent-text)]">
                <Satellite className="h-3 w-3 shrink-0" />
                <span>Last Satellite Observation</span>
                {nationalMapData?.observation_summary?.is_demo && <ProvenanceBadge isDemo />}
              </div>
              <div className="mt-0.5 font-mono-data text-[var(--text-primary)]">
                {nationalMapData?.observation_summary?.last_observation_time
                  ? new Date(
                      nationalMapData.observation_summary.last_observation_time
                    ).toLocaleString()
                  : 'Not recorded'}
                {nationalMapData?.observation_summary?.sensor
                  ? ` · ${nationalMapData.observation_summary.sensor}`
                  : ''}
              </div>
              <div className="text-[var(--text-muted)]">
                {nationalMapData?.observation_summary?.notice || 'Awaiting observation metadata'}
              </div>
            </div>
          </div>

          {popupIncident && (
            <div
              role="dialog"
              aria-label="Selected incident popup"
              className="r360-panel r360-modal-enter pointer-events-auto absolute inset-x-2.5 bottom-10 z-20 max-h-[60%] space-y-2 overflow-y-auto rounded-lg border-[var(--accent-primary)]/40 p-3 text-xs text-[var(--text-secondary)] backdrop-blur-md sm:inset-x-auto sm:bottom-auto sm:top-14 sm:right-12 sm:w-72"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-1">
                    <SeverityBadge severity={popupIncident.severity} />
                    <ProvenanceBadge
                      isDemo={popupIncident.is_demo}
                      mode={popupIncident.mode}
                      dataRole={popupIncident.data_role}
                      verificationStatus={popupIncident.verification_status}
                    />
                  </div>
                  <div className="mt-1 font-semibold leading-snug text-[var(--text-primary)]">
                    {popupIncident.name}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setPopupIncident(null)}
                  aria-label="Close incident popup"
                  className="rounded-md p-0.5 text-[var(--text-muted)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
              <div className="grid grid-cols-2 gap-1.5 text-[11px]">
                <div className="r360-surface rounded-md px-2 py-1">
                  <div className="text-[10px] text-[var(--text-muted)]">Location</div>
                  <div className="truncate text-[var(--text-primary)]">{popupIncident.location}</div>
                </div>
                <div className="r360-surface rounded-md px-2 py-1">
                  <div className="text-[10px] text-[var(--text-muted)]">Affected Pop.</div>
                  <div className="font-mono-data text-[var(--text-primary)]">
                    {popupIncident.affected_population !== null &&
                    popupIncident.affected_population !== undefined
                      ? popupIncident.affected_population.toLocaleString()
                      : 'Unavailable'}
                  </div>
                </div>
              </div>
              <div className="flex items-center justify-between font-mono-data text-[10px] text-[var(--text-muted)]">
                <span>
                  Coords: {popupIncident.coordinates[1].toFixed(3)},{' '}
                  {popupIncident.coordinates[0].toFixed(3)}
                </span>
                <span>Missions: {popupIncident.active_missions_count}</span>
              </div>
            </div>
          )}
        </>
      )}

      {/* Live Cursor Coordinate Readout */}
      {hoverCoords && (
        <div className="r360-panel pointer-events-none absolute bottom-2 left-28 z-10 hidden rounded-md px-2 py-0.5 font-mono-data text-[10px] text-[var(--text-secondary)] backdrop-blur-md sm:block">
          {formatCoordinatePair(hoverCoords[1], hoverCoords[0])}
        </div>
      )}

      {/* Visible Basemap Attribution & Non-Analysis Disclaimer */}
      <div className="r360-panel pointer-events-none absolute bottom-2 left-1/2 z-10 hidden max-w-[55%] -translate-x-1/2 truncate rounded-md px-2.5 py-1 text-[10px] text-[var(--text-muted)] backdrop-blur-md sm:block">
        <span className="font-medium text-[var(--text-primary)]">Basemap:</span>{' '}
        {activeBasemap.attribution} · <span>{activeBasemap.notice}</span>
      </div>
    </>
  );
};
