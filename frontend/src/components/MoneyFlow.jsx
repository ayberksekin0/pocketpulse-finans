// "Paranız nereye gitti?" — gelirden giderlere ve birikime akan para diyagramı (Sankey).
// Bant kalınlığı tutarla orantılıdır. Bir banda/kutuya gelince o akış öne çıkar.
import { useEffect, useMemo, useRef, useState } from 'react';
import { money } from '../utils/format';

const SAVE_COLOR = 'rgb(var(--c-emerald-500))';
const DEFICIT_COLOR = 'rgb(var(--c-red-500))';
const NODE_W = 12;
const GAP = 8;

function band(x0, y0t, y0b, x1, y1t, y1b) {
  const xm = (x0 + x1) / 2;
  return `M${x0},${y0t} C${xm},${y0t} ${xm},${y1t} ${x1},${y1t} L${x1},${y1b} C${xm},${y1b} ${xm},${y0b} ${x0},${y0b} Z`;
}

export function flowSentence(income, expenseItems) {
  if (income <= 0 || !expenseItems.length) return null;
  const top = [...expenseItems].sort((a, b) => b.total - a.total).slice(0, 2);
  const per = (v) => Math.round((v / income) * 100);
  const spent = expenseItems.reduce((s, i) => s + i.total, 0);
  const left = 100 - per(spent);
  const parts = top.map((t) => `${per(t.total)} TL'si ${t.category_name.toLocaleLowerCase('tr-TR')}`);
  return `Her 100 TL gelirin ${parts.join(', ')} için harcandı; ${left >= 0 ? `${left} TL birikime kaldı` : `${-left} TL fazladan harcandı`}.`;
}

export default function MoneyFlow({ incomeItems, expenseItems, income, expense }) {
  const ref = useRef(null);
  const [width, setWidth] = useState(0);
  const [hover, setHover] = useState(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    const ro = new ResizeObserver(([e]) => setWidth(Math.round(e.contentRect.width)));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const layout = useMemo(() => {
    if (!width || (income <= 0 && expense <= 0)) return null;
    const total = Math.max(income, expense);
    const left = incomeItems.map((i) => ({ id: `in-${i.category_id}`, label: i.category_name, value: i.total, color: i.color }));
    if (expense > income) left.push({ id: 'deficit', label: 'Birikimden harcanan', value: expense - income, color: DEFICIT_COLOR });
    const right = [...expenseItems].sort((a, b) => b.total - a.total)
      .map((i) => ({ id: `out-${i.category_id}`, label: i.category_name, value: i.total, color: i.color }));
    if (income > expense) right.push({ id: 'save', label: 'Birikime kalan', value: income - expense, color: SAVE_COLOR, save: true });

    const narrow = width < 560;
    const labelL = narrow ? 70 : Math.min(170, width * 0.2);
    const labelR = narrow ? 118 : Math.min(210, width * 0.24);
    // Bant kalınlığı tutarla orantılı; küçük kalemlerin etiketleri üst üste binmesin diye
    // her kutuya en az MIN_SLOT kadar dikey yer ayrılır (kutunun kendisi yine orantılıdır).
    const MIN_SLOT = narrow ? 26 : 34;
    const k = (narrow ? 200 : 260) / total;
    const xL = labelL, xR = width - labelR - NODE_W;
    const xM = xL + (xR - xL) * (narrow ? 0.38 : 0.47);
    const slots = (nodes) => nodes.map((n) => Math.max(n.value * k, MIN_SLOT));
    const span = (nodes) => slots(nodes).reduce((s, h) => s + h, 0) + GAP * Math.max(nodes.length - 1, 0);
    const midH = total * k;
    const height = Math.max(span(left), span(right), midH) + 40;

    const stack = (nodes, x) => {
      const sl = slots(nodes);
      let y = (height - span(nodes)) / 2;
      return nodes.map((n, i) => {
        const h = Math.max(n.value * k, 2);
        const node = { ...n, x, y: y + (sl[i] - h) / 2, h };
        y += sl[i] + GAP;
        return node;
      });
    };
    const L = stack(left, xL), R = stack(right, xR);
    const midY = (height - midH) / 2;
    let inY = midY, outY = midY;
    const links = [
      ...L.map((n) => { const l = { id: n.id, color: n.color, d: band(xL + NODE_W, n.y, n.y + n.h, xM, inY, inY + n.value * k), node: n }; inY += n.value * k; return l; }),
      ...R.map((n) => { const l = { id: n.id, color: n.color, d: band(xM + NODE_W, outY, outY + n.value * k, xR, n.y, n.y + n.h), node: n }; outY += n.value * k; return l; }),
    ];
    return { L, R, links, height, midY, midH, xM, narrow, total };
  }, [width, incomeItems, expenseItems, income, expense]);

  const share = (v) => (income > 0 ? `gelirin %${Math.round((v / income) * 100)}` : '');
  const active = hover && layout ? [...layout.L, ...layout.R].find((n) => n.id === hover) : null;

  return (
    <div ref={ref} className="w-full">
      {layout && (
        <svg width={width} height={layout.height} role="img" aria-label="Gelirin giderlere ve birikime dağılımı" className="block overflow-visible">
          {layout.links.map((l, i) => (
            <g key={l.id} className="anim-fade" style={{ animationDelay: `${i * 50}ms` }}>
              <path d={l.d} style={{ fill: l.color, opacity: hover ? (hover === l.id ? 0.75 : 0.1) : l.node.save ? 0.55 : 0.42 }}
                className="cursor-pointer transition-opacity duration-200"
                onMouseEnter={() => setHover(l.id)} onMouseLeave={() => setHover(null)} />
            </g>
          ))}
          {/* Orta düğüm: bu ayın parası */}
          <rect x={layout.xM} y={layout.midY} width={NODE_W} height={layout.midH} rx="3" className="fill-slate-800" />
          {!layout.narrow && <text x={layout.xM + NODE_W / 2} y={layout.midY - 8} textAnchor="middle" className="fill-slate-500 text-[12px]">Bu ayın parası</text>}
          <text x={layout.xM + NODE_W / 2} y={layout.midY + layout.midH + 18} textAnchor="middle" className="num fill-slate-900 text-[14px] font-semibold">
            {money(layout.total, 'TRY', { decimals: 0 })}
          </text>

          {layout.L.map((n) => (
            <g key={n.id} onMouseEnter={() => setHover(n.id)} onMouseLeave={() => setHover(null)} className="cursor-pointer">
              <rect x={n.x} y={n.y} width={NODE_W} height={n.h} rx="3" style={{ fill: n.color }} />
              <text x={n.x - 8} y={n.y + n.h / 2 - (layout.narrow ? 0 : 6)} textAnchor="end" dominantBaseline="middle" className="fill-slate-800 text-[13px] font-medium">
                {n.label.length > (layout.narrow ? 8 : 20) ? `${n.label.slice(0, layout.narrow ? 7 : 19)}…` : n.label}
              </text>
              {!layout.narrow && (
                <text x={n.x - 8} y={n.y + n.h / 2 + 10} textAnchor="end" dominantBaseline="middle" className="num fill-slate-500 text-[12px]">
                  {money(n.value, 'TRY', { decimals: 0 })}
                </text>
              )}
            </g>
          ))}
          {layout.R.map((n) => (
            <g key={n.id} onMouseEnter={() => setHover(n.id)} onMouseLeave={() => setHover(null)} className="cursor-pointer">
              <rect x={n.x} y={n.y} width={NODE_W} height={n.h} rx="3" style={{ fill: n.color }} />
              <text x={n.x + NODE_W + 8} y={n.y + n.h / 2 - 7} dominantBaseline="middle"
                className={`text-[13px] font-medium ${n.save ? 'fill-emerald-700' : 'fill-slate-800'}`}>
                {n.label.length > (layout.narrow ? 13 : 22) ? `${n.label.slice(0, layout.narrow ? 12 : 21)}…` : n.label}
              </text>
              <text x={n.x + NODE_W + 8} y={n.y + n.h / 2 + 9} dominantBaseline="middle" className="num fill-slate-500 text-[12px]">
                {money(n.value, 'TRY', { decimals: 0 })}{income > 0 && !layout.narrow ? `, %${Math.round((n.value / income) * 100)}` : ''}
              </text>
            </g>
          ))}
        </svg>
      )}
      <p className="mt-3 min-h-[22px] text-[14px] text-slate-600" aria-live="polite">
        {active
          ? <><b className="text-slate-900">{active.label}</b>: <span className="num font-semibold">{money(active.value)}</span> {active.id.startsWith('out-') || active.save ? `(${share(active.value)})` : ''}</>
          : 'Bir akışın üzerine gelerek ayrıntısını görün.'}
      </p>
    </div>
  );
}
