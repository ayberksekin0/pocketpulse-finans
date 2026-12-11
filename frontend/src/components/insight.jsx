// Analizi kolaylaştıran küçük görseller: içgörü kartları, ay sonu tahmin çubuğu, hedef halkası.
import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import clsx from 'clsx';
import { money } from '../utils/format';
import { prefersReducedMotion } from './motion';

const TONE = {
  positive: { dot: 'bg-emerald-500', ring: 'ring-emerald-200', bg: 'bg-emerald-50', text: 'text-emerald-700' },
  negative: { dot: 'bg-red-500', ring: 'ring-red-200', bg: 'bg-red-50', text: 'text-red-700' },
  neutral: { dot: 'bg-brand-400', ring: 'ring-accent-line', bg: 'bg-accent-soft', text: 'text-accent' },
};

/** Özet sayfasındaki otomatik içgörü kartları (sunucu kurallarla üretir) */
export function InsightCards({ items }) {
  if (!items?.length) return null;
  return (
    <section aria-label="Öne çıkanlar" className="-mx-4 overflow-x-auto px-4 pb-1 sm:mx-0 sm:px-0">
      <ul className="flex snap-x gap-3 sm:grid sm:grid-cols-2 xl:grid-cols-4">
        {items.map((it, i) => {
          const t = TONE[it.tone] || TONE.neutral;
          return (
            <li key={`${it.kind}-${i}`} className="anim-pop w-[78%] shrink-0 snap-start sm:w-auto" style={{ animationDelay: `${i * 90}ms` }}>
              <Link to={it.link || '#'} className={clsx('group flex h-full flex-col rounded-panel p-4 ring-1 ring-inset transition hover:-translate-y-0.5', t.bg, t.ring)}>
                <span className="flex items-center gap-2">
                  <span className={clsx('h-2 w-2 shrink-0 rounded-full', t.dot)} aria-hidden="true" />
                  <span className={clsx('text-[14px] font-semibold', t.text)}>{it.title}</span>
                </span>
                <span className="mt-1.5 text-[13.5px] leading-snug text-slate-700">{it.text}</span>
                <span className="mt-auto pt-2 text-[12px] font-medium text-slate-500 group-hover:text-slate-800">Ayrıntılar</span>
              </Link>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

/**
 * Bütçe çubuğu + ay sonu tahmini: dolu kısım harcanan, taralı kısım "bu hızla ay sonuna kadar
 * harcanacak" tutar, dikey çizgi limit.
 */
export function ForecastBar({ spent, projected, limit, compact = false }) {
  const max = Math.max(limit, projected, spent, 1) * 1.04;
  const pct = (v) => `${Math.min(100, (v / max) * 100)}%`;
  const over = projected > limit;
  const nowOver = spent > limit;
  const solid = nowOver ? 'bg-red-500' : spent / limit >= 0.8 ? 'bg-saffron-500' : 'bg-brand-500';
  const ghost = over ? 'rgb(var(--c-red-400))' : 'rgb(var(--c-slate-400))';
  return (
    <div className={clsx('relative w-full', compact ? 'h-2' : 'h-3')} aria-hidden="true">
      <div className="absolute inset-0 rounded-full bg-slate-100" />
      {projected > spent && (
        <div className="absolute inset-y-0 left-0 rounded-full opacity-60"
          style={{ width: pct(projected), backgroundImage: `repeating-linear-gradient(-45deg, ${ghost} 0 4px, transparent 4px 8px)` }} />
      )}
      <div className={clsx('absolute inset-y-0 left-0 origin-left rounded-full [animation:grow-x_0.9s_cubic-bezier(.2,.8,.2,1)_both]', solid)} style={{ width: pct(spent) }} />
      <div className="absolute -bottom-1 -top-1 w-0.5 rounded bg-slate-800" style={{ left: pct(limit) }} title="Limit" />
    </div>
  );
}

export function ForecastLegend() {
  return (
    <p className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px] text-slate-500">
      <span className="flex items-center gap-1.5"><span className="h-2 w-3 rounded-sm bg-brand-500" />Harcanan</span>
      <span className="flex items-center gap-1.5">
        <span className="h-2 w-3 rounded-sm" style={{ backgroundImage: 'repeating-linear-gradient(-45deg, rgb(var(--c-slate-400)) 0 3px, transparent 3px 6px)' }} />
        Bu hızla ay sonuna kadar
      </span>
      <span className="flex items-center gap-1.5"><span className="h-3 w-0.5 rounded bg-slate-800" />Limit</span>
    </p>
  );
}

/** Dolan halka: hedefin yüzde kaçı birikti */
export function GoalRing({ percent, size = 92, stroke = 9, tone = 'brand', children }) {
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  const target = Math.max(0, Math.min(100, percent));
  // İlk açılışta halka boştan dolarak gelir
  const [p, setP] = useState(prefersReducedMotion() ? target : 0);
  useEffect(() => {
    const id = requestAnimationFrame(() => setP(target));
    return () => cancelAnimationFrame(id);
  }, [target]);
  const color = tone === 'done' ? 'rgb(var(--c-emerald-500))' : tone === 'late' ? 'rgb(var(--c-red-500))' : '#1D6774';
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90" aria-hidden="true">
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" strokeWidth={stroke} style={{ stroke: 'rgb(var(--c-slate-100))' }} />
        <circle
          cx={size / 2} cy={size / 2} r={r} fill="none" strokeWidth={stroke} strokeLinecap="round"
          style={{
            stroke: color, strokeDasharray: c, strokeDashoffset: c * (1 - p / 100),
            transition: prefersReducedMotion() ? 'none' : 'stroke-dashoffset 1.2s cubic-bezier(.2,.8,.2,1)',
          }}
          className="goal-ring"
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center text-center">{children}</div>
    </div>
  );
}

const dayFmt = new Intl.DateTimeFormat('tr-TR', { day: 'numeric', month: 'long', year: 'numeric' });

/** Hedefin "bu hızla ne zaman biter" cümlesi */
export function goalForecastText(g) {
  if (g.status === 'COMPLETED') return { tone: 'positive', text: 'Hedefe ulaşıldı.' };
  if (!g.projected_completion_date) {
    return { tone: 'neutral', text: `Henüz birikim yok. Zamanında ulaşmak için ayda ${money(g.monthly_required_saving, 'TRY', { decimals: 0 })} ayırın.` };
  }
  const when = dayFmt.format(new Date(g.projected_completion_date));
  const diff = Math.round((new Date(g.deadline) - new Date(g.projected_completion_date)) / 86400000);
  if (g.on_track) {
    return { tone: 'positive', text: `Bu hızla ${when} tarihinde ulaşırsınız${diff > 0 ? `, son tarihten ${diff} gün önce` : ''}.` };
  }
  return {
    tone: 'negative',
    text: `Bu hızla ${when} tarihinde ulaşırsınız; son tarihten ${-diff} gün sonra. Yetişmek için ayda ${money(g.monthly_required_saving, 'TRY', { decimals: 0 })} gerekiyor.`,
  };
}
