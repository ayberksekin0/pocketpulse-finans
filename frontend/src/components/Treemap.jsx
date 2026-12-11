// Portföy haritası: kutunun büyüklüğü varlığın değerini, rengi kazanç/kaybını gösterir.
import { useEffect, useRef, useState } from 'react';
import { money, percent } from '../utils/format';

/** Kareye yakın kutular üreten "squarified treemap" yerleşimi */
function squarify(items, rect) {
  const total = items.reduce((s, i) => s + i.value, 0);
  if (!total || rect.w <= 0 || rect.h <= 0) return [];
  const scale = (rect.w * rect.h) / total;
  const nodes = items.map((i) => ({ ...i, area: i.value * scale })).sort((a, b) => b.area - a.area);
  const out = [];
  let r = { ...rect };
  let row = [];
  const worst = (rw, len) => {
    const s = rw.reduce((a, n) => a + n.area, 0);
    const max = Math.max(...rw.map((n) => n.area)), min = Math.min(...rw.map((n) => n.area));
    return Math.max((len * len * max) / (s * s), (s * s) / (len * len * min));
  };
  const place = (rw) => {
    const s = rw.reduce((a, n) => a + n.area, 0);
    if (r.w >= r.h) {
      const cw = s / r.h; let cy = r.y;
      rw.forEach((n) => { const ch = n.area / cw; out.push({ ...n, x: r.x, y: cy, w: cw, h: ch }); cy += ch; });
      r = { x: r.x + cw, y: r.y, w: r.w - cw, h: r.h };
    } else {
      const ch = s / r.w; let cx = r.x;
      rw.forEach((n) => { const cw = n.area / ch; out.push({ ...n, x: cx, y: r.y, w: cw, h: ch }); cx += cw; });
      r = { x: r.x, y: r.y + ch, w: r.w, h: r.h - ch };
    }
  };
  nodes.forEach((n) => {
    const len = Math.min(r.w, r.h);
    if (!row.length || worst([...row, n], len) <= worst(row, len)) row.push(n);
    else { place(row); row = [n]; }
  });
  if (row.length) place(row);
  return out;
}

// Kazanç yüzdesine göre renk: %0 açık, ±%30 ve üstü koyu yeşil / kırmızı
const mix = (a, b, t) => a.map((v, i) => Math.round(v + (b[i] - v) * t));
function tileColor(pct) {
  const t = Math.min(1, Math.abs(pct) / 30);
  const [from, to] = pct >= 0 ? [[205, 235, 217], [25, 105, 63]] : [[248, 217, 211], [147, 49, 38]];
  const [r, g, b] = mix(from, to, 0.15 + t * 0.85);
  return { bg: `rgb(${r},${g},${b})`, dark: 0.15 + t * 0.85 > 0.45 };
}

export default function Treemap({ items, height = 280, onSelect }) {
  const ref = useRef(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    const ro = new ResizeObserver(([e]) => setWidth(e.contentRect.width));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const tiles = squarify(items.filter((i) => i.value > 0), { x: 0, y: 0, w: width, h: height });
  const GAP = 3;
  return (
    <div ref={ref} className="relative w-full overflow-hidden rounded-xl" style={{ height }} role="list" aria-label="Portföy haritası">
      {tiles.map((t, i) => {
        const c = tileColor(t.pct);
        const big = t.w > 120 && t.h > 70;
        const small = t.w < 64 || t.h < 40;
        return (
          <button
            key={t.id} role="listitem" onClick={() => onSelect?.(t)}
            className="anim-pop absolute flex flex-col justify-between overflow-hidden rounded-lg p-2.5 text-left transition hover:z-10 hover:ring-2 hover:ring-slate-900/60 focus-visible:z-10"
            style={{
              left: t.x + GAP / 2, top: t.y + GAP / 2, width: Math.max(0, t.w - GAP), height: Math.max(0, t.h - GAP),
              background: c.bg, color: c.dark ? '#fff' : '#16201D', animationDelay: `${i * 60}ms`,
            }}
            title={`${t.label}: ${money(t.value, 'TRY', { decimals: 0 })}, ${percent(t.pct)}`}
          >
            {!small && <span className={`truncate font-semibold leading-tight ${big ? 'text-[16px]' : 'text-[13px]'}`}>{t.label}</span>}
            <span className="min-w-0">
              <span className={`num block font-semibold leading-none ${big ? 'text-[24px]' : 'text-[14px]'}`}>
                {t.pct >= 0 ? '▲' : '▼'} {percent(Math.abs(t.pct), { sign: false })}
              </span>
              {big && <span className="num mt-1 block text-[13px] opacity-90">{money(t.value, 'TRY', { decimals: 0 })}</span>}
            </span>
          </button>
        );
      })}
    </div>
  );
}
