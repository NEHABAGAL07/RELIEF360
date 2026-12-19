import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import {
  ChevronDown,
  ChevronUp,
  LayoutGrid,
  PanelRight,
  Pin,
} from 'lucide-react';

export interface DockNavItem {
  to: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  end?: boolean;
}

interface MacDockTaskbarProps {
  items: DockNavItem[];
  dockPinned: boolean;
  onTogglePin: () => void;
  copilotOpen: boolean;
  onToggleCopilot: () => void;
  collapsed?: boolean;
  onToggleCollapsed?: () => void;
  floatingOverMap?: boolean;
}

const PRIMARY_ROUTES = new Set([
  '/dashboard',
  '/command',
  '/watch',
  '/mapping',
  '/impact',
  '/rescue',
  '/explore',
  '/copilot',
]);

const BASE_SIZE = 38;
const MAX_EXTRA = 16; // Hovered icon blooms cleanly within dedicated footer band
const WAVE_RADIUS = 132;

/**
 * Dedicated non-overlapping workspace toolbar & dock.
 * Renders inside a shrink-0 footer region below the active workspace so it never
 * overlaps chat composers, scrollable message lists, or sidebars at any viewport size.
 */
export const MacDockTaskbar: React.FC<MacDockTaskbarProps> = ({
  items,
  dockPinned,
  onTogglePin,
  copilotOpen,
  onToggleCopilot,
  collapsed: controlledCollapsed,
  onToggleCollapsed,
  floatingOverMap = false,
}) => {
  const [internalCollapsed, setInternalCollapsed] = useState(false);
  const isCollapsed = controlledCollapsed ?? internalCollapsed;
  const toggleCollapsed = () => {
    if (onToggleCollapsed) onToggleCollapsed();
    else setInternalCollapsed((v) => !v);
  };

  const [moreOpen, setMoreOpen] = useState(false);
  const [mouseX, setMouseX] = useState<number | null>(null);
  const [centers, setCenters] = useState<number[]>([]);
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);
  const [reducedMotion, setReducedMotion] = useState(false);

  const location = useLocation();
  const dockRef = useRef<HTMLDivElement | null>(null);
  const moreMenuRef = useRef<HTMLDivElement | null>(null);
  const slotRefs = useRef<Array<HTMLAnchorElement | null>>([]);
  const rafRef = useRef<number | null>(null);

  const { primaryItems, secondaryItems } = useMemo(() => {
    const primary = items.filter((item) => PRIMARY_ROUTES.has(item.to));
    const secondary = items.filter((item) => !PRIMARY_ROUTES.has(item.to));
    return {
      primaryItems: primary.length > 0 ? primary : items,
      secondaryItems: secondary,
    };
  }, [items]);

  const activeItem = useMemo(
    () =>
      items.find((item) =>
        item.end
          ? location.pathname === item.to
          : location.pathname.startsWith(item.to)
      ),
    [items, location.pathname]
  );

  const secondaryIsActive = secondaryItems.some((item) =>
    location.pathname.startsWith(item.to)
  );

  useEffect(() => {
    setMoreOpen(false);
  }, [location.pathname, isCollapsed]);

  useEffect(() => {
    if (!moreOpen) return;
    const onPointerDown = (e: MouseEvent) => {
      if (moreMenuRef.current && !moreMenuRef.current.contains(e.target as Node)) {
        setMoreOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setMoreOpen(false);
    };
    document.addEventListener('mousedown', onPointerDown);
    window.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('mousedown', onPointerDown);
      window.removeEventListener('keydown', onKeyDown);
    };
  }, [moreOpen]);

  useEffect(() => {
    const mq = window.matchMedia?.('(prefers-reduced-motion: reduce)');
    setReducedMotion(Boolean(mq?.matches));
    const onChange = (e: MediaQueryListEvent) => setReducedMotion(e.matches);
    mq?.addEventListener?.('change', onChange);
    return () => mq?.removeEventListener?.('change', onChange);
  }, []);

  const measureCenters = useCallback(() => {
    setCenters(
      primaryItems.map((_, idx) => {
        const el = slotRefs.current[idx];
        if (!el) return 0;
        const rect = el.getBoundingClientRect();
        return rect.left + rect.width / 2;
      })
    );
  }, [primaryItems]);

  const handleMouseMove = (e: React.MouseEvent<HTMLDivElement>) => {
    const x = e.clientX;
    if (rafRef.current !== null) cancelAnimationFrame(rafRef.current);
    rafRef.current = requestAnimationFrame(() => {
      if (centers.length !== primaryItems.length) {
        measureCenters();
      }
      setMouseX(x);
    });
  };

  const handleMouseEnter = () => {
    measureCenters();
  };

  const handleMouseLeave = () => {
    if (rafRef.current !== null) cancelAnimationFrame(rafRef.current);
    setMouseX(null);
    setHoveredIdx(null);
  };

  useEffect(() => {
    const onResize = () => measureCenters();
    window.addEventListener('resize', onResize);
    return () => {
      window.removeEventListener('resize', onResize);
      if (rafRef.current !== null) cancelAnimationFrame(rafRef.current);
    };
  }, [measureCenters]);

  const getMagnification = (idx: number): { size: number; lift: number; iconScale: number } => {
    if (reducedMotion || mouseX === null || !centers[idx]) {
      if (hoveredIdx === idx && !reducedMotion) {
        return { size: 48, lift: 5, iconScale: 1.24 };
      }
      return { size: BASE_SIZE, lift: 0, iconScale: 1 };
    }
    const dist = Math.abs(mouseX - centers[idx]);
    if (dist >= WAVE_RADIUS) {
      return { size: BASE_SIZE, lift: 0, iconScale: 1 };
    }
    const norm = Math.cos((dist / WAVE_RADIUS) * (Math.PI / 2));
    const wave = Math.pow(Math.max(0, norm), 1.35);
    return {
      size: BASE_SIZE + MAX_EXTRA * wave,
      lift: 6 * wave,
      iconScale: 1 + 0.32 * wave,
    };
  };

  const navWrapperClass = floatingOverMap
    ? 'pointer-events-none absolute inset-x-0 bottom-3 z-[1050] flex justify-center px-3'
    : 'relative z-20 flex shrink-0 justify-center px-3 py-1.5';

  if (isCollapsed) {
    return (
      <nav
        aria-label="Workspace dock taskbar"
        data-testid="workspace-toolbar-collapsed"
        className={navWrapperClass}
      >
        <div className="pointer-events-auto inline-flex items-center gap-2 rounded-full border border-black/15 bg-white/88 px-3 py-1 text-xs shadow-xl backdrop-blur-xl dark:border-white/12 dark:bg-[#0b101b]/90">
          {activeItem && (
            <span className="truncate text-[11px] font-medium text-[var(--text-primary)]">
              {activeItem.label}
            </span>
          )}

          <button
            type="button"
            onClick={toggleCollapsed}
            aria-label="Expand navigation toolbar"
            aria-expanded={false}
            className="inline-flex items-center gap-1 rounded-full border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-0.5 text-[11px] font-medium text-[var(--text-secondary)] transition-colors hover:border-[var(--accent-primary)] hover:text-[var(--text-primary)]"
          >
            <ChevronUp className="h-3.5 w-3.5" />
            <span>Expand Toolbar</span>
          </button>

          <button
            type="button"
            onClick={onToggleCopilot}
            aria-label="Open Sarthi side panel"
            aria-expanded={copilotOpen}
            title="Open Sarthi side panel"
            className={`inline-flex h-7 w-7 items-center justify-center rounded-full border transition-colors ${
              copilotOpen
                ? 'border-[#38bdf8]/55 bg-[#0ea5e9]/20 text-[#0284c7] dark:text-[#38bdf8]'
                : 'border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
            }`}
          >
            <PanelRight className="h-3.5 w-3.5" />
          </button>
        </div>
      </nav>
    );
  }

  return (
    <nav
      aria-label="Workspace dock taskbar"
      data-testid="workspace-toolbar"
      className={`${navWrapperClass} transition-opacity duration-200 ${
        dockPinned ? 'opacity-100' : 'opacity-80 hover:opacity-100'
      }`}
    >
      <div
        ref={dockRef}
        onMouseEnter={handleMouseEnter}
        onMouseMove={handleMouseMove}
        onMouseLeave={handleMouseLeave}
        className="pointer-events-auto flex max-w-full items-center gap-1.5 rounded-2xl border border-black/15 bg-white/88 px-2.5 py-1 shadow-2xl backdrop-blur-xl dark:border-white/12 dark:bg-[#0b101b]/90"
      >
        <div className="flex items-end gap-1.5 overflow-x-auto py-0.5 sm:overflow-visible">
          {primaryItems.map((item, idx) => {
            const Icon = item.icon;
            const { size, lift, iconScale } = getMagnification(idx);
            const isHovered = hoveredIdx === idx;

            return (
              <NavLink
                key={item.to}
                ref={(el) => {
                  slotRefs.current[idx] = el;
                }}
                to={item.to}
                end={item.end}
                aria-label={item.label}
                onMouseEnter={() => setHoveredIdx(idx)}
                onFocus={() => setHoveredIdx(idx)}
                onBlur={() => setHoveredIdx(null)}
                style={{
                  width: `${size}px`,
                  height: `${size}px`,
                  transform: `translateY(${-lift}px)`,
                }}
                className={({ isActive }) =>
                  `group relative flex shrink-0 items-center justify-center rounded-full border will-change-[width,height,transform] transition-[width,height,transform,background-color,box-shadow] duration-150 ease-out ${
                    isActive
                      ? 'border-[#b4b5ff]/55 bg-[#9290f8] text-[#080b14] shadow-[0_0_18px_rgba(146,144,248,0.5)]'
                      : isHovered
                      ? 'border-black/20 bg-white text-[#080909] shadow-md dark:border-white/25 dark:bg-[#1f2636] dark:text-white'
                      : 'border-black/10 bg-[#f5f5f2]/95 text-[#202321] hover:text-black dark:border-white/10 dark:bg-[#141923]/95 dark:text-slate-300 dark:hover:text-white'
                  }`
                }
              >
                {({ isActive }) => (
                  <>
                    <span
                      style={{ transform: `scale(${iconScale})` }}
                      className="flex items-center justify-center transition-transform duration-150 ease-out"
                    >
                      <Icon className="h-4 w-4 shrink-0" />
                    </span>

                    <span
                      className={`pointer-events-none absolute -top-9 left-1/2 hidden -translate-x-1/2 whitespace-nowrap rounded-lg border border-black/10 bg-[#0d121d]/95 px-2.5 py-1 text-[11px] font-semibold tracking-tight text-white shadow-xl backdrop-blur-md transition-all duration-150 dark:border-white/12 sm:block ${
                        isHovered
                          ? 'opacity-100 -translate-y-0.5 scale-100'
                          : 'opacity-0 translate-y-1 scale-95'
                      }`}
                    >
                      {item.label}
                    </span>

                    {isActive && (
                      <span
                        aria-hidden="true"
                        className="absolute -bottom-1 left-1/2 h-[3px] w-4 -translate-x-1/2 rounded-full bg-[#a3e635] shadow-[0_0_8px_#a3e635]"
                      />
                    )}
                  </>
                )}
              </NavLink>
            );
          })}
        </div>

        {/* Expandable Secondary Tools Menu */}
        {secondaryItems.length > 0 && (
          <div ref={moreMenuRef} className="relative flex shrink-0 items-center">
            <button
              type="button"
              onClick={() => setMoreOpen((v) => !v)}
              aria-label="More workspace tools"
              aria-expanded={moreOpen}
              aria-haspopup="menu"
              title="More workspace tools"
              className={`relative flex h-9 items-center gap-1 rounded-xl border px-2 text-[11px] font-medium transition-colors ${
                moreOpen || secondaryIsActive
                  ? 'border-[var(--accent-primary)] bg-[var(--accent-surface)] text-[var(--accent-text)]'
                  : 'border-black/10 bg-[#f5f5f2]/95 text-[#202321] hover:text-black dark:border-white/10 dark:bg-[#141923]/95 dark:text-slate-300 dark:hover:text-white'
              }`}
            >
              <LayoutGrid className="h-3.5 w-3.5 shrink-0" />
              <span className="hidden md:inline">Tools</span>
              <ChevronUp
                className={`h-3 w-3 transition-transform ${moreOpen ? 'rotate-180' : ''}`}
              />
            </button>

            {moreOpen && (
              <div
                role="menu"
                aria-label="Secondary workspace tools"
                className="r360-shell absolute bottom-12 right-0 z-50 w-52 rounded-xl border border-[var(--border-default)] bg-[var(--bg-panel)] p-1.5 shadow-2xl"
              >
                <div className="px-2 py-1 text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                  Secondary Modules
                </div>
                {secondaryItems.map((item) => {
                  const Icon = item.icon;
                  return (
                    <NavLink
                      key={item.to}
                      to={item.to}
                      role="menuitem"
                      onClick={() => setMoreOpen(false)}
                      className={({ isActive }) =>
                        `flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs font-medium transition-colors ${
                          isActive
                            ? 'bg-[var(--accent-surface)] text-[var(--accent-text)]'
                            : 'text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]'
                        }`
                      }
                    >
                      <Icon className="h-4 w-4 shrink-0" />
                      <span>{item.label}</span>
                    </NavLink>
                  );
                })}
              </div>
            )}
          </div>
        )}

        <span
          className="mx-0.5 h-6 w-px shrink-0 bg-black/15 dark:bg-white/12"
          aria-hidden="true"
        />

        {/* Pin Taskbar Toggle */}
        <button
          type="button"
          onClick={onTogglePin}
          aria-label={dockPinned ? 'Unpin taskbar dock' : 'Pin taskbar dock'}
          aria-pressed={dockPinned}
          title={dockPinned ? 'Taskbar pinned (click to dim when idle)' : 'Pin taskbar'}
          className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border transition-colors ${
            dockPinned
              ? 'border-[#a3e635]/45 bg-[#65a30d]/25 text-[#4d7c0f] dark:text-[#d9f99d]'
              : 'border-black/10 bg-[#f5f5f2]/95 text-[#202321] dark:border-white/10 dark:bg-[#141923]/95 dark:text-slate-300'
          }`}
        >
          <Pin className="h-3.5 w-3.5" />
        </button>

        {/* Sarthi Side Panel Toggle */}
        <button
          type="button"
          onClick={onToggleCopilot}
          aria-label="Open Sarthi side panel"
          aria-expanded={copilotOpen}
          title="Open Sarthi side panel"
          className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border transition-colors ${
            copilotOpen
              ? 'border-[#38bdf8]/55 bg-[#0ea5e9]/20 text-[#0284c7] dark:text-[#38bdf8]'
              : 'border-black/10 bg-[#f5f5f2]/95 text-[#202321] dark:border-white/10 dark:bg-[#141923]/95 dark:text-slate-300'
          }`}
        >
          <PanelRight className="h-3.5 w-3.5" />
        </button>

        {/* Collapse Toolbar Button */}
        <button
          type="button"
          onClick={toggleCollapsed}
          aria-label="Collapse navigation toolbar"
          aria-expanded={true}
          title="Collapse workspace toolbar"
          className="flex h-9 w-8 shrink-0 items-center justify-center rounded-xl border border-black/10 bg-[#f5f5f2]/95 text-[#202321] transition-colors hover:text-black dark:border-white/10 dark:bg-[#141923]/95 dark:text-slate-300 dark:hover:text-white"
        >
          <ChevronDown className="h-3.5 w-3.5" />
        </button>
      </div>
    </nav>
  );
};
