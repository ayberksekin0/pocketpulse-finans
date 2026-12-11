import { useState } from 'react';
import { Link } from 'react-router-dom';
import api, { errorMessage } from '../api/client';
import { TxAmount, txSubtitle } from '../components/finance';
import { Button, Card, Change, ErrorBox, ProgressBar, Spinner } from '../components/ui';
import { useToast } from '../context/ToastContext';
import { AnimatedNumber } from '../components/motion';
import { ForecastBar, GoalRing, InsightCards, goalForecastText } from '../components/insight';
import useApi from '../hooks/useApi';
import { LABELS, date, money, percent } from '../utils/format';

// Yatırım dağılımı için marka paletinden türetilen renkler
const MIX_COLORS = ['#0F5562', '#E5992B', '#3F8590', '#6FA7B0', '#C67E18', '#A3C9CF', '#66736E', '#24302C'];

function today() {
  return new Date().toLocaleDateString('tr-TR', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
}

/** Son 6 ayın aylık net nakit akışını "nabız" çizgisi olarak çizer. */
function PulseLine({ points }) {
  if (!points?.length) return null;
  const W = 320, H = 96, PAD = 10;
  const values = points.map((p) => p.net);
  const max = Math.max(...values, 0), min = Math.min(...values, 0);
  const span = max - min || 1;
  const x = (i) => PAD + (i * (W - PAD * 2)) / Math.max(points.length - 1, 1);
  const y = (v) => PAD + ((max - v) / span) * (H - PAD * 2);
  const path = points.map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)} ${y(p.net).toFixed(1)}`).join(' ');
  const last = points.length - 1;
  return (
    <figure className="w-full">
      <svg viewBox={`0 0 ${W} ${H}`} className="h-28 w-full overflow-visible" role="img" aria-label="Son 6 ayın aylık net nakit akışı">
        <line x1={PAD} x2={W - PAD} y1={y(0)} y2={y(0)} stroke="rgba(255,255,255,.22)" strokeDasharray="3 5" />
        <path d={path} fill="none" stroke="#EDB050" strokeWidth="2.5" strokeLinejoin="round" strokeLinecap="round" pathLength="1" className="draw-line" />
        {points.map((p, i) => (
          <circle key={p.label} cx={x(i)} cy={y(p.net)} r={i === last ? 5 : 2.5} fill={i === last ? '#E5992B' : '#F6D493'} className={i === last ? 'live-dot' : undefined}>
            <title>{`${p.label}: ${money(p.net)}`}</title>
          </circle>
        ))}
      </svg>
      <figcaption className="mt-1 flex justify-between text-[12px] text-brand-200">
        {points.map((p) => <span key={p.label}>{p.label.split(' ')[0]}</span>)}
      </figcaption>
    </figure>
  );
}

function Section({ title, to, linkText = 'Tümünü gör', children }) {
  return (
    <Card title={title} actions={to && <Link to={to} className="link text-sm">{linkText}</Link>} bodyClass="px-5 pb-5 pt-3">
      {children}
    </Card>
  );
}

export default function Dashboard() {
  const toast = useToast();
  // Özet ve trend dakikada bir yenilenir (canlı fiyatlarla güncel değerler); sekme gizliyken durur
  const { data: d, loading, error, reload } = useApi('/dashboard/summary', { pollMs: 60000 });
  const trend = useApi('/reports/trend', { params: { months: 6 }, pollMs: 300000 });
  const insights = useApi('/dashboard/insights', { params: { limit: 4 }, pollMs: 300000 });
  const now = new Date();
  const budgets = useApi('/budgets/overview', { params: { year: now.getFullYear(), month: now.getMonth() + 1 } });
  const [loadingDemo, setLoadingDemo] = useState(false);

  if (loading && !d) return <Spinner />;
  if (error && !d) return <ErrorBox message={error} onRetry={reload} />;
  const isEmpty = d.recent_transactions.length === 0 && d.asset_count === 0;

  const loadDemo = async () => {
    setLoadingDemo(true);
    try {
      await api.post('/dashboard/load-demo');
      toast.success('Örnek veriler yüklendi.');
      reload(); trend.reload(); budgets.reload();
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setLoadingDemo(false);
    }
  };

  const income = d.this_month_income, expense = d.this_month_expense;
  const spentShare = income > 0 ? Math.min(100, (expense / income) * 100) : expense > 0 ? 100 : 0;
  const dist = d.asset_distribution;
  const mix = dist.length > 7
    ? [...dist.slice(0, 6), { symbol: '_rest', name: `Diğer ${dist.length - 6} varlık`, percentage: Math.round(dist.slice(6).reduce((s, x) => s + x.percentage, 0) * 100) / 100 }]
    : dist;

  return (
    <>
      <p className="mb-3 text-sm capitalize text-slate-500">{today()}</p>

      {/* Nabız paneli: net varlık ve son 6 ayın akışı */}
      <section className="on-dark relative overflow-hidden rounded-[20px] bg-brand-700 px-6 py-7 text-white sm:px-8">
        <div className="grid gap-8 lg:grid-cols-[1.25fr_1fr] lg:items-end">
          <div>
            <p className="text-[15px] text-brand-100">Net varlığınız</p>
            <p className="num mt-1 text-[44px] font-semibold leading-none tracking-tight sm:text-hero"><AnimatedNumber value={d.total_net_worth} countUp duration={1400} flash format={(v) => money(v)} /></p>
            <dl className="mt-7 grid grid-cols-3 gap-4 border-t border-white/15 pt-4 text-sm">
              <div>
                <dt className="text-brand-100">Hesaplarda</dt>
                <dd className="num mt-0.5 text-[19px] font-medium">{money(d.cash_balance_total, 'TRY', { decimals: 0 })}</dd>
              </div>
              <div>
                <dt className="text-brand-100">Yatırımlarda</dt>
                <dd className="num mt-0.5 text-[19px] font-medium">{money(d.total_investments_value, 'TRY', { decimals: 0 })}</dd>
                {d.total_investments_cost > 0 && <dd className="num text-[13px] text-saffron-200">{percent(d.total_investments_pnl_percent)} kâr/zarar</dd>}
              </div>
              <div>
                <dt className="text-brand-100">Hedeflerde</dt>
                <dd className="num mt-0.5 text-[19px] font-medium">{money(d.goals_saved_total, 'TRY', { decimals: 0 })}</dd>
              </div>
            </dl>
          </div>
          <div>
            <p className="mb-1 text-sm text-brand-100">Aylık net nakit akışı, son 6 ay</p>
            {trend.data && <PulseLine points={trend.data.points} />}
          </div>
        </div>
      </section>

      {!isEmpty && <div className="mt-6"><InsightCards items={insights.data} /></div>}

      {isEmpty && (
        <div className="mt-6 flex flex-col gap-4 rounded-panel border border-dashed border-slate-300 bg-surface p-6 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <p className="font-semibold">Henüz kayıt yok</p>
            <p className="mt-1 text-sm text-slate-500">İlk gelir veya giderinizi ekleyin ya da sistemi tanımak için örnek veri yükleyin.</p>
          </div>
          <div className="flex gap-2">
            <Button variant="secondary" onClick={loadDemo} loading={loadingDemo}>Örnek veri yükle</Button>
            <Link to="/islemler?yeni=1"><Button>İlk işlemi ekle</Button></Link>
          </div>
        </div>
      )}

      <div className="mt-6 grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <div className="min-w-0 space-y-6">
          <Section title="Bu ay" to="/raporlar" linkText="Raporlar">
            <div className="grid grid-cols-3 gap-4">
              <div><p className="text-[13px] text-slate-500">Gelir</p><p className="num text-[22px] font-semibold text-emerald-700">{money(income, 'TRY', { decimals: 0 })}</p></div>
              <div><p className="text-[13px] text-slate-500">Gider</p><p className="num text-[22px] font-semibold text-red-600">{money(expense, 'TRY', { decimals: 0 })}</p></div>
              <div><p className="text-[13px] text-slate-500">Kalan</p><p className="num text-[22px] font-semibold">{money(d.this_month_net, 'TRY', { decimals: 0 })}</p></div>
            </div>
            <div className="mt-4 h-2.5 overflow-hidden rounded-full bg-emerald-100" aria-hidden="true">
              <div className="h-full rounded-full bg-red-500/80" style={{ width: `${spentShare}%` }} />
            </div>
            <p className="mt-2 text-[13px] text-slate-500">
              {income > 0
                ? `Gelirinizin ${percent(spentShare, { sign: false })} kadarını harcadınız; tasarruf oranınız ${percent(d.savings_rate, { sign: false })}.`
                : 'Bu ay henüz gelir kaydı yok.'}
            </p>
          </Section>

          <Section title="Son hareketler" to="/islemler">
            {d.recent_transactions.length ? (
              <ul className="-mx-5 divide-y divide-slate-100">
                {d.recent_transactions.map((t) => (
                  <li key={t.id} className="flex items-center justify-between gap-4 px-5 py-3">
                    <div className="min-w-0">
                      <p className="truncate font-medium">{t.description || txSubtitle(t)}</p>
                      <p className="truncate text-[13px] text-slate-500">{date(t.transaction_date)}, {txSubtitle(t)}</p>
                    </div>
                    <TxAmount tx={t} className="shrink-0 text-[15px]" />
                  </li>
                ))}
              </ul>
            ) : <p className="text-sm text-slate-500">Henüz işlem yok.</p>}
          </Section>

          <Section title="Hesaplar" to="/hesaplar">
            <ul className="grid gap-x-8 gap-y-3 sm:grid-cols-2">
              {d.accounts.map((a) => (
                <li key={a.id} className="flex items-baseline justify-between gap-3 border-b border-slate-100 pb-2.5">
                  <span className="min-w-0">
                    <span className="block truncate text-[15px]">{a.name}</span>
                    <span className="block text-[12px] text-slate-500">{LABELS.accountType[a.account_type]}</span>
                  </span>
                  <span className={`num shrink-0 font-semibold ${a.balance < 0 ? 'text-red-600' : ''}`}>{money(a.balance, a.currency)}</span>
                </li>
              ))}
            </ul>
          </Section>
        </div>

        <div className="min-w-0 space-y-6">
          <Section title="Bütçeler" to="/butceler">
            {budgets.data?.budgets.length ? (
              <ul className="space-y-4">
                {budgets.data.budgets.map((b) => (
                  <li key={b.id}>
                    <div className="mb-1.5 flex items-baseline justify-between gap-2 text-sm">
                      <span className="font-medium">{b.category_name}</span>
                      <span className={`num ${b.status === 'EXCEEDED' ? 'text-red-600' : 'text-slate-500'}`}>
                        {money(b.spent_amount, 'TRY', { decimals: 0 })} / {money(b.limit_amount, 'TRY', { decimals: 0 })}
                      </span>
                    </div>
                    <ForecastBar spent={b.spent_amount} projected={b.projected_spent} limit={b.limit_amount} compact />
                    {b.projected_status === 'EXCEEDED' && b.status !== 'EXCEEDED' && (
                      <p className="mt-1.5 text-[12.5px] text-red-600">{b.forecast_message}</p>
                    )}
                  </li>
                ))}
              </ul>
            ) : <p className="text-sm text-slate-500">Bu ay için bütçe tanımlanmamış.</p>}
          </Section>

          <Section title="Hedefler" to="/hedefler">
            {d.goals.length ? (
              <ul className="space-y-4">
                {d.goals.map((g) => (
                  <li key={g.id} className="flex items-center gap-4">
                    <GoalRing percent={g.progress_percentage} size={58} stroke={6} tone={g.status === 'OVERDUE' || g.on_track === false ? 'late' : 'brand'}>
                      <span className="num text-[13px] font-semibold">%{Math.round(g.progress_percentage)}</span>
                    </GoalRing>
                    <div className="min-w-0">
                      <p className="truncate text-[15px] font-medium">{g.title}</p>
                      <p className={`text-[13px] ${goalForecastText(g).tone === 'negative' ? 'text-red-600' : 'text-slate-500'}`}>
                        {g.status === 'OVERDUE' ? 'Hedef tarihi geçti.' : goalForecastText(g).text}
                      </p>
                    </div>
                  </li>
                ))}
              </ul>
            ) : <p className="text-sm text-slate-500">Aktif hedef yok.</p>}
          </Section>

          <Section title="Yatırım dağılımı" to="/yatirimlar" linkText="Yatırımlar">
            {mix.length ? (
              <>
                <div className="flex h-3 overflow-hidden rounded-full" aria-hidden="true">
                  {mix.map((m, i) => <div key={m.symbol} style={{ width: `${m.percentage}%`, background: MIX_COLORS[i % MIX_COLORS.length] }} />)}
                </div>
                <ul className="mt-4 space-y-2 text-sm">
                  {mix.map((m, i) => (
                    <li key={m.symbol} className="flex items-center justify-between gap-3">
                      <span className="flex min-w-0 items-center gap-2">
                        <span className="h-2.5 w-2.5 shrink-0 rounded-sm" style={{ background: MIX_COLORS[i % MIX_COLORS.length] }} />
                        <span className="truncate">{m.name}</span>
                      </span>
                      <span className="num shrink-0 text-slate-500">{percent(m.percentage, { sign: false })}</span>
                    </li>
                  ))}
                </ul>
                <p className="mt-3 text-[13px] text-slate-500">
                  Toplam kâr/zarar <span className={d.total_investments_pnl >= 0 ? 'text-emerald-700' : 'text-red-600'}>{money(d.total_investments_pnl, 'TRY', { decimals: 0 })}</span> (<Change value={d.total_investments_pnl_percent} />)
                </p>
              </>
            ) : <p className="text-sm text-slate-500">Henüz yatırım eklenmemiş.</p>}
          </Section>
        </div>
      </div>
    </>
  );
}
