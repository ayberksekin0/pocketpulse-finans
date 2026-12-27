import { useEffect, useState } from 'react';
import { ArrowRightLeft, Search } from 'lucide-react';
import api, { errorMessage } from '../api/client';
import { Card, EmptyState, ErrorBox, Field, Input, LiveDot, PageHeader, Select, Spinner } from '../components/ui';
import { SignedMoney, TrendPill, direction, friendlyName, unitText } from '../components/invest';
import { AnimatedNumber, Sparkline } from '../components/motion';
import WhatIfRace from '../components/WhatIfRace';
import { useMarket, useSpark } from '../context/MarketContext';
import { LABELS, money, price, timeAgo } from '../utils/format';

const GROUPS = [
  { type: 'FOREX', title: 'Döviz', hint: 'Yabancı paraların Türk lirası karşılığı.' },
  { type: 'COMMODITY', title: 'Altın ve emtia', hint: 'Gram, çeyrek, yarım ve tam altın; gümüş ve petrol. Çeyrek, yarım ve tam altında içindeki altının değeri gösterilir, kuyumcu işçiliği dahil değildir.' },
  { type: 'STOCK', title: 'Hisse senetleri', hint: 'Şirket hisselerinin 1 adet fiyatı. Borsa İstanbul fiyatları yaklaşık 15 dk gecikmelidir.' },
  { type: 'CRYPTO', title: 'Kripto paralar', hint: 'Kripto paraların 1 adet fiyatı. Dolar fiyatının altında TL karşılığı yazar.' },
  { type: 'FUND', title: 'Yatırım fonları', hint: 'TEFAS fonlarının 1 pay fiyatı. Fon fiyatı günde bir kez açıklanır; değişim bir önceki güne göredir.' },
];

const TRY_RATE = { USD: 'USDTRY=X', EUR: 'EURTRY=X', GBP: 'GBPTRY=X' };

/** Tek fiyat kartı: ad, ne anlama geldiği, canlı fiyat, mini grafik ve bugünkü değişim. Tıklanınca detay açılır. */
function QuoteTile({ q, rates, onOpen }) {
  const d = direction(q.change_24h);
  const spark = useSpark(q.symbol);
  const changeAmount = q.change_amount || (q.change_24h ? q.price - q.price / (1 + q.change_24h / 100) : 0);
  const tryRate = q.currency !== 'TRY' && rates[q.currency];
  const edge = d === 'up' ? 'border-t-emerald-500' : d === 'down' ? 'border-t-red-500' : 'border-t-slate-300';
  return (
    <button
      type="button" onClick={() => onOpen(q.symbol)}
      className={`group flex flex-col rounded-panel border border-t-[3px] border-slate-200 bg-surface p-4 text-left transition duration-200 hover:-translate-y-0.5 hover:border-slate-300 hover:shadow-[0_10px_30px_-12px_rgba(12,70,82,0.35)] ${edge}`}
      aria-label={`${friendlyName(q)}: ${price(q.price, q.currency, q.asset_type)}. Grafiği aç`}
    >
      <span className="flex w-full items-start justify-between gap-2">
        <span className="min-w-0">
          <span className={`block text-[16px] font-semibold text-slate-900 ${q.asset_type === 'FUND' ? 'line-clamp-2 leading-snug' : 'truncate'}`}>{friendlyName(q)}</span>
          <span className="block text-[12px] leading-5 text-slate-500">{unitText(q)}</span>
        </span>
        <TrendPill value={q.change_24h} />
      </span>

      <span className="num mt-3 block text-[28px] font-semibold leading-none text-slate-900">
        <AnimatedNumber value={q.price} format={(v) => price(v, q.currency, q.asset_type)} flash />
      </span>
      {tryRate ? <span className="num mt-1 block text-[13px] text-slate-500">yaklaşık {money(q.price * tryRate, 'TRY', { decimals: q.price * tryRate < 10 ? 2 : 0 })}</span> : <span className="mt-1 block h-5" />}

      <span className="mt-3 block">
        {spark ? <Sparkline values={spark} height={40} live={q.is_live} tone={d === 'down' ? 'down' : 'up'} /> : (
          <span className="flex h-10 items-center text-[12px] text-slate-400">Grafik canlı bağlantıyla görünür</span>
        )}
      </span>

      <span className="mt-2 block text-[13px] text-slate-600">
        {d === 'flat' ? 'Dünden bu yana değişmedi' : <>Dünden bu yana <SignedMoney value={changeAmount} currency={q.currency} decimals={q.asset_type === 'FUND' ? 6 : Math.abs(changeAmount) < 1 ? 4 : 2} className="font-semibold" /> {d === 'up' ? 'arttı' : 'azaldı'}</>}
      </span>

      <span className="mt-auto flex w-full items-center justify-between gap-2 pt-3 text-[12px] text-slate-400">
        <span className="transition group-hover:text-accent">Grafiği aç</span>
        <LiveDot live={q.is_live} label={q.is_live ? timeAgo(q.updated_at) : q.source === 'OFFLINE_REFERENCE' ? 'Son bilinen fiyat' : timeAgo(q.updated_at)} />
      </span>
    </button>
  );
}

function SpotStar({ q, kind, onOpen }) {
  const spark = useSpark(q.symbol);
  const isUp = kind === 'up';
  return (
    <button type="button" onClick={() => onOpen(q.symbol)}
      className="group relative flex flex-col overflow-hidden rounded-2xl bg-white/[0.06] p-5 text-left ring-1 ring-white/10 transition hover:bg-white/[0.1]">
      <span className={`text-[13px] font-medium ${isUp ? 'text-emerald-300' : 'text-red-300'}`}>{isUp ? 'Günün en çok yükseleni' : 'Günün en çok düşeni'}</span>
      <span className="mt-1 text-[22px] font-semibold">{friendlyName(q)}</span>
      <span className={`num mt-2 text-[44px] font-semibold leading-none ${isUp ? 'text-emerald-300' : 'text-red-300'}`}>
        {isUp ? '▲' : '▼'} %{Math.abs(q.change_24h).toLocaleString('tr-TR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
      </span>
      <span className="num mt-2 text-[15px] text-brand-100">{price(q.price, q.currency, q.asset_type)}</span>
      <span className="mt-3 block opacity-90">{spark && <Sparkline values={spark} height={44} tone={kind} live={q.is_live} strokeWidth={2.2} />}</span>
    </button>
  );
}

/** Günün en çok yükseleni ve en çok düşeni — koyu, dikkat çeken üst bölüm */
function Spotlight({ tickers, onOpen, live, lastUpdate }) {
  const sorted = [...tickers].sort((a, b) => b.change_24h - a.change_24h);
  const best = sorted[0], worst = sorted[sorted.length - 1];
  const up = tickers.filter((q) => direction(q.change_24h) === 'up').length;
  const down = tickers.filter((q) => direction(q.change_24h) === 'down').length;
  return (
    <section className="on-dark mb-8 overflow-hidden rounded-[22px] bg-brand-800 text-white grid-texture">
      <div className="grid gap-4 p-5 sm:p-7 lg:grid-cols-[1fr_1.3fr_1.3fr]">
        <div className="flex flex-col justify-between gap-6">
          <div>
            <p className="text-[15px] text-brand-100">Son 24 saatte piyasalar</p>
            <div className="mt-3 flex items-end gap-6">
              <p><span className="num block text-[52px] font-semibold leading-none text-emerald-300">{up}</span><span className="text-[14px] text-brand-100">fiyat yükseldi</span></p>
              <p><span className="num block text-[52px] font-semibold leading-none text-red-300">{down}</span><span className="text-[14px] text-brand-100">fiyat düştü</span></p>
            </div>
            {/* Yükselen / düşen oranı */}
            <div className="mt-4 flex h-2 overflow-hidden rounded-full bg-white/10" aria-hidden="true">
              <div className="bg-emerald-400" style={{ width: `${(up / (tickers.length || 1)) * 100}%`, transition: 'width 1s' }} />
              <div className="ml-auto bg-red-400" style={{ width: `${(down / (tickers.length || 1)) * 100}%`, transition: 'width 1s' }} />
            </div>
          </div>
          <div className="text-[13px] text-brand-100 [&_span]:text-brand-100">
            <LiveDot live={live} label={live ? `Canlı, ${lastUpdate ? timeAgo(lastUpdate) : 'şimdi'} güncellendi` : 'Canlı bağlantı yok, son bilinen fiyatlar'} />
          </div>
        </div>
        {best && <SpotStar q={best} kind="up" onOpen={onOpen} />}
        {worst && worst !== best && <SpotStar q={worst} kind="down" onOpen={onOpen} />}
      </div>
    </section>
  );
}

function SymbolLookup() {
  const market = useMarket();
  const [symbol, setSymbol] = useState('');
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const lookup = async (e) => {
    e.preventDefault();
    if (!symbol.trim()) return;
    setLoading(true);
    setError('');
    try {
      const res = await api.get('/market/quote', { params: { symbol: symbol.trim() } });
      setResult(res.data);
    } catch (err) {
      setResult(null);
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <Card title="Sembol sorgula">
      <form onSubmit={lookup} className="flex gap-2">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <Input className="pl-9" value={symbol} onChange={(e) => setSymbol(e.target.value)} placeholder="Örn. GOOGL, KCHOL.IS, SOL" aria-label="Sembol" />
        </div>
        <button className="rounded-lg bg-brand-600 px-4 text-sm font-medium text-white hover:bg-brand-700 disabled:opacity-60" disabled={loading}>
          {loading ? '…' : 'Sorgula'}
        </button>
      </form>
      <p className="mt-2 text-xs text-slate-500">BIST hisseleri için sonuna <b>.IS</b> ekleyin (ör. KCHOL.IS). Döviz için USDTRY=X biçimini kullanın.</p>
      {error && <p className="mt-3 text-sm text-red-600">{error}</p>}
      {result && (
        <div className="mt-4 rounded-lg border border-slate-200 p-4">
          <div className="flex items-start justify-between gap-2">
            <div>
              <p className="font-semibold text-slate-900">{result.name}</p>
              <p className="text-xs text-slate-500">{result.symbol}, {LABELS.assetType[result.asset_type] || result.asset_type}, kaynak: {LABELS.source[result.source] || result.source}</p>
            </div>
            <LiveDot live={result.is_live} />
          </div>
          <p className="num mt-2 text-2xl font-bold">{price(result.price, result.currency, result.asset_type)}</p>
          <p className="mt-1 flex items-center gap-2 text-sm"><TrendPill value={result.change_24h} /> <span className="text-slate-500">son 24 saatte</span></p>
          <button type="button" onClick={() => market.openDetail(result.symbol)} className="link mt-3 text-sm font-medium">Grafiği ve "Ne olurdu?" hesabını aç</button>
        </div>
      )}
    </Card>
  );
}

function Converter({ tickers }) {
  const [amount, setAmount] = useState('100');
  const [from, setFrom] = useState('USD');
  const [to, setTo] = useState('TRY');
  const [result, setResult] = useState(null);

  useEffect(() => {
    const value = Number(amount);
    if (!value || value <= 0) { setResult(null); return undefined; }
    const id = setTimeout(async () => {
      try {
        const res = await api.get('/market/convert', { params: { amount: value, from_currency: from, to_currency: to } });
        setResult(res.data);
      } catch {
        setResult(null);
      }
    }, 300);
    return () => clearTimeout(id);
  }, [amount, from, to, tickers]);

  return (
    <Card title="Döviz çevirici">
      <div className="grid grid-cols-[1fr_auto] gap-2">
        <Field label="Tutar"><Input type="number" min="0" step="any" value={amount} onChange={(e) => setAmount(e.target.value)} /></Field>
        <Field label="Birim">
          <Select value={from} onChange={(e) => setFrom(e.target.value)}>{['USD', 'EUR', 'GBP', 'TRY'].map((c) => <option key={c}>{c}</option>)}</Select>
        </Field>
      </div>
      <div className="my-3 flex items-center gap-2 text-slate-400">
        <div className="h-px flex-1 bg-slate-200" />
        <button type="button" onClick={() => { setFrom(to); setTo(from); }} className="rounded-full border border-slate-200 p-1.5 hover:bg-slate-50" aria-label="Yer değiştir">
          <ArrowRightLeft className="h-4 w-4" />
        </button>
        <div className="h-px flex-1 bg-slate-200" />
      </div>
      <div className="grid grid-cols-[1fr_auto] items-end gap-2">
        <div className="rounded-lg bg-slate-50 px-3 py-2">
          <p className="text-xs text-slate-500">Sonuç</p>
          <p className="num text-lg font-bold text-slate-900">{result ? money(result.result, to) : '—'}</p>
        </div>
        <Select value={to} onChange={(e) => setTo(e.target.value)} aria-label="Hedef birim">{['TRY', 'USD', 'EUR', 'GBP'].map((c) => <option key={c}>{c}</option>)}</Select>
      </div>
      {result && <p className="mt-2 text-xs text-slate-500">1 {from} = {price(result.rate, to, 'FOREX')}</p>}
    </Card>
  );
}

export default function Market() {
  const m = useMarket();
  const tickers = m.tickers;
  const [status, setStatus] = useState(null);
  useEffect(() => { api.get('/market/status').then((r) => setStatus(r.data)).catch(() => {}); }, [m.lastUpdate]);
  const rates = Object.fromEntries(Object.entries(TRY_RATE).map(([c, sym]) => [c, m.bySymbol[sym]?.price]).filter(([, v]) => v));

  return (
    <>
      <PageHeader
        title="Piyasa"
        description="Döviz, altın, hisse ve kripto paraların canlı fiyatları. Yeşil ve ▲ yükseleni, kırmızı ve ▼ düşeni gösterir. Bir fiyata tıklayınca grafiği açılır."
      />

      {status && (status.sources.BINANCE === 'down' || status.sources.YAHOO_FINANCE === 'down') && (
        <div className="mb-4 rounded-lg border border-saffron-200 bg-saffron-50 px-4 py-3 text-sm text-saffron-800">
          Bazı veri kaynaklarına şu an ulaşılamıyor ({Object.entries(status.sources).filter(([, v]) => v === 'down').map(([k]) => LABELS.source[k]).join(', ')}).
          Son bilinen fiyatlar gösteriliyor; bağlantı gelince otomatik güncellenecek.
        </div>
      )}

      {m.loading ? <Spinner /> : m.error ? <ErrorBox message={m.error} onRetry={m.reload} /> : !tickers.length ? (
        <Card><EmptyState title="Fiyat verisi henüz yok" description="Sunucu ilk fiyatları çekiyor, birkaç saniye içinde görünecek." /></Card>
      ) : (
        <>
          <Spotlight tickers={tickers} onOpen={m.openDetail} live={m.live} lastUpdate={m.lastUpdate} />
          <div className="space-y-9">
            {GROUPS.map(({ type, title, hint }) => {
              const rows = tickers.filter((q) => q.asset_type === type);
              if (!rows.length) return null;
              return (
                <section key={type} aria-labelledby={`grp-${type}`}>
                  <h2 id={`grp-${type}`} className="text-[19px] font-semibold text-slate-900">{title}</h2>
                  <p className="mb-3 text-sm text-slate-500">{hint}</p>
                  <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
                    {rows.map((q) => <QuoteTile key={q.symbol} q={q} rates={rates} onOpen={m.openDetail} />)}
                  </div>
                </section>
              );
            })}
          </div>
        </>
      )}

      <div className="mt-10"><WhatIfRace /></div>

      <div className="mt-8 grid gap-6 lg:grid-cols-2">
        <Converter tickers={tickers} />
        <SymbolLookup />
      </div>
    </>
  );
}
