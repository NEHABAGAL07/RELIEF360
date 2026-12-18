import React, { useCallback, useEffect, useState } from 'react';
import { ExternalLink, Newspaper, Radio, RefreshCw, ShieldAlert, SlidersHorizontal } from 'lucide-react';
import { apiClient } from '../api/client';
import { HazardBadge, ProvenanceBadge, SeverityBadge } from '../components/StatusBadges';
import { CollapsibleSection, ModuleHeader } from '../components/ui';
import type { WatchAlert, WatchNewsItem, WatchSource } from '../types/relief360';

export const WatchPage: React.FC = () => {
  const [sources, setSources] = useState<WatchSource[]>([]);
  const [alerts, setAlerts] = useState<WatchAlert[]>([]);
  const [news, setNews] = useState<WatchNewsItem[]>([]);
  const [hazardFilter, setHazardFilter] = useState('');
  const [severityFilter, setSeverityFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [sourcesOpen, setSourcesOpen] = useState(false);

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [srcRes, alertRes, newsRes] = await Promise.all([
        apiClient.getWatchSources(),
        apiClient.getWatchAlerts({
          hazard: hazardFilter || undefined,
          severity: severityFilter || undefined,
          limit: 50,
        }),
        apiClient.getWatchNews(),
      ]);
      const loadedSources = (srcRes.sources as WatchSource[]) || [];
      setSources(loadedSources);
      setAlerts((alertRes.items as WatchAlert[]) || []);
      setNews((newsRes.items as WatchNewsItem[]) || []);
      if (loadedSources.some((s) => s.status === 'error' || s.status === 'unavailable' || Boolean(s.error_message))) {
        setSourcesOpen(true);
      }
    } catch (err) {
      setNotice(err instanceof Error ? err.message : 'Failed to load official watch feeds.');
    } finally {
      setLoading(false);
    }
  }, [hazardFilter, severityFilter]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleSync = async (provider?: string) => {
    setSyncing(true);
    setNotice(null);
    try {
      const res = await apiClient.syncWatch(provider);
      await loadAll();
      const inserted =
        typeof res.total_inserted === 'number'
          ? `${res.total_inserted} new record(s) stored.`
          : typeof res.inserted === 'number'
          ? `${res.inserted} new record(s) stored.`
          : 'Sync completed.';
      setNotice(
        `Sync completed${provider ? ` for ${provider.toUpperCase()}` : ''}: ${inserted}`
      );
    } catch (err) {
      setNotice(err instanceof Error ? err.message : 'Feed synchronization failed.');
    } finally {
      setSyncing(false);
    }
  };

  return (
    <div className="flex h-full w-full flex-col overflow-hidden">
      <ModuleHeader
        title="Disaster Watch"
        description="Official hazard warnings from NDMA/SACHET, IMD, CWC, GDACS, and USGS"
        icon={<Radio className="h-4 w-4" />}
        actions={
          <>
            <button
              type="button"
              aria-expanded={filtersOpen}
              onClick={() => setFiltersOpen((v) => !v)}
              className="flex items-center gap-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-[11px] font-medium text-[var(--text-secondary)] hover:border-[var(--accent-primary)]"
            >
              <SlidersHorizontal className="h-3.5 w-3.5" />
              <span>Filters</span>
              {(hazardFilter || severityFilter) && (
                <span className="rounded bg-[var(--accent-surface)] px-1 text-[10px] text-[var(--accent-text)]">
                  {[hazardFilter, severityFilter].filter(Boolean).length}
                </span>
              )}
            </button>
            <button
              type="button"
              disabled={syncing}
              onClick={() => void handleSync()}
              className="r360-btn-primary inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${syncing ? 'animate-spin' : ''}`} />
              {syncing ? 'Syncing...' : 'Sync Official Feeds'}
            </button>
          </>
        }
      />

      {filtersOpen && (
        <div className="flex flex-wrap items-center gap-2 border-b border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-4 py-2 text-xs">
          <select
            aria-label="Filter alerts by hazard"
            value={hazardFilter}
            onChange={(e) => setHazardFilter(e.target.value)}
            className="r360-input rounded-md px-2.5 py-1 text-xs"
          >
            <option value="">All hazards</option>
            <option value="flood">Flood</option>
            <option value="cyclone">Cyclone</option>
            <option value="earthquake">Earthquake</option>
            <option value="landslide">Landslide</option>
          </select>
          <select
            aria-label="Filter alerts by severity"
            value={severityFilter}
            onChange={(e) => setSeverityFilter(e.target.value)}
            className="r360-input rounded-md px-2.5 py-1 text-xs"
          >
            <option value="">All severities</option>
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="moderate">Moderate</option>
            <option value="low">Low</option>
          </select>
        </div>
      )}

      <div className="flex-1 overflow-y-auto px-4 py-6 sm:px-6 lg:px-8 text-xs">
        <div className="mx-auto max-w-6xl space-y-5">
        {notice && (
          <div className="r360-badge-info rounded-lg px-3 py-2 text-[var(--text-primary)]">
            {notice}
          </div>
        )}

        {/* Official Provider Status (collapsible; auto-opens on provider issues) */}
        <CollapsibleSection
          title="Official Feed Synchronization"
          subtitle="Upstream status across NDMA, IMD, CWC, GDACS, and USGS"
          open={sourcesOpen}
          onOpenChange={setSourcesOpen}
          badge={
            <span className="font-mono-data rounded bg-[var(--bg-muted)] px-1.5 py-0.5 text-[10px] text-[var(--text-secondary)]">
              {sources.filter((s) => s.status === 'ok' || s.status === 'synced' || s.status === 'ready').length}/{sources.length} ready
            </span>
          }
        >
          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-5">
            {loading && sources.length === 0 ? (
              Array.from({ length: 5 }).map((_, i) => (
                <div key={i} className="r360-skeleton h-24 rounded-lg" />
              ))
            ) : (
              sources.map((src) => {
                const syncTs = src.last_success_at || src.last_attempt_at;
                return (
                  <div key={src.provider_name} className="r360-panel rounded-lg p-3 space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-[var(--text-primary)] truncate">
                        {src.display_name || src.provider_name}
                      </span>
                      <span
                        className={`shrink-0 rounded-md px-1.5 py-0.5 text-[10px] font-semibold uppercase ${
                          src.status === 'ok' || src.status === 'synced' || src.status === 'ready'
                            ? 'r360-badge-resolved'
                            : src.status === 'error' ||
                              src.status === 'unavailable' ||
                              src.status === 'not_configured'
                            ? 'r360-badge-warning'
                            : 'bg-[var(--bg-muted)] text-[var(--text-secondary)]'
                        }`}
                      >
                        {src.status.replace(/_/g, ' ')}
                      </span>
                    </div>
                    <div className="font-mono-data text-[10px] text-[var(--text-muted)]">
                      Last sync: {syncTs ? new Date(syncTs).toLocaleString() : 'Never synced'}
                    </div>
                    {src.error_message && (
                      <p className="line-clamp-2 text-[10px] text-[var(--status-warning-text)]">
                        {src.error_message}
                      </p>
                    )}
                    <button
                      type="button"
                      disabled={syncing}
                      onClick={() => void handleSync(src.provider_name)}
                      className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] py-1 text-[10px] font-medium text-[var(--text-secondary)] hover:border-[var(--accent-primary)] hover:text-[var(--accent-text)] disabled:opacity-50"
                    >
                      Sync {src.provider_name.toUpperCase()}
                    </button>
                  </div>
                );
              })
            )}
          </div>
        </CollapsibleSection>

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          {/* Official Alerts */}
          <section className="space-y-2 lg:col-span-7">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                <ShieldAlert className="h-3.5 w-3.5 text-[var(--accent-text)]" />
                Official Alerts ({alerts.length})
              </div>
            </div>
            {alerts.length === 0 ? (
              <div className="r360-panel rounded-lg p-4 text-[var(--text-muted)]">
                No official alerts stored for the current filter. Click{' '}
                <strong>Sync Official Feeds</strong> to query upstream providers without fabricating placeholder warnings.
              </div>
            ) : (
              <div className="space-y-2">
                {alerts.map((al) => (
                  <div key={al.id} className="r360-panel rounded-lg p-3 space-y-1.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <SeverityBadge severity={al.severity} />
                        <HazardBadge hazard={al.hazard_category} />
                        <ProvenanceBadge
                          isDemo={al.is_demo}
                          mode="real_data"
                          verificationStatus={al.verification_status}
                        />
                        <span className="font-mono-data text-[10px] uppercase text-[var(--text-muted)]">
                          {al.issuer}
                        </span>
                      </div>
                      <span className="font-mono-data text-[10px] text-[var(--text-muted)]">
                        {al.issued_at
                          ? new Date(al.issued_at).toLocaleString()
                          : al.retrieved_at
                          ? new Date(al.retrieved_at).toLocaleString()
                          : 'Timestamp unavailable'}
                      </span>
                    </div>
                    <div className="font-semibold text-[var(--text-primary)]">{al.headline}</div>
                    {al.description && (
                      <p className="text-[11px] leading-relaxed text-[var(--text-secondary)]">
                        {al.description}
                      </p>
                    )}
                    <div className="flex items-center justify-between text-[10px] text-[var(--text-muted)]">
                      <span>{al.region_text || 'Region unspecified'}</span>
                      {al.source_url && (
                        <a
                          href={al.source_url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 text-[var(--accent-text)] hover:underline"
                        >
                          Source <ExternalLink className="h-3 w-3" />
                        </a>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* News & Dispatches */}
          <section className="space-y-2 lg:col-span-5">
            <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
              <Newspaper className="h-3.5 w-3.5 text-[var(--accent-text)]" />
              Media / Unverified Bulletins ({news.length})
            </div>
            {news.length === 0 ? (
              <div className="r360-panel rounded-lg p-4 text-[var(--text-muted)]">
                No external bulletin items cached yet.
              </div>
            ) : (
              <div className="space-y-2">
                {news.map((item) => (
                  <div key={item.id} className="r360-panel rounded-lg p-3 space-y-1">
                    <div className="flex items-center justify-between text-[10px] text-[var(--text-muted)]">
                      <span className="font-semibold uppercase text-[var(--accent-text)]">
                        {item.publisher}
                      </span>
                      <span className="font-mono-data">
                        {item.published_at ? new Date(item.published_at).toLocaleDateString() : ''}
                      </span>
                    </div>
                    <div className="font-medium text-[var(--text-primary)]">{item.headline}</div>
                    {item.summary && (
                      <p className="line-clamp-3 text-[11px] text-[var(--text-secondary)]">
                        {item.summary}
                      </p>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
        </div>
      </div>
    </div>
  );
};
