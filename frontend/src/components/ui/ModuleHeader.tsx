import React from 'react';

interface ModuleHeaderProps {
  title: string;
  description?: string;
  icon?: React.ReactNode;
  badge?: React.ReactNode;
  actions?: React.ReactNode;
}

export const ModuleHeader: React.FC<ModuleHeaderProps> = ({
  title,
  description,
  icon,
  badge,
  actions,
}) => {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-4 py-3 text-xs shrink-0 sm:px-6">
      <div className="flex min-w-0 items-center gap-3">
        {icon && (
          <div className="r360-forest flex h-8 w-8 shrink-0 items-center justify-center rounded-lg">
            {icon}
          </div>
        )}
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="truncate text-sm font-semibold tracking-tight text-[var(--text-primary)]">
              {title}
            </h1>
            {badge}
          </div>
          {description && (
            <p className="truncate text-[11px] text-[var(--text-muted)]">{description}</p>
          )}
        </div>
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
};
