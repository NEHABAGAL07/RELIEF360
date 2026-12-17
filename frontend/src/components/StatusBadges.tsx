import React from 'react';

export const ProvenanceBadge: React.FC<{
  isDemo?: boolean;
  mode?: string;
  dataRole?: string;
  verificationStatus?: string;
}> = ({ isDemo, mode, dataRole, verificationStatus }) => {
  if (isDemo || mode === 'demo' || dataRole === 'demo') {
    return (
      <span
        className="inline-flex items-center rounded-md border border-purple-300 bg-purple-50 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-purple-700 dark:border-purple-400/45 dark:bg-purple-500/15 dark:text-purple-200"
        title="Synthetic demo data — not live satellite or field measurements"
      >
        DEMO DATA
      </span>
    );
  }
  if (verificationStatus === 'verified') {
    return (
      <span className="inline-flex items-center rounded-md border border-emerald-300 bg-emerald-50 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-emerald-700 dark:border-emerald-500/40 dark:bg-emerald-500/15 dark:text-emerald-300">
        VERIFIED
      </span>
    );
  }
  if (mode === 'real_data') {
    return (
      <span className="inline-flex items-center rounded-md border border-sky-300 bg-sky-50 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-sky-700 dark:border-sky-500/40 dark:bg-sky-500/15 dark:text-sky-300">
        REAL DATA
      </span>
    );
  }
  if (mode === 'computed_real') {
    return (
      <span className="inline-flex items-center rounded-md border border-teal-300 bg-teal-50 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-teal-700 dark:border-teal-500/40 dark:bg-teal-500/15 dark:text-teal-300">
        COMPUTED
      </span>
    );
  }
  if (mode === 'unavailable') {
    return (
      <span className="inline-flex items-center rounded-md border border-amber-300 bg-amber-50 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-amber-800 dark:border-amber-500/45 dark:bg-amber-500/15 dark:text-amber-300">
        UNAVAILABLE
      </span>
    );
  }
  return (
    <span className="inline-flex items-center rounded-md border border-slate-300 bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-slate-700 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-300">
      UNVERIFIED
    </span>
  );
};

export const HazardBadge: React.FC<{ hazard: string }> = ({ hazard }) => {
  const colors: Record<string, string> = {
    flood:
      'border-blue-300 bg-blue-50 text-blue-700 dark:border-blue-500/40 dark:bg-blue-500/15 dark:text-blue-300',
    flash_flood:
      'border-blue-300 bg-blue-50 text-blue-700 dark:border-blue-500/40 dark:bg-blue-500/15 dark:text-blue-300',
    cyclone:
      'border-cyan-300 bg-cyan-50 text-cyan-800 dark:border-cyan-500/40 dark:bg-cyan-500/15 dark:text-cyan-300',
    landslide:
      'border-amber-300 bg-amber-50 text-amber-800 dark:border-amber-500/40 dark:bg-amber-500/15 dark:text-amber-300',
    earthquake:
      'border-red-300 bg-red-50 text-red-700 dark:border-red-500/40 dark:bg-red-500/15 dark:text-red-300',
    wildfire:
      'border-orange-300 bg-orange-50 text-orange-800 dark:border-orange-500/40 dark:bg-orange-500/15 dark:text-orange-300',
  };
  return (
    <span
      className={`inline-flex items-center rounded-md border px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${
        colors[hazard?.toLowerCase()] ||
        'border-slate-300 bg-slate-100 text-slate-700 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-300'
      }`}
    >
      {hazard.replace(/_/g, ' ')}
    </span>
  );
};

export const SeverityBadge: React.FC<{ severity?: string | null }> = ({ severity }) => {
  const key = (severity || 'unknown').toLowerCase();
  const styles: Record<string, string> = {
    critical:
      'border-red-300 bg-red-50 text-red-700 dark:border-red-500/50 dark:bg-red-500/15 dark:text-red-300',
    high:
      'border-orange-300 bg-orange-50 text-orange-800 dark:border-orange-500/50 dark:bg-orange-500/15 dark:text-orange-300',
    moderate:
      'border-amber-300 bg-amber-50 text-amber-800 dark:border-amber-500/50 dark:bg-amber-500/15 dark:text-amber-300',
    low:
      'border-sky-300 bg-sky-50 text-sky-700 dark:border-sky-500/40 dark:bg-sky-500/15 dark:text-sky-300',
    info:
      'border-slate-300 bg-slate-100 text-slate-700 dark:border-slate-500/40 dark:bg-slate-700/40 dark:text-slate-300',
    normal:
      'border-emerald-300 bg-emerald-50 text-emerald-700 dark:border-emerald-500/40 dark:bg-emerald-500/15 dark:text-emerald-300',
  };
  return (
    <span
      className={`inline-flex items-center rounded-md border px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${
        styles[key] ||
        'border-slate-300 bg-slate-100 text-slate-700 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-300'
      }`}
    >
      {severity || 'Unknown'}
    </span>
  );
};

export const EpistemicBadge: React.FC<{ epistemicClass: string }> = ({ epistemicClass }) => {
  const map: Record<string, { label: string; style: string }> = {
    verified_observation: {
      label: 'Verified Observation',
      style:
        'border-emerald-300 bg-emerald-50 text-emerald-700 dark:border-emerald-500/45 dark:bg-emerald-500/15 dark:text-emerald-300',
    },
    model_prediction: {
      label: 'Model Estimate',
      style:
        'border-blue-300 bg-blue-50 text-blue-700 dark:border-blue-500/45 dark:bg-blue-500/15 dark:text-blue-300',
    },
    rule_based_recommendation: {
      label: 'Rule-Based Priority',
      style:
        'border-amber-300 bg-amber-50 text-amber-800 dark:border-amber-500/45 dark:bg-amber-500/15 dark:text-amber-300',
    },
    unverified_report: {
      label: 'Unverified Field Report',
      style:
        'border-orange-300 bg-orange-50 text-orange-800 dark:border-orange-500/45 dark:bg-orange-500/15 dark:text-orange-300',
    },
    unavailable: {
      label: 'Unavailable',
      style:
        'border-slate-300 bg-slate-100 text-slate-700 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-300',
    },
  };
  const info = map[epistemicClass] || {
    label: epistemicClass,
    style:
      'border-slate-300 bg-slate-100 text-slate-700 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-300',
  };
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[10px] font-medium ${info.style}`}
    >
      {info.label}
    </span>
  );
};

export const EmptyOrUnavailableState: React.FC<{
  title: string;
  description: string;
  tone?: 'neutral' | 'warning' | 'error';
}> = ({ title, description, tone = 'neutral' }) => {
  const border =
    tone === 'error'
      ? 'border-red-300 bg-red-50/80 dark:border-red-500/40 dark:bg-red-950/25'
      : tone === 'warning'
      ? 'border-amber-300 bg-amber-50/80 dark:border-amber-500/40 dark:bg-amber-950/25'
      : 'border-[var(--border-subtle)] bg-[var(--bg-surface)]';
  return (
    <div className={`rounded-lg border p-3 text-xs ${border}`}>
      <div className="font-semibold text-[var(--text-primary)]">{title}</div>
      <div className="mt-1 leading-relaxed text-[var(--text-muted)]">{description}</div>
    </div>
  );
};
