import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Trash2 } from 'lucide-react';
import api, { errorMessage } from '../api/client';
import { TrendPill, friendlyName } from '../components/invest';
import SymbolPicker from '../components/SymbolPicker';
import { Badge, Button, Card, ConfirmDialog, EmptyState, ErrorBox, Field, FormError, Input, Modal, PageHeader, Spinner } from '../components/ui';
import { useMarket } from '../context/MarketContext';
import { useToast } from '../context/ToastContext';
import useApi from '../hooks/useApi';
import useForm from '../hooks/useForm';
import { dateTime, price } from '../utils/format';

const QUICK = ['GRAMALTIN', 'USDTRY=X', 'BTCUSDT', 'THYAO.IS', 'AAPL'];
const fx = (a) => (a.symbol.endsWith('=X') ? 'FOREX' : undefined);
const STATUS = { ACTIVE: ['İzleniyor', 'blue'], TRIGGERED: ['Gerçekleşti', 'green'], PAUSED: ['Durduruldu', 'gray'] };

function useQuote(symbol) {
  const [state, setState] = useState({ status: 'idle', quote: null });
  useEffect(() => {
    const s = symbol.trim();
    if (!s) { setState({ status: 'idle', quote: null }); return undefined; }
    setState((x) => ({ ...x, status: 'loading' }));
    const id = setTimeout(async () => {
      try {
        const res = await api.get('/market/quote', { params: { symbol: s } });
        setState({ status: 'ok', quote: res.data });
      } catch (err) {
        setState({ status: err.response?.status === 503 ? 'down' : 'notfound', quote: null, message: errorMessage(err) });
      }
    }, 450);
    return () => clearTimeout(id);
  }, [symbol]);
  return state;
}

function AlertForm({ open, onClose, alert, initialSymbol, onSaved }) {
  const toast = useToast();
  const form = useForm({ symbol: '', condition: 'BELOW', target_price: '', note: '' });
  const { status, quote } = useQuote(alert ? '' : form.values.symbol);
  const current = alert ? alert.current_price : quote?.price;
  const currency = alert ? alert.currency : quote?.currency;

  useEffect(() => {
    if (!open) return;
    form.reset(alert
      ? { symbol: alert.symbol, condition: alert.condition, target_price: String(alert.target_price), note: alert.note || '' }
      : { symbol: initialSymbol || '', condition: 'BELOW', target_price: '', note: '' });
  }, [open, alert]); // eslint-disable-line react-hooks/exhaustive-deps

  const setTarget = (factor) => {
    if (!current) return;
    const v = current * factor;
    form.setValues((x) => ({ ...x, target_price: String(Number(v.toPrecision(v < 10 ? 5 : 6))), condition: factor >= 1 ? 'ABOVE' : 'BELOW' }));
  };

  const save = (e) => {
    e.preventDefault();
    const body = { condition: form.values.condition, target_price: Number(form.values.target_price), note: form.values.note || null };
    form.submit(() => (alert ? api.patch(`/alerts/${alert.id}`, body) : api.post('/alerts', { ...body, symbol: form.values.symbol.trim() })), {
      onSuccess: (res) => {
        toast.success(alert ? 'Alarm güncellendi.' : 'Alarm kuruldu. Fiyat hedefe gelince haber vereceğiz.');
        onSaved(res.data);
        onClose();
      },
    });
  };

  const target = Number(form.values.target_price);
  const diff = current && target ? ((target - current) / current) * 100 : null;

  return (
    <Modal open={open} onClose={onClose} title={alert ? `${alert.name} alarmını düzenle` : 'Yeni fiyat alarmı'}
      footer={<><Button variant="secondary" onClick={onClose}>Vazgeç</Button><Button type="submit" form="alert-form" loading={form.submitting}>{alert ? 'Kaydet' : 'Alarmı kur'}</Button></>}>
      <FormError message={form.formError} />
      <form id="alert-form" onSubmit={save} className="space-y-4">
        {!alert && (
          <>
            <Field label="Neyi izleyelim?" error={form.errors.symbol} hint="Ad da yazabilirsiniz: dolar, euro, altın, bitcoin, THY, apple">
              <SymbolPicker value={form.values.symbol} onChange={(v) => form.setValues((x) => ({ ...x, symbol: v }))} autoFocus={!initialSymbol} />
            </Field>
            <div className="flex flex-wrap gap-1.5">
              {QUICK.map((s) => (
                <button key={s} type="button" onClick={() => form.setValues((v) => ({ ...v, symbol: s }))}
                  className="rounded-full border border-slate-200 px-2.5 py-1 text-xs text-slate-600 hover:bg-slate-50">{s}</button>
              ))}
            </div>
          </>
        )}
        <div className="min-h-[48px] rounded-lg bg-slate-50 px-3 py-2 text-sm">
          {alert ? (
            <p>Güncel fiyat: <b className="num">{price(current, currency)}</b></p>
          ) : status === 'loading' ? <span className="text-slate-500">Fiyat aranıyor…</span>
            : status === 'notfound' ? <span className="text-red-600">Bulunamadı. Yazarken açılan listeden seçin ya da kodu yazın (ör. THYAO.IS, AAPL, BTC, USDTRY=X).</span>
            : status === 'down' ? <span className="text-saffron-800">Fiyat kaynağına şu an ulaşılamıyor. İnternet bağlantısını kontrol edip tekrar deneyin.</span>
              : quote ? (
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium">{friendlyName(quote)}</span>
                  <span className="flex items-center gap-2"><b className="num">{price(quote.price, quote.currency, quote.asset_type)}</b><TrendPill value={quote.change_24h} size="sm" /></span>
                </div>
              ) : <span className="text-slate-400">Sembol yazınca güncel fiyat burada görünür.</span>}
        </div>

        <Field label="Ne zaman haber verelim?">
          <div className="grid grid-cols-2 gap-2" role="radiogroup">
            {[['BELOW', '▼ Altına inince', 'red'], ['ABOVE', '▲ Üstüne çıkınca', 'emerald']].map(([v, label, c]) => (
              <button key={v} type="button" role="radio" aria-checked={form.values.condition === v}
                onClick={() => form.setValues((x) => ({ ...x, condition: v }))}
                className={`h-11 rounded-lg border text-[14px] font-semibold transition ${form.values.condition === v
                  ? (c === 'red' ? 'border-red-300 bg-red-50 text-red-700' : 'border-emerald-300 bg-emerald-50 text-emerald-700')
                  : 'border-slate-200 text-slate-600 hover:bg-slate-50'}`}>
                {label}
              </button>
            ))}
          </div>
        </Field>

        <Field label={`Hedef fiyat${currency ? ` (${currency})` : ''}`} error={form.errors.target_price}
          hint={diff !== null ? `Güncel fiyattan %${Math.abs(diff).toLocaleString('tr-TR', { maximumFractionDigits: 1 })} ${diff >= 0 ? 'yukarıda' : 'aşağıda'}` : undefined}>
          <Input type="number" step="any" min="0" value={form.values.target_price} onChange={form.set('target_price')} error={form.errors.target_price} />
        </Field>
        {current && (
          <div className="flex flex-wrap gap-1.5">
            {[0.9, 0.95, 1.05, 1.1].map((f) => (
              <button key={f} type="button" onClick={() => setTarget(f)}
                className={`rounded-full px-2.5 py-1 text-xs font-medium ring-1 ring-inset ${f < 1 ? 'text-red-700 ring-red-200 hover:bg-red-50' : 'text-emerald-700 ring-emerald-200 hover:bg-emerald-50'}`}>
                {f < 1 ? '−' : '+'}%{Math.round(Math.abs(f - 1) * 100)}
              </button>
            ))}
          </div>
        )}
        <Field label="Not (isteğe bağlı)" error={form.errors.note}>
          <Input value={form.values.note} onChange={form.set('note')} placeholder="Örn. Altın alma zamanı" />
        </Field>
      </form>
    </Modal>
  );
}

/** Başlangıç fiyatından hedefe ne kadar yol alındığını gösteren çubuk */
function Journey({ a }) {
  if (a.current_price == null) return null;
  const start = a.price_at_creation, end = a.target_price;
  const progress = Math.max(0, Math.min(100, ((a.current_price - start) / (end - start || 1)) * 100));
  const up = a.condition === 'ABOVE';
  return (
    <div className="mt-4">
      <div className="relative h-2 rounded-full bg-slate-100">
        <div className={`absolute inset-y-0 left-0 rounded-full ${up ? 'bg-emerald-500' : 'bg-red-500'} transition-[width] duration-700`} style={{ width: `${progress}%` }} />
        <span className="absolute top-1/2 h-3.5 w-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-surface bg-slate-800 shadow" style={{ left: `${progress}%` }} />
      </div>
      <div className="num mt-1.5 flex justify-between text-[12px] text-slate-500">
        <span>Kurulduğunda {price(start, a.currency, fx(a))}</span>
        <span>Hedef {price(end, a.currency, fx(a))}</span>
      </div>
    </div>
  );
}

export default function Alerts() {
  const toast = useToast();
  const market = useMarket();
  const { data, loading, error, reload } = useApi('/alerts', { pollMs: 30000 });
  const [params, setParams] = useSearchParams();
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [initialSymbol, setInitialSymbol] = useState('');
  const [deleting, setDeleting] = useState(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (params.get('yeni')) {
      setEditing(null);
      setInitialSymbol(params.get('sembol') || '');
      setFormOpen(true);
      setParams({}, { replace: true });
    }
  }, [params, setParams]);

  const toggle = async (a) => {
    try {
      await api.patch(`/alerts/${a.id}`, { is_active: a.status !== 'ACTIVE' });
      toast.success(a.status === 'ACTIVE' ? 'Alarm durduruldu.' : 'Alarm yeniden başlatıldı.');
      reload({ silent: true });
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };
  const remove = async () => {
    setBusy(true);
    try {
      await api.delete(`/alerts/${deleting.id}`);
      toast.success('Alarm silindi.');
      reload({ silent: true });
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setBusy(false);
      setDeleting(null);
    }
  };

  const groups = [
    ['ACTIVE', 'İzlenen alarmlar'],
    ['TRIGGERED', 'Gerçekleşenler'],
    ['PAUSED', 'Durdurulanlar'],
  ];

  return (
    <>
      <PageHeader
        title="Fiyat alarmları"
        description="Bir fiyat istediğiniz seviyeye gelince haber verelim. Alarmlar sunucuda sürekli kontrol edilir; sayfa kapalıyken gerçekleşenler bir sonraki girişinizde bildirim olarak görünür."
        actions={<Button onClick={() => { setEditing(null); setInitialSymbol(''); setFormOpen(true); }}>Yeni alarm</Button>}
      />
      {loading && !data ? <Spinner /> : error ? <ErrorBox message={error} onRetry={reload} /> : !data.length ? (
        <Card><EmptyState title="Henüz alarm yok" description="Örneğin gram altın 3.500 TL'nin altına inince ya da Bitcoin 100.000 doları geçince haber alın."
          action={<Button onClick={() => setFormOpen(true)}>İlk alarmı kur</Button>} /></Card>
      ) : (
        <div className="space-y-8">
          {groups.map(([st, title]) => {
            const rows = data.filter((a) => a.status === st);
            if (!rows.length) return null;
            return (
              <section key={st}>
                <h2 className="mb-3 text-[17px] font-semibold">{title} <span className="text-slate-400">({rows.length})</span></h2>
                <div className="grid gap-4 md:grid-cols-2">
                  {rows.map((a) => {
                    const up = a.condition === 'ABOVE';
                    return (
                      <article key={a.id} className={`card p-5 ${a.status === 'TRIGGERED' && !a.seen ? 'ring-2 ring-saffron-400' : ''}`}>
                        <header className="flex items-start justify-between gap-3">
                          <div className="min-w-0">
                            <button type="button" onClick={() => market.openDetail(a.symbol)} className="truncate text-left text-[17px] font-semibold hover:text-accent hover:underline">{friendlyName(a)}</button>
                            <p className={`mt-0.5 text-[14px] font-medium ${up ? 'text-emerald-700' : 'text-red-600'}`}>
                              {up ? '▲' : '▼'} <span className="num">{price(a.target_price, a.currency, fx(a))}</span> {up ? 'üstüne çıkınca' : 'altına inince'}
                            </p>
                          </div>
                          <Badge tone={STATUS[a.status][1]}>{STATUS[a.status][0]}</Badge>
                        </header>
                        {a.status === 'TRIGGERED' ? (
                          <p className="mt-4 rounded-lg bg-emerald-50 px-3 py-2 text-[13.5px] text-emerald-800">
                            {a.message} <span className="text-emerald-700/80">({dateTime(a.triggered_at)})</span>
                          </p>
                        ) : (
                          <>
                            <div className="mt-3 flex items-baseline justify-between gap-3">
                              <p className="text-[13px] text-slate-500">Şu an <b className="num text-[17px] text-slate-900">{a.current_price != null ? price(a.current_price, a.currency, fx(a)) : '—'}</b></p>
                              {a.distance_percent != null && (
                                <p className="text-[13px] text-slate-500">Hedefe <b className="num text-slate-800">%{Math.abs(a.distance_percent).toLocaleString('tr-TR', { maximumFractionDigits: 2 })}</b> kaldı</p>
                              )}
                            </div>
                            <Journey a={a} />
                          </>
                        )}
                        {a.note && <p className="mt-3 text-[13px] italic text-slate-500">{a.note}</p>}
                        <footer className="mt-4 flex flex-wrap gap-1 border-t border-slate-100 pt-3">
                          <Button size="sm" variant="ghost" onClick={() => { setEditing(a); setFormOpen(true); }}>{a.status === 'TRIGGERED' ? 'Yeni hedefle kur' : 'Düzenle'}</Button>
                          {a.status !== 'TRIGGERED' && <Button size="sm" variant="ghost" onClick={() => toggle(a)}>{a.status === 'ACTIVE' ? 'Durdur' : 'Başlat'}</Button>}
                          <Button size="sm" variant="ghost" icon={Trash2} className="ml-auto text-red-600 hover:bg-red-50" onClick={() => setDeleting(a)} aria-label="Sil" />
                        </footer>
                      </article>
                    );
                  })}
                </div>
              </section>
            );
          })}
        </div>
      )}
      <AlertForm open={formOpen} onClose={() => setFormOpen(false)} alert={editing} initialSymbol={initialSymbol} onSaved={() => reload({ silent: true })} />
      <ConfirmDialog open={Boolean(deleting)} onClose={() => setDeleting(null)} onConfirm={remove} loading={busy}
        message={`${deleting ? friendlyName(deleting) : ''} için kurulan alarm silinecek.`} />
    </>
  );
}
