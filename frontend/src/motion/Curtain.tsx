import { useEffect, useState } from 'react';
import { useLocation } from 'react-router-dom';

/**
 * Subtle non-blocking route transition indicator.
 * Never intercepts clicks or delays emergency navigation.
 */
export function Curtain() {
  const { pathname } = useLocation();
  const [active, setActive] = useState(false);

  useEffect(() => {
    setActive(true);
    const timer = window.setTimeout(() => setActive(false), 220);
    return () => window.clearTimeout(timer);
  }, [pathname]);

  return (
    <div
      aria-hidden="true"
      className={`pointer-events-none fixed inset-x-0 top-0 z-[2000] h-[2px] origin-left bg-gradient-to-r from-sky-500 via-cyan-400 to-sky-500 transition-opacity duration-200 ${
        active ? 'opacity-90' : 'opacity-0'
      }`}
    />
  );
}
