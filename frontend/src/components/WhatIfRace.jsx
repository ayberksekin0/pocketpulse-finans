// "Hangisi kazandırırdı?" — aynı parayı farklı yatırımlara koysaydınız bugün ne olurdu?
// Hazır aralıklar (1 hafta / 1 ay / 1 yıl) ya da takvimden seçilen bir alış tarihi.
// Gerçek geçmiş fiyatlarla hesaplanır, sonuçlar yarışan çubuklar olarak gösterilir.
import { useEffect, useState } from 'react';
import api, { errorMessage } from '../api/client';
import { useMarket } from '../context/MarketContext';
import { money } from '../utils/format';
import { RANGES } from './AssetDrawer';
import { TrendPill, direction } from './invest';
import { AnimatedNumber } from './motion';
import PastDateInput, { dayLabel, daysAgo, isValidPastDate } from './PastDateInput';

const CONTENDERS = [
  { symbol: 'USDTRY=X', label: 'Dolar' },
  { symbol: 'EURTRY=X', label: 'Euro' },
  { symbol: 'GRAMALTIN', label: 'Gram altın' },
  { symbol: 'BTCUSDT', label: 'Bitcoin' },
  { symbol: 'THYAO.IS', label: 'THY hissesi' },
  { symbol: 'AAPL', label: 'Apple hissesi' },
];
const CHOICES = [...RANGES.filter((r) => r.id !== '1d'), { id: 'date', long: 'Tarih seç' }];

/** Kâr/zararı işaretli TL olarak yazar: +₺3.450 / −₺500 */
export function signedTl(v) {
  const d = direction(v);
  return `${d === 'down' ? '−' : d === 'up' ? '+' : ''}${money(Math.abs(v), 'TRY', { decimals: 0 })}`;
}

export default function WhatIfRace() {
  const market = useMarket();
  const [range, setRange] = useState('1y');
  const [day, setDay] = useState(() => daysAgo(90));
  const [amount, setAmount] = useState('10000');
  const [state, setState] = useState({ status: 'loading', rows: [] });
  const [go, setGo] = useState(false);

  useEffect(() => {
    const value = Number(amount);
    if (!value || value <= 0) return undefined;
    const byDate = range === 'date';
    if (byDate && !isValidPastDate(day)) {
      setState({ status: 'error', rows: [], message: 'Dünden önce ve en fazla 2 yıl öncesine kadar bir tarih seçin.' });
      return undefined;
    }
    let cancelled = false;
    setGo(false);
    setState((s) => (s.status === 'ok' ? s : { status: 'loading', rows: [] }));
    const id = setTimeout(async () => {
      const when = byDate ? { date: day } : { range };
      const results = await Promise.allSettled(CONTENDERS.map((c) => api.get('/market/what-if', { params: { symbol: c.symbol, amount: value, ...when } })));
      if (cancelled) return;
      const rows = results.map((r, i) => (r.status === 'fulfilled' ? { ...CONTENDERS[i], ...r.value.data } : null)).filter(Boolean);
      if (!rows.length) {
        const firstErr = results.find((r) => r.status === 'rejected');
        setState({ status: 'error', rows: [], message: firstErr ? errorMessage(firstErr.reason) : 'Veri alınamadı.' });
        return;
      }
      rows.push({ symbol: 'TL', label: 'TL olarak tutsaydınız', value, pnl: 0, pnl_percent: 0, baseline: true });
      rows.sort((a, b) => b.value - a.value);
      const missing = results.map((r, i) => (r.status === 'rejected' ? CONTENDERS[i].label : null)).filter(Boolean);
      setState({ status: 'ok', rows, missing });
      requestAnimationFrame(() => requestAnimationFrame(() => setGo(true)));
    }, 350);
    return () => { cancelled = true; clearTimeout(id); };
  }, [range, amount, day]);

  const max = Math.max(...state.rows.map((r) => r.value), Number(amount) || 1);
  const base = Number(amount) || 0;
  const byDate = range === 'date';
  const whenText = byDate ? `${dayLabel(day)} günü` : `${RANGES.find((r) => r.id === range)?.long} önce`;
  const winner = state.rows[0];

  return (
    <section className="on-dark overflow-hidden rounded-[22px] bg-brand-900 text-white grid-texture">
      <div className="flex flex-wrap items-end justify-between gap-4 px-5 pb-2 pt-6 sm:px-7">
        <div>
          <h2 className="text-[24px] font-semibold leading-tight text-white">Hangisi kazandırırdı?</h2>
          <p className="mt-1 max-w-xl text-[14px] text-brand-100">
            Aynı parayı {whenText} farklı yerlere koysaydınız bugün ne olurdu, ne kadar kazanırdınız? Gerçek geçmiş fiyatlarla hesaplanır.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <label className="relative">
            <span className="sr-only">Tutar (TL)</span>
            <input type="number" min="1" step="any" value={amount} onChange={(e) => setAmount(e.target.value)}
              className="num h-10 w-36 rounded-lg border border-white/20 bg-white/10 pl-3 pr-8 text-[16px] font-semibold text-white outline-none focus:border-saffron-300" />
            <span className="pointer-events-none absolute right-3 top-2 text-brand-100">₺</span>
          </label>
          <div role="tablist" aria-label="Ne zaman alsaydınız" className="inline-flex flex-wrap rounded-xl bg-white/10 p-1">
            {CHOICES.map((r) => (
              <button key={r.id} role="tab" aria-selected={range === r.id} onClick={() => setRange(r.id)}
                className={`rounded-lg px-3 py-1.5 text-[13px] font-semibold transition ${range === r.id ? 'bg-surface text-brand-800 shadow' : 'text-brand-100 hover:text-white'}`}>
                {r.long}
              </button>
            ))}
          </div>
          {byDate && <PastDateInput value={day} onChange={setDay} id="whatif-date" />}
        </div>
      </div>

      <div className="px-5 pb-6 pt-4 sm:px-7">
        {state.status === 'loading' && <p className="py-10 text-center text-brand-100">Geçmiş fiyatlar hesaplanıyor…</p>}
        {state.status === 'error' && (
          <div className="rounded-xl bg-white/5 px-5 py-8 text-center">
            <p className="font-medium">Karşılaştırma şu an yapılamıyor</p>
            <p className="mt-1 text-[13px] text-brand-100">{state.message}</p>
          </div>
        )}
        {state.status === 'ok' && (
          <ol className="relative space-y-2.5">
            {state.rows.map((r, i) => {
              const d = direction(r.pnl);
              const w = (r.value / max) * 100;
              const bar = r.baseline ? 'bg-white/35' : d === 'up' ? 'bg-gradient-to-r from-emerald-600 to-emerald-400' : d === 'down' ? 'bg-gradient-to-r from-red-700 to-red-400' : 'bg-white/40';
              return (
                <li key={r.symbol} className="grid grid-cols-[28px_1fr] items-center gap-3 sm:grid-cols-[28px_170px_1fr]">
                  <span className={`num flex h-7 w-7 items-center justify-center rounded-full text-[13px] font-bold ${i === 0 ? 'bg-saffron-500 text-brand-900' : 'bg-white/10 text-brand-100'}`}>{i + 1}</span>
                  <button type="button" disabled={r.baseline} onClick={() => market?.openDetail(r.symbol)}
                    className="hidden truncate text-left text-[15px] font-medium enabled:hover:underline sm:block">{r.label}</button>
                  <div className="min-w-0">
                    <p className="mb-1 truncate text-[14px] font-medium sm:hidden">{r.label}</p>
                    <div className="relative h-9 rounded-lg bg-white/5">
                      <div className={`absolute inset-y-0 left-0 rounded-lg ${bar}`}
                        style={{ width: go ? `${Math.max(w, 2)}%` : '0%', transition: `width 1.3s cubic-bezier(.2,.8,.2,1) ${i * 110}ms` }} />
                      <div className="absolute inset-0 flex items-center justify-between gap-2 px-3">
                        <span className="num text-[15px] font-semibold drop-shadow-sm">
                          {go ? <AnimatedNumber value={r.value} countUp duration={1300 + i * 110} format={(v) => money(v, 'TRY', { decimals: 0 })} /> : money(0, 'TRY', { decimals: 0 })}
                        </span>
                        {!r.baseline && (
                          <span className="flex shrink-0 items-center gap-2">
                            <span className={`num hidden text-[13px] font-semibold sm:inline ${direction(r.pnl) === 'down' ? 'text-red-200' : 'text-emerald-100'}`}>{signedTl(r.pnl)}</span>
                            <TrendPill value={r.pnl_percent} size="sm" />
                          </span>
                        )}
                      </div>
                    </div>
                  </div>
                </li>
              );
            })}
            {/* Yatırılan tutar çizgisi */}
            <div className="pointer-events-none absolute -bottom-1 top-0 hidden border-l-2 border-dashed border-saffron-300/70 sm:block"
              style={{ left: `calc(28px + 170px + 24px + (100% - 28px - 170px - 24px) * ${base / max})` }} aria-hidden="true">
              <span className="absolute -top-5 -translate-x-1/2 whitespace-nowrap text-[11px] text-saffron-200">yatırdığınız</span>
            </div>
          </ol>
        )}
        {state.status === 'ok' && winner && (
          <p className="mt-5 text-[15px] text-brand-100">
            {winner.baseline ? (
              <>Bu dönemde hiçbiri kazandırmadı; parayı TL olarak tutmak en iyisi olurdu.</>
            ) : (
              <>
                Kazanan: <b className="text-white">{winner.label}</b>. {whenText} yatırdığınız {money(base, 'TRY', { decimals: 0 })} bugün{' '}
                <b className="num text-white">{money(winner.value, 'TRY', { decimals: 0 })}</b> olurdu; yani{' '}
                <b className="num text-emerald-300">{signedTl(winner.pnl)}</b> kazanırdınız.
              </>
            )}
          </p>
        )}
        {state.status === 'ok' && byDate && (
          <p className="mt-2 text-[12px] text-brand-200">
            Seçilen günün kapanış fiyatı kullanılır; hafta sonu ya da tatilse bir önceki işlem günü.
            {state.missing?.length > 0 && ` Bu tarih için verisi olmayan: ${state.missing.join(', ')}.`}
          </p>
        )}
      </div>
    </section>
  );
}
