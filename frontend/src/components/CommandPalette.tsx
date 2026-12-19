import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Activity,
  AlertTriangle,
  Bot,
  Compass,
  CornerDownLeft,
  FileText,
  Layers,
  LayoutDashboard,
  MapPin,
  Moon,
  Package,
  Radio,
  Route,
  Search,
  ShieldAlert,
  Sun,
} from 'lucide-react';
import { useIncident } from '../context/IncidentContext';
import { useTheme } from '../context/ThemeContext';

interface CommandPaletteProps {
  open: boolean;
  onClose: () => void;
}

interface PaletteItem {
  id: string;
  section: string;
  label: string;
  hint?: string;
  icon: React.ReactNode;
  run: () => void;
}

export const CommandPalette: React.FC<CommandPaletteProps> = ({ open, onClose }) => {
  const navigate = useNavigate();
  const { incidents, selectIncident, copilotOpen, setCopilotOpen } = useIncident();
  const { setTheme } = useTheme();
  const [query, setQuery] = useState('');
  const [selectedIndex, setSelectedIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (!open) return;
    setQuery('');
    setSelectedIndex(0);
    window.setTimeout(() => inputRef.current?.focus(), 10);
  }, [open]);

  const items = useMemo<PaletteItem[]>(() => {
    const navItems: PaletteItem[] = [
      { id: 'nav-dash', section: 'Workspaces', label: 'Operations Dashboard', hint: 'Monitor', icon: <LayoutDashboard className="h-3.5 w-3.5" />, run: () => navigate('/dashboard') },
      { id: 'nav-cmd', section: 'Workspaces', label: 'Command Center', hint: 'Monitor', icon: <Activity className="h-3.5 w-3.5" />, run: () => navigate('/command') },
      { id: 'nav-watch', section: 'Workspaces', label: 'Disaster Watch', hint: 'Monitor', icon: <Radio className="h-3.5 w-3.5" />, run: () => navigate('/watch') },
      { id: 'nav-map', section: 'Workspaces', label: 'Disaster Mapping', hint: 'Investigate', icon: <Layers className="h-3.5 w-3.5" />, run: () => navigate('/mapping') },
      { id: 'nav-impact', section: 'Workspaces', label: 'Impact Assessment', hint: 'Investigate', icon: <AlertTriangle className="h-3.5 w-3.5" />, run: () => navigate('/impact') },
      { id: 'nav-rescue', section: 'Workspaces', label: 'Rescue Operations', hint: 'Respond', icon: <Route className="h-3.5 w-3.5" />, run: () => navigate('/rescue') },
      { id: 'nav-res', section: 'Workspaces', label: 'Resources & Teams', hint: 'Manage', icon: <Package className="h-3.5 w-3.5" />, run: () => navigate('/resources') },
      { id: 'nav-rep', section: 'Workspaces', label: 'Reports & Intel', hint: 'Analyse', icon: <FileText className="h-3.5 w-3.5" />, run: () => navigate('/reports') },
      { id: 'nav-exp', section: 'Workspaces', label: 'Explore Disasters', hint: 'Analyse', icon: <Compass className="h-3.5 w-3.5" />, run: () => navigate('/explore') },
      { id: 'nav-prep', section: 'Workspaces', label: 'Preparedness', hint: 'Analyse', icon: <ShieldAlert className="h-3.5 w-3.5" />, run: () => navigate('/preparedness') },
      { id: 'nav-cop', section: 'Workspaces', label: 'Sarthi Operational Copilot', hint: 'Assistant', icon: <Bot className="h-3.5 w-3.5" />, run: () => navigate('/copilot') },
    ];

    const incItems: PaletteItem[] = incidents.slice(0, 8).map((inc) => ({
      id: `inc-${inc.id}`,
      section: 'Switch Incident',
      label: inc.name,
      hint: `${inc.hazard_type}${inc.state ? ` · ${inc.state}` : ''}`,
      icon: <MapPin className="h-3.5 w-3.5" />,
      run: () => selectIncident(inc.id),
    }));

    const actionItems: PaletteItem[] = [
      {
        id: 'act-sarthi',
        section: 'Actions',
        label: copilotOpen ? 'Close Sarthi Assistant Drawer' : 'Open Sarthi Assistant Drawer',
        hint: 'Toggle',
        icon: <Bot className="h-3.5 w-3.5" />,
        run: () => setCopilotOpen(!copilotOpen),
      },
      {
        id: 'act-dark',
        section: 'Appearance',
        label: 'Switch to Dark Mode',
        hint: 'Theme',
        icon: <Moon className="h-3.5 w-3.5" />,
        run: () => setTheme('dark'),
      },
      {
        id: 'act-light',
        section: 'Appearance',
        label: 'Switch to Light Mode',
        hint: 'Theme',
        icon: <Sun className="h-3.5 w-3.5" />,
        run: () => setTheme('light'),
      },
    ];

    const all = [...navItems, ...incItems, ...actionItems];
    const q = query.trim().toLowerCase();
    if (!q) return all;
    return all.filter(
      (item) =>
        item.label.toLowerCase().includes(q) ||
        (item.hint || '').toLowerCase().includes(q) ||
        item.section.toLowerCase().includes(q)
    );
  }, [incidents, query, navigate, selectIncident, copilotOpen, setCopilotOpen, setTheme]);

  useEffect(() => {
    setSelectedIndex(0);
  }, [query]);

  if (!open) return null;

  const executeItem = (item: PaletteItem | undefined) => {
    if (!item) return;
    item.run();
    onClose();
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Quick Command Palette"
      onClick={onClose}
      className="fixed inset-0 z-50 flex items-start justify-center bg-black/55 px-4 pt-[12vh] backdrop-blur-[2px]"
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="r360-panel r360-modal-enter w-full max-w-lg overflow-hidden rounded-2xl shadow-2xl"
      >
        <div className="flex items-center gap-2.5 border-b border-[var(--border-subtle)] px-4 py-3">
          <Search className="h-4 w-4 shrink-0 text-[var(--accent-text)]" />
          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Escape') {
                e.preventDefault();
                onClose();
              } else if (e.key === 'ArrowDown') {
                e.preventDefault();
                setSelectedIndex((i) => (items.length === 0 ? 0 : (i + 1) % items.length));
              } else if (e.key === 'ArrowUp') {
                e.preventDefault();
                setSelectedIndex((i) =>
                  items.length === 0 ? 0 : (i - 1 + items.length) % items.length
                );
              } else if (e.key === 'Enter') {
                e.preventDefault();
                executeItem(items[selectedIndex]);
              }
            }}
            placeholder="Jump to workspace, switch incident, or run command..."
            className="w-full bg-transparent text-xs text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none"
          />
          <kbd className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-1.5 py-0.5 font-mono-data text-[10px] text-[var(--text-muted)]">
            ESC
          </kbd>
        </div>

        <div className="max-h-80 overflow-y-auto p-2 text-xs">
          {items.length === 0 ? (
            <div className="px-3 py-6 text-center text-[var(--text-muted)]">
              No matching workspaces or incidents.
            </div>
          ) : (
            items.map((item, idx) => {
              const active = idx === selectedIndex;
              return (
                <button
                  key={item.id}
                  type="button"
                  onMouseEnter={() => setSelectedIndex(idx)}
                  onClick={() => executeItem(item)}
                  className={`flex w-full items-center justify-between gap-3 rounded-lg px-3 py-2 text-left transition-colors ${
                    active
                      ? 'bg-[#183D2B] text-[#FFFFFF]'
                      : 'text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]'
                  }`}
                >
                  <span className="flex min-w-0 items-center gap-2.5">
                    <span className={active ? 'text-[#FFFFFF]' : 'text-[var(--text-muted)]'}>
                      {item.icon}
                    </span>
                    <span className="truncate font-medium">{item.label}</span>
                  </span>
                  <span className={`flex shrink-0 items-center gap-2 text-[10px] ${active ? 'text-[#F5F5F2]/80' : 'text-[var(--text-muted)]'}`}>
                    <span>{item.hint || item.section}</span>
                    {active && <CornerDownLeft className="h-3 w-3 text-[#FFFFFF]" />}
                  </span>
                </button>
              );
            })
          )}
        </div>
      </div>
    </div>
  );
};
