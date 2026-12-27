import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import api, { errorMessage } from '../api/client';
import {
  Button, Card, ConfirmDialog, EmptyState, ErrorBox, Field, FormError, Input, LiveDot, Modal, PageHeader,
  Select, Spinner,
} from '../components/ui';
import SymbolPicker from '../components/SymbolPicker';
import { KIND, SignedMoney, TrendPill, direction, friendlyName, gainWord, trendText } from '../components/invest';
import { AnimatedNumber, Sparkline, fireConfetti } from '../components/motion';
import Treemap from '../components/Treemap';
import { useMarket, useSpark } from '../context/MarketContext';
import { useToast } from '../context/ToastContext';
import useApi from '../hooks/useApi';
import useForm from '../hooks/useForm';
import { LABELS, money, number, price, timeAgo } from '../utils/format';

const QUICK = ['GRAMALTIN', 'CEYREKALTIN', 'USDTRY=X', 'THYAO.IS', 'AAPL', 'BTC', 'ZBJ'];
const FX = { USD: 'USDTRY=X', EUR: 'EURTRY=X', GBP: 'GBPTRY=X' };
// Hisse ve fon payı tam adet alınır/satılır; altın, döviz, kripto küsuratlı olabilir (backend ile aynı kural)
const WHOLE = new Set(['STOCK', 'FUND']);

/** 1 birim yabancı para kaç TL? (TL için 1) */
function useTryRate(currency) {
  const market = useMarket();
  if (!currency || currency === 'TRY') return 1;
  return Number(market?.bySymbol?.[FX[currency]]?.price || 0);
}

/** TL tutarından adet: hisse/fonda aşağı yuvarlanır */
function qtyForTry(amountTry, unitPrice, rate, assetType) {
  const unitTry = unitPrice * rate;
  if (!amountTry || !unitTry) return 0;
  const raw = amountTry / unitTry;
  return WHOLE.has(assetType) ? Math.floor(raw + 1e-9) : Math.round(raw * 1e8) / 1e8;
}

/** "Adet ile" / "TL tutarı ile" seçimi */
function ModeSwitch({ value, onChange }) {
  return (
    <div role="radiogroup" aria-label="Nasıl gireceksiniz?" className="inline-flex rounded-xl bg-slate-100 p-1">
      {[['try', 'TL tutarı ile'], ['qty', 'Adet ile']].map(([id, label]) => (
        <button key={id} type="button" role="radio" aria-checked={value === id} onClick={() => onChange(id)}
          className={`rounded-lg px-3.5 py-1.5 text-[13px] font-semibold transition ${value === id ? 'bg-surface text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-900'}`}>
          {label}
        </button>
      ))}
    </div>
  );
}

function useQuote(symbol) {
  const [quote, setQuote] = useState(null);
  const [status, setStatus] = useState('idle');
  useEffect(() => {
    const s = symbol.trim();
    if (!s) { setQuote(null); setStatus('idle'); return undefined; }
    setStatus('loading');
    const id = setTimeout(async () => {
      try {
        const res = await api.get('/market/quote', { params: { symbol: s } });
        setQuote(res.data);
        setStatus('ok');
      } catch (err) {
        setQuote(null);
        setStatus(err.response?.status === 503 ? 'down' : 'notfound');
      }
    }, 600);
    return () => clearTimeout(id);
  }, [symbol]);
  return { quote, status };
}

function BuyForm({ open, onClose, portfolioId, accounts, onSaved, initialSymbol = '' }) {
  const toast = useToast();
  const form = useForm({ symbol: '', quantity: '', amount_try: '', unit_price: '', account_id: '' });
  const [mode, setMode] = useState('try');
  const { quote, status } = useQuote(form.values.symbol);
  const rate = useTryRate(quote?.currency);

  useEffect(() => {
    if (open) { form.reset({ symbol: initialSymbol, quantity: '', amount_try: '', unit_price: '', account_id: '' }); setMode('try'); }
  }, [open]); // eslint-disable-line react-hooks/exhaustive-deps

  const matching = accounts.filter((a) => quote && a.currency === quote.currency);
  const unit = Number(form.values.unit_price || quote?.price || 0);
  const qty = mode === 'try'
    ? qtyForTry(Number(form.values.amount_try || 0), unit, rate, quote?.asset_type)
    : Number(form.values.quantity || 0);
  const totalCost = unit * qty;
  const tooSmall = mode === 'try' && Number(form.values.amount_try) > 0 && quote && qty === 0;

  const save = (e) => {
    e.preventDefault();
    form.submit((v) => api.post('/assets', {
      portfolio_id: portfolioId,
      symbol: v.symbol.trim(),
      quantity: mode === 'qty' ? Number(v.quantity) : null,
      amount_try: mode === 'try' ? Number(v.amount_try) : null,
      unit_price: v.unit_price ? Number(v.unit_price) : null,
      account_id: v.account_id ? Number(v.account_id) : null,
    }), {
      onSuccess: (res) => {
        toast.success(res.data.detail);
        onSaved();
        onClose();
      },
    });
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Varlık al"
      footer={<><Button variant="secondary" onClick={onClose}>Vazgeç</Button><Button type="submit" form="buy-form" loading={form.submitting} disabled={status !== 'ok' || tooSmall}>Satın al</Button></>}
    >
      <FormError message={form.formError} />
      <form id="buy-form" onSubmit={save} className="space-y-4">
        <Field label="Ne almak istiyorsunuz?" error={form.errors.symbol} hint="Ad da yazabilirsiniz: dolar, altın, bitcoin, THY, apple; ya da kod: THYAO.IS, AAPL, BTC">
          <SymbolPicker value={form.values.symbol} onChange={(v) => form.setValues((x) => ({ ...x, symbol: v, account_id: '' }))} autoFocus />
        </Field>
        <div className="flex flex-wrap gap-1.5">
          {QUICK.map((s) => (
            <button key={s} type="button" className="rounded-full border border-slate-200 px-2.5 py-1 text-xs text-slate-600 hover:bg-slate-50"
              onClick={() => form.setValues((v) => ({ ...v, symbol: s, account_id: '' }))}>{s}</button>
          ))}
        </div>
        <div className="min-h-[52px] rounded-lg bg-slate-50 px-3 py-2 text-sm">
          {status === 'loading' && <span className="text-slate-500">Fiyat aranıyor…</span>}
          {status === 'notfound' && <span className="text-red-600">Bulunamadı. Yazarken açılan listeden seçin ya da kodu yazın (ör. THYAO.IS, AAPL, BTC, USDTRY=X).</span>}
          {status === 'down' && <span className="text-saffron-800">Fiyat kaynağına şu an ulaşılamıyor. İnternet bağlantısını kontrol edip tekrar deneyin.</span>}
          {status === 'idle' && <span className="text-slate-400">Sembol yazınca güncel fiyat burada görünür.</span>}
          {status === 'ok' && quote && (
            <div className="flex items-center justify-between gap-2">
              <div>
                <p className="font-medium text-slate-800">{friendlyName(quote)} <span className="text-slate-400">({quote.symbol})</span></p>
                <LiveDot live={quote.is_live} label={`${LABELS.source[quote.source] || quote.source}, ${timeAgo(quote.updated_at)}`} />
              </div>
              <div className="text-right">
                <p className="num font-semibold">{price(quote.price, quote.currency, quote.asset_type)}</p>
                <TrendPill value={quote.change_24h} size="sm" suffix=" bugün" />
              </div>
            </div>
          )}
        </div>
        <ModeSwitch value={mode} onChange={setMode} />
        <div className="grid gap-4 sm:grid-cols-2">
          {mode === 'try' ? (
            <Field label="Kaç TL'lik almak istiyorsunuz?" error={form.errors.amount_try}
              hint={quote && WHOLE.has(quote.asset_type) ? 'Hisse ve fon payı tam adet alınır; artan küsurat harcanmaz.' : 'Adet sizin yerinize hesaplanır.'}>
              <Input type="number" step="any" min="0" value={form.values.amount_try} onChange={form.set('amount_try')} placeholder="ör. 10000" error={form.errors.amount_try} />
            </Field>
          ) : (
            <Field label="Kaç adet?" error={form.errors.quantity}>
              <Input type="number" step="any" min="0" value={form.values.quantity} onChange={form.set('quantity')} error={form.errors.quantity} />
            </Field>
          )}
          <Field label={`Birim fiyat${quote ? ` (${quote.currency})` : ''}`} error={form.errors.unit_price} hint="Boş bırakılırsa güncel fiyat kullanılır">
            <Input type="number" step="any" min="0" value={form.values.unit_price} onChange={form.set('unit_price')} placeholder={quote ? String(quote.price) : ''} error={form.errors.unit_price} />
          </Field>
        </div>
        <Field label="Ödeme hesabı (isteğe bağlı)" hint={quote ? `Seçerseniz tutar bu hesaptan düşülür. Yalnızca ${quote.currency} hesapları listelenir.` : 'Önce sembol seçin.'}>
          <Select value={form.values.account_id} onChange={form.set('account_id')} disabled={!quote}>
            <option value="">Hesaptan düşme</option>
            {matching.map((a) => <option key={a.id} value={a.id}>{a.name} ({money(a.balance, a.currency)})</option>)}
          </Select>
        </Field>
        {tooSmall && <p className="text-sm text-red-600">Bu tutar 1 adete yetmiyor. 1 adet yaklaşık {money(unit * rate, 'TRY')}.</p>}
        {totalCost > 0 && quote && (
          <p className="rounded-lg bg-accent-soft px-3 py-2 text-sm text-slate-700">
            {mode === 'try' && <><b className="num">{number(qty, 8)}</b> adet alınır. </>}
            Toplam tutar: <b className="num">{money(totalCost, quote.currency)}</b>
            {quote.currency !== 'TRY' && rate > 0 && <> (yaklaşık <b className="num">{money(totalCost * rate, 'TRY')}</b>)</>}
          </p>
        )}
      </form>
    </Modal>
  );
}

function SellForm({ asset, onClose, accounts, onSaved }) {
  const toast = useToast();
  const form = useForm({ quantity: '', amount_try: '', unit_price: '', account_id: '' });
  const [mode, setMode] = useState('try');
  const rate = useTryRate(asset?.currency);

  useEffect(() => {
    if (asset) { form.reset({ quantity: String(asset.quantity), amount_try: '', unit_price: '', account_id: '' }); setMode('try'); }
  }, [asset]); // eslint-disable-line react-hooks/exhaustive-deps

  const unit = Number(form.values.unit_price || asset?.current_price || 0);
  const holdingTry = asset ? asset.quantity * unit * rate : 0;
  const amountTry = Number(form.values.amount_try || 0);
  const sellsAll = mode === 'try' && holdingTry > 0 && amountTry >= holdingTry * 0.995 && amountTry <= holdingTry * 1.005;
  const qty = mode === 'try'
    ? (sellsAll ? asset.quantity : qtyForTry(amountTry, unit, rate, asset?.asset_type))
    : Number(form.values.quantity || 0);
  const overHolding = asset && qty > asset.quantity + 1e-9;
  const estimatedPnl = asset ? (unit - asset.average_buy_price) * qty : 0;

  const save = (e) => {
    e.preventDefault();
    form.submit((v) => api.post(`/assets/${asset.id}/sell`, {
      quantity: mode === 'qty' ? Number(v.quantity) : null,
      amount_try: mode === 'try' ? Number(v.amount_try) : null,
      unit_price: v.unit_price ? Number(v.unit_price) : null,
      account_id: v.account_id ? Number(v.account_id) : null,
    }), {
      onSuccess: (res) => {
        const pnl = res.data.realized_pnl;
        toast.success(`${res.data.detail} Gerçekleşen kâr/zarar: ${money(pnl, asset.currency)}`);
        if (pnl > 0) fireConfetti();
        onSaved();
        onClose();
      },
    });
  };

  return (
    <Modal
      open={Boolean(asset)}
      onClose={onClose}
      title={`${asset?.name} sat`}
      footer={<><Button variant="secondary" onClick={onClose}>Vazgeç</Button><Button type="submit" form="sell-form" loading={form.submitting} disabled={overHolding || qty <= 0}>Sat</Button></>}
    >
      <FormError message={form.formError} />
      {asset && (
        <form id="sell-form" onSubmit={save} className="space-y-4">
          <p className="rounded-lg bg-slate-50 px-3 py-2 text-sm text-slate-600">
            Elinizde <b>{number(asset.quantity, 8)}</b> adet var. Ortalama maliyet <b>{price(asset.average_buy_price, asset.currency, asset.asset_type)}</b>, güncel fiyat <b>{price(asset.current_price, asset.currency, asset.asset_type)}</b>
          </p>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <ModeSwitch value={mode} onChange={setMode} />
            <button type="button" className="text-[13px] font-semibold text-accent hover:underline"
              onClick={() => { setMode('qty'); form.setValues((v) => ({ ...v, quantity: String(asset.quantity) })); }}>
              Tümünü sat
            </button>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            {mode === 'try' ? (
              <Field label="Kaç TL'lik satmak istiyorsunuz?" error={form.errors.amount_try}
                hint={`Elinizdekinin bugünkü değeri yaklaşık ${money(holdingTry, 'TRY')}`}>
                <Input type="number" step="any" min="0" value={form.values.amount_try} onChange={form.set('amount_try')} placeholder="ör. 2500" error={form.errors.amount_try} />
              </Field>
            ) : (
              <Field label="Kaç adet satılacak?" error={form.errors.quantity}>
                <Input type="number" step="any" min="0" value={form.values.quantity} onChange={form.set('quantity')} error={form.errors.quantity} />
              </Field>
            )}
            <Field label={`Satış fiyatı (${asset.currency})`} error={form.errors.unit_price} hint="Boş bırakılırsa güncel fiyat">
              <Input type="number" step="any" min="0" value={form.values.unit_price} onChange={form.set('unit_price')} placeholder={String(asset.current_price)} error={form.errors.unit_price} />
            </Field>
          </div>
          <Field label="Tutarın yatırılacağı hesap (isteğe bağlı)">
            <Select value={form.values.account_id} onChange={form.set('account_id')}>
              <option value="">Hesaba yatırma</option>
              {accounts.filter((a) => a.currency === asset.currency).map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
            </Select>
          </Field>
          {overHolding && <p className="text-sm text-red-600">Bu tutar elinizdekinden fazla. En fazla yaklaşık {money(holdingTry, 'TRY')} satabilirsiniz.</p>}
          {mode === 'try' && amountTry > 0 && qty === 0 && <p className="text-sm text-red-600">Bu tutar 1 adete yetmiyor.</p>}
          {qty > 0 && !overHolding && (
            <p className="rounded-lg bg-accent-soft px-3 py-2 text-sm text-slate-700">
              {mode === 'try' && <><b className="num">{number(qty, 8)}</b> adet satılır{sellsAll ? ' (tamamı)' : ''}, tutar <b className="num">{money(qty * unit * rate, 'TRY')}</b>. </>}
              Bu satışta tahmini {estimatedPnl >= 0 ? 'kazancınız' : 'kaybınız'}: <b><SignedMoney value={estimatedPnl} currency={asset.currency} /></b>
            </p>
          )}
        </form>
      )}
    </Modal>
  );
}

function PortfolioForm({ open, onClose, portfolio, onSaved }) {
  const toast = useToast();
  const form = useForm({ name: '', description: '' });
  useEffect(() => {
    if (open) form.reset(portfolio ? { name: portfolio.name, description: portfolio.description || '' } : { name: '', description: '' });
  }, [open, portfolio]); // eslint-disable-line react-hooks/exhaustive-deps
  const save = (e) => {
    e.preventDefault();
    form.submit((v) => {
      const body = { name: v.name, description: v.description || null };
      return portfolio ? api.patch(`/portfolios/${portfolio.id}`, body) : api.post('/portfolios', body);
    }, {
      onSuccess: (res) => {
        toast.success(portfolio ? 'Portföy güncellendi.' : 'Portföy oluşturuldu.');
        onSaved(res.data.id);
        onClose();
      },
    });
  };
  return (
    <Modal
      open={open}
      onClose={onClose}
      title={portfolio ? 'Portföyü düzenle' : 'Yeni portföy'}
      size="sm"
      footer={<><Button variant="secondary" onClick={onClose}>Vazgeç</Button><Button type="submit" form="pf-form" loading={form.submitting}>Kaydet</Button></>}
    >
      <FormError message={form.formError} />
      <form id="pf-form" onSubmit={save} className="space-y-4">
        <Field label="Portföy adı" error={form.errors.name}><Input value={form.values.name} onChange={form.set('name')} error={form.errors.name} /></Field>
        <Field label="Açıklama (isteğe bağlı)"><Input value={form.values.description} onChange={form.set('description')} /></Field>
      </form>
    </Modal>
  );
}

/** Sayfanın en üstü: "ne kadar yatırdım, bugün ne ediyor, ne kazandım" tek bakışta */
function Summary({ cost, value, pnl }) {
  const pct = cost ? (pnl / cost) * 100 : 0;
  const d = direction(pnl);
  const max = Math.max(cost, value) || 1;
  const panel = d === 'up' ? 'bg-emerald-50 ring-emerald-200' : d === 'down' ? 'bg-red-50 ring-red-200' : 'bg-slate-100 ring-slate-200';
  return (
    <section className="card mb-6 p-5 sm:p-6">
      <div className="grid gap-4 md:grid-cols-[1fr_1fr_1.2fr] md:items-stretch">
        <div className="rounded-xl bg-slate-50 p-4">
          <p className="text-sm text-slate-600">Yatırdığınız para</p>
          <p className="num mt-1 text-[28px] font-semibold text-slate-900"><AnimatedNumber value={cost} countUp format={(v) => money(v, 'TRY', { decimals: 0 })} /></p>
          <p className="mt-1 text-[13px] text-slate-500">Alırken ödediğiniz toplam tutar</p>
        </div>
        <div className="rounded-xl bg-slate-50 p-4">
          <p className="text-sm text-slate-600">Bugünkü değeri</p>
          <p className="num mt-1 text-[28px] font-semibold text-slate-900"><AnimatedNumber value={value} countUp flash format={(v) => money(v, 'TRY', { decimals: 0 })} /></p>
          <p className="mt-1 text-[13px] text-slate-500">Şimdi satsanız eline geçecek yaklaşık tutar</p>
        </div>
        <div className={`rounded-xl p-4 ring-1 ring-inset ${panel}`}>
          <p className={`text-sm font-medium ${trendText(pnl)}`}>Toplam {gainWord(pnl).toLocaleLowerCase('tr-TR')}</p>
          <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1">
            <span className={`num text-[32px] font-semibold leading-tight ${trendText(pnl)}`}>
              <AnimatedNumber value={pnl} countUp flash format={(v) => `${v > 0.5 ? '+' : v < -0.5 ? '−' : ''}${money(Math.abs(v), 'TRY', { decimals: 0 })}`} />
            </span>
            <TrendPill value={pct} size="lg" />
          </div>
          <p className="mt-1 text-[13px] text-slate-600">
            {d === 'up' ? 'Yatırımlarınız değer kazandı.' : d === 'down' ? 'Yatırımlarınız şu an alış fiyatının altında.' : 'Henüz kazanç ya da kayıp yok.'}
          </p>
        </div>
      </div>

      {cost > 0 && (
        <div className="mt-5" aria-hidden="true">
          <div className="flex h-3 overflow-hidden rounded-full bg-slate-100">
            <div className="bg-slate-400 origin-left [animation:grow-x_1s_cubic-bezier(.2,.8,.2,1)_both]" style={{ width: `${(Math.min(cost, value) / max) * 100}%` }} />
            {d === 'up' && <div className="bg-emerald-500 origin-left [animation:grow-x_1s_.6s_cubic-bezier(.2,.8,.2,1)_both]" style={{ width: `${(pnl / max) * 100}%` }} />}
            {d === 'down' && <div className="bg-red-400 opacity-70 origin-left [animation:grow-x_1s_.6s_cubic-bezier(.2,.8,.2,1)_both]" style={{ width: `${(-pnl / max) * 100}%` }} />}
          </div>
          <div className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-[13px] text-slate-600">
            <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm bg-slate-400" />{d === 'down' ? 'Kalan değer' : 'Yatırdığınız'}</span>
            {d === 'up' && <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm bg-emerald-500" />Kazanç</span>}
            {d === 'down' && <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm bg-red-400" />Kayıp</span>}
          </div>
        </div>
      )}
    </section>
  );
}

/** Tek varlık: büyük ve net üç sayı (yatırılan, bugünkü değer, kazanç/kayıp) + fiyat bilgisi */
function AssetCard({ a, onSell, onOpen }) {
  const spark = useSpark(a.symbol);
  const costTry = a.current_value_in_base - a.pnl_in_base;
  const d = direction(a.pnl_in_base);
  const edge = d === 'up' ? 'border-l-emerald-500' : d === 'down' ? 'border-l-red-500' : 'border-l-slate-300';
  return (
    <article className={`rounded-panel border border-l-4 border-slate-200 bg-surface p-4 sm:p-5 ${edge}`}>
      <header className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="truncate text-[17px] font-semibold text-slate-900">
            <button type="button" onClick={() => onOpen(a.symbol)} className="hover:text-accent hover:underline" title="Grafiği aç">{a.name}</button>
          </h3>
          <p className="mt-0.5 text-[13px] text-slate-500">
            {KIND[a.asset_type]}, elinizde <b className="num font-semibold text-slate-700">{number(a.quantity, 6)}</b> adet
          </p>
        </div>
        <TrendPill value={a.pnl_percentage} size="lg" />
      </header>

      <dl className="mt-4 grid grid-cols-3 gap-2 sm:gap-4">
        <div>
          <dt className="text-[12px] text-slate-500 sm:text-[13px]">Yatırdığınız</dt>
          <dd className="num mt-0.5 text-[15px] font-semibold text-slate-800 sm:text-[18px]">{money(costTry, 'TRY', { decimals: 0 })}</dd>
        </div>
        <div>
          <dt className="text-[12px] text-slate-500 sm:text-[13px]">Bugünkü değeri</dt>
          <dd className="num mt-0.5 text-[15px] font-semibold text-slate-900 sm:text-[18px]">{money(a.current_value_in_base, 'TRY', { decimals: 0 })}</dd>
        </div>
        <div>
          <dt className={`text-[12px] sm:text-[13px] ${trendText(a.pnl_in_base)}`}>{gainWord(a.pnl_in_base)}</dt>
          <dd className="mt-0.5"><SignedMoney value={a.pnl_in_base} decimals={0} className="text-[15px] font-semibold sm:text-[18px]" /></dd>
        </div>
      </dl>

      {spark && <div className="mt-3"><Sparkline values={spark} height={32} live={a.price_source !== 'COST'} tone={direction(a.change_24h) === 'down' ? 'down' : 'up'} /></div>}

      <footer className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-3">
        <div className="text-[13px] leading-6 text-slate-600">
          <p>
            1 adet alış fiyatınız <b className="num font-semibold text-slate-800">{price(a.average_buy_price, a.currency, a.asset_type)}</b>,
            bugün <b className={`num font-semibold ${trendText(a.current_price - a.average_buy_price)}`}>{price(a.current_price, a.currency, a.asset_type)}</b>
          </p>
          <p className="flex items-center gap-1.5">
            {a.asset_type === 'FUND' ? 'Bir önceki güne göre' : 'Son 24 saatte'} <TrendPill value={a.change_24h} size="sm" />
            {a.price_source === 'COST' && <span className="text-saffron-600">Güncel fiyat alınamadı, alış fiyatı gösteriliyor</span>}
          </p>
        </div>
        <Button size="sm" variant="secondary" onClick={() => onSell(a)}>Sat</Button>
      </footer>
    </article>
  );
}

export default function Investments() {
  const toast = useToast();
  const market = useMarket();
  const [searchParams, setSearchParams] = useSearchParams();
  const [buySymbol, setBuySymbol] = useState('');
  const list = useApi('/portfolios');
  const portfolios = list.data || [];
  const [selected, setSelected] = useState(null);
  const activeId = selected && portfolios.some((p) => p.id === selected) ? selected : portfolios[0]?.id;
  // Seçili portföy her dakika canlı fiyatlarla yenilenir (sekme gizliyken durur)
  const detail = useApi(activeId ? `/portfolios/${activeId}` : null, { pollMs: 60000 });
  const accounts = (useApi('/accounts').data || []).filter((a) => !a.is_archived);

  const [buyOpen, setBuyOpen] = useState(false);
  const [selling, setSelling] = useState(null);
  const [pfForm, setPfForm] = useState({ open: false, portfolio: null });
  const [deletingPf, setDeletingPf] = useState(null);
  const [busy, setBusy] = useState(false);

  // Detay panelinden / komut paletinden "?al=SEMBOL" ile gelinirse satın alma formu hazır açılır
  useEffect(() => {
    const al = searchParams.get('al');
    if (al && activeId) {
      setBuySymbol(al === '1' ? '' : al);
      setBuyOpen(true);
      setSearchParams({}, { replace: true });
    }
  }, [searchParams, activeId, setSearchParams]);

  const refresh = () => { list.reload({ silent: true }); detail.reload({ silent: true }); };
  const p = detail.data;
  const totalValue = portfolios.reduce((s, x) => s + x.total_value, 0);
  const totalPnl = portfolios.reduce((s, x) => s + x.total_pnl, 0);
  const totalCost = portfolios.reduce((s, x) => s + x.total_cost, 0);

  const deletePortfolio = async () => {
    setBusy(true);
    try {
      await api.delete(`/portfolios/${deletingPf.id}`, { params: deletingPf.asset_count ? { force: true } : {} });
      toast.success('Portföy silindi.');
      setSelected(null);
      list.reload();
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setBusy(false);
      setDeletingPf(null);
    }
  };

  return (
    <>
      <PageHeader
        title="Yatırımlar"
        description="Ne kadar yatırdığınızı, bugün ne ettiğini ve ne kadar kazandığınızı ya da kaybettiğinizi görün. Fiyatlar gerçek piyasadan gelir."
        actions={
          <>
            <Button variant="secondary" onClick={() => setPfForm({ open: true, portfolio: null })}>Yeni portföy</Button>
            <Button onClick={() => { setBuySymbol(''); setBuyOpen(true); }} disabled={!activeId}>Varlık al</Button>
          </>
        }
      />

      {portfolios.length > 0 && <Summary cost={totalCost} value={totalValue} pnl={totalPnl} />}

      {list.loading && !list.data ? <Spinner /> : list.error ? <ErrorBox message={list.error} onRetry={list.reload} /> : !portfolios.length ? (
        <Card><EmptyState title="Portföy yok" description="Önce bir portföy oluşturun." /></Card>
      ) : (
        <>
          <div className="mb-4 flex gap-2 overflow-x-auto pb-1">
            {portfolios.map((x) => (
              <button
                key={x.id}
                onClick={() => setSelected(x.id)}
                className={`shrink-0 rounded-lg border px-4 py-2 text-left text-sm transition ${x.id === activeId ? 'border-accent bg-accent-soft' : 'border-slate-200 bg-surface hover:bg-slate-50'}`}
              >
                <p className="font-medium text-slate-800">{x.name}</p>
                <p className="mt-0.5 flex items-center gap-2 text-xs">
                  <span className="num text-slate-600">{money(x.total_value, 'TRY', { decimals: 0 })}</span>
                  <TrendPill value={x.total_pnl_percent} size="sm" />
                </p>
              </button>
            ))}
          </div>

          <Card
            title={p ? p.name : 'Portföy'}
            actions={p && (
              <>
                <Button size="sm" variant="ghost" onClick={() => setPfForm({ open: true, portfolio: p })}>Düzenle</Button>
                <Button size="sm" variant="ghost" className="text-red-600 hover:bg-red-50" onClick={() => setDeletingPf(p)}>Sil</Button>
              </>
            )}
            bodyClass="p-0"
          >
            {detail.loading && !p ? <Spinner /> : detail.error ? <div className="p-4"><ErrorBox message={detail.error} onRetry={detail.reload} /></div> : !p?.assets.length ? (
              <EmptyState title="Bu portföy boş" description="“Varlık al” ile hisse, döviz, altın veya kripto ekleyin." />
            ) : (
              <div className="p-4 sm:p-5">
                {(() => {
                  const cost = p.assets.reduce((t, a) => t + (a.current_value_in_base - a.pnl_in_base), 0);
                  const value = p.assets.reduce((t, a) => t + a.current_value_in_base, 0);
                  return (
                    <p className="mb-4 text-[15px] text-slate-700">
                      Bu portföye <b className="num">{money(cost, 'TRY', { decimals: 0 })}</b> yatırdınız, bugün <b className="num">{money(value, 'TRY', { decimals: 0 })}</b> ediyor:{' '}
                      <SignedMoney value={value - cost} decimals={0} className="font-semibold" /> {direction(value - cost) === 'down' ? 'kayıp' : 'kazanç'}.
                    </p>
                  );
                })()}
                <div className="mb-5">
                  <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
                    <h3 className="text-[15px] font-semibold text-slate-800">Portföy haritası</h3>
                    <p className="text-[12px] text-slate-500">Kutu büyüdükçe o varlıkta daha çok paranız var. Koyu yeşil daha çok kazanç, koyu kırmızı daha çok kayıp demek.</p>
                  </div>
                  <Treemap
                    height={240}
                    items={p.assets.map((a) => ({ id: a.id, symbol: a.symbol, label: a.name, value: a.current_value_in_base, pct: a.pnl_percentage }))}
                    onSelect={(t) => market.openDetail(t.symbol)}
                  />
                </div>
                <div className="grid gap-4 lg:grid-cols-2">
                  {[...p.assets].sort((x, y) => y.current_value_in_base - x.current_value_in_base).map((a) => (
                    <AssetCard key={a.id} a={a} onSell={setSelling} onOpen={market.openDetail} />
                  ))}
                </div>
                <p className="mt-4 text-xs text-slate-500">
                  Tutarlar Türk lirasıdır; dolar bazlı varlıklar güncel kurla çevrilir. Fiyatlar Binance, Yahoo Finance ve TEFAS'tan (fonlar) gelir
                  (Borsa İstanbul ~15 dk gecikmeli) ve sayfa her dakika kendiliğinden güncellenir.
                </p>
              </div>
            )}
          </Card>
        </>
      )}

      <BuyForm open={buyOpen} onClose={() => setBuyOpen(false)} portfolioId={activeId} accounts={accounts} onSaved={refresh} initialSymbol={buySymbol} />
      <SellForm asset={selling} onClose={() => setSelling(null)} accounts={accounts} onSaved={refresh} />
      <PortfolioForm open={pfForm.open} portfolio={pfForm.portfolio} onClose={() => setPfForm({ open: false, portfolio: null })}
        onSaved={(id) => { list.reload(); if (id) setSelected(id); detail.reload({ silent: true }); }} />
      <ConfirmDialog
        open={Boolean(deletingPf)}
        onClose={() => setDeletingPf(null)}
        onConfirm={deletePortfolio}
        loading={busy}
        message={deletingPf?.asset_count
          ? `"${deletingPf.name}" portföyünde ${deletingPf.asset_count} varlık var. Portföy ve içindeki varlıklar silinecek (geçmiş alım/satım kayıtları korunur).`
          : `"${deletingPf?.name}" portföyü silinecek.`}
      />
    </>
  );
}
