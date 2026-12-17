import { useEffect, useRef } from 'react';
import { Link } from 'react-router-dom';
import '../motion/motion.css';

const FS = `#version 300 es
precision highp float;uniform vec2 r,m;uniform float t,l;out vec4 o;
float h(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+1.),f.x),f.y);}
float fb(vec2 p){float a=.5,s=0.;for(int i=0;i<5;i++){s+=a*n(p);p=p*2.03+7.1;a*=.5;}return s;}
void main(){
vec2 p=(gl_FragCoord.xy-.5*r)/r.y,q=p-(m-.5*r)/r.y;float d=length(q);
p+=q*.03*sin(d*40.-t*4.)*exp(-d*7.);
float z=fb(p*1.8+fb(p*1.3+t*.02))*.75+abs(p.y+.05-.22*sin(p.x*2.2))*.55;
float lv=.36+l*.42,w=smoothstep(.012,-.012,z-lv);
float c=z*24.,line=1.-smoothstep(0.,1.5,abs(fract(c-.5)-.5)/fwidth(c));
vec3 land=vec3(.008,.024,.06)+line*vec3(.08,.2,.36)*(1.2-z*.6);
float f=fb(p*4.+vec2(t*.15,-t*.1)+fb(p*6.-t*.2));
vec3 sea=mix(vec3(.01,.08,.3),vec3(.08,.38,1.),smoothstep(.3,.75,f));
sea+=vec3(.3,.95,.85)*pow(max(0.,1.-abs(f-.5)*9.),3.)*.35;
vec3 col=mix(land,sea,w)+vec3(.24,.94,.82)*exp(-abs(z-lv)*70.)*.8+vec3(.1,.2,.5)*exp(-d*4.)*.5;
o=vec4(col*(1.-.35*dot(p,p)*.6),1.);}`;

const PANELS = [
  ['/mapping', 'Map the water', 'Draw an area, switch layers and compare before with after.', 'art-rings'],
  ['/impact', 'Count what it touches', 'Exposed buildings, roads and bridges, kept separate from confirmed damage.', 'art-grid'],
  ['/rescue', 'Route the teams', 'Rank settlements and reroute when a field report closes a bridge.', 'art-radar'],
  ['/explore', 'Learn from the last one', 'Search Indian places and the disaster archive.', 'art-waves'],
];
const BLIPS: [number, number, string][] = [
  [28, 31, 'Boat 1'], [74, 40, 'Village A'], [131, 22, 'Shelter'], [168, 39, 'Boat 2'],
  [222, 30, 'Hospital'], [281, 41, 'Village B'], [324, 19, 'Team 3'],
];
const TEXT = 'When a river leaves its banks, the first questions are simple. Who is cut off? Which road still works? Where should the next boat go?';
const clamp = (v: number) => Math.max(0, Math.min(1, v));
const split = (s: string, base: number) => s.split('').map((c, i) => <b key={i} style={{ animationDelay: `${base + i * 0.035}s` }}>{c === ' ' ? '\u00a0' : c}</b>);

/** Isometric town with a river through it; buildings beside the water are marked as exposed. */
function City() {
  const at = (x: number, y: number, z = 0) => `${200 + (x - y) * 29},${75 + (x + y) * 17 - z}`;
  const face = (...p: string[]) => p.join(' ');
  return (
    <svg viewBox="0 0 400 360">
      {Array.from({ length: 49 }, (_, i) => [i % 7, Math.floor(i / 7)]).sort((p, q) => p[0] + p[1] - q[0] - q[1]).map(([x, y]) => {
        const gap = x - y;
        const tile = face(at(x, y), at(x + 1, y), at(x + 1, y + 1), at(x, y + 1));
        if (gap === 0 || gap === 1) return <polygon key={`${x}-${y}`} className="water" points={tile} style={{ animationDelay: `${(x + y) * 0.15}s` }} />;
        const h = 14 + ((x * 31 + y * 17) % 46), a = x + 0.16, b = x + 0.84, c = y + 0.16, d = y + 0.84;
        return (
          <g key={`${x}-${y}`} className={gap === -1 || gap === 2 ? 'bld hit' : 'bld'}>
            <polygon className="ground" points={tile} />
            <polygon points={face(at(a, d), at(b, d), at(b, d, h), at(a, d, h))} />
            <polygon points={face(at(b, c), at(b, d), at(b, d, h), at(b, c, h))} />
            <polygon points={face(at(a, c, h), at(b, c, h), at(b, d, h), at(a, d, h))} />
          </g>
        );
      })}
      <g className="key"><circle cx="120" cy="344" r="5" /><text x="132" y="348">Exposed</text><rect x="220" y="339" width="10" height="10" /><text x="236" y="348">Clear</text></g>
    </svg>
  );
}

export function LandingPage() {
  const root = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = root.current!;
    const canvas = el.querySelector('canvas')!;
    const gl = canvas.getContext?.('webgl2');
    let uni = (_: string): WebGLUniformLocation | null => null;
    if (gl) {
      const prog = gl.createProgram()!;
      for (const [type, src] of [[gl.VERTEX_SHADER, '#version 300 es\nvoid main(){gl_Position=vec4(vec2(gl_VertexID%2,gl_VertexID/2)*4.-1.,0,1);}'], [gl.FRAGMENT_SHADER, FS]] as const) {
        const s = gl.createShader(type)!;
        gl.shaderSource(s, src);
        gl.compileShader(s);
        gl.attachShader(prog, s);
      }
      gl.linkProgram(prog);
      if (gl.getProgramParameter(prog, gl.LINK_STATUS)) {
        gl.useProgram(prog);
        uni = (n) => gl.getUniformLocation(prog, n);
      }
    }
    const [ur, um, ut, ul] = ['r', 'm', 't', 'l'].map(uni);
    const still = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    const cur: number[] = [];
    let mx = innerWidth * 0.7, my = innerHeight * 0.4, sx = mx, sy = my, level = 0, y = scrollY, drift = 0, raf = 0;
    const move = (e: PointerEvent) => {
      mx = e.clientX; my = e.clientY;
      el.querySelectorAll<HTMLElement>('.go').forEach((b) => {
        const r = b.getBoundingClientRect(), dx = mx - r.x - r.width / 2, dy = my - r.y - r.height / 2;
        b.style.translate = Math.hypot(dx, dy) < 130 && !still ? `${dx * 0.3}px ${dy * 0.3}px` : '0 0';
      });
    };
    const frame = (time: number) => {
      const hero = el.querySelector<HTMLElement>('.hero')!;
      const p = clamp(-hero.getBoundingClientRect().top / (hero.offsetHeight - innerHeight || 1));
      level += (p - level) * 0.06; sx += (mx - sx) * 0.08; sy += (my - sy) * 0.08;
      el.style.setProperty('--p', String(level));
      if (gl && hero.getBoundingClientRect().bottom > 0) {
        const k = Math.min(devicePixelRatio, 1) * 0.8;
        const W = Math.round(canvas.clientWidth * k), H = Math.round(canvas.clientHeight * k);
        if (canvas.width !== W || canvas.height !== H) { canvas.width = W; canvas.height = H; gl.viewport(0, 0, W, H); }
        gl.uniform2f(ur, W, H); gl.uniform2f(um, sx * k, H - sy * k);
        gl.uniform1f(ut, still ? 0 : time / 1000); gl.uniform1f(ul, level);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
      }
      const text = el.querySelector('.scrub')!.getBoundingClientRect();
      const words = el.querySelectorAll('.scrub span');
      words.forEach((w, i) => w.classList.toggle('on', i < clamp((innerHeight * 0.8 - text.top) / text.height) * words.length));
      const scrub = el.querySelector<HTMLElement>('.scrub')!;
      const start = scrub.offsetTop + scrub.offsetHeight;
      el.querySelectorAll<HTMLElement>('.slot').forEach((slot, i) => {
        const d = (scrollY - start - i * innerHeight) / innerHeight;
        cur[i] = (cur[i] ?? d) + (d - (cur[i] ?? d)) * 0.14;
        const enter = clamp(cur[i] + 1), leave = clamp(cur[i]);
        const [veil, shade, art] = ['.veil', '.shade', '.art'].map((q) => slot.querySelector<HTMLElement>(q)!);
        veil.style.transform = `translate3d(0,${-101 * clamp(enter * 1.4 - 0.2)}%,0)`;
        shade.style.opacity = String(leave * 0.65);
        (slot.firstElementChild as HTMLElement).style.transform = `scale(${1 - leave * 0.07})`;
        art.style.transform = `translate3d(0,${(1 - enter) * 18}vh,0) scale(${0.75 + enter * 0.25})`;
      });
      const v = scrollY - y; y = scrollY;
      drift = (drift + (still ? 0 : 1 + Math.abs(v) * 0.3)) % 2000;
      el.querySelector<HTMLElement>('.marquee div')!.style.transform = `translateX(${-drift}px) skewX(${Math.max(-12, Math.min(12, -v * 0.3))}deg)`;
      raf = requestAnimationFrame(frame);
    };
    raf = requestAnimationFrame(frame);
    window.addEventListener('pointermove', move);
    return () => { cancelAnimationFrame(raf); window.removeEventListener('pointermove', move); };
  }, []);

  return (
    <div className="land" ref={root}>
      <div className="loader" aria-hidden="true">{[0, 1, 2, 3, 4, 5].map((i) => <i key={i} style={{ animationDelay: `${1.3 + i * 0.07}s` }} />)}<em /></div>
      <header className="hero"><div className="pin">
        <canvas aria-hidden="true" />
        <h1 aria-label="Before the water rises"><span aria-hidden="true">{split('Before the', 1.6)}</span><span aria-hidden="true">{split('water rises', 1.85)}</span></h1>
        <div className="foot"><p>RELIEF360 is flood mapping and rescue coordination for India. Scroll to raise the river.</p>
          <Link className="go" to="/command">Open command center</Link></div>
      </div></header>
      <div className="marquee" aria-hidden="true"><div>{'Mapping  Impact  Routing  Rescue  '.repeat(8)}</div></div>
      <p className="scrub">{TEXT.split(' ').map((w, i) => <span key={i}>{w} </span>)}</p>
      {PANELS.map(([to, title, body, art]) => (
        <section className="slot" key={to}><article className="panel">
          <div><h2>{title}</h2><p>{body}</p><Link className="go" to={to}>Open {to === '/rescue' ? 'rescue operations' : to === '/impact' ? 'impact assessment' : to.slice(1)}</Link></div>
          <div className={`art ${art}`} aria-hidden="true">
            {art === 'art-radar' && BLIPS.map(([deg, dist, name]) => (
              <span key={name} className="blip" style={{ left: `${50 + dist * Math.sin((deg * Math.PI) / 180)}%`, top: `${50 - dist * Math.cos((deg * Math.PI) / 180)}%`, animationDelay: `${(deg / 360) * 4}s` }}>{name}</span>
            ))}
            {art === 'art-rings' && (
              <svg viewBox="0 0 400 400">
                <path className="flood" d="M-20 270C80 210 130 300 210 210S320 130 420 120" />
                <path className="river" d="M-20 270C80 210 130 300 210 210S320 130 420 120" />
                <path className="aoi" d="M90 110L260 80L330 220L200 320L80 250Z" />
                {[[90,110],[260,80],[330,220],[200,320],[80,250]].map(([x, y]) => <circle key={x} cx={x} cy={y} r="6" />)}
              </svg>
            )}
            {art === 'art-grid' && <City />}
            {art === 'art-waves' && ([['2018', 'Kerala monsoon floods'], ['2022', 'Assam and Meghalaya floods'], ['2023', 'Sikkim lake outburst flood'], ['2024', 'Wayanad landslides']] as const).map(([year, name], i) => (
              <p key={year} style={{ animationDelay: `${i * 0.2}s` }}><strong>{year}</strong>{name}</p>
            ))}
          </div>
          <i className="shade" /><i className="veil" />
        </article></section>
      ))}
      <footer className="end"><h2>Find who needs help</h2><Link className="go" to="/command">Open command center</Link></footer>
    </div>
  );
}
