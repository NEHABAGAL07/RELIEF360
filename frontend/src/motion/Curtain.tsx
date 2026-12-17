import { useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import './motion.css';

/** Intercepts internal link clicks: cover, swap route, reveal. */
export function Curtain() {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const [phase, setPhase] = useState<'idle' | 'in' | 'out'>('idle');
  const busy = useRef(false);
  const path = useRef(pathname);
  path.current = pathname;
  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      const a = (e.target as Element).closest?.('a[href^="/"]');
      const href = a?.getAttribute('href');
      if (!href || href.startsWith('/api') || e.button || e.metaKey || e.ctrlKey || e.shiftKey) return;
      if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return;
      e.preventDefault();
      if (busy.current || href === path.current) return;
      busy.current = true;
      setPhase('in');
      setTimeout(() => { navigate(href); window.scrollTo(0, 0); setPhase('out'); }, 650);
      setTimeout(() => { setPhase('idle'); busy.current = false; }, 1400);
    };
    document.addEventListener('click', onClick, true);
    return () => document.removeEventListener('click', onClick, true);
  }, [navigate]);
  return <div className={`curtain ${phase}`} aria-hidden="true"><i /><i /><i /></div>;
}
