import React, { useState } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import {
  Activity,
  AlertTriangle,
  Bot,
  Compass,
  FileText,
  Layers,
  Menu,
  Radio,
  Route,
  Search,
  ShieldAlert,
  X,
} from 'lucide-react';
import { useIncident } from '../context/IncidentContext';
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

export const AppShell: React.FC = () => {
  const {
    health,
    incidents,
    activeIncident,
    selectIncident,
    copilotOpen,
    setCopilotOpen,
  } = useIncident();
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const navigate = useNavigate();

  const dbConnected = health?.database.connected ?? false;
  const schemaReady = health?.database.schema_ready ?? true;
  const dbErrorCode = health?.database.error_code;
  const dbLabel = !dbConnected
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
    : 'PostGIS Online';
  const dbOnlineAndReady = dbConnected && health?.database.postgis && schemaReady;

  return (
    <div className="flex h-screen w-screen flex-col overflow-hidden bg-[#02060f] text-slate-100">
      {/* Top Bar */}
      <header className="flex h-12 shrink-0 items-center justify-between border-b border-[#1c2c5c] bg-[#050b1a] px-3 gap-3">
        <div className="flex items-center gap-2.5 min-w-0">
          <button
            type="button"
            onClick={() => setMobileNavOpen((v) => !v)}
            aria-label="Toggle navigation"
            className="rounded p-1 text-slate-300 hover:bg-[#132542] md:hidden"
          >
            {mobileNavOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>

          <div className="flex items-center gap-2 shrink-0">
            <span className="inline-flex h-6 w-6 items-center justify-center rounded bg-cyan-500/20 border border-cyan-400/50 text-xs font-bold text-cyan-300">
              R3
            </span>
            <span className="text-sm font-bold tracking-wider text-white">RELIEF360</span>
            <span className="hidden sm:inline text-[10px] uppercase tracking-widest text-slate-400">
              India Disaster Intel
            </span>
          </div>

          <div className="h-5 w-px bg-[#1c2c5c] hidden sm:block" />

          {/* Incident Selector */}
          <div className="flex items-center gap-2 min-w-0">
            <label htmlFor="incident-selector" className="sr-only">
              Active Incident
            </label>
            <select
              id="incident-selector"
              value={activeIncident?.id || ''}
              onChange={(e) => selectIncident(e.target.value)}
              className="max-w-[260px] md:max-w-sm truncate rounded border border-[#1c2c5c] bg-[#0c1836] px-2 py-1 text-xs text-slate-100 focus:border-cyan-400 focus:outline-none"
            >
              {incidents.length === 0 ? (
                <option value="">No incidents loaded</option>
              ) : (
                incidents.map((inc) => (
                  <option key={inc.id} value={inc.id}>
                    {inc.is_demo ? '[DEMO] ' : ''}
                    {inc.name}
                  </option>
                ))
              )}
            </select>

            {activeIncident && (
              <div className="hidden lg:flex items-center gap-1.5 shrink-0">
                <ProvenanceBadge
                  isDemo={activeIncident.is_demo}
                  mode={activeIncident.mode}
                  dataRole={activeIncident.data_role}
                />
                <HazardBadge hazard={activeIncident.hazard_type} />
              </div>
            )}
          </div>
        </div>

        {/* Right Top Controls */}
        <div className="flex items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={() => navigate('/explore')}
            className="hidden sm:flex items-center gap-1.5 rounded border border-[#1c2c5c] bg-[#0c1836] px-2.5 py-1 text-xs text-slate-300 hover:border-cyan-500/50 hover:text-white"
          >
            <Search className="h-3.5 w-3.5 text-cyan-400" />
            Find Place / Archive
          </button>

          <div
            className={`hidden md:flex items-center gap-1.5 rounded border px-2 py-1 text-[10px] font-medium ${
              dbOnlineAndReady
                ? 'border-emerald-500/40 bg-emerald-950/30 text-emerald-300'
                : 'border-amber-500/40 bg-amber-950/30 text-amber-300'
            }`}
            title={
              dbOnlineAndReady
                ? `PostGIS ${health?.database.postgis_version || 'connected'}`
                : health?.database.error ||
                  (dbErrorCode === 'schema_not_migrated'
                    ? "Run 'alembic upgrade head' inside backend/"
                    : 'Database offline or missing PostGIS')
            }
          >
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                dbOnlineAndReady ? 'bg-emerald-400' : 'bg-amber-400'
              }`}
            />
            {dbLabel}
          </div>

          <button
            type="button"
            onClick={() => setCopilotOpen(!copilotOpen)}
            aria-expanded={copilotOpen}
            className={`flex items-center gap-1.5 rounded border px-2.5 py-1 text-xs font-medium transition-colors ${
              copilotOpen
                ? 'border-cyan-400 bg-cyan-500/20 text-cyan-200'
                : 'border-[#1c2c5c] bg-[#0c1836] text-slate-200 hover:border-cyan-500/50'
            }`}
          >
            <Bot className="h-3.5 w-3.5 text-cyan-400" />
            <span>Copilot</span>
          </button>
        </div>
      </header>

      {/* Main Body: Left Nav Rail + Workspace + Collapsible Copilot */}
      <div className="relative flex flex-1 overflow-hidden">
        {/* Left Navigation Rail */}
        <nav
          aria-label="Primary navigation"
          className={`${
            mobileNavOpen ? 'flex' : 'hidden'
          } md:flex absolute md:static inset-y-0 left-0 z-30 w-52 md:w-48 shrink-0 flex-col border-r border-[#1c2c5c] bg-[#050b1a] p-2 gap-0.5`}
        >
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                onClick={() => setMobileNavOpen(false)}
                className={({ isActive }) =>
                  `flex items-center gap-2.5 rounded px-2.5 py-2 text-xs font-medium transition-colors ${
                    isActive
                      ? 'bg-cyan-500/15 text-cyan-300 border-l-2 border-cyan-400'
                      : 'text-slate-400 hover:bg-[#0e1a38] hover:text-slate-100'
                  }`
                }
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span className="truncate">{item.label}</span>
              </NavLink>
            );
          })}

          <div className="mt-auto border-t border-[#1c2c5c] pt-2 px-1 text-[10px] text-slate-500">
            <div>India-First Geospatial Ops</div>
            <div className="mt-0.5 text-slate-600">Modular Monolith · v0.1</div>
          </div>
        </nav>

        {/* Active Workspace */}
        <main className="flex-1 overflow-hidden relative">
          <Outlet />
        </main>

        {/* Collapsible Persistent Copilot Drawer */}
        {copilotOpen && (
          <aside
            aria-label="RELIEF360 Copilot Drawer"
            className="w-80 shrink-0 border-l border-[#1c2c5c] bg-[#081126] flex flex-col"
          >
            <div className="flex items-center justify-between border-b border-[#1c2c5c] px-3 py-2.5">
              <div className="flex items-center gap-2 text-xs font-semibold text-cyan-300">
                <Bot className="h-4 w-4" />
                <span>RELIEF360 Copilot</span>
              </div>
              <button
                type="button"
                onClick={() => setCopilotOpen(false)}
                aria-label="Close Copilot"
                className="rounded p-1 text-slate-400 hover:bg-[#132542] hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="p-3 text-xs space-y-2.5 overflow-y-auto flex-1">
              <div className="rounded border border-[#1c2c5c] bg-[#0e1a38] p-2.5">
                <div className="text-[10px] uppercase tracking-wider text-slate-400">
                  Active Incident Context
                </div>
                <div className="mt-1 font-medium text-slate-100">
                  {activeIncident ? activeIncident.name : 'No incident selected'}
                </div>
              </div>
              <div className="rounded border border-amber-500/40 bg-amber-950/25 p-2.5 text-amber-100">
                <div className="font-semibold">Copilot LLM not configured</div>
                <p className="mt-1 text-[11px] text-amber-200/80">
                  Set <code className="text-amber-300">LLM_PROVIDER</code> and{' '}
                  <code className="text-amber-300">LLM_API_KEY</code> in <code className="text-amber-300">.env</code>{' '}
                  to enable RAG + tool-backed disaster queries. Full Copilot tools &amp; knowledge base arrive in Phase 9.
                </p>
              </div>
            </div>
          </aside>
        )}
      </div>
    </div>
  );
};
