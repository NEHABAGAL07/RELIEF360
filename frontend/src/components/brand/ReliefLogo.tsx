import React, { useId } from 'react';
import { useTheme } from '../../context/ThemeContext';

export interface ReliefLogoProps {
  /** Pixel size (width & height). Defaults to 28px. */
  size?: number;
  /** Activates axial Earth globe rotation ONLY during active loading. */
  spinning?: boolean;
  /** Optional explicit palette override; defaults to active app theme. */
  variant?: 'auto' | 'dark' | 'light';
  /** Subtle scale lift on hover in navigation bars. */
  interactive?: boolean;
  className?: string;
}

const R_UPPER_WING =
  'M 10.8 11.4 L 22.0 11.4 C 27.6 11.4 29.0 17.2 23.6 21.6 L 28.4 29.6 L 23.7 29.6 L 19.3 22.2 C 23.2 19.8 24.1 17.9 23.9 16.4 C 23.7 15.0 22.3 14.3 20.1 14.3 L 12.8 14.3 Z';
const R_LEFT_PILLAR = 'M 13.6 17.1 L 18.2 17.1 L 11.9 28.6 L 7.4 28.6 Z';
const BEACON_STAR =
  'M 19.6 17.1 L 20.4 19.3 L 22.6 20.1 L 20.4 20.9 L 19.6 23.1 L 18.8 20.9 L 16.6 20.1 L 18.8 19.3 Z';

// Seamless 27px-period landmass silhouettes + curved meridians clipped inside the Earth globe
const EARTH_TILE = (
  <>
    {/* Landmass silhouettes */}
    <path
      d="M 8 12 C 11 10 15 11 17 14 C 19 16 18 20 15 22 C 12 24 9 20 8 16 Z M 21 15 C 23 13 27 14 29 17 C 31 20 28 26 24 28 C 21 27 20 21 21 15 Z"
      fill="currentColor"
      fillOpacity="0.26"
    />
    {/* Curved longitudinal meridians */}
    <path
      d="M 10 6 Q 13 19.5 10 33 M 19 6 Q 22 19.5 19 33 M 28 6 Q 31 19.5 28 33"
      stroke="currentColor"
      strokeOpacity="0.24"
      strokeWidth="0.65"
      fill="none"
    />
  </>
);

/**
 * Custom RELIEF360 Brand Mark featuring a 3D-shaded rotating Earth sphere
 * behind the sculpted stencil R monogram & orbital arc.
 */
export const ReliefLogo: React.FC<ReliefLogoProps> = ({
  size = 28,
  spinning = false,
  variant = 'auto',
  interactive = false,
  className = '',
}) => {
  const uid = useId().replace(/:/g, '');
  let resolved: 'dark' | 'light' = 'dark';
  try {
    // eslint-disable-next-line react-hooks/rules-of-hooks
    const { resolvedTheme } = useTheme();
    resolved = variant === 'auto' ? resolvedTheme : variant;
  } catch {
    resolved = variant === 'light' ? 'light' : 'dark';
  }

  const isDark = resolved === 'dark';

  const rGradId = `r360-r-${uid}`;
  const orbitGradId = `r360-orb-${uid}`;
  const satGradId = `r360-sat-${uid}`;
  const globeGradId = `r360-globe-${uid}`;
  const shadeGradId = `r360-shade-${uid}`;
  const earthClipId = `r360-clip-${uid}`;

  return (
    <span
      className={`inline-flex shrink-0 items-center justify-center ${
        interactive ? 'transition-transform duration-150 hover:scale-[1.05]' : ''
      } ${className}`}
      style={{ width: size, height: size }}
    >
      <svg
        viewBox="0 0 40 40"
        width={size}
        height={size}
        fill="none"
        aria-hidden="true"
        className={spinning ? 'r360-logo-breathe' : ''}
      >
        <defs>
          <clipPath id={earthClipId}>
            <circle cx="20" cy="19.5" r="13.2" />
          </clipPath>

          {/* Earth ocean base */}
          <radialGradient id={globeGradId} cx="38%" cy="32%" r="72%">
            <stop offset="0%" stopColor={isDark ? '#1e4d6b' : '#dbeafe'} stopOpacity="0.95" />
            <stop offset="55%" stopColor={isDark ? '#102a43' : '#bfdbfe'} stopOpacity="0.92" />
            <stop offset="100%" stopColor={isDark ? '#06111e' : '#93c5fd'} stopOpacity="0.96" />
          </radialGradient>

          {/* 3D Spherical terminator & limb shadow */}
          <radialGradient id={shadeGradId} cx="32%" cy="28%" r="74%">
            <stop offset="0%" stopColor="#FFFFFF" stopOpacity={isDark ? '0.18' : '0.35'} />
            <stop offset="58%" stopColor="#000000" stopOpacity="0" />
            <stop offset="100%" stopColor="#020617" stopOpacity={isDark ? '0.58' : '0.28'} />
          </radialGradient>

          <linearGradient id={rGradId} x1="8" y1="10" x2="30" y2="30" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor={isDark ? '#FFFFFF' : '#080909'} />
            <stop offset="60%" stopColor={isDark ? '#F5F5F2' : '#1e293b'} />
            <stop offset="100%" stopColor={isDark ? '#cbd5e1' : '#0f172a'} />
          </linearGradient>

          <linearGradient id={orbitGradId} x1="8" y1="30" x2="34" y2="8" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#38bdf8" stopOpacity="0.25" />
            <stop offset="55%" stopColor={isDark ? '#38bdf8' : '#0284c7'} stopOpacity="0.92" />
            <stop offset="100%" stopColor="#2dd4bf" stopOpacity="0.7" />
          </linearGradient>

          <radialGradient id={satGradId} cx="35%" cy="35%" r="65%">
            <stop offset="0%" stopColor="#FFFFFF" />
            <stop offset="55%" stopColor="#38bdf8" />
            <stop offset="100%" stopColor="#0284c7" />
          </radialGradient>
        </defs>

        {/* Earth Ocean Sphere */}
        <circle
          cx="20"
          cy="19.5"
          r="13.5"
          fill={`url(#${globeGradId})`}
          stroke={isDark ? '#38bdf8' : '#64748b'}
          strokeOpacity="0.55"
          strokeWidth="0.75"
        />

        {/* Rotating Earth Continents + Latitude/Longitude Grid */}
        <g
          clipPath={`url(#${earthClipId})`}
          className={isDark ? 'text-[#2dd4bf]' : 'text-[#183D2B]'}
        >
          {/* Subtle static latitude arcs */}
          <path
            d="M 6.5 19.5 Q 20 22 33.5 19.5 M 8 13.5 Q 20 15.5 32 13.5 M 8 25.5 Q 20 27.5 32 25.5"
            stroke="currentColor"
            strokeOpacity="0.2"
            strokeWidth="0.6"
            fill="none"
          />
          {/* Seamless horizontal scroll creates authentic 3D planetary axial rotation */}
          <g className={spinning ? 'r360-earth-spin' : ''}>
            <g transform="translate(0, 0)">{EARTH_TILE}</g>
            <g transform="translate(27, 0)">{EARTH_TILE}</g>
          </g>
        </g>

        {/* Spherical 3D Limb Shading */}
        <circle cx="20" cy="19.5" r="13.4" fill={`url(#${shadeGradId})`} />

        {/* Static Elliptical Satellite Horizon Arc (never spins like a pin) */}
        <ellipse
          cx="20.4"
          cy="18.6"
          rx="16.2"
          ry="6.4"
          transform="rotate(-38 20.4 18.6)"
          stroke={`url(#${orbitGradId})`}
          strokeWidth="1.2"
          strokeDasharray="34 18"
          strokeLinecap="round"
        />
        <circle
          cx="31.3"
          cy="11.2"
          r="2.0"
          fill={`url(#${satGradId})`}
          stroke={isDark ? '#FFFFFF' : '#F5F5F2'}
          strokeWidth="0.45"
        />

        {/* Sculpted Stencil R Monogram */}
        <path d={R_UPPER_WING} fill={`url(#${rGradId})`} />
        <path d={R_LEFT_PILLAR} fill={`url(#${rGradId})`} />

        {/* Central 4-Point Beacon Star */}
        <path d={BEACON_STAR} fill={isDark ? '#38bdf8' : '#0284c7'} />
      </svg>
    </span>
  );
};
