import { useCallback, useEffect, useState } from 'react';
import { apiClient } from '../api/client';
import { useIncident } from '../context/IncidentContext';
import { Relief360Map } from '../components/Relief360Map';
import type { Incident } from '../types/relief360';

async function call<T>(url: string, method = 'GET'): Promise<T> {
  const res = await fetch(`${import.meta.env.VITE_API_BASE_URL || ''}${url}`, { method });
  if (!res.ok) throw new Error(`Request failed (${res.status}). Check that the backend is running.`);
  return res.json();
}
type Place = { id: string; display_name: string; lat: number; lon: number; bbox?: [number, number, number, number] };
const field = 'w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 text-[var(--text-primary)]';

export function ExplorePage() {
  const { refreshIncidents, selectIncident } = useIncident();
  const [q, setQ] = useState('');
  const [hazard, setHazard] = useState('');
  const [places, setPlaces] = useState<Place[]>([]);
  const [items, setItems] = useState<Incident[]>([]);
  const [saved, setSaved] = useState<string[]>([]);
  const [target, setTarget] = useState<any>(null);
  const [note, setNote] = useState('');
  const fail = (e: unknown) => setNote(e instanceof Error ? e.message : 'Request failed.');

  const load = useCallback(() => {
    apiClient.listIncidents({ hazard, page_size: 50 }).then((r) => setItems(r.items)).catch(fail);
    call<{ incident_ids: string[] }>('/api/saved-incidents').then((r) => setSaved(r.incident_ids)).catch(fail);
  }, [hazard]);
  useEffect(load, [load]);

  const search = async (e: React.FormEvent) => {
    e.preventDefault();
    setNote('Searching places…');
    try {
      const r = await call<{ results: Place[]; error?: string }>(`/api/geocoding/search?q=${encodeURIComponent(q)}`);
      setPlaces(r.results);
      setNote(r.error || '');
    } catch (err) { fail(err); }
  };
  const run = (p: Promise<unknown>) => p.then(async () => { await refreshIncidents(); load(); }).catch(fail);

  return (
    <div className="flex h-full flex-col md:flex-row overflow-hidden">
      <div className="w-full md:w-96 shrink-0 overflow-y-auto p-4 space-y-3 text-xs border-r border-[var(--border-subtle)]">
        <h1 className="text-xl font-semibold text-[var(--text-primary)]">Explore Disasters</h1>
        <form onSubmit={search} className="flex gap-2">
          <input className={field} required minLength={2} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Town, district or river" aria-label="Place name" />
          <button className="rounded-md bg-cyan-600 px-3 text-white">Search</button>
        </form>
        {note && <p role="status" className="text-amber-800 dark:text-amber-200">{note}</p>}
        {places.map((p) => (
          <button key={p.id} className={`${field} text-left`} onClick={() => setTarget({ center: [p.lon, p.lat], bbox: p.bbox, key: Date.now() })}>{p.display_name}</button>
        ))}
        <select className={field} value={hazard} onChange={(e) => setHazard(e.target.value)} aria-label="Hazard type">
          <option value="">All hazards</option>
          {['flood', 'cyclone', 'landslide', 'earthquake', 'wildfire'].map((h) => <option key={h}>{h}</option>)}
        </select>
        <div className="grid grid-cols-2 gap-2">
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
        {items.map((i) => (
          <div key={i.id} className="rounded-md border border-[var(--border-subtle)] p-3">
            <button className="text-left font-medium text-[var(--text-primary)] hover:underline" onClick={() => { selectIncident(i.id); if (i.centroid) setTarget({ center: i.centroid, bbox: i.bbox, key: Date.now() }); }}>{i.name}</button>
            <div className="mt-1 flex justify-between text-[var(--text-muted)]">
              <span>{i.hazard_type}{i.state ? `, ${i.state}` : ''}{i.is_demo ? ' (demo data)' : ''}</span>
              <button className="text-sky-700 dark:text-cyan-300" aria-pressed={saved.includes(i.id)} onClick={() => run(call(`/api/saved-incidents/${i.id}/toggle`, 'POST'))}>{saved.includes(i.id) ? 'Saved' : 'Save'}</button>
            </div>
          </div>
        ))}
      </div>
      <div className="flex-1 min-h-64"><Relief360Map heightClass="h-full" flyToTarget={target} /></div>
    </div>
  );
}
