import { useCallback, useEffect, useRef, useState } from 'react';
import type React from 'react';

export interface UseResizableSidebarOptions {
  widthStorageKey: string;
  collapsedStorageKey?: string;
  defaultWidth?: number;
  minWidth?: number;
  maxWidth?: number;
  /** 'right' means the sidebar sits on the right edge (dragging left widens it). */
  side?: 'left' | 'right';
  /** Name of the CSS custom property written directly onto panelRef during drag. */
  cssVarName?: string;
}

function clampWidth(value: number, minWidth: number, maxWidth: number): number {
  const viewportCap =
    typeof window !== 'undefined' && window.innerWidth >= 768
      ? Math.max(minWidth, window.innerWidth - 280)
      : maxWidth;
  const effectiveMax = Math.min(maxWidth, viewportCap);
  return Math.round(Math.min(effectiveMax, Math.max(minWidth, value)));
}

function readStoredWidth(
  key: string,
  defaultWidth: number,
  minWidth: number,
  maxWidth: number
): number {
  if (typeof window === 'undefined') return defaultWidth;
  try {
    const raw = window.localStorage.getItem(key);
    if (!raw) return defaultWidth;
    const parsed = Number(raw);
    if (!Number.isFinite(parsed)) return defaultWidth;
    return clampWidth(parsed, minWidth, maxWidth);
  } catch {
    return defaultWidth;
  }
}

function readStoredCollapsed(key?: string): boolean {
  if (!key || typeof window === 'undefined') return false;
  try {
    return window.localStorage.getItem(key) === 'true';
  } catch {
    return false;
  }
}

/**
 * Zero-lag sidebar resizing and collapse hook backed by localStorage and requestAnimationFrame.
 * During pointer drags, width is mutated directly via a CSS variable on panelRef so React
 * does not re-render per pointer frame.
 */
export function useResizableSidebar({
  widthStorageKey,
  collapsedStorageKey,
  defaultWidth = 340,
  minWidth = 240,
  maxWidth = 520,
  side = 'right',
  cssVarName = '--sarthi-sidebar-w',
}: UseResizableSidebarOptions) {
  const [width, setWidthState] = useState<number>(() =>
    readStoredWidth(widthStorageKey, defaultWidth, minWidth, maxWidth)
  );
  const [collapsed, setCollapsedState] = useState<boolean>(() =>
    readStoredCollapsed(collapsedStorageKey)
  );
  const [isDragging, setIsDragging] = useState(false);

  const panelRef = useRef<HTMLElement | null>(null);
  const handleRef = useRef<HTMLDivElement>(null);
  const liveWidthRef = useRef<number>(width);
  const rafRef = useRef<number | null>(null);
  const cleanupDragRef = useRef<(() => void) | null>(null);

  liveWidthRef.current = width;

  const applyDomWidth = useCallback(
    (nextWidth: number) => {
      liveWidthRef.current = nextWidth;
      if (panelRef.current) {
        panelRef.current.style.setProperty(cssVarName, `${nextWidth}px`);
      }
      if (handleRef.current) {
        handleRef.current.setAttribute('aria-valuenow', String(nextWidth));
      }
    },
    [cssVarName]
  );

  const commitWidth = useCallback(
    (nextRaw: number) => {
      const clamped = clampWidth(nextRaw, minWidth, maxWidth);
      applyDomWidth(clamped);
      setWidthState(clamped);
      try {
        window.localStorage.setItem(widthStorageKey, String(clamped));
      } catch {
        // Ignore storage write restriction errors
      }
      return clamped;
    },
    [applyDomWidth, maxWidth, minWidth, widthStorageKey]
  );

  const setCollapsed = useCallback(
    (nextCollapsed: boolean | ((prev: boolean) => boolean)) => {
      setCollapsedState((prev) => {
        const resolved = typeof nextCollapsed === 'function' ? nextCollapsed(prev) : nextCollapsed;
        if (collapsedStorageKey) {
          try {
            window.localStorage.setItem(collapsedStorageKey, String(resolved));
          } catch {
            // Ignore storage write restriction errors
          }
        }
        return resolved;
      });
    },
    [collapsedStorageKey]
  );

  const resetWidth = useCallback(() => {
    return commitWidth(defaultWidth);
  }, [commitWidth, defaultWidth]);

  useEffect(() => {
    applyDomWidth(width);
  }, [applyDomWidth, width, collapsed]);

  useEffect(() => {
    if (typeof window === 'undefined') return;
    let resizeRaf: number | null = null;
    const onResize = () => {
      if (resizeRaf !== null) return;
      resizeRaf = window.requestAnimationFrame(() => {
        resizeRaf = null;
        const clamped = clampWidth(liveWidthRef.current, minWidth, maxWidth);
        if (clamped !== liveWidthRef.current) {
          applyDomWidth(clamped);
          setWidthState(clamped);
        }
      });
    };
    window.addEventListener('resize', onResize, { passive: true });
    return () => {
      window.removeEventListener('resize', onResize);
      if (resizeRaf !== null) window.cancelAnimationFrame(resizeRaf);
    };
  }, [applyDomWidth, maxWidth, minWidth]);

  useEffect(() => {
    return () => {
      if (rafRef.current !== null) {
        window.cancelAnimationFrame(rafRef.current);
      }
      cleanupDragRef.current?.();
    };
  }, []);

  const handlePointerDown = useCallback(
    (e: React.PointerEvent<HTMLDivElement>) => {
      if (typeof e.button === 'number' && e.button > 0) return;
      e.preventDefault();

      cleanupDragRef.current?.();

      const startX = Number.isFinite(e.clientX) ? e.clientX : 0;
      const startWidth = liveWidthRef.current;
      let latestClientX = startX;
      const prevCursor = document.body.style.cursor;
      const prevUserSelect = document.body.style.userSelect;

      document.body.style.cursor = 'col-resize';
      document.body.style.userSelect = 'none';
      setIsDragging(true);

      const updateFrame = () => {
        rafRef.current = null;
        const rawDelta =
          side === 'right' ? startX - latestClientX : latestClientX - startX;
        const nextWidth = clampWidth(startWidth + rawDelta, minWidth, maxWidth);
        applyDomWidth(nextWidth);
      };

      const onPointerMove = (moveEv: PointerEvent) => {
        latestClientX = moveEv.clientX;
        if (rafRef.current === null) {
          rafRef.current = window.requestAnimationFrame(updateFrame);
        }
      };

      const finish = () => {
        if (rafRef.current !== null) {
          window.cancelAnimationFrame(rafRef.current);
          rafRef.current = null;
          updateFrame();
        }
        cleanupDrag();
        setIsDragging(false);
        commitWidth(liveWidthRef.current);
      };

      const cleanupDrag = () => {
        window.removeEventListener('pointermove', onPointerMove);
        window.removeEventListener('pointerup', finish);
        window.removeEventListener('pointercancel', finish);
        document.body.style.cursor = prevCursor;
        document.body.style.userSelect = prevUserSelect;
        cleanupDragRef.current = null;
      };

      cleanupDragRef.current = cleanupDrag;
      window.addEventListener('pointermove', onPointerMove, { passive: true });
      window.addEventListener('pointerup', finish);
      window.addEventListener('pointercancel', finish);
    },
    [applyDomWidth, commitWidth, maxWidth, minWidth, side]
  );

  const handleKeyDown = useCallback(
    (e: React.KeyboardEvent<HTMLDivElement>) => {
      const step = e.shiftKey ? 48 : 16;
      const dir = side === 'right' ? -1 : 1;
      if (e.key === 'ArrowLeft') {
        e.preventDefault();
        commitWidth(liveWidthRef.current - step * dir);
      } else if (e.key === 'ArrowRight') {
        e.preventDefault();
        commitWidth(liveWidthRef.current + step * dir);
      } else if (e.key === 'Home') {
        e.preventDefault();
        commitWidth(minWidth);
      } else if (e.key === 'End') {
        e.preventDefault();
        commitWidth(maxWidth);
      } else if (e.key === 'Enter') {
        e.preventDefault();
        resetWidth();
      }
    },
    [commitWidth, maxWidth, minWidth, resetWidth, side]
  );

  return {
    width,
    minWidth,
    maxWidth,
    collapsed,
    setCollapsed,
    toggleCollapsed: () => setCollapsed((v) => !v),
    isDragging,
    panelRef,
    handleRef,
    resetWidth,
    handlePointerDown,
    handleKeyDown,
  };
}
