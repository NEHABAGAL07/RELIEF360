import React, { Suspense, useEffect, useMemo, useRef, useState } from 'react';
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import {
  Activity,
  AlertTriangle,
  Bell,
  Bot,
  Compass,
  FileText,
  Layers,
  LayoutDashboard,
  Menu,
  Monitor,
  Moon,
  Package,
  Radio,
  Route,
  Search,
  Server,
  Settings,
  ShieldAlert,
  Sun,
  UserCircle2,
  X,
} from 'lucide-react';
import { useIncident } from '../context/IncidentContext';
import { useTheme } from '../context/ThemeContext';
import { deriveOperationalStatus } from '../utils/operationalStatus';
import { CommandPalette } from './CommandPalette';
import { MacDockTaskbar } from './MacDockTaskbar';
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
      { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard, end: true },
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
    loading: healthLoading,
    error: contextError,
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
  const [dockPinned, setDockPinned] = useState(true);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const topMenusRef = useRef<HTMLDivElement | null>(null);
  const navigate = useNavigate();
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
    setNotificationsOpen(false);
    setProfileOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    const onGlobalKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setPaletteOpen((v) => !v);
      } else if (e.key === 'Escape') {
        if (mobileNavOpen) setMobileNavOpen(false);
        if (notificationsOpen) setNotificationsOpen(false);
        if (profileOpen) setProfileOpen(false);
      }
    };
    const onDocPointerDown = (e: MouseEvent) => {
      if (topMenusRef.current && !topMenusRef.current.contains(e.target as Node)) {
        setNotificationsOpen(false);
        setProfileOpen(false);
      }
    };
    window.addEventListener('keydown', onGlobalKey);
    document.addEventListener('mousedown', onDocPointerDown);
    return () => {
      window.removeEventListener('keydown', onGlobalKey);
      document.removeEventListener('mousedown', onDocPointerDown);
    };
  }, [mobileNavOpen, notificationsOpen, profileOpen]);

  const opStatus = useMemo(
    () =>
      deriveOperationalStatus({
        health,
        incidents,
        loading: healthLoading,
        error: contextError,
      }),
    [health, incidents, healthLoading, contextError]
  );

  const urgentNotifications = useMemo(() => {
    const list: Array<{ id: string; title: string; detail: string; to: string; critical: boolean }> = [];
    if (health && !health.database?.connected) {
      list.push({
        id: 'notif-db',
        title: 'Database connectivity degraded',
        detail: health.database?.error || 'Check PostgreSQL / AWS RDS network security rules.',
        to: '/command',
        critical: true,
      });
    }
    for (const inc of incidents) {
      const sev = (inc.severity || '').toLowerCase();
      if (sev === 'critical' || sev === 'high' || list.length < 3) {
        list.push({
          id: `notif-inc-${inc.id}`,
          title: inc.name,
          detail: `${(inc.severity || inc.hazard_type).toUpperCase()} · ${inc.state || inc.country || 'Active incident'}`,
          to: '/command',
          critical: sev === 'critical',
        });
      }
    }
    return list.slice(0, 5);
  }, [health, incidents]);

  const dbConnected = health?.database?.connected ?? false;
  const schemaReady = health?.database?.schema_ready ?? true;
  const dbErrorCode = health?.database?.error_code;
  const dbLabel =
    healthLoading && !health
      ? 'Checking'
      : !health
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
  const dbHealthy = dbConnected && Boolean(health?.database?.postgis) && schemaReady;
  const dbWarning = (healthLoading && !health) || (dbConnected && !dbHealthy);
  const apiStatusLabel =
    healthLoading && !health ? 'Checking' : health ? 'Connected' : 'Disconnected';

  return (
    <div className="flex h-screen supports-[height:100dvh]:h-dvh w-full max-w-full flex-col overflow-hidden bg-[var(--bg-canvas)] text-[var(--text-primary)]">
      {/* Top Global Incident Bar */}
      <header className="r360-shell z-30 flex min-h-12 shrink-0 items-center justify-between gap-1.5 border-b px-2 py-1 sm:gap-2.5 sm:px-3">
        <div className="flex min-w-0 flex-1 items-center gap-1.5 sm:gap-2.5">
          <button
            type="button"
            className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-md text-[var(--shell-text-muted)] transition-colors hover:bg-[var(--bg-hover)] hover:text-[var(--shell-text)]"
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

        <div ref={topMenusRef} className="relative flex shrink-0 items-center gap-1.5 sm:gap-2">
          <div
            role="status"
            aria-live="polite"
            aria-label={`${opStatus.label}. ${opStatus.detail}`}
            title={opStatus.detail}
            className="hidden select-none items-center gap-1.5 px-1.5 py-0.5 text-[10px] font-medium tracking-wide xl:inline-flex"
          >
            <span className="uppercase text-[var(--shell-text-muted)]">Response Status</span>
            <span
              className={`inline-flex items-center gap-1.5 rounded px-1.5 py-0.5 font-mono-data text-[10px] font-semibold uppercase ${opStatus.badgeClass}`}
            >
              <span className={`h-1.5 w-1.5 rounded-full ${opStatus.dotClass}`} aria-hidden="true" />
              {opStatus.statusText}
            </span>
          </div>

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

          {/* Notifications Popover */}
          <div className="relative">
            <button
              type="button"
              onClick={() => {
                setProfileOpen(false);
                setNotificationsOpen((v) => !v);
              }}
              aria-label={`Notifications (${urgentNotifications.length})`}
              aria-expanded={notificationsOpen}
              className="relative inline-flex h-9 w-9 items-center justify-center rounded-md border border-[var(--border-subtle)] bg-[var(--bg-panel)] text-[var(--text-primary)] transition-colors hover:border-[#24563B] sm:h-auto sm:w-auto sm:p-1.5"
            >
              <Bell className="h-3.5 w-3.5" />
              {urgentNotifications.length > 0 && (
                <span className="absolute -top-1 -right-1 inline-flex h-4 min-w-[16px] items-center justify-center rounded-full bg-[#8F252D] px-1 font-mono-data text-[9px] font-bold text-[#FFFFFF]">
                  {urgentNotifications.length}
                </span>
              )}
            </button>

            {notificationsOpen && (
              <div
                role="region"
                aria-label="Operational Notifications"
                className="r360-panel absolute right-0 top-full z-50 mt-2 w-80 max-w-[90vw] overflow-hidden rounded-xl shadow-2xl text-xs"
              >
                <div className="flex items-center justify-between border-b border-[var(--border-subtle)] px-3.5 py-2.5">
                  <span className="font-semibold text-[var(--text-primary)]">
                    Priority Notifications
                  </span>
                  <button
                    type="button"
                    onClick={() => {
                      setNotificationsOpen(false);
                      navigate('/watch');
                    }}
                    className="text-[11px] font-medium text-[var(--accent-text)] hover:underline"
                  >
                    Open Watch →
                  </button>
                </div>
                <div className="max-h-72 divide-y divide-[var(--border-subtle)] overflow-y-auto">
                  {urgentNotifications.length === 0 ? (
                    <div className="p-4 text-center text-[11px] text-[var(--text-muted)]">
                      No urgent incident or system notifications.
                    </div>
                  ) : (
                    urgentNotifications.map((item) => (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => {
                          setNotificationsOpen(false);
                          navigate(item.to);
                        }}
                        className="flex w-full items-start gap-2.5 px-3.5 py-2.5 text-left hover:bg-[var(--bg-hover)]"
                      >
                        <span
                          className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${
                            item.critical ? 'bg-[#8F252D]' : 'bg-[#24563B]'
                          }`}
                        />
                        <div className="min-w-0">
                          <div className="truncate font-medium text-[var(--text-primary)]">
                            {item.title}
                          </div>
                          <div className="truncate text-[11px] text-[var(--text-muted)]">
                            {item.detail}
                          </div>
                        </div>
                      </button>
                    ))
                  )}
                </div>
              </div>
            )}
          </div>

          {/* Ops Console Panel (System Health + Theme + Quick Links) */}
          <div className="relative">
            <button
              type="button"
              onClick={() => {
                setNotificationsOpen(false);
                setProfileOpen((v) => !v);
              }}
              aria-label="Operator profile and settings"
              aria-expanded={profileOpen}
              title={`Ops Console · ${dbLabel} · Theme: ${theme}`}
              className="inline-flex h-9 items-center justify-center gap-1.5 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-panel)] px-2.5 py-1 text-[11px] font-medium text-[var(--text-primary)] transition-colors hover:border-[#24563B] sm:h-auto"
            >
              <UserCircle2 className="h-3.5 w-3.5 text-[var(--accent-text)]" />
              <span className="hidden sm:inline">Ops Console</span>
              <span
                aria-hidden="true"
                className={`h-1.5 w-1.5 rounded-full ${
                  dbHealthy
                    ? 'bg-[#24563B]'
                    : dbWarning
                      ? 'bg-[#EAB308]'
                      : 'bg-[#8F252D]'
                }`}
              />
            </button>

            {profileOpen && (
              <div
                role="region"
                aria-label="Operator Profile and Settings"
                className="r360-panel absolute right-0 top-full z-50 mt-2 w-72 max-w-[92vw] rounded-xl p-3.5 shadow-2xl text-xs space-y-3"
              >
                <div className="flex items-center justify-between gap-2 border-b border-[var(--border-subtle)] pb-2">
                  <div>
                    <div className="font-semibold text-[var(--text-primary)]">Nodal Ops Console</div>
                    <div className="text-[11px] text-[var(--text-muted)]">
                      {health?.environment
                        ? `${health.environment.toUpperCase()} environment`
                        : 'Local Operations Session'}
                    </div>
                  </div>
                  <span className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-1.5 py-0.5 font-mono-data text-[10px] capitalize text-[var(--text-secondary)]">
                    {resolvedTheme}
                  </span>
                </div>

                {/* System Health Section */}
                <div className="space-y-1.5">
                  <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                    <Server className="h-3 w-3" />
                    <span>System Health</span>
                  </div>
                  <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2.5 space-y-1.5 text-[11px]">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[var(--text-muted)]">PostgreSQL / PostGIS</span>
                      <span
                        title={health?.database?.error || undefined}
                        className={`inline-flex items-center gap-1.5 font-mono-data text-[10px] font-semibold ${
                          dbHealthy
                            ? 'text-[var(--status-resolved-text)]'
                            : dbWarning
                              ? 'text-[var(--status-caution-text)]'
                              : 'text-[var(--status-critical-text)]'
                        }`}
                      >
                        <span
                          className={`h-1.5 w-1.5 rounded-full ${
                            dbHealthy
                              ? 'bg-[#24563B]'
                              : dbWarning
                                ? 'bg-[#EAB308]'
                                : 'bg-[#8F252D]'
                          }`}
                        />
                        {dbLabel}
                      </span>
                    </div>

                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[var(--text-muted)]">Backend API</span>
                      <span
                        className={`font-mono-data text-[10px] font-medium ${
                          health
                            ? 'text-[var(--status-resolved-text)]'
                            : healthLoading
                              ? 'text-[var(--status-caution-text)]'
                              : 'text-[var(--status-critical-text)]'
                        }`}
                      >
                        {apiStatusLabel}
                      </span>
                    </div>

                    {health?.database?.postgis_version && (
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[var(--text-muted)]">Spatial / Vector</span>
                        <span className="font-mono-data text-[10px] text-[var(--text-secondary)]">
                          PostGIS {health.database.postgis_version}
                          {health.database.pgvector ? ' · pgvector' : ''}
                        </span>
                      </div>
                    )}

                    {health?.providers?.basemap && (
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[var(--text-muted)]">Basemap Provider</span>
                        <span className="font-mono-data text-[10px] text-[var(--text-secondary)]">
                          {health.providers.basemap}
                        </span>
                      </div>
                    )}
                  </div>
                </div>

                {/* Compact Theme Selector */}
                <div className="space-y-1.5 border-t border-[var(--border-subtle)] pt-2.5">
                  <div className="flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                    <span>Theme</span>
                    <span className="font-mono-data capitalize text-[var(--text-secondary)]">
                      {theme}
                    </span>
                  </div>
                  <div className="grid grid-cols-3 gap-1">
                    {(
                      [
                        { id: 'light', label: 'Light', Icon: Sun },
                        { id: 'dark', label: 'Dark', Icon: Moon },
                        { id: 'system', label: 'System', Icon: Monitor },
                      ] as const
                    ).map(({ id, label, Icon }) => (
                      <button
                        key={id}
                        type="button"
                        aria-pressed={theme === id}
                        onClick={() => setTheme(id)}
                        className={`inline-flex items-center justify-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium transition-colors ${
                          theme === id
                            ? 'bg-[#183D2B] text-[#FFFFFF]'
                            : 'border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:border-[#24563B]'
                        }`}
                      >
                        <Icon className="h-3 w-3" />
                        <span>{label}</span>
                      </button>
                    ))}
                  </div>
                </div>

                <div className="space-y-1 border-t border-[var(--border-subtle)] pt-2">
                  <button
                    type="button"
                    onClick={() => {
                      setProfileOpen(false);
                      navigate('/preparedness');
                    }}
                    className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                  >
                    <Settings className="h-3.5 w-3.5" />
                    <span>Preparedness &amp; Config</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setProfileOpen(false);
                      navigate('/reports');
                    }}
                    className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                  >
                    <FileText className="h-3.5 w-3.5" />
                    <span>Situation Reports</span>
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      </header>

      <div className="relative flex min-h-0 flex-1 overflow-hidden">
        {/* On-Demand Navigation Drawer */}
        {mobileNavOpen && (
          <>
            <div
              aria-hidden="true"
              onClick={() => setMobileNavOpen(false)}
              className="fixed inset-0 z-30 bg-black/50 backdrop-blur-[1px]"
            />
            <aside
              id="r360-primary-nav"
              aria-label="Sidebar navigation"
              className="r360-shell fixed inset-y-0 left-0 z-40 flex w-64 max-w-[82vw] shrink-0 flex-col overflow-y-auto border-r py-3 shadow-2xl"
            >
              <div className="mb-2 flex items-center justify-between border-b border-[var(--border-subtle)] px-3 pb-2.5">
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

              <nav className="flex flex-1 flex-col gap-3 overflow-y-auto px-2" aria-label="Main navigation">
                {NAV_GROUPS.map((section) => (
                  <div key={section.group} className="space-y-0.5">
                    <div className="px-2.5 pb-0.5 text-[9px] font-semibold uppercase tracking-widest text-[var(--shell-text-muted)]">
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
                          <span className="inline truncate opacity-100">{item.label}</span>
                        </NavLink>
                      );
                    })}
                  </div>
                ))}
              </nav>

              <div className="space-y-2 border-t border-[var(--border-subtle)] px-2.5 pt-2.5 text-[10px] text-[var(--text-muted)]">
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
                <div className="flex items-center gap-1.5">
                  <span className="h-2 w-2 shrink-0 rounded-full bg-[var(--accent-primary)]" />
                  <span className="truncate">
                    {health?.environment ? `${health.environment.toUpperCase()} · Live API` : 'Live System'}
                  </span>
                </div>
              </div>
            </aside>
          </>
        )}

        {/* Main Active View */}
        <main className="relative flex min-w-0 flex-1 flex-col overflow-hidden">
          <div key={location.pathname} className="r360-page-enter flex min-h-0 flex-1 flex-col pb-16 sm:pb-0">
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

          {/* Floating macOS-style Magnification Dock Taskbar */}
          <MacDockTaskbar
            items={NAV_GROUPS.flatMap((g) => g.items)}
            dockPinned={dockPinned}
            onTogglePin={() => setDockPinned((v) => !v)}
            copilotOpen={copilotOpen}
            onToggleCopilot={() => setCopilotOpen(!copilotOpen)}
          />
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
