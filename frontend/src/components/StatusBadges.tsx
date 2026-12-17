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
        className="inline-flex items-center rounded border border-purple-400/50 bg-purple-500/15 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-purple-200"
        title="Synthetic demo data — not live satellite or field measurements"
      >
        DEMO DATA
      </span>
    );
  }
  if (mode === 'historical') {
    return (
      <span className="inline-flex items-center rounded border border-slate-500/50 bg-slate-700/40 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-slate-200">
        HISTORICAL
      </span>
    );
  }
  if (verificationStatus === 'official_verified' || dataRole === 'official_reported') {
    return (
      <span className="inline-flex items-center rounded border border-emerald-500/40 bg-emerald-500/15 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-emerald-300">
        OFFICIAL
      </span>
    );
  }
  if (dataRole === 'field_confirmed' || verificationStatus === 'field_confirmed') {
    return (
      <span className="inline-flex items-center rounded border border-emerald-400/50 bg-emerald-500/15 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-emerald-200">
        FIELD CONFIRMED
      </span>
    );
  }
  if (dataRole === 'model_estimate') {
    return (
      <span className="inline-flex items-center rounded border border-amber-400/40 bg-amber-500/15 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-amber-200">
        ESTIMATED
      </span>
    );
  }
  return (
    <span className="inline-flex items-center rounded border border-slate-600 bg-slate-800 px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wider text-slate-300">
      {dataRole || 'RECORD'}
    </span>
  );
};

export const HazardBadge: React.FC<{ hazard: string }> = ({ hazard }) => {
  const colors: Record<string, string> = {
    flood: 'border-blue-500/40 bg-blue-500/15 text-blue-300',
    cyclone: 'border-cyan-500/40 bg-cyan-500/15 text-cyan-300',
    landslide: 'border-amber-500/40 bg-amber-500/15 text-amber-300',
    earthquake: 'border-red-500/40 bg-red-500/15 text-red-300',
    wildfire: 'border-violet-500/40 bg-violet-500/15 text-violet-300',
  };
  return (
    <span
      className={`inline-flex items-center rounded border px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${
        colors[hazard.toLowerCase()] || 'border-slate-600 bg-slate-800 text-slate-300'
      }`}
    >
      {hazard}
    </span>
  );
};

export const SeverityBadge: React.FC<{ severity?: string | null }> = ({ severity }) => {
  const key = (severity || 'unknown').toLowerCase();
  const styles: Record<string, string> = {
    critical: 'border-red-500/50 bg-red-500/15 text-red-300',
    high: 'border-orange-500/50 bg-orange-500/15 text-orange-300',
    moderate: 'border-amber-500/50 bg-amber-500/15 text-amber-300',
    low: 'border-cyan-500/40 bg-cyan-500/15 text-cyan-300',
    info: 'border-slate-500/40 bg-slate-700/40 text-slate-300',
    normal: 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300',
  };
  return (
    <span
      className={`inline-flex items-center rounded border px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${
        styles[key] || 'border-slate-600 bg-slate-800 text-slate-300'
      }`}
    >
      {key}
    </span>
  );
};

export const EpistemicBadge: React.FC<{ epistemicClass: string }> = ({ epistemicClass }) => {
  const map: Record<string, { label: string; style: string }> = {
    verified_observation: {
      label: 'Verified Observation',
      style: 'border-emerald-500/45 bg-emerald-500/15 text-emerald-300',
    },
    model_prediction: {
      label: 'Model Estimate',
      style: 'border-blue-500/45 bg-blue-500/15 text-blue-300',
    },
    rule_based_recommendation: {
      label: 'Rule-Based Priority',
      style: 'border-cyan-500/45 bg-cyan-500/15 text-cyan-300',
    },
    unverified_report: {
      label: 'Unverified Report',
      style: 'border-amber-500/45 bg-amber-500/15 text-amber-300',
    },
  };
  const cfg = map[epistemicClass] || {
    label: epistemicClass.replace(/_/g, ' '),
    style: 'border-slate-600 bg-slate-800 text-slate-300',
  };
  return (
    <span
      className={`inline-flex items-center rounded border px-1.5 py-0.5 text-[10px] font-medium tracking-wide ${cfg.style}`}
    >
      {cfg.label}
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
      ? 'border-red-500/40 bg-red-950/30 text-red-200'
      : tone === 'warning'
      ? 'border-amber-500/40 bg-amber-950/25 text-amber-100'
      : 'border-[#1c2c5c] bg-[#081126] text-slate-200';
  return (
    <div className={`rounded border p-3 text-xs ${border}`} role="status">
      <div className="font-semibold">{title}</div>
      <div className="mt-1 text-slate-400">{description}</div>
    </div>
  );
};
