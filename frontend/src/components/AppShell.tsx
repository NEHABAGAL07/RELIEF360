import React, { Suspense, useEffect, useState } from 'react';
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
  ShieldAlert,
  Sun,
  X,
} from 'lucide-react';
import { useIncident } from '../context/IncidentContext';
import { useTheme, type ThemePreference } from '../context/ThemeContext';
import { CopilotAssistantPanel } from './copilot/CopilotAssistantPanel';
import { SidebarResizeHandle } from './copilot/SidebarResizeHandle';
import { useResizableSidebar } from './copilot/useResizableSidebar';
import { HazardBadge, ProvenanceBadge } from './StatusBadges';

const NAV_ITEMS = [
  { to: '/command', label: 'Command Center', icon: Activity, end: true },
  { to: '/mapping', label: 'Disaster Mapping', icon: Layers },
  { to: '/impact', label: 'Impact Assessment', icon: AlertTriangle },
  { to: '/rescue', label: 'Rescue Operations', icon: Route },
  { to: '/copilot', label: 'Sarthi', icon: Bot },
  { to: '/watch', label: 'Disaster Watch', icon: Radio },
  { to: '/reports', label: 'Reports & Intel', icon: FileText },
  { to: '/preparedness', label: 'Preparedness', icon: ShieldAlert },
  { to: '/explore', label: 'Explore Disasters', icon: Compass },
];

export const AppShell: React.FC = () => {
  const {
    health,
    incidents,
    activeIncident,
    selectIncident,
    copilotOpen,
    setCopilotOpen,
  } = useIncident();
  const { theme, resolvedTheme, setTheme } = useTheme();
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const drawerSidebar = useResizableSidebar({
    widthStorageKey: 'sarthi_drawer_width',
    defaultWidth: 384,
    minWidth: 280,
    maxWidth: 600,
    side: 'right',
    cssVarName: '--sarthi-drawer-w',
  });
  const navigate = useNavigate();
  const location = useLocation();

  useEffect(() => {
    setMobileNavOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    if (!mobileNavOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setMobileNavOpen(false);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [mobileNavOpen]);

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
    <div className="flex h-screen supports-[height:100dvh]:h-dvh w-full max-w-full flex-col overflow-hidden bg-[var(--bg-canvas)] text-[var(--text-primary)]">
      {/* Top Global Incident Bar */}
      <header className="r360-shell z-30 flex min-h-12 shrink-0 items-center justify-between gap-1.5 border-b px-2 py-1 sm:gap-2.5 sm:px-3">
        <div className="flex min-w-0 flex-1 items-center gap-1.5 sm:gap-2.5">
          <button
            type="button"
            className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-md text-[var(--text-secondary)] transition-colors hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)] lg:hidden"
            onClick={() => setMobileNavOpen((v) => !v)}
            aria-label="Toggle navigation"
            aria-expanded={mobileNavOpen}
            aria-controls="r360-primary-nav"
          >
            <Menu className="h-4 w-4" />
          </button>

          <NavLink
            to="/command"
            className="flex shrink-0 items-center gap-2 rounded-md pr-1 transition-opacity hover:opacity-90 sm:pr-2"
          >
            <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-gradient-to-br from-sky-500 to-blue-600 text-[11px] font-bold tracking-tight text-white shadow-sm">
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
          <div className="flex min-w-0 flex-1 items-center gap-2 border-l border-[var(--border-subtle)] pl-2 sm:pl-2.5">
            <select
              aria-label="Active incident"
              value={activeIncident?.id || ''}
              onChange={(e) => selectIncident(e.target.value)}
              className="r360-input w-full min-w-0 max-w-[135px] truncate rounded-md px-2 py-1 text-xs font-medium min-[375px]:max-w-[180px] sm:max-w-[270px]"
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

        <div className="flex shrink-0 items-center gap-1.5 sm:gap-2">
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
            className="inline-flex h-9 w-9 items-center justify-center gap-1.5 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 text-[11px] font-medium text-[var(--text-secondary)] transition-colors hover:border-[var(--border-strong)] hover:text-[var(--text-primary)] sm:h-auto sm:w-auto"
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
            type="button"
            onClick={() => setCopilotOpen(!copilotOpen)}
            aria-label="Toggle Sarthi assistant"
            aria-expanded={copilotOpen}
            className={`flex h-9 min-w-[36px] items-center justify-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-medium transition-colors sm:h-auto sm:min-w-0 ${
              copilotOpen
                ? 'border-[var(--accent-primary)] bg-[var(--accent-surface)] text-[var(--accent-primary)]'
                : 'border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:text-[var(--text-primary)]'
            }`}
          >
            <Bot className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Sarthi</span>
          </button>
        </div>
      </header>

      <div className="relative flex min-h-0 flex-1 overflow-hidden">
        {/* Mobile & Tablet Drawer Backdrop */}
        {mobileNavOpen && (
          <div
            aria-hidden="true"
            onClick={() => setMobileNavOpen(false)}
            className="fixed inset-0 z-30 bg-black/50 backdrop-blur-[1px] lg:hidden"
          />
        )}

        {/* Left Navigation Rail / Mobile Drawer */}
        <aside
          id="r360-primary-nav"
          aria-label="Sidebar navigation"
          className={`r360-shell shrink-0 flex-col border-r ${
            mobileNavOpen
              ? 'fixed inset-y-0 left-0 z-40 flex w-64 max-w-[82vw] overflow-y-auto py-3 shadow-2xl lg:static lg:inset-auto lg:z-20 lg:w-auto lg:max-w-none lg:py-2.5 lg:shadow-none'
              : 'r360-sidebar z-20 hidden py-2.5 lg:flex'
          }`}
        >
          {mobileNavOpen && (
            <div className="mb-2 flex items-center justify-between border-b border-[var(--border-subtle)] px-3 pb-2.5 lg:hidden">
              <div className="flex items-center gap-2">
                <div className="flex h-6 w-6 items-center justify-center rounded bg-gradient-to-br from-sky-500 to-blue-600 text-[10px] font-bold text-white">
                  R3
                </div>
                <span className="text-xs font-bold tracking-wider text-[var(--text-primary)]">
                  RELIEF360
                </span>
              </div>
              <button
                type="button"
                onClick={() => setMobileNavOpen(false)}
                aria-label="Close navigation"
                className="inline-flex h-9 w-9 items-center justify-center rounded-md text-[var(--text-muted)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          )}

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
                    `group flex items-center gap-3 rounded-md px-2.5 py-2.5 text-xs font-medium whitespace-nowrap transition-colors duration-150 lg:py-2 ${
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

          <div className="space-y-2 border-t border-[var(--border-subtle)] px-2.5 pt-2.5 text-[10px] text-[var(--text-muted)]">
            {mobileNavOpen && (
              <div className="flex items-center justify-between gap-2 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1.5 sm:hidden">
                <span className="font-medium text-[var(--text-secondary)]">Backend</span>
                <span
                  className={
                    dbHealthy
                      ? 'font-semibold text-emerald-600 dark:text-emerald-400'
                      : dbWarning
                      ? 'font-semibold text-amber-600 dark:text-amber-400'
                      : 'font-semibold text-red-600 dark:text-red-400'
                  }
                >
                  {dbLabel}
                </span>
              </div>
            )}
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
            <Suspense
              fallback={
                <div className="flex h-full w-full items-center justify-center bg-[var(--bg-canvas)] p-6">
                  <div className="r360-skeleton h-8 w-48 rounded-md" />
                </div>
              }
            >
              <Outlet />
            </Suspense>
          </div>
        </main>

        {/* Persistent Streaming Sarthi Drawer */}
        {copilotOpen && (
          <>
            <SidebarResizeHandle
              className="hidden md:flex"
              handleRef={drawerSidebar.handleRef}
              ariaLabel="Resize Sarthi drawer"
              valueNow={drawerSidebar.width}
              valueMin={drawerSidebar.minWidth}
              valueMax={drawerSidebar.maxWidth}
              isDragging={drawerSidebar.isDragging}
              onPointerDown={drawerSidebar.handlePointerDown}
              onDoubleClick={drawerSidebar.resetWidth}
              onKeyDown={drawerSidebar.handleKeyDown}
            />
            <aside
              ref={drawerSidebar.panelRef}
              aria-label="Sarthi assistant drawer"
              style={{ '--sarthi-drawer-w': `${drawerSidebar.width}px` } as React.CSSProperties}
              className="r360-shell r360-drawer-enter fixed inset-0 z-40 flex w-full shrink-0 flex-col shadow-2xl md:static md:inset-auto md:z-20 md:w-[var(--sarthi-drawer-w)] md:border-l md:shadow-xl"
            >
              <CopilotAssistantPanel variant="drawer" onClose={() => setCopilotOpen(false)} />
            </aside>
          </>
        )}
      </div>
    </div>
  );
};
