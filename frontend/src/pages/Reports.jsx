import { useState } from 'react';
import { downloadFile, errorMessage } from '../api/client';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import { Bar, BarChart, CartesianGrid, Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import MoneyFlow, { flowSentence } from '../components/MoneyFlow';
import { Button, Card, EmptyState, ErrorBox, PageHeader, Spinner, StatCard } from '../components/ui';
import { useToast } from '../context/ToastContext';
import { useChartColors } from '../context/ThemeContext';
import useApi from '../hooks/useApi';
import { MONTHS, date, money, number, percent } from '../utils/format';

function Breakdown({ items, emptyText }) {
  if (!items.length) return <EmptyState title={emptyText} />;
  return (
    <div className="flex flex-col items-center gap-4 md:flex-row">
      <div className="h-52 w-52 shrink-0">
        <ResponsiveContainer>
          <PieChart>
            <Pie data={items} dataKey="total" nameKey="category_name" innerRadius={55} outerRadius={95} paddingAngle={1} isAnimationActive={false}>
              {items.map((i) => <Cell key={i.category_id} fill={i.color} />)}
            </Pie>
            <Tooltip formatter={(v) => money(v)} />
          </PieChart>
        </ResponsiveContainer>
      </div>
      <ul className="w-full divide-y divide-slate-100 text-sm">
        {items.map((i) => (
          <li key={i.category_id} className="flex items-center justify-between gap-3 py-2">
            <span className="flex min-w-0 items-center gap-2.5">
              <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: i.color }} />
              <span className="min-w-0">
                <span className="block truncate font-medium text-slate-700">{i.category_name}</span>
                <span className="block text-xs text-slate-400">{i.transaction_count} işlem</span>
              </span>
            </span>
            <span className="num shrink-0 text-right">
              <span className="block font-semibold text-slate-800">{money(i.total)}</span>
              <span className="block text-xs text-slate-500">{percent(i.percentage, { sign: false })}</span>
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export default function Reports() {
  const cc = useChartColors();
  const now = new Date();
  const [period, setPeriod] = useState({ year: now.getFullYear(), month: now.getMonth() + 1 });
  const monthly = useApi('/reports/monthly', { params: period });
  const trend = useApi('/reports/trend', { params: { months: 6 } });

  const shift = (delta) => setPeriod(({ year, month }) => {
    const idx = year * 12 + (month - 1) + delta;
    return { year: Math.floor(idx / 12), month: (idx % 12) + 1 };
  });
  const r = monthly.data;
  const toast = useToast();
  const [busy, setBusy] = useState('');
  const download = async (kind) => {
    setBusy(kind);
    try {
      const name = kind === 'pdf'
        ? await downloadFile('/reports/export/monthly.pdf', period, 'pocketpulse-rapor.pdf')
        : await downloadFile('/reports/export/transactions.xlsx', { start_date: `${period.year}-01-01` }, 'pocketpulse-islemler.xlsx');
      toast.success(`${name} indirildi.`);
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setBusy('');
    }
  };

  return (
    <>
      <PageHeader
        title="Raporlar"
        description="Paranızın nereden gelip nereye gittiği, kategori dağılımı ve son 6 ayın trendi."
        actions={(
          <>
            <Button variant="secondary" loading={busy === 'xlsx'} onClick={() => download('xlsx')} title={`${period.year} yılının tüm işlemleri, formüllü özet sayfasıyla`}>Excel indir</Button>
            <Button loading={busy === 'pdf'} onClick={() => download('pdf')} title="Seçili ayın raporu">PDF rapor</Button>
          </>
        )}
      />
      <div className="mb-6 flex items-center gap-2">
        <Button variant="secondary" size="sm" icon={ChevronLeft} onClick={() => shift(-1)} aria-label="Önceki ay" />
        <span className="min-w-[140px] text-center font-semibold text-slate-800">{MONTHS[period.month - 1]} {period.year}</span>
        <Button variant="secondary" size="sm" icon={ChevronRight} onClick={() => shift(1)} aria-label="Sonraki ay" />
      </div>

      {monthly.loading && !r ? <Spinner /> : monthly.error ? <ErrorBox message={monthly.error} onRetry={monthly.reload} /> : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard label="Gelir" tone="positive" value={money(r.total_income)} />
            <StatCard label="Gider" tone="negative" value={money(r.total_expense)}
              hint={r.expense_change_percent !== null ? <span>Önceki aya göre <b className={r.expense_change_percent > 0 ? 'text-red-600' : 'text-emerald-600'}>{percent(r.expense_change_percent)}</b></span> : 'Önceki ay verisi yok'} />
            <StatCard label="Net" tone={r.net >= 0 ? 'positive' : 'negative'} value={money(r.net)} hint={`Tasarruf oranı ${percent(r.savings_rate, { sign: false })}`} />
            <StatCard label="Günlük ortalama gider" value={money(r.daily_average_expense)} />
          </div>

          <Card title="Paranız nereye gitti?" description={flowSentence(r.total_income, r.expense_by_category) || 'Gelirin giderlere ve birikime nasıl dağıldığı.'} className="mt-6">
            {r.total_income > 0 || r.total_expense > 0 ? (
              <MoneyFlow incomeItems={r.income_by_category} expenseItems={r.expense_by_category} income={r.total_income} expense={r.total_expense} />
            ) : <EmptyState title="Bu ay kayıt yok" description="Gelir ya da gider ekleyince para akışı burada görünür." />}
          </Card>

          <div className="mt-6 grid gap-6 lg:grid-cols-2">
            <Card title="Giderlerin dağılımı"><Breakdown items={r.expense_by_category} emptyText="Bu ay gider yok" /></Card>
            <Card title="Gelirlerin dağılımı"><Breakdown items={r.income_by_category} emptyText="Bu ay gelir yok" /></Card>
          </div>

          <Card title="En yüksek 5 harcama" className="mt-6" bodyClass="p-0">
            {r.top_expenses.length ? (
              <ul className="divide-y divide-slate-100">
                {r.top_expenses.map((t) => (
                  <li key={t.id} className="flex items-center justify-between px-5 py-3 text-sm">
                    <div>
                      <p className="font-medium text-slate-800">{t.description || t.category_name}</p>
                      <p className="text-xs text-slate-500">{date(t.transaction_date)}, {t.category_name}, {t.account_name}</p>
                    </div>
                    <span className="num font-semibold text-red-600">−{money(t.amount, t.currency)}</span>
                  </li>
                ))}
              </ul>
            ) : <EmptyState title="Bu ay harcama yok" />}
          </Card>
        </>
      )}

      <Card title="Son 6 ay: gelir ve gider" className="mt-6">
        {trend.loading && !trend.data ? <Spinner /> : trend.error ? <ErrorBox message={trend.error} onRetry={trend.reload} /> : (
          <>
            <div className="h-72">
              <ResponsiveContainer>
                <BarChart data={trend.data.points} margin={{ top: 16, right: 8, left: 8, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke={cc.grid} />
                  <XAxis dataKey="label" tick={{ fontSize: 12, fill: cc.tick }} />
                  <YAxis tickFormatter={(v) => `${number(v / 1000, 0)} bin`} tick={{ fontSize: 12, fill: cc.tick }} width={60} />
                  <Tooltip formatter={(v) => money(v)} />
                  <Legend />
                  <Bar dataKey="income" name="Gelir" fill={cc.gain} radius={[4, 4, 0, 0]} />
                  <Bar dataKey="expense" name="Gider" fill={cc.loss} radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <p className="mt-2 text-sm text-slate-500">
              Kayıt bulunan aylarda ortalama aylık gelir <b className="num text-slate-700">{money(trend.data.average_income)}</b>, ortalama aylık gider <b className="num text-slate-700">{money(trend.data.average_expense)}</b>
            </p>
          </>
        )}
      </Card>
    </>
  );
}
