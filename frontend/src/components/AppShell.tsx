import React, { Suspense, useEffect, useState } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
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
  Package,
  Radio,
  Route,
  Search,
  ShieldAlert,
  Sun,
  X,
} from 'lucide-react';
import { useIncident } from '../context/IncidentContext';
import { useTheme, type ThemePreference } from '../context/ThemeContext';
import { CommandPalette } from './CommandPalette';
import { BrandLoadingScreen, ReliefLogo } from './brand';
import { CopilotAssistantPanel } from './copilot/CopilotAssistantPanel';
import { SidebarResizeHandle } from './copilot/SidebarResizeHandle';
import { useResizableSidebar } from './copilot/useResizableSidebar';

const NAV_GROUPS: Array<{
  group: string;
  items: Array<{
    to: string;
    label: string;
    icon: React.ComponentType<{ className?: string }>;
    end?: boolean;
  }>;
}> = [
  {
    group: 'Monitor',
    items: [
      { to: '/command', label: 'Command Center', icon: Activity, end: true },
      { to: '/watch', label: 'Disaster Watch', icon: Radio },
    ],
  },
  {
    group: 'Investigate',
    items: [
      { to: '/mapping', label: 'Disaster Mapping', icon: Layers },
      { to: '/impact', label: 'Impact Assessment', icon: AlertTriangle },
    ],
  },
  {
    group: 'Respond',
    items: [{ to: '/rescue', label: 'Rescue Operations', icon: Route }],
  },
  {
    group: 'Manage',
    items: [{ to: '/resources', label: 'Resources & Teams', icon: Package }],
  },
  {
    group: 'Analyse',
    items: [
      { to: '/reports', label: 'Reports & Intel', icon: FileText },
      { to: '/explore', label: 'Explore Disasters', icon: Compass },
      { to: '/preparedness', label: 'Preparedness', icon: ShieldAlert },
      { to: '/copilot', label: 'Sarthi', icon: Bot },
    ],
  },
];

export const AppShell: React.FC = () => {
  const {
    health,
    incidents,
    dataMode,
    setDataMode,
    includeDemo,
    setIncludeDemo,
    copilotOpen,
    setCopilotOpen,
  } = useIncident();
  const effectiveMode: 'demo' | 'live' =
    dataMode ?? (includeDemo === true ? 'demo' : 'live');
  const handleModeChange = (nextMode: 'demo' | 'live') => {
    if (setDataMode) {
      setDataMode(nextMode);
    } else if (setIncludeDemo) {
      setIncludeDemo(nextMode === 'demo');
    }
  };
  const { theme, resolvedTheme, setTheme } = useTheme();
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const drawerSidebar = useResizableSidebar({
    widthStorageKey: 'sarthi_drawer_width',
    defaultWidth: 384,
    minWidth: 280,
    maxWidth: 600,
    side: 'right',
    cssVarName: '--sarthi-drawer-w',
  });
  const location = useLocation();

  useEffect(() => {
    setMobileNavOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    const onGlobalKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setPaletteOpen((v) => !v);
      } else if (e.key === 'Escape' && mobileNavOpen) {
        setMobileNavOpen(false);
      }
    };
    window.addEventListener('keydown', onGlobalKey);
    return () => window.removeEventListener('keydown', onGlobalKey);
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
            className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-md text-[var(--shell-text-muted)] transition-colors hover:bg-[var(--bg-hover)] hover:text-[var(--shell-text)] lg:hidden"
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
            <ReliefLogo size={30} interactive variant="auto" />
            <div className="leading-none">
              <div className="text-xs font-bold tracking-wider text-[var(--shell-text)]">
                RELIEF360
              </div>
              <div className="hidden text-[9px] font-medium uppercase tracking-widest text-[var(--shell-text-muted)] sm:block">
                Geospatial Ops
              </div>
            </div>
          </NavLink>

          {/* Intelligence Data Mode selector (Live Web/APIs vs Archive / Ops DB) */}
          <div className="flex min-w-0 flex-1 items-center gap-2 border-l border-[var(--border-subtle)] pl-2 sm:pl-2.5">
            <select
              aria-label="Intelligence mode (Live or Archive / Ops DB)"
              title="Switch between Live Web & APIs and PostGIS Archive / Ops DB"
              value={effectiveMode}
              onChange={(e) => handleModeChange(e.target.value === 'demo' ? 'demo' : 'live')}
              className="r360-input w-full min-w-0 max-w-[140px] truncate rounded-md px-2 py-1 text-xs font-medium min-[375px]:max-w-[175px] sm:max-w-[205px]"
            >
              <option value="live">Live</option>
              <option value="demo">Archive / Ops DB</option>
            </select>
            <div className="hidden items-center gap-1.5 md:flex">
              {effectiveMode === 'demo' ? (
                <>
                  <span
                    title="PostgreSQL / PostGIS operational archive & historical records"
                    className="r360-badge-warning inline-flex items-center gap-1.5 rounded-md px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide"
                  >
                    <span className="h-1.5 w-1.5 rounded-full bg-amber-500" />
                    POSTGIS ARCHIVE
                  </span>
                  <span className="font-mono-data text-[10px] text-[var(--shell-text-muted)]">
                    {incidents.length} DB record(s)
                  </span>
                </>
              ) : (
                <span
                  title="Live real-time weather, seismic feeds, and web updates"
                  className="inline-flex items-center gap-1.5 rounded-md border border-emerald-500/40 bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-emerald-700 dark:text-emerald-300"
                >
                  <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
                  LIVE WEB &amp; APIS
                </span>
              )}
            </div>
          </div>
        </div>

        <div className="flex shrink-0 items-center gap-1.5 sm:gap-2">
          <button
            type="button"
            onClick={() => setPaletteOpen(true)}
            aria-label="Open quick command palette"
            className="hidden items-center gap-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-panel)] px-2.5 py-1 text-[11px] text-[var(--text-secondary)] transition-colors hover:border-[#24563B] hover:text-[var(--text-primary)] md:inline-flex"
          >
            <Search className="h-3 w-3 text-[#24563B] dark:text-[#A5AAA6]" />
            <span>Quick Jump</span>
            <kbd className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-1 font-mono-data text-[9px] text-[var(--text-muted)]">
              ⌘K
            </kbd>
          </button>

          <span
            className={`hidden items-center gap-1.5 rounded-md border px-2 py-1 text-[10px] font-semibold uppercase tracking-wide sm:inline-flex ${
              dbHealthy
                ? 'border-[var(--border-subtle)] bg-[var(--bg-panel)] text-[var(--text-primary)]'
                : dbWarning
                ? 'border-[var(--border-strong)] bg-[var(--bg-panel)] text-[var(--text-secondary)]'
                : 'border-[#8F252D] bg-[#8F252D] text-[#FFFFFF]'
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
                dbHealthy
                  ? 'bg-[#24563B]'
                  : dbWarning
                  ? 'bg-[#A5AAA6]'
                  : 'bg-[#FFFFFF]'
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
            className="inline-flex h-9 w-9 items-center justify-center gap-1.5 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-panel)] px-2 py-1 text-[11px] font-medium text-[var(--text-primary)] transition-colors hover:border-[#24563B] sm:h-auto sm:w-auto"
          >
            {theme === 'light' ? (
              <Sun className="h-3.5 w-3.5 text-[#183D2B]" />
            ) : theme === 'dark' ? (
              <Moon className="h-3.5 w-3.5 text-[#FFFFFF]" />
            ) : (
              <Monitor className="h-3.5 w-3.5 text-[#A5AAA6]" />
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
                ? 'border-[#24563B] bg-[#183D2B] text-[#FFFFFF]'
                : 'border-[var(--border-subtle)] bg-[var(--bg-panel)] text-[var(--text-primary)] hover:border-[#24563B]'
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
                <ReliefLogo size={26} variant="auto" />
                <span className="text-xs font-bold tracking-wider text-[var(--shell-text)]">
                  RELIEF360
                </span>
              </div>
              <button
                type="button"
                onClick={() => setMobileNavOpen(false)}
                aria-label="Close navigation"
                className="inline-flex h-9 w-9 items-center justify-center rounded-md text-[var(--shell-text-muted)] hover:bg-[var(--bg-hover)] hover:text-[var(--shell-text)]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          )}

          <nav className="flex flex-1 flex-col gap-3 overflow-y-auto px-2" aria-label="Main navigation">
            {NAV_GROUPS.map((section) => (
              <div key={section.group} className="space-y-0.5">
                <div
                  className={`px-2.5 pb-0.5 text-[9px] font-semibold uppercase tracking-widest text-[var(--shell-text-muted)] ${
                    mobileNavOpen ? 'block' : 'nav-text truncate'
                  }`}
                >
                  {section.group}
                </div>
                {section.items.map((item) => {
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
                            ? 'border-l-[3px] border-[#8F252D] bg-[#183D2B] text-[#FFFFFF] shadow-sm'
                            : 'text-[var(--shell-text-muted)] hover:bg-[var(--bg-hover)] hover:text-[var(--shell-text)]'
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
              </div>
            ))}
          </nav>

          <div className="space-y-2 border-t border-[var(--border-subtle)] px-2.5 pt-2.5 text-[10px] text-[var(--text-muted)]">
            {mobileNavOpen && (
              <div className="flex items-center justify-between gap-2 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1.5 sm:hidden">
                <span className="font-medium text-[var(--text-secondary)]">Backend</span>
                <span
                  className={
                    dbHealthy
                      ? 'font-semibold text-[var(--accent-text)]'
                      : dbWarning
                      ? 'font-semibold text-[var(--status-warning-text)]'
                      : 'font-semibold text-[var(--status-critical-text)]'
                  }
                >
                  {dbLabel}
                </span>
              </div>
            )}
            <div className="flex items-center justify-center gap-1.5 lg:justify-start">
              <span className="h-2 w-2 shrink-0 rounded-full bg-[var(--accent-primary)]" />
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
                <BrandLoadingScreen
                  variant="fullscreen"
                  label="Opening module"
                  sublabel="Connecting live incident telemetry"
                />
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

      <CommandPalette open={paletteOpen} onClose={() => setPaletteOpen(false)} />
    </div>
  );
};
