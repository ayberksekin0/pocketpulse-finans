// Hareketli parçalar: sayı sayacı + fiyat flaşı, mini grafik, konfeti.
// Hepsi "hareketi azalt" (prefers-reduced-motion) ayarına uyar.
import { useEffect, useId, useRef, useState } from 'react';
import clsx from 'clsx';

export function prefersReducedMotion() {
  return typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
}

const easeOut = (t) => 1 - (1 - t) ** 3;

/**
 * Değer değişince eski değerden yenisine akarak geçen sayı.
 * countUp: ilk açılışta 0'dan sayarak gelir.  flash: değişimde yeşil/kırmızı parlar.
 */
export function AnimatedNumber({ value, format, duration = 900, countUp = false, flash = false, className }) {
  const target = Number(value ?? 0);
  const [shown, setShown] = useState(countUp && !prefersReducedMotion() ? 0 : target);
  const [pulse, setPulse] = useState(null);
  const fromRef = useRef(shown);
  const prevTarget = useRef(countUp ? null : target);
  const frame = useRef(0);

  useEffect(() => {
    const prev = prevTarget.current;
    prevTarget.current = target;
    if (prev !== null && prev === target) return undefined;
    if (flash && prev !== null && prev !== target) {
      setPulse({ dir: target > prev ? 'up' : 'down', key: Date.now() });
    }
    if (prefersReducedMotion()) { setShown(target); fromRef.current = target; return undefined; }
    const from = fromRef.current;
    const start = performance.now();
    cancelAnimationFrame(frame.current);
    const step = (now) => {
      const t = Math.min(1, (now - start) / duration);
      const v = from + (target - from) * easeOut(t);
      fromRef.current = v;
      setShown(v);
      if (t < 1) frame.current = requestAnimationFrame(step);
    };
    frame.current = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame.current);
  }, [target, duration, flash]);

  return (
    <span key={pulse?.key} className={clsx(className, pulse && (pulse.dir === 'up' ? 'flash-up' : 'flash-down'))}>
      {format ? format(shown) : Math.round(shown)}
    </span>
  );
}

/** Mini fiyat grafiği. Genişliği kutusuna göre ölçülür (çizgi ve nokta bozulmaz). Son nokta canlıysa atar. */
export function Sparkline({ values, height = 36, live = false, strokeWidth = 1.8, className, tone }) {
  const id = useId().replace(/:/g, '');
  const ref = useRef(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    const ro = new ResizeObserver(([e]) => setWidth(Math.round(e.contentRect.width)));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const ok = values && values.length >= 2 && width > 0;
  let body = null;
  if (ok) {
    const min = Math.min(...values), max = Math.max(...values);
    const span = max - min || Math.abs(max) * 0.01 || 1;
    const pad = 4;
    const x = (i) => pad + (i * (width - pad * 2)) / (values.length - 1);
    const y = (v) => pad + ((max - v) / span) * (height - pad * 2);
    const d = values.map((v, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)} ${y(v).toFixed(1)}`).join(' ');
    const up = tone ? tone === 'up' : values[values.length - 1] >= values[0];
    // Renkler tema değişkenlerinden gelir: koyu temada otomatik olarak açılır
    const color = up ? 'rgb(var(--c-emerald-600))' : 'rgb(var(--c-red-600))';
    const lx = x(values.length - 1), ly = y(values[values.length - 1]);
    body = (
      <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} className="block overflow-visible">
        <defs>
          <linearGradient id={`sg${id}`} x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" style={{ stopColor: color, stopOpacity: 0.22 }} />
            <stop offset="100%" style={{ stopColor: color, stopOpacity: 0 }} />
          </linearGradient>
        </defs>
        <path d={`${d} L${lx} ${height} L${pad} ${height} Z`} fill={`url(#sg${id})`} className="anim-fade" />
        <path d={d} fill="none" style={{ stroke: color }} strokeWidth={strokeWidth} strokeLinejoin="round" strokeLinecap="round" pathLength="1" className="draw-line" />
        {live && <circle cx={lx} cy={ly} r="6" style={{ fill: color }} opacity="0.18" className="live-dot" />}
        <circle cx={lx} cy={ly} r="3" style={{ fill: color, stroke: 'rgb(var(--c-surface))' }} strokeWidth="1.2" />
      </svg>
    );
  }
  return <div ref={ref} className={clsx('w-full', className)} style={{ height }} aria-hidden="true">{body}</div>;
}

/** Ekranın üstünden dökülen konfeti (başarı anları için). */
export function fireConfetti({ count = 160, origin } = {}) {
  if (prefersReducedMotion() || typeof document === 'undefined') return;
  const canvas = document.createElement('canvas');
  canvas.setAttribute('aria-hidden', 'true');
  Object.assign(canvas.style, { position: 'fixed', inset: '0', pointerEvents: 'none', zIndex: 100 });
  const dpr = window.devicePixelRatio || 1;
  canvas.width = innerWidth * dpr; canvas.height = innerHeight * dpr;
  canvas.style.width = `${innerWidth}px`; canvas.style.height = `${innerHeight}px`;
  document.body.appendChild(canvas);
  const ctx = canvas.getContext('2d');
  ctx.scale(dpr, dpr);
  const colors = ['#0F5562', '#3F8590', '#E5992B', '#F6D493', '#2E9A63', '#9FD5B6', '#ffffff'];
  const ox = origin?.x ?? innerWidth / 2, oy = origin?.y ?? innerHeight * 0.35;
  const parts = Array.from({ length: count }, () => {
    const a = Math.random() * Math.PI * 2, s = 4 + Math.random() * 9;
    return {
      x: ox, y: oy, vx: Math.cos(a) * s, vy: Math.sin(a) * s - 6, r: 3 + Math.random() * 5,
      c: colors[(Math.random() * colors.length) | 0], rot: Math.random() * 6, vr: (Math.random() - 0.5) * 0.4,
      shape: Math.random() > 0.5 ? 'rect' : 'circle',
    };
  });
  const start = performance.now();
  const tick = (now) => {
    const t = now - start;
    ctx.clearRect(0, 0, innerWidth, innerHeight);
    parts.forEach((p) => {
      p.vy += 0.28; p.vx *= 0.985; p.x += p.vx; p.y += p.vy; p.rot += p.vr;
      ctx.save(); ctx.globalAlpha = Math.max(0, 1 - t / 2600);
      ctx.translate(p.x, p.y); ctx.rotate(p.rot); ctx.fillStyle = p.c;
      if (p.shape === 'rect') ctx.fillRect(-p.r, -p.r / 2, p.r * 2, p.r);
      else { ctx.beginPath(); ctx.arc(0, 0, p.r / 1.6, 0, Math.PI * 2); ctx.fill(); }
      ctx.restore();
    });
    if (t < 2600) requestAnimationFrame(tick); else canvas.remove();
  };
  requestAnimationFrame(tick);
}
