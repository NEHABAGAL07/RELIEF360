import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Bookmark,
  Compass,
  MapPin,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  X,
} from 'lucide-react';
import { apiClient } from '../api/client';
import { useIncident } from '../context/IncidentContext';
import { Relief360Map } from '../components/Relief360Map';
import { CollapsibleSection } from '../components/ui';
import type { Incident, PlaceSearchResult } from '../types/relief360';

const field =
  'w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 text-[var(--text-primary)]';

function formatPlaceHierarchy(p: PlaceSearchResult): string {
  const parts: string[] = [];
  if (p.subdistrict && p.subdistrict.toLowerCase() !== p.name.toLowerCase()) {
    parts.push(p.subdistrict);
  }
  if (p.district && p.district.toLowerCase() !== p.name.toLowerCase()) {
    parts.push(p.district);
  }
  if (p.state && p.state.toLowerCase() !== p.name.toLowerCase()) {
    parts.push(p.state);
  }
  if (p.country) {
    parts.push(p.country);
  }
  return parts.length > 0 ? parts.join(' · ') : p.display_name;
}

export function ExplorePage() {
  const { activeIncident, refreshIncidents, selectIncident } = useIncident();
  const [explorerOpen, setExplorerOpen] = useState(true);
  const [listFilter, setListFilter] = useState<'all' | 'saved'>('all');
  const [q, setQ] = useState('');
  const [hazard, setHazard] = useState('');
  const [places, setPlaces] = useState<PlaceSearchResult[]>([]);
  const [placesLoading, setPlacesLoading] = useState(false);
  const [placesError, setPlacesError] = useState<string | null>(null);
  const [hasSearched, setHasSearched] = useState(false);
  const [showAllPlaces, setShowAllPlaces] = useState(false);
  const [selectedPlaceId, setSelectedPlaceId] = useState<string | null>(null);
  const [items, setItems] = useState<Incident[]>([]);
  const [saved, setSaved] = useState<string[]>([]);
  const [target, setTarget] = useState<{
    center?: [number, number];
    bbox?: [number, number, number, number];
    key?: number;
  } | null>(null);
  const [note, setNote] = useState('');
  const searchSeqRef = useRef(0);

  const fail = (e: unknown) => setNote(e instanceof Error ? e.message : 'Request failed.');

  const load = useCallback(() => {
    apiClient
      .listIncidents({ hazard: hazard || undefined, page_size: 50 })
      .then((r) => {
        setItems(r.items);
        setNote((prev) => (prev.startsWith('Rate limit') || prev.startsWith('HTTP ') ? '' : prev));
      })
      .catch(fail);
    apiClient
      .listSavedIncidents()
      .then((r) => setSaved(r.incident_ids))
      .catch(fail);
  }, [hazard]);
  useEffect(load, [load]);

  const ctxState = activeIncident?.state;
  const ctxDistrict = activeIncident?.district;
  const ctxLat = activeIncident?.centroid?.[1];
  const ctxLon = activeIncident?.centroid?.[0];

  const executeSearch = useCallback(
    async (rawQuery: string) => {
      const cleaned = rawQuery.trim();
      if (cleaned.length < 2) {
        searchSeqRef.current += 1;
        setPlaces([]);
        setPlacesError(null);
        setHasSearched(false);
        setPlacesLoading(false);
        return;
      }

      const seq = ++searchSeqRef.current;
      setPlacesLoading(true);
      setPlacesError(null);
      setShowAllPlaces(false);

      try {
        const res = await apiClient.searchPlaces(cleaned, 8, {
          state: ctxState,
          district: ctxDistrict,
          lat: ctxLat,
          lon: ctxLon,
        });
        if (seq !== searchSeqRef.current) return;
        setHasSearched(true);
        setPlaces(res.results || []);
        if (res.status === 'error' || (res.results?.length === 0 && res.error)) {
          setPlacesError(res.error || 'No locations matched your query.');
        }
      } catch (err) {
        if (seq !== searchSeqRef.current) return;
        setHasSearched(true);
        setPlaces([]);
        setPlacesError(err instanceof Error ? err.message : 'Location search failed.');
      } finally {
        if (seq === searchSeqRef.current) {
          setPlacesLoading(false);
        }
      }
    },
    [ctxState, ctxDistrict, ctxLat, ctxLon]
  );

  // Debounced live search (320ms) as the user types
  useEffect(() => {
    const trimmed = q.trim();
    if (!trimmed) {
      searchSeqRef.current += 1;
      setPlaces([]);
      setPlacesError(null);
      setHasSearched(false);
      setPlacesLoading(false);
      return;
    }
    if (trimmed.length < 2) return;
    const timer = window.setTimeout(() => {
      void executeSearch(trimmed);
    }, 320);
    return () => window.clearTimeout(timer);
  }, [q, executeSearch]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    void executeSearch(q);
  };

  const run = (p: Promise<unknown>) =>
    p
      .then(async () => {
        await refreshIncidents();
        load();
      })
      .catch(fail);

  const visiblePlaces = showAllPlaces ? places : places.slice(0, 5);

  const displayedItems = useMemo(() => {
    if (listFilter === 'saved') {
      return items.filter((i) => saved.includes(i.id));
    }
    return items;
  }, [items, listFilter, saved]);

  return (
    <div
      data-testid="explore-canvas-root"
      className="relative h-full w-full overflow-hidden bg-[var(--bg-canvas)]"
    >
      {/* Full-Screen Dominant Geospatial Map Workspace */}
      <div data-testid="explore-map-stage" className="absolute inset-0 h-full w-full">
        <Relief360Map heightClass="h-full" flyToTarget={target} />
      </div>

      {/* Contextual Floating Collapsible Disaster Explorer Overlay */}
      {!explorerOpen ? (
        <div className="pointer-events-none absolute top-14 left-2.5 z-[1020] flex items-center gap-2">
          <button
            type="button"
            data-testid="explore-collapsed-pill"
            onClick={() => setExplorerOpen(true)}
            aria-label="Open disaster explorer"
            aria-expanded={false}
            className="pointer-events-auto inline-flex items-center gap-2 rounded-xl border border-black/15 bg-white/90 px-3 py-2 text-xs font-semibold text-[#080909] shadow-xl backdrop-blur-xl transition-all duration-200 hover:border-[#183D2B] dark:border-white/15 dark:bg-[#0b101b]/92 dark:text-white dark:hover:border-[#24563B]"
          >
            <PanelLeftOpen className="h-3.5 w-3.5 text-[#183D2B] dark:text-[#24563B]" />
            <span>Explore Disasters</span>
            <span className="rounded-full bg-[var(--bg-surface)] px-1.5 py-0.5 font-mono-data text-[10px] text-[var(--text-secondary)]">
              {items.length}
            </span>
          </button>
        </div>
      ) : (
        <aside
          data-testid="explore-floating-drawer"
          aria-label="Disaster explorer panel"
          className="absolute top-14 left-2.5 z-[1020] flex max-h-[calc(100%-7.75rem)] w-[calc(100vw-1.25rem)] max-w-[356px] flex-col overflow-hidden rounded-2xl border border-black/15 bg-white/92 text-xs shadow-2xl backdrop-blur-xl transition-all duration-200 dark:border-white/12 dark:bg-[#0a0f1a]/92"
        >
          {/* Floating Panel Header */}
          <div className="flex shrink-0 items-center justify-between gap-2 border-b border-[var(--border-subtle)] px-3.5 py-2.5">
            <div className="flex min-w-0 items-center gap-2">
              <Compass className="h-4 w-4 shrink-0 text-[#183D2B] dark:text-[#24563B]" />
              <div className="min-w-0">
                <h1 className="truncate text-sm font-semibold leading-tight text-[var(--text-primary)]">
                  Explore Disasters
                </h1>
                <p className="truncate text-[10px] text-[var(--text-muted)]">
                  Places, archives &amp; live USGS feed
                </p>
              </div>
            </div>

            <button
              type="button"
              onClick={() => setExplorerOpen(false)}
              aria-label="Collapse disaster explorer"
              aria-expanded={true}
              title="Collapse explorer to expand map"
              className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-muted)] transition-colors hover:border-[var(--border-strong)] hover:text-[var(--text-primary)]"
            >
              <PanelLeftClose className="h-3.5 w-3.5" />
            </button>
          </div>

          {/* Scrollable Explorer Body */}
          <div className="min-h-0 flex-1 space-y-3 overflow-y-auto overscroll-contain p-3">
            <form onSubmit={handleSubmit} className="flex gap-1.5">
              <div className="relative flex-1">
                <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-muted)]" />
                <input
                  className="r360-input w-full rounded-lg py-1.5 pl-8 pr-7 text-xs"
                  required
                  minLength={2}
                  value={q}
                  onChange={(e) => setQ(e.target.value)}
                  placeholder="City, district, river or country..."
                  aria-label="Place name"
                />
                {q && (
                  <button
                    type="button"
                    aria-label="Clear search query"
                    onClick={() => {
                      searchSeqRef.current += 1;
                      setQ('');
                      setPlaces([]);
                      setPlacesError(null);
                      setHasSearched(false);
                      setSelectedPlaceId(null);
                    }}
                    className="absolute right-2 top-1/2 -translate-y-1/2 text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>
              <button
                type="submit"
                disabled={placesLoading || q.trim().length < 2}
                className="r360-btn-primary rounded-lg px-3 py-1.5 font-medium disabled:opacity-50"
              >
                {placesLoading ? '...' : 'Search'}
              </button>
            </form>

            {placesLoading && (
              <div role="status" className="text-[11px] text-[var(--text-muted)]">
                Searching global locations in English...
              </div>
            )}

            {placesError && !placesLoading && (
              <p
                role="status"
                className="r360-badge-warning rounded-lg px-2.5 py-1.5 text-[11px]"
              >
                {placesError}
              </p>
            )}

            {!placesLoading && hasSearched && places.length === 0 && !placesError && (
              <div className="r360-surface rounded-lg p-2.5 text-[11px] text-[var(--text-muted)]">
                No matching places found. Try adding a district or state name.
              </div>
            )}

            {places.length > 0 && (
              <div className="space-y-1.5">
                <div className="flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                  <span>Distinct Locations ({places.length})</span>
                  {places.length > 1 && <span>Ranked</span>}
                </div>
                {visiblePlaces.map((p, idx) => {
                  const selected = selectedPlaceId === p.id;
                  return (
                    <button
                      key={p.id}
                      type="button"
                      onClick={() => {
                        setSelectedPlaceId(p.id);
                        setTarget({
                          center: [p.lon, p.lat],
                          bbox: p.bbox ?? undefined,
                          key: Date.now(),
                        });
                      }}
                      className={`w-full rounded-lg border p-2 text-left transition-colors ${
                        selected
                          ? 'border-[#183D2B] bg-[#183D2B]/10 dark:border-[#24563B] dark:bg-[#183D2B]/25'
                          : 'border-[var(--border-subtle)] bg-[var(--bg-surface)]/75 hover:border-[var(--border-strong)]'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="flex items-center gap-1.5 font-semibold text-[var(--text-primary)]">
                          <MapPin className="h-3.5 w-3.5 shrink-0 text-[#183D2B] dark:text-[#24563B]" />
                          <span>{p.name}</span>
                        </span>
                        <div className="flex shrink-0 items-center gap-1">
                          {idx === 0 && places.length > 1 && (
                            <span className="r360-badge-forest rounded px-1.5 py-0.5 text-[9px] font-semibold uppercase">
                              Best Match
                            </span>
                          )}
                          <span className="rounded border border-[var(--border-subtle)] bg-[var(--bg-panel)] px-1.5 py-0.5 text-[9px] uppercase text-[var(--text-muted)]">
                            {p.feature_type}
                          </span>
                        </div>
                      </div>
                      <div className="mt-1 pl-5 text-[11px] text-[var(--text-secondary)]">
                        {formatPlaceHierarchy(p)}
                      </div>
                      <div className="mt-0.5 pl-5 font-mono-data text-[10px] text-[var(--text-muted)]">
                        {p.lat.toFixed(4)}° N, {p.lon.toFixed(4)}° E
                      </div>
                    </button>
                  );
                })}
                {places.length > 5 && (
                  <button
                    type="button"
                    onClick={() => setShowAllPlaces((v) => !v)}
                    className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] py-1 text-[11px] font-medium text-[var(--accent-text)] hover:border-[var(--accent-primary)]"
                  >
                    {showAllPlaces
                      ? 'Show fewer results'
                      : `Show ${places.length - 5} more distinct location(s)`}
                  </button>
                )}
              </div>
            )}

            {note && (
              <p role="status" className="text-[11px] text-[var(--status-warning-text)]">
                {note}
              </p>
            )}

            <CollapsibleSection
              title="Archive Filters & Sync"
              subtitle="Hazard filter, historical records & USGS sync"
              defaultOpen={items.length === 0}
            >
              <div className="space-y-2">
                <select
                  className={field}
                  value={hazard}
                  onChange={(e) => setHazard(e.target.value)}
                  aria-label="Hazard type"
                >
                  <option value="">All hazards</option>
                  {['flood', 'cyclone', 'landslide', 'earthquake', 'wildfire'].map((h) => (
                    <option key={h}>{h}</option>
                  ))}
                </select>

                <div className="grid grid-cols-1 gap-1.5 min-[320px]:grid-cols-2">
                  <button
                    type="button"
                    className={field}
                    onClick={() => run(apiClient.seedHistoricalArchive())}
                  >
                    Load historical records
                  </button>
                  <button
                    type="button"
                    className={field}
                    onClick={() =>
                      run(
                        apiClient.ingestUsgsArchive(4.5).then((res) => {
                          setNote(
                            res.status === 'ok'
                              ? `USGS sync: ${res.ingested_count ?? 0} ingested.`
                              : String(res.error || res.message || 'USGS feed unavailable.')
                          );
                        })
                      )
                    }
                  >
                    Ingest Live USGS
                  </button>
                </div>
              </div>
            </CollapsibleSection>

            {/* Scope Tabs: All Incidents vs Saved */}
            <div className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-1.5">
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  onClick={() => setListFilter('all')}
                  className={`rounded-md px-2 py-1 text-[11px] font-medium transition-colors ${
                    listFilter === 'all'
                      ? 'bg-[#183D2B] text-white'
                      : 'text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]'
                  }`}
                >
                  Incidents ({items.length})
                </button>
                <button
                  type="button"
                  onClick={() => setListFilter('saved')}
                  className={`inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium transition-colors ${
                    listFilter === 'saved'
                      ? 'bg-[#183D2B] text-white'
                      : 'text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]'
                  }`}
                >
                  <Bookmark className="h-3 w-3" />
                  <span>Saved ({saved.length})</span>
                </button>
              </div>
              {hazard && (
                <button
                  type="button"
                  onClick={() => setHazard('')}
                  className="text-[10px] text-[var(--accent-text)] hover:underline"
                >
                  Reset
                </button>
              )}
            </div>

            {displayedItems.length === 0 ? (
              <div className="rounded-lg border border-dashed border-[var(--border-subtle)] p-3 text-center text-[11px] text-[var(--text-muted)]">
                {listFilter === 'saved'
                  ? 'No saved incidents yet.'
                  : 'No incidents loaded for current filter.'}
              </div>
            ) : (
              <div className="space-y-1.5">
                {displayedItems.map((i) => {
                  const isActive = activeIncident?.id === i.id;
                  const isSaved = saved.includes(i.id);
                  return (
                    <div
                      key={i.id}
                      className={`rounded-lg border p-2.5 transition-colors ${
                        isActive
                          ? 'border-[#183D2B] bg-[#183D2B]/10 dark:border-[#24563B] dark:bg-[#183D2B]/20'
                          : 'border-[var(--border-subtle)] bg-[var(--bg-surface)]/75 hover:border-[var(--border-strong)]'
                      }`}
                    >
                      <button
                        type="button"
                        className="text-left font-medium text-[var(--text-primary)] hover:underline"
                        onClick={() => {
                          selectIncident(i.id);
                          if (i.centroid)
                            setTarget({
                              center: i.centroid,
                              bbox: i.bbox ?? undefined,
                              key: Date.now(),
                            });
                        }}
                      >
                        {i.name}
                      </button>
                      <div className="mt-1 flex items-center justify-between gap-2 text-[11px] text-[var(--text-muted)]">
                        <span className="truncate">
                          {i.hazard_type}
                          {i.state ? ` · ${i.state}` : ''}
                          {i.is_demo ? ' (demo data)' : ''}
                        </span>
                        <button
                          type="button"
                          className="shrink-0 font-medium text-[var(--accent-text)] hover:underline"
                          aria-pressed={isSaved}
                          onClick={() => run(apiClient.toggleSavedIncident(i.id))}
                        >
                          {isSaved ? 'Saved' : 'Save'}
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </aside>
      )}
    </div>
  );
}
