// Herhangi bir fiyata tıklayınca sağdan açılan detay paneli:
// büyük etkileşimli grafik (1 gün / 1 hafta / 1 ay / 1 yıl) ve "Ne olurdu?" hesaplayıcısı.
import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Area, AreaChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { X } from 'lucide-react';
import api, { errorMessage } from '../api/client';
import { useMarket } from '../context/MarketContext';
import { useChartColors } from '../context/ThemeContext';
import useApi from '../hooks/useApi';
import { money, number, price, timeAgo, toDateInput } from '../utils/format';
import { SignedMoney, TrendPill, direction, friendlyName, fundDate, isFund, unitText } from './invest';
import { AnimatedNumber, fireConfetti } from './motion';
import { LiveDot, Spinner } from './ui';
import PastDateInput, { dayLabel, isValidPastDate } from './PastDateInput';

export const RANGES = [
  { id: '1d', short: '1G', long: '1 gün' },
  { id: '1w', short: '1H', long: '1 hafta' },
  { id: '1m', short: '1A', long: '1 ay' },
  { id: '1y', short: '1Y', long: '1 yıl' },
];

const fmt = {
  '1d': new Intl.DateTimeFormat('tr-TR', { hour: '2-digit', minute: '2-digit' }),
  '1w': new Intl.DateTimeFormat('tr-TR', { weekday: 'short', day: 'numeric' }),
  '1m': new Intl.DateTimeFormat('tr-TR', { day: 'numeric', month: 'short' }),
  '1y': new Intl.DateTimeFormat('tr-TR', { month: 'short', year: '2-digit' }),
};
const full = new Intl.DateTimeFormat('tr-TR', { day: 'numeric', month: 'long', year: 'numeric', hour: '2-digit', minute: '2-digit' });
const dayOnly = new Intl.DateTimeFormat('tr-TR', { day: 'numeric', month: 'long', year: 'numeric' });

export function RangeTabs({ value, onChange, dark = false, hide = [] }) {
  return (
    <div role="tablist" aria-label="Zaman aralığı" className={`inline-flex rounded-xl p-1 ${dark ? 'bg-white/10' : 'bg-slate-100'}`}>
      {RANGES.filter((r) => !hide.includes(r.id)).map((r) => (
        <button key={r.id} role="tab" aria-selected={value === r.id} onClick={() => onChange(r.id)}
          title={r.long}
          className={`num min-w-[44px] rounded-lg px-3 py-1.5 text-[13px] font-semibold transition ${value === r.id
            ? (dark ? 'bg-surface text-brand-800 shadow' : 'bg-surface text-slate-900 shadow-sm')
            : (dark ? 'text-brand-100 hover:text-white' : 'text-slate-500 hover:text-slate-900')}`}>
          {r.short}
        </button>
      ))}
    </div>
  );
}

function ChartTooltip({ active, payload, q }) {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload;
  return (
    <div className="rounded-lg bg-ink px-3 py-2 text-white shadow-xl ring-1 ring-white/10">
      <p className="num text-[15px] font-semibold">{price(p.p, q.currency, q.asset_type)}</p>
      <p className="text-[12px] text-white/70">{full.format(new Date(p.t))}</p>
    </div>
  );
}

function WhatIf({ symbol, range, name }) {
  const [amount, setAmount] = useState('10000');
  const [day, setDay] = useState(''); // boşsa grafikteki aralık kullanılır
  const [state, setState] = useState({ status: 'idle' });
  const celebrated = useRef(false);

  // Grafikte aralık değişince tarih seçimi sıfırlanır
  useEffect(() => { setDay(''); }, [range]);

  useEffect(() => {
    const value = Number(amount);
    if (!value || value <= 0) { setState({ status: 'idle' }); return undefined; }
    if (day && !isValidPastDate(day)) {
      setState({ status: 'error', message: 'Dünden önce ve en fazla 2 yıl öncesine kadar bir tarih seçin.' });
      return undefined;
    }
    setState((s) => ({ ...s, status: 'loading' }));
    const id = setTimeout(async () => {
      try {
        const when = day ? { date: day } : { range };
        const res = await api.get('/market/what-if', { params: { symbol, amount: value, ...when } });
        setState({ status: 'ok', data: res.data });
      } catch (err) {
        setState({ status: 'error', message: errorMessage(err) });
      }
    }, 400);
    return () => clearTimeout(id);
  }, [symbol, range, amount, day]);

  const d = state.data;
  useEffect(() => {
    // Büyük kazançta küçük bir kutlama (oturum başına bir kez)
    if (d && d.pnl_percent >= 50 && !celebrated.current) { celebrated.current = true; fireConfetti({ count: 90 }); }
  }, [d]);

  const label = RANGES.find((r) => r.id === range)?.long;
  const shownDay = day || (d ? toDateInput(new Date(d.start_time)) : '');
  const usedDay = d ? toDateInput(new Date(d.start_time)) : '';
  const down = d && direction(d.pnl) === 'down';
  return (
    <section className="on-dark rounded-2xl bg-brand-800 p-5 text-white grid-texture">
      <h3 className="text-[17px] font-semibold text-white">Ne olurdu?</h3>
      <p className="mt-0.5 text-[13px] text-brand-100">Geçmişte bu varlığı alsaydınız bugün ne kadar ederdi, ne kadar kazanırdınız?</p>

      <div className="mt-4 flex flex-wrap items-center gap-2 text-[15px]">
        <PastDateInput value={shownDay} onChange={setDay} label="Hangi gün alsaydınız" />
        <span className="text-brand-100">günü</span>
        <span className="relative">
          <input
            type="number" min="1" step="any" value={amount} onChange={(e) => setAmount(e.target.value)}
            className="num h-10 w-32 rounded-lg border border-white/20 bg-white/10 pl-3 pr-8 text-[16px] font-semibold text-white outline-none focus:border-saffron-300"
            aria-label="Yatırılacak tutar (TL)"
          />
          <span className="pointer-events-none absolute right-3 top-2 text-brand-100">₺</span>
        </span>
        <span className="text-brand-100">ile alsaydınız</span>
      </div>
      <p className="mt-2 text-[12px] text-brand-200">
        {day
          ? <>Takvimden seçtiğiniz gün kullanılıyor. <button type="button" onClick={() => setDay('')} className="font-semibold text-saffron-200 underline-offset-2 hover:underline">{label} önceye dön</button></>
          : <>Grafikteki aralık: {label} önce. Başka bir gün için tarihe tıklayın.</>}
      </p>

      <div className="mt-4 min-h-[92px]" aria-live="polite">
        {state.status === 'loading' && !d && <p className="text-brand-100">Hesaplanıyor…</p>}
        {state.status === 'error' && <p className="text-[14px] text-saffron-200">{state.message}</p>}
        {d && state.status !== 'error' && (
          <>
            <p className="text-[14px] text-brand-100">bugün elinizde</p>
            <p className="num text-[40px] font-semibold leading-tight">
              <AnimatedNumber value={d.value} format={(v) => money(v, 'TRY', { decimals: 0 })} />
            </p>
            <p className="mt-1 flex flex-wrap items-center gap-2 text-[15px]">
              <span className={`num font-semibold ${down ? 'text-red-300' : 'text-emerald-300'}`}>
                {down ? '−' : '+'}{money(Math.abs(d.pnl), 'TRY', { decimals: 0 })}
              </span>
              <TrendPill value={d.pnl_percent} size="sm" />
              <span className="text-brand-100">{down ? 'zarar ederdiniz.' : 'kazanırdınız.'}</span>
            </p>
            <p className="mt-3 text-[12px] leading-5 text-brand-200">
              {dayOnly.format(new Date(d.start_time))} günü {name} fiyatı {price(d.start_price, d.currency)} idi; {number(d.units, 6)} adet alınabilirdi.
              {day && usedDay !== day && ` (${dayLabel(day)} piyasa kapalıydı; bir önceki işlem gününün fiyatı kullanıldı.)`}
              {d.currency !== 'TRY' && ' Dolar kurundaki değişim de hesaba katıldı.'}
            </p>
          </>
        )}
      </div>
    </section>
  );
}

export default function AssetDrawer({ symbol, onClose }) {
  const market = useMarket();
  const navigate = useNavigate();
  // Fon fiyatı günde bir açıklanır: grafik 1 aylıkla açılır, "1 gün" sekmesi gösterilmez
  const fundSymbol = String(symbol).endsWith('.FON');
  const [range, setRange] = useState(fundSymbol ? '1m' : '1d');
  const fallback = useApi(market?.bySymbol?.[symbol] ? null : '/market/quote', { params: { symbol } });
  const q = market?.bySymbol?.[symbol] || fallback.data;
  const hist = useApi('/market/history', { params: { symbol, range } });
  const closeRef = useRef(null);

  useEffect(() => {
    closeRef.current?.focus();
    const onKey = (e) => e.key === 'Escape' && onClose();
    document.addEventListener('keydown', onKey);
    document.body.style.overflow = 'hidden';
    return () => { document.removeEventListener('keydown', onKey); document.body.style.overflow = ''; };
  }, [onClose]);

  const h = hist.data;
  const points = h?.points || [];
  const up = h ? h.change_percent >= 0 : (q?.change_24h ?? 0) >= 0;
  const cc = useChartColors();
  const color = up ? cc.gain : cc.loss;
  const yDomain = useMemo(() => {
    if (!h) return ['auto', 'auto'];
    const pad = (h.high - h.low) * 0.12 || h.high * 0.01;
    return [h.low - pad, h.high + pad];
  }, [h]);
  const name = q ? friendlyName(q) : symbol;
  const rangeLabel = RANGES.find((r) => r.id === range)?.long;

  return (
    <div className="fixed inset-0 z-50" role="dialog" aria-modal="true" aria-label={`${name} fiyat detayı`}>
      <div className="anim-fade absolute inset-0 bg-ink/50" onClick={onClose} />
      <aside className="anim-drawer absolute inset-x-0 bottom-0 max-h-[94vh] overflow-y-auto rounded-t-[22px] bg-surface shadow-2xl md:inset-y-0 md:left-auto md:right-0 md:max-h-none md:w-[560px] md:rounded-none md:rounded-l-[22px]">
        <header className="sticky top-0 z-10 flex items-start justify-between gap-3 border-b border-slate-100 bg-surface/95 px-5 pb-4 pt-5 backdrop-blur sm:px-7">
          <div className="min-w-0">
            <p className="text-[13px] text-slate-500">{q ? unitText(q) : symbol}</p>
            <h2 className="truncate text-[22px] font-semibold text-slate-900">{name}</h2>
          </div>
          <button ref={closeRef} onClick={onClose} className="rounded-xl p-2 text-slate-500 hover:bg-slate-100 hover:text-slate-900" aria-label="Kapat">
            <X className="h-5 w-5" />
          </button>
        </header>

        <div className="space-y-6 px-5 py-5 sm:px-7">
          {!q ? <Spinner /> : (
            <div className="flex flex-wrap items-end justify-between gap-3">
              <div>
                <p className="num text-[42px] font-semibold leading-none text-slate-900">
                  <AnimatedNumber value={q.price} format={(v) => price(v, q.currency, q.asset_type)} flash />
                </p>
                <p className="mt-2 flex items-center gap-2 text-[13px] text-slate-500">
                  <TrendPill value={q.change_24h} /> {isFund(q) ? 'bir önceki güne göre' : 'son 24 saatte'}
                </p>
              </div>
              <LiveDot live={q.is_live} label={isFund(q) ? (fundDate(q) ? `TEFAS, ${fundDate(q)} fiyatı` : 'TEFAS günlük fiyatı') : q.is_live ? `Canlı, ${timeAgo(q.updated_at)}` : 'Son bilinen fiyat'} />
            </div>
          )}

          <section>
            <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
              <RangeTabs value={range} onChange={setRange} hide={fundSymbol ? ['1d'] : []} />
              {h && (
                <p className="text-[14px] text-slate-600">
                  Son {rangeLabel}: <SignedMoney value={h.change_amount} currency={q?.currency || 'TRY'} decimals={fundSymbol ? 6 : Math.abs(h.change_amount) < 1 ? 4 : 2} className="font-semibold" />{' '}
                  <TrendPill value={h.change_percent} size="sm" />
                </p>
              )}
            </div>
            <div className="h-[260px] rounded-2xl border border-slate-100 bg-gradient-to-b from-surface to-slate-50/80 p-2">
              {hist.loading && !h ? <Spinner /> : hist.error ? (
                <div className="flex h-full flex-col items-center justify-center px-6 text-center">
                  <p className="font-medium text-slate-800">Grafik şu an gösterilemiyor</p>
                  <p className="mt-1 text-[13px] text-slate-500">{hist.error}</p>
                </div>
              ) : (
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={points} margin={{ top: 10, right: 8, bottom: 0, left: 0 }}>
                    <defs>
                      <linearGradient id="drawerFill" x1="0" x2="0" y1="0" y2="1">
                        <stop offset="0%" stopColor={color} stopOpacity={0.28} />
                        <stop offset="100%" stopColor={color} stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <XAxis dataKey="t" type="number" domain={['dataMin', 'dataMax']} scale="time" tickFormatter={(t) => fmt[range].format(new Date(t))}
                      tick={{ fontSize: 11, fill: cc.tick }} axisLine={false} tickLine={false} minTickGap={36} />
                    <YAxis domain={yDomain} hide />
                    {h && <ReferenceLine y={h.first} stroke={cc.muted} strokeDasharray="4 4" />}
                    <Tooltip content={<ChartTooltip q={q || { currency: 'USD' }} />} cursor={{ stroke: cc.ink, strokeWidth: 1, strokeDasharray: '3 3' }} />
                    <Area type="monotone" dataKey="p" stroke={color} strokeWidth={2.2} fill="url(#drawerFill)" isAnimationActive animationDuration={900}
                      activeDot={{ r: 5, stroke: cc.surface, strokeWidth: 2, fill: color }} />
                  </AreaChart>
                </ResponsiveContainer>
              )}
            </div>
            {h && q && (
              <dl className="mt-3 grid grid-cols-3 gap-2 text-[13px]">
                <div><dt className="text-slate-500">Dönem başı</dt><dd className="num font-semibold text-slate-800">{price(h.first, q.currency, q.asset_type)}</dd></div>
                <div><dt className="text-slate-500">En düşük</dt><dd className="num font-semibold text-red-600">{price(h.low, q.currency, q.asset_type)}</dd></div>
                <div><dt className="text-slate-500">En yüksek</dt><dd className="num font-semibold text-emerald-700">{price(h.high, q.currency, q.asset_type)}</dd></div>
              </dl>
            )}
          </section>

          {q && <WhatIf symbol={symbol} range={range === '1d' ? '1w' : range} name={name} />}

          <div className="flex flex-wrap gap-2 pb-2">
            <button onClick={() => { onClose(); navigate(`/yatirimlar?al=${encodeURIComponent(symbol)}`); }}
              className="h-11 flex-1 rounded-xl bg-brand-600 px-5 text-[15px] font-semibold text-white hover:bg-brand-700">
              {name} al
            </button>
            <button onClick={() => { onClose(); navigate(`/alarmlar?yeni=1&sembol=${encodeURIComponent(symbol)}`); }}
              className="h-11 rounded-xl border border-slate-200 px-5 text-[15px] font-medium text-slate-700 hover:bg-slate-50">Alarm kur</button>
          </div>
        </div>
      </aside>
    </div>
  );
}
