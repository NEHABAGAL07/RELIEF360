import { useCallback, useEffect, useRef, useState } from 'react';
import { MapPin, Search, X } from 'lucide-react';
import { apiClient } from '../api/client';
import { useIncident } from '../context/IncidentContext';
import { Relief360Map } from '../components/Relief360Map';
import { CollapsibleSection } from '../components/ui';
import type { Incident, PlaceSearchResult } from '../types/relief360';

const field =
  'w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 text-[var(--text-primary)]';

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
        if (seq !== searchSeqRef.current) return; // Discard stale out-of-order response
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

  return (
    <div className="flex h-full flex-col md:flex-row overflow-hidden">
      <div className="w-full max-h-[50%] md:max-h-none md:w-80 lg:w-96 shrink-0 overflow-y-auto p-3 sm:p-4 space-y-3 text-xs border-b md:border-b-0 md:border-r border-[var(--border-subtle)] bg-[var(--bg-canvas)]">
        <div>
          <h1 className="text-base font-semibold text-[var(--text-primary)]">Explore Disasters</h1>
          <p className="mt-0.5 text-[11px] text-[var(--text-muted)]">
            Search cities, districts, and rivers or browse archived incidents
          </p>
        </div>

        <form onSubmit={handleSubmit} className="flex gap-2">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-muted)]" />
            <input
              className="r360-input w-full rounded-md py-2 pl-8 pr-7 text-xs"
              required
              minLength={2}
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="City, district, state or country (e.g. Pune, Tokyo, Paris)"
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
            className="r360-btn-primary rounded-md px-3 font-medium disabled:opacity-50"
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
            className="r360-badge-warning rounded-md px-2.5 py-1.5 text-[11px]"
          >
            {placesError}
          </p>
        )}

        {!placesLoading && hasSearched && places.length === 0 && !placesError && (
          <div className="r360-surface rounded-md p-2.5 text-[11px] text-[var(--text-muted)]">
            No matching places found. Try adding a district or state name.
          </div>
        )}

        {places.length > 0 && (
          <div className="space-y-1.5">
            <div className="flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
              <span>Distinct Locations ({places.length})</span>
              {places.length > 1 && <span>Ranked by prominence &amp; match</span>}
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
                  className={`r360-panel w-full rounded-lg p-2.5 text-left transition-colors ${selected
                      ? 'border-[var(--accent-primary)] bg-[var(--accent-surface)]'
                      : 'hover:border-[var(--border-strong)]'
                    }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="flex items-center gap-1.5 font-semibold text-[var(--text-primary)]">
                      <MapPin className="h-3.5 w-3.5 shrink-0 text-[var(--accent-text)]" />
                      <span>{p.name}</span>
                    </span>
                    <div className="flex items-center gap-1 shrink-0">
                      {idx === 0 && places.length > 1 && (
                        <span className="r360-badge-forest rounded px-1.5 py-0.5 text-[9px] font-semibold uppercase">
                          Best Match
                        </span>
                      )}
                      <span className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-1.5 py-0.5 text-[9px] uppercase text-[var(--text-muted)]">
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
                className="w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] py-1 text-[11px] font-medium text-[var(--accent-text)] hover:border-[var(--accent-primary)]"
              >
                {showAllPlaces
                  ? 'Show fewer results'
                  : `Show ${places.length - 5} more distinct location(s)`}
              </button>
            )}
          </div>
        )}

        {note && (
          <p role="status" className="text-[var(--status-warning-text)]">
            {note}
          </p>
        )}

        <CollapsibleSection
          title="Archive Filters &amp; Sync"
          subtitle="Filter by hazard or import historical / USGS records"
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

            <div className="grid grid-cols-1 min-[360px]:grid-cols-2 gap-2">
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

        {items.map((i) => (
          <div key={i.id} className="r360-panel rounded-md p-3">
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
            <div className="mt-1 flex justify-between text-[var(--text-muted)]">
              <span>
                {i.hazard_type}
                {i.state ? `, ${i.state}` : ''}
                {i.is_demo ? ' (demo data)' : ''}
              </span>
              <button
                type="button"
                className="text-[var(--accent-text)] hover:underline"
                aria-pressed={saved.includes(i.id)}
                onClick={() => run(apiClient.toggleSavedIncident(i.id))}
              >
                {saved.includes(i.id) ? 'Saved' : 'Save'}
              </button>
            </div>
          </div>
        ))}
      </div>
      <div className="relative flex-1 h-72 md:h-full min-h-64">
        <Relief360Map heightClass="h-full" flyToTarget={target} />
      </div>
    </div>
  );
}
