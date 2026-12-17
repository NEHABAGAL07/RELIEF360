import React, { useEffect, useState } from 'react';
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import {
  Activity,
  AlertTriangle,
  Bot,
  Compass,
  FileText,
  Layers,
  Menu,
  Monitor,
  Moon,
  Radio,
  Route,
  Search,
  Send,
  ShieldAlert,
  Sun,
  X,
} from 'lucide-react';
import { apiClient } from '../api/client';
import { useIncident } from '../context/IncidentContext';
import { useTheme, type ThemePreference } from '../context/ThemeContext';
import type { CopilotResponse, CopilotStatusResponse } from '../types/relief360';
import { HazardBadge, ProvenanceBadge } from './StatusBadges';

const NAV_ITEMS = [
  { to: '/command', label: 'Command Center', icon: Activity, end: true },
  { to: '/mapping', label: 'Disaster Mapping', icon: Layers },
  { to: '/impact', label: 'Impact Assessment', icon: AlertTriangle },
  { to: '/rescue', label: 'Rescue Operations', icon: Route },
  { to: '/copilot', label: 'RELIEF360 Copilot', icon: Bot },
  { to: '/watch', label: 'Disaster Watch', icon: Radio },
  { to: '/reports', label: 'Reports & Intel', icon: FileText },
  { to: '/preparedness', label: 'Preparedness', icon: ShieldAlert },
  { to: '/explore', label: 'Explore Disasters', icon: Compass },
];

const QUICK_PROMPTS = [
  'Summarize the current disaster situation',
  'Which settlements are isolated?',
  'Which roads are currently inaccessible?',
  'Where should rescue resources be prioritized?',
];

export const AppShell: React.FC = () => {
  const {
    health,
    incidents,
    activeIncident,
    selectIncident,
    copilotOpen,
    setCopilotOpen,
    executeWorkspaceAction,
  } = useIncident();
  const { theme, resolvedTheme, setTheme } = useTheme();
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();

  // Persistent Copilot Drawer State
  const [copilotStatus, setCopilotStatus] = useState<CopilotStatusResponse | null>(null);
  const [copilotInput, setCopilotInput] = useState('');
  const [copilotLoading, setCopilotLoading] = useState(false);
  const [copilotError, setCopilotError] = useState<string | null>(null);
  const [copilotReply, setCopilotReply] = useState<CopilotResponse | null>(null);

  useEffect(() => {
    if (!copilotOpen || copilotStatus) return;
    apiClient
      .getCopilotStatus()
      .then(setCopilotStatus)
      .catch(() => {
        setCopilotStatus(null);
      });
  }, [copilotOpen, copilotStatus]);

  const askCopilot = async (question: string) => {
    const trimmed = question.trim();
    if (!trimmed) return;
    setCopilotLoading(true);
    setCopilotError(null);
    try {
      const res = await apiClient.queryCopilot(trimmed, activeIncident?.id);
      setCopilotReply(res);
    } catch (err) {
      setCopilotError(err instanceof Error ? err.message : 'Copilot query failed.');
    } finally {
      setCopilotLoading(false);
    }
  };

  const cycleTheme = () => {
    const order: ThemePreference[] = ['light', 'dark', 'system'];
    const idx = order.indexOf(theme);
    setTheme(order[(idx + 1) % order.length]);
  };

  const dbConnected = health?.database.connected ?? false;
  const schemaReady = health?.database.schema_ready ?? true;
  const dbErrorCode = health?.database.error_code;
  const dbLabel = !health
    ? 'API Offline'
    : !dbConnected
    ? dbErrorCode === 'db_auth_failed'
      ? 'DB Auth Failed'
      : dbErrorCode === 'db_not_found'
      ? 'DB Missing'
      : 'DB Offline'
    : !health?.database.postgis || dbErrorCode === 'postgis_missing'
    ? 'PostGIS Missing'
    : dbErrorCode === 'db_permission_denied'
    ? 'DB Permission Error'
    : dbErrorCode === 'migration_failed'
    ? 'Migration Failed'
    : !schemaReady
    ? 'Schema Pending'
    : 'PostGIS Connected';
  const dbHealthy = dbConnected && Boolean(health?.database.postgis) && schemaReady;
  const dbWarning = dbConnected && !dbHealthy;

  return (
    <div className="flex h-screen w-screen flex-col overflow-hidden bg-[var(--bg-canvas)] text-[var(--text-primary)]">
      {/* Top Global Incident Bar */}
      <header className="r360-shell z-30 flex h-12 shrink-0 items-center justify-between border-b px-3">
        <div className="flex min-w-0 items-center gap-2.5">
          <button
            className="rounded-md p-1.5 text-[var(--text-secondary)] transition-colors hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)] lg:hidden"
            onClick={() => setMobileNavOpen((v) => !v)}
            aria-label="Toggle navigation"
          >
            <Menu className="h-4 w-4" />
          </button>

          <NavLink
            to="/command"
            className="flex items-center gap-2 rounded-md pr-2 transition-opacity hover:opacity-90"
          >
            <div className="flex h-7 w-7 items-center justify-center rounded-md bg-gradient-to-br from-sky-500 to-blue-600 text-[11px] font-bold tracking-tight text-white shadow-sm">
              R3
            </div>
            <div className="leading-none">
              <div className="text-xs font-bold tracking-wider text-[var(--text-primary)]">
                RELIEF360
              </div>
              <div className="hidden text-[9px] font-medium uppercase tracking-widest text-[var(--text-muted)] sm:block">
                Geospatial Ops
              </div>
            </div>
          </NavLink>

          {/* Incident selector */}
          <div className="flex items-center gap-2 border-l border-[var(--border-subtle)] pl-2.5">
            <select
              aria-label="Active incident"
              value={activeIncident?.id || ''}
              onChange={(e) => selectIncident(e.target.value)}
              className="r360-input max-w-[200px] truncate rounded-md px-2 py-1 text-xs font-medium sm:max-w-[270px]"
            >
              {incidents.length === 0 ? (
                <option value="">No incidents loaded</option>
              ) : (
                incidents.map((inc) => (
                  <option key={inc.id} value={inc.id}>
                    {inc.name} ({inc.hazard_type})
                  </option>
                ))
              )}
            </select>
            {activeIncident && (
              <div className="hidden items-center gap-1.5 md:flex">
                <HazardBadge hazard={activeIncident.hazard_type} />
                <ProvenanceBadge
                  isDemo={activeIncident.is_demo}
                  mode={activeIncident.mode}
                  dataRole={activeIncident.data_role}
                />
              </div>
            )}
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={() => navigate('/explore')}
            className="hidden items-center gap-1.5 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1 text-xs font-medium text-[var(--text-secondary)] transition-colors hover:border-[var(--border-strong)] hover:text-[var(--text-primary)] md:flex"
          >
            <Search className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
            <span>Find Place / Archive</span>
          </button>

          <span
            className={`hidden items-center gap-1.5 rounded-md border px-2 py-1 text-[10px] font-semibold uppercase tracking-wide sm:inline-flex ${
              dbHealthy
                ? 'border-emerald-300 bg-emerald-50 text-emerald-700 dark:border-emerald-500/40 dark:bg-emerald-500/10 dark:text-emerald-300'
                : dbWarning
                ? 'border-amber-300 bg-amber-50 text-amber-800 dark:border-amber-500/40 dark:bg-amber-500/10 dark:text-amber-300'
                : 'border-red-300 bg-red-50 text-red-700 dark:border-red-500/40 dark:bg-red-500/10 dark:text-red-300'
            }`}
            title={
              health?.database.error ||
              (health?.database.postgis
                ? 'PostgreSQL + PostGIS ready'
                : 'PostGIS extension required')
            }
          >
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                dbHealthy ? 'bg-emerald-500' : dbWarning ? 'bg-amber-500' : 'bg-red-500'
              }`}
            />
            {dbLabel}
          </span>

          {/* Theme Switcher */}
          <button
            type="button"
            onClick={cycleTheme}
            aria-label={`Switch color theme (current: ${theme})`}
            title={`Theme: ${theme} (resolved: ${resolvedTheme}). Click to cycle Light / Dark / System`}
            className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 text-[11px] font-medium text-[var(--text-secondary)] transition-colors hover:border-[var(--border-strong)] hover:text-[var(--text-primary)]"
          >
            {theme === 'light' ? (
              <Sun className="h-3.5 w-3.5 text-amber-500" />
            ) : theme === 'dark' ? (
              <Moon className="h-3.5 w-3.5 text-sky-400" />
            ) : (
              <Monitor className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
            )}
            <span className="hidden capitalize xl:inline">{theme}</span>
          </button>

          <button
            onClick={() => setCopilotOpen(!copilotOpen)}
            className={`flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-medium transition-colors ${
              copilotOpen
                ? 'border-[var(--accent-primary)] bg-[var(--accent-surface)] text-[var(--accent-primary)]'
                : 'border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:text-[var(--text-primary)]'
            }`}
          >
            <Bot className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Copilot</span>
          </button>
        </div>
      </header>

      <div className="relative flex min-h-0 flex-1 overflow-hidden">
        {/* Left Navigation Rail */}
        <aside
          className={`r360-shell z-20 shrink-0 flex-col border-r py-2.5 ${
            mobileNavOpen
              ? 'fixed inset-y-12 left-0 flex w-60 shadow-xl'
              : 'r360-sidebar hidden lg:flex'
          }`}
        >
          <nav className="flex flex-1 flex-col gap-0.5 px-2" aria-label="Main navigation">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.end}
                  onClick={() => setMobileNavOpen(false)}
                  title={item.label}
                  className={({ isActive }) =>
                    `group flex items-center gap-3 rounded-md px-2.5 py-2 text-xs font-medium whitespace-nowrap transition-colors duration-150 ${
                      isActive
                        ? 'bg-[var(--accent-surface)] text-[var(--accent-primary)] ring-1 ring-inset ring-[var(--accent-primary)]/25'
                        : 'text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]'
                    }`
                  }
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  <span
                    className={
                      mobileNavOpen ? 'inline opacity-100' : 'nav-text truncate'
                    }
                  >
                    {item.label}
                  </span>
                </NavLink>
              );
            })}
          </nav>

          <div className="border-t border-[var(--border-subtle)] px-2.5 pt-2 text-[10px] text-[var(--text-muted)]">
            <div className="flex items-center justify-center gap-1.5 lg:justify-start">
              <span className="h-2 w-2 shrink-0 rounded-full bg-emerald-500" />
              <span className={mobileNavOpen ? 'inline' : 'nav-text truncate'}>
                {health?.environment ? `${health.environment.toUpperCase()} · Live API` : 'Live System'}
              </span>
            </div>
          </div>
        </aside>

        {/* Main Active View */}
        <main className="relative flex min-w-0 flex-1 flex-col overflow-hidden">
          <div key={location.pathname} className="r360-page-enter flex min-h-0 flex-1 flex-col">
            <Outlet />
          </div>
        </main>

        {/* Persistent Copilot Drawer */}
        {copilotOpen && (
          <aside className="r360-shell r360-drawer-enter z-20 flex w-80 shrink-0 flex-col border-l shadow-xl sm:w-96">
            <div className="flex items-center justify-between border-b border-[var(--border-subtle)] px-3.5 py-2.5">
              <div className="flex items-center gap-2 text-xs font-semibold text-[var(--text-primary)]">
                <Bot className="h-4 w-4 text-[var(--accent-primary)]" />
                <span>RELIEF360 Copilot</span>
              </div>
              <button
                onClick={() => setCopilotOpen(false)}
                className="rounded-md p-1 text-[var(--text-muted)] transition-colors hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                aria-label="Close Copilot drawer"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="flex-1 space-y-3 overflow-y-auto p-3.5 text-xs">
              <div className="r360-surface rounded-lg p-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-[var(--text-primary)]">
                    Grounded Intelligence
                  </span>
                  <span className="font-mono-data text-[10px] text-[var(--text-muted)]">
                    {copilotStatus?.configured
                      ? `${copilotStatus.provider}${copilotStatus.model ? ` · ${copilotStatus.model}` : ''}`
                      : 'Deterministic Grounding'}
                  </span>
                </div>
                <p className="mt-1 text-[11px] leading-relaxed text-[var(--text-muted)]">
                  Answers use verified PostGIS, routing, watch, and incident records for{' '}
                  <strong className="text-[var(--text-secondary)]">
                    {activeIncident ? activeIncident.name : 'the active workspace'}
                  </strong>
                  . Unavailable metrics are never fabricated.
                </p>
              </div>

              <div className="space-y-1">
                <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                  Quick Operational Prompts
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {QUICK_PROMPTS.map((q) => (
                    <button
                      key={q}
                      type="button"
                      disabled={copilotLoading}
                      onClick={() => {
                        setCopilotInput(q);
                        void askCopilot(q);
                      }}
                      className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 text-left text-[11px] text-[var(--text-secondary)] transition-colors hover:border-[var(--accent-primary)] hover:text-[var(--accent-primary)] disabled:opacity-50"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>

              {copilotError && (
                <div className="rounded-lg border border-red-300 bg-red-50 p-2.5 text-[11px] text-red-700 dark:border-red-500/40 dark:bg-red-950/30 dark:text-red-300">
                  {copilotError}
                </div>
              )}

              {copilotLoading && (
                <div className="space-y-2">
                  <div className="r360-skeleton h-4 w-3/4 rounded" />
                  <div className="r360-skeleton h-20 rounded" />
                </div>
              )}

              {copilotReply && !copilotLoading && (
                <div className="space-y-2.5">
                  <div className="r360-panel rounded-lg p-3">
                    <div className="mb-1 flex items-center justify-between text-[10px] text-[var(--text-muted)]">
                      <span>Provider: {copilotReply.llm?.provider || 'grounded'}</span>
                      <span className="font-mono-data">{copilotReply.mode}</span>
                    </div>
                    <p className="whitespace-pre-wrap leading-relaxed text-[var(--text-primary)]">
                      {copilotReply.answer}
                    </p>
                  </div>

                  {copilotReply.verified_facts.length > 0 && (
                    <div className="rounded-lg border border-emerald-300 bg-emerald-50/70 p-2.5 dark:border-emerald-500/35 dark:bg-emerald-950/20">
                      <div className="text-[10px] font-semibold uppercase tracking-wider text-emerald-700 dark:text-emerald-300">
                        Verified Facts
                      </div>
                      <ul className="mt-1 list-disc space-y-0.5 pl-4 text-[11px] text-emerald-900 dark:text-emerald-200">
                        {copilotReply.verified_facts.map((fact, idx) => (
                          <li key={idx}>{fact}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {copilotReply.estimates.length > 0 && (
                    <div className="rounded-lg border border-sky-300 bg-sky-50/70 p-2.5 dark:border-sky-500/35 dark:bg-sky-950/20">
                      <div className="text-[10px] font-semibold uppercase tracking-wider text-sky-700 dark:text-sky-300">
                        Estimates
                      </div>
                      <ul className="mt-1 list-disc space-y-0.5 pl-4 text-[11px] text-sky-900 dark:text-sky-200">
                        {copilotReply.estimates.map((est, idx) => (
                          <li key={idx}>{est}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {copilotReply.unavailable_information.length > 0 && (
                    <div className="rounded-lg border border-amber-300 bg-amber-50/70 p-2.5 dark:border-amber-500/35 dark:bg-amber-950/20">
                      <div className="text-[10px] font-semibold uppercase tracking-wider text-amber-800 dark:text-amber-300">
                        Unavailable Information
                      </div>
                      <ul className="mt-1 list-disc space-y-0.5 pl-4 text-[11px] text-amber-900 dark:text-amber-200">
                        {copilotReply.unavailable_information.map((unav, idx) => (
                          <li key={idx}>{unav}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {copilotReply.workspace_actions && copilotReply.workspace_actions.length > 0 && (
                    <div className="flex flex-wrap gap-1.5">
                      {copilotReply.workspace_actions.map((act, idx) => (
                        <button
                          key={idx}
                          type="button"
                          onClick={() => executeWorkspaceAction?.(act, (p) => navigate(p))}
                          className="rounded-md border border-[var(--accent-primary)]/40 bg-[var(--accent-primary)]/10 px-2 py-1 text-[11px] font-medium text-[var(--accent-primary)] hover:bg-[var(--accent-primary)]/20"
                        >
                          {act.label}
                        </button>
                      ))}
                    </div>
                  )}

                  {copilotReply.proposed_actions && copilotReply.proposed_actions.length > 0 && (
                    <div className="rounded-lg border border-rose-300 bg-rose-50/70 p-2.5 dark:border-rose-500/40 dark:bg-rose-950/20">
                      <div className="text-[10px] font-semibold uppercase tracking-wider text-rose-700 dark:text-rose-300">
                        {copilotReply.proposed_actions.length} Critical Action(s) Pending Operator Approval
                      </div>
                      <button
                        type="button"
                        onClick={() => {
                          setCopilotOpen(false);
                          navigate('/copilot');
                        }}
                        className="mt-1.5 rounded bg-rose-600 px-2 py-1 text-[11px] font-medium text-white hover:bg-rose-700"
                      >
                        Review & Approve in Copilot
                      </button>
                    </div>
                  )}
                </div>
              )}
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                void askCopilot(copilotInput);
              }}
              className="flex items-center gap-2 border-t border-[var(--border-subtle)] p-2.5"
            >
              <input
                type="text"
                value={copilotInput}
                onChange={(e) => setCopilotInput(e.target.value)}
                placeholder="Ask about isolated zones, routes, teams..."
                className="r360-input flex-1 rounded-md px-2.5 py-1.5 text-xs"
              />
              <button
                type="submit"
                disabled={copilotLoading || !copilotInput.trim()}
                className="inline-flex items-center justify-center rounded-md bg-[var(--accent-primary)] px-2.5 py-1.5 text-white transition-opacity hover:opacity-90 disabled:opacity-40"
                aria-label="Send Copilot prompt"
              >
                <Send className="h-3.5 w-3.5" />
              </button>
            </form>
          </aside>
        )}
      </div>
    </div>
  );
};
