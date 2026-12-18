import React from 'react';
import { Navigation } from 'lucide-react';

interface RoutingAndPriorityTabProps {
  settlements: Array<Record<string, any>>;
  routes: Array<Record<string, any>>;
  priorities: Array<Record<string, any>>;
  originId: string;
  destId: string;
  setOriginId: React.Dispatch<React.SetStateAction<string>>;
  setDestId: React.Dispatch<React.SetStateAction<string>>;
  onComputeRoute: () => void;
}

export const RoutingAndPriorityTab: React.FC<RoutingAndPriorityTabProps> = ({
  settlements,
  routes,
  priorities,
  originId,
  destId,
  setOriginId,
  setDestId,
  onComputeRoute,
}) => {
  return (
    <div className="space-y-5">
      {/* Route Calculator */}
      <div className="r360-panel rounded-xl p-3.5 space-y-2.5">
        <div className="flex items-center gap-1.5 font-semibold text-[var(--text-primary)]">
          <Navigation className="h-3.5 w-3.5 text-[var(--accent-text)]" />
          Route Feasibility Check
        </div>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          <select
            aria-label="Origin settlement"
            value={originId}
            onChange={(e) => setOriginId(e.target.value)}
            className="r360-input rounded-md px-2 py-1.5 text-xs"
          >
            {settlements.map((s) => (
              <option key={s.id} value={s.id}>
                From: {s.name}
              </option>
            ))}
          </select>
          <select
            aria-label="Destination settlement"
            value={destId}
            onChange={(e) => setDestId(e.target.value)}
            className="r360-input rounded-md px-2 py-1.5 text-xs"
          >
            {settlements.map((s) => (
              <option key={s.id} value={s.id}>
                To: {s.name}
              </option>
            ))}
          </select>
        </div>
        <button
          type="button"
          onClick={onComputeRoute}
          className="r360-btn-primary w-full rounded-md py-1.5 font-medium"
        >
          Calculate Feasible Routes
        </button>
      </div>

      {/* Computed Routes */}
      <div className="space-y-2">
        <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
          Corridor Status ({routes.length})
        </div>
        {routes.length === 0 ? (
          <div className="r360-surface rounded-lg p-3 text-[11px] text-[var(--text-muted)]">
            Select origin and destination above to evaluate primary and alternate corridors.
          </div>
        ) : (
          routes.map((r) => (
            <div key={r.id} className="r360-panel rounded-lg p-3 space-y-1">
              <div className="flex items-center justify-between gap-2">
                <span className="font-medium text-[var(--text-primary)]">
                  {r.origin_name} → {r.destination_name}
                </span>
                <span
                  className={`rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase ${
                    r.status === 'feasible' ? 'r360-badge-resolved' : 'r360-badge-critical'
                  }`}
                >
                  {r.route_kind} · {r.status.replace(/_/g, ' ')}
                </span>
              </div>
              <div className="font-mono-data text-[11px] text-[var(--text-secondary)]">
                {r.status === 'feasible'
                  ? `${r.distance_km ?? '?'} km · ${r.estimated_time_min ?? 'Time unavailable'} min`
                  : 'No road route available'}
              </div>
              {r.assumptions && (
                <div className="text-[10px] text-[var(--text-muted)]">{r.assumptions}</div>
              )}
            </div>
          ))
        )}
      </div>

      {/* Priority Settlements */}
      <div className="space-y-2">
        <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
          Settlement Priority Queue ({priorities.length})
        </div>
        {priorities.map((p) => (
          <div key={p.id || p.settlement_id} className="r360-panel rounded-lg p-3 space-y-1.5">
            <div className="flex items-center justify-between">
              <span className="font-semibold text-[var(--text-primary)]">
                #{p.rank} {p.settlement_name}
              </span>
              <span className="font-mono-data text-sm font-bold text-[var(--status-warning-text)]">
                {p.total_score}
              </span>
            </div>
            <div className="flex flex-wrap gap-1.5 text-[10px] text-[var(--text-secondary)]">
              {Object.entries(p.factor_breakdown || {}).map(([k, v]) => (
                <span key={k} className="rounded bg-[var(--bg-surface)] px-2 py-0.5">
                  {k.replace(/_/g, ' ')}:{' '}
                  <strong className="font-mono-data text-[var(--accent-text)]">+{String(v)}</strong>
                </span>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
