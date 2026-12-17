import React from 'react';
import { GripVertical } from 'lucide-react';

interface SidebarResizeHandleProps {
  handleRef: React.RefObject<HTMLDivElement>;
  ariaLabel: string;
  valueNow: number;
  valueMin: number;
  valueMax: number;
  isDragging: boolean;
  onPointerDown: (e: React.PointerEvent<HTMLDivElement>) => void;
  onDoubleClick: () => void;
  onKeyDown: (e: React.KeyboardEvent<HTMLDivElement>) => void;
  className?: string;
}

export const SidebarResizeHandle: React.FC<SidebarResizeHandleProps> = ({
  handleRef,
  ariaLabel,
  valueNow,
  valueMin,
  valueMax,
  isDragging,
  onPointerDown,
  onDoubleClick,
  onKeyDown,
  className = '',
}) => {
  return (
    <div
      ref={handleRef}
      role="separator"
      tabIndex={0}
      aria-orientation="vertical"
      aria-label={ariaLabel}
      aria-valuemin={valueMin}
      aria-valuemax={valueMax}
      aria-valuenow={valueNow}
      title="Drag to resize sidebar (double-click to reset width)"
      onPointerDown={onPointerDown}
      onDoubleClick={onDoubleClick}
      onKeyDown={onKeyDown}
      className={`group relative z-10 w-1.5 shrink-0 cursor-col-resize touch-none select-none items-center justify-center border-l border-[var(--border-subtle)] bg-[var(--bg-canvas)] transition-colors hover:bg-[var(--accent-surface)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-primary)] ${
        isDragging ? 'bg-[var(--accent-surface)]' : ''
      } ${className}`}
    >
      <span
        aria-hidden="true"
        className={`pointer-events-none absolute inset-y-0 left-0 w-0.5 transition-colors ${
          isDragging
            ? 'bg-[var(--accent-primary)]'
            : 'bg-transparent group-hover:bg-[var(--accent-primary)]'
        }`}
      />
      <GripVertical
        aria-hidden="true"
        className={`h-3.5 w-3.5 transition-opacity ${
          isDragging
            ? 'text-[var(--accent-primary)] opacity-100'
            : 'text-[var(--text-muted)] opacity-0 group-hover:opacity-100 group-focus-visible:opacity-100'
        }`}
      />
    </div>
  );
};
