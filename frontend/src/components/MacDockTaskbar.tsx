import React, { useCallback, useEffect, useRef, useState } from 'react';
import { NavLink } from 'react-router-dom';
import { PanelRight, Pin } from 'lucide-react';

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
}

const BASE_SIZE = 40;
const MAX_EXTRA = 20; // Hovered icon blooms from 40px -> 60px
const WAVE_RADIUS = 140; // Cosine falloff radius across neighboring icons

/**
 * macOS-inspired floating dock taskbar with continuous cosine wave magnification,
 * subtle hover bloom, glowing active indicator, and floating tooltip pill.
 */
export const MacDockTaskbar: React.FC<MacDockTaskbarProps> = ({
  items,
  dockPinned,
  onTogglePin,
  copilotOpen,
  onToggleCopilot,
}) => {
  const [mouseX, setMouseX] = useState<number | null>(null);
  const [centers, setCenters] = useState<number[]>([]);
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);
  const [reducedMotion, setReducedMotion] = useState(false);

  const dockRef = useRef<HTMLDivElement | null>(null);
  const slotRefs = useRef<Array<HTMLAnchorElement | null>>([]);
  const rafRef = useRef<number | null>(null);

  useEffect(() => {
    const mq = window.matchMedia?.('(prefers-reduced-motion: reduce)');
    setReducedMotion(Boolean(mq?.matches));
    const onChange = (e: MediaQueryListEvent) => setReducedMotion(e.matches);
    mq?.addEventListener?.('change', onChange);
    return () => mq?.removeEventListener?.('change', onChange);
  }, []);

  const measureCenters = useCallback(() => {
    setCenters(
      items.map((_, idx) => {
        const el = slotRefs.current[idx];
        if (!el) return 0;
        const rect = el.getBoundingClientRect();
        return rect.left + rect.width / 2;
      })
    );
  }, [items]);

  const handleMouseMove = (e: React.MouseEvent<HTMLDivElement>) => {
    const x = e.clientX;
    if (rafRef.current !== null) cancelAnimationFrame(rafRef.current);
    rafRef.current = requestAnimationFrame(() => {
      if (centers.length !== items.length) {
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
        return { size: 54, lift: 7, iconScale: 1.32 };
      }
      return { size: BASE_SIZE, lift: 0, iconScale: 1 };
    }
    const dist = Math.abs(mouseX - centers[idx]);
    if (dist >= WAVE_RADIUS) {
      return { size: BASE_SIZE, lift: 0, iconScale: 1 };
    }
    // Smooth cosine curve matching macOS Dock wave physics
    const norm = Math.cos((dist / WAVE_RADIUS) * (Math.PI / 2));
    const wave = Math.pow(Math.max(0, norm), 1.35);
    return {
      size: BASE_SIZE + MAX_EXTRA * wave,
      lift: 9 * wave,
      iconScale: 1 + 0.42 * wave,
    };
  };

  return (
    <nav
      aria-label="Workspace dock taskbar"
      className={`pointer-events-none absolute inset-x-0 bottom-2.5 z-[1100] flex justify-center px-2 transition-all duration-200 ${
        dockPinned
          ? 'opacity-100 translate-y-0'
          : 'opacity-60 translate-y-1.5 hover:opacity-100 hover:translate-y-0'
      }`}
    >
      <div
        ref={dockRef}
        onMouseEnter={handleMouseEnter}
        onMouseMove={handleMouseMove}
        onMouseLeave={handleMouseLeave}
        className="pointer-events-auto flex max-w-full items-end gap-1.5 overflow-x-auto rounded-2xl border border-black/10 bg-white/75 px-2.5 py-1.5 shadow-[0_12px_36px_rgba(0,0,0,0.20)] backdrop-blur-xl dark:border-white/10 dark:bg-[#080c16]/72 dark:shadow-[0_14px_44px_rgba(0,0,0,0.72)] sm:overflow-visible"
      >
        {items.map((item, idx) => {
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
                    ? 'border-[#b4b5ff]/55 bg-[#9290f8] text-[#080b14] shadow-[0_0_26px_rgba(146,144,248,0.62)]'
                    : isHovered
                    ? 'border-black/20 bg-white text-[#080909] shadow-[0_8px_22px_rgba(0,0,0,0.25)] dark:border-white/25 dark:bg-[#1f2636] dark:text-white dark:shadow-[0_8px_24px_rgba(0,0,0,0.65)]'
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

                  {/* Floating Apple-style label pill above hovered / focused / active icon */}
                  <span
                    className={`pointer-events-none absolute -top-9 left-1/2 hidden -translate-x-1/2 whitespace-nowrap rounded-lg border border-black/10 bg-[#0d121d]/95 px-2.5 py-1 text-[11px] font-semibold tracking-tight text-white shadow-xl backdrop-blur-md transition-all duration-150 dark:border-white/12 sm:block ${
                      isHovered
                        ? 'opacity-100 -translate-y-0.5 scale-100'
                        : 'opacity-0 translate-y-1 scale-95'
                    }`}
                  >
                    {item.label}
                  </span>

                  {/* Bright lime-emerald active dot/pill directly below active circle */}
                  {isActive && (
                    <span
                      aria-hidden="true"
                      className="absolute -bottom-1.5 left-1/2 h-[3px] w-4 -translate-x-1/2 rounded-full bg-[#a3e635] shadow-[0_0_8px_#a3e635]"
                    />
                  )}
                </>
              )}
            </NavLink>
          );
        })}

        <span
          className="mx-0.5 mb-2 h-6 w-px shrink-0 bg-black/15 dark:bg-white/12"
          aria-hidden="true"
        />

        {/* Pin Taskbar Toggle (olive-green active state matching screenshot) */}
        <button
          type="button"
          onClick={onTogglePin}
          aria-label={dockPinned ? 'Unpin taskbar dock' : 'Pin taskbar dock'}
          aria-pressed={dockPinned}
          title={dockPinned ? 'Taskbar pinned (click to auto-dim)' : 'Pin taskbar'}
          className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border transition-all duration-150 hover:-translate-y-1 hover:scale-110 ${
            dockPinned
              ? 'border-[#a3e635]/45 bg-[#65a30d]/35 text-[#4d7c0f] shadow-[0_0_14px_rgba(163,230,53,0.22)] dark:bg-[#65a30d]/35 dark:text-[#d9f99d]'
              : 'border-black/10 bg-[#f5f5f2]/95 text-[#202321] dark:border-white/10 dark:bg-[#141923]/95 dark:text-slate-300'
          }`}
        >
          <Pin className="h-4 w-4" />
        </button>

        {/* Sarthi Side Panel Toggle */}
        <button
          type="button"
          onClick={onToggleCopilot}
          aria-label="Open Sarthi side panel"
          aria-expanded={copilotOpen}
          title="Open Sarthi side panel"
          className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border transition-all duration-150 hover:-translate-y-1 hover:scale-110 ${
            copilotOpen
              ? 'border-[#38bdf8]/55 bg-[#0ea5e9]/25 text-[#0284c7] shadow-[0_0_16px_rgba(56,189,248,0.3)] dark:text-[#38bdf8]'
              : 'border-black/10 bg-[#f5f5f2]/95 text-[#202321] dark:border-white/10 dark:bg-[#141923]/95 dark:text-slate-300'
          }`}
        >
          <PanelRight className="h-4 w-4" />
        </button>
      </div>
    </nav>
  );
};
