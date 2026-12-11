import { useEffect, useState } from 'react';
import useOpenFromQuery from '../hooks/useOpenFromQuery';
import { ChevronLeft, ChevronRight, Trash2 } from 'lucide-react';
import api, { errorMessage } from '../api/client';
import { BUDGET_TONE } from '../components/finance';
import {
  Badge, Button, Card, ConfirmDialog, EmptyState, ErrorBox, Field, FormError, Input, Modal, PageHeader, ProgressBar, Select,
  Spinner, StatCard,
} from '../components/ui';
import { ForecastBar, ForecastLegend } from '../components/insight';
import { useToast } from '../context/ToastContext';
import useApi from '../hooks/useApi';
import useForm from '../hooks/useForm';
import { LABELS, MONTHS, money, pctTr, percent } from '../utils/format';

function BudgetForm({ open, onClose, budget, period, categories, onSaved }) {
  const toast = useToast();
  const form = useForm({});
  const isEdit = Boolean(budget);

  useEffect(() => {
    if (!open) return;
    form.reset(budget
      ? { category_id: String(budget.category_id), limit_amount: String(budget.limit_amount), alert_threshold: String(budget.alert_threshold) }
      : { category_id: '', limit_amount: '', alert_threshold: '80' });
  }, [open, budget]); // eslint-disable-line react-hooks/exhaustive-deps

  const save = (e) => {
    e.preventDefault();
    if (!form.values.category_id) {
      form.setFormError('Lütfen bir gider kategorisi seçin.');
      return;
    }
    form.submit((values) => {
      const body = {
        category_id: Number(values.category_id),
        limit_amount: Number(values.limit_amount),
        alert_threshold: Number(values.alert_threshold || 80),
      };
      return isEdit ? api.patch(`/budgets/${budget.id}`, body) : api.post('/budgets', { ...body, ...period });
    }, {
      onSuccess: () => {
        toast.success(isEdit ? 'Bütçe güncellendi.' : 'Bütçe oluşturuldu.');
        onSaved();
        onClose();
      },
    });
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={isEdit ? 'Bütçeyi düzenle' : `${MONTHS[period.month - 1]} ${period.year} için bütçe`}
      footer={<><Button variant="secondary" onClick={onClose}>Vazgeç</Button><Button type="submit" form="budget-form" loading={form.submitting}>Kaydet</Button></>}
    >
      <FormError message={form.formError} />
      <form id="budget-form" onSubmit={save} className="space-y-4">
        <Field label="Gider kategorisi" error={form.errors.category_id}>
          <Select value={form.values.category_id ?? ''} onChange={form.set('category_id')}>
            <option value="">Seçin…</option>
            {categories.filter((c) => c.category_type === 'EXPENSE').map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </Select>
        </Field>
        <Field label="Aylık limit (TL)" error={form.errors.limit_amount}>
          <Input type="number" step="0.01" min="0" value={form.values.limit_amount ?? ''} onChange={form.set('limit_amount')} error={form.errors.limit_amount} />
        </Field>
        <Field label="Uyarı eşiği (%)" error={form.errors.alert_threshold} hint="Harcama limitin bu yüzdesine ulaşınca uyarı verilir">
          <Input type="number" min="1" max="100" value={form.values.alert_threshold ?? ''} onChange={form.set('alert_threshold')} error={form.errors.alert_threshold} />
        </Field>
      </form>
    </Modal>
  );
}

export default function Budgets() {
  const toast = useToast();
  const now = new Date();
  const [period, setPeriod] = useState({ year: now.getFullYear(), month: now.getMonth() + 1 });
  const { data, loading, error, reload } = useApi('/budgets/overview', { params: period });
  const categories = useApi('/categories', { params: { category_type: 'EXPENSE' } }).data || [];
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  useOpenFromQuery(() => { setEditing(null); setFormOpen(true); });
  const [deleting, setDeleting] = useState(null);
  const [busy, setBusy] = useState(false);

  const shift = (delta) => setPeriod(({ year, month }) => {
    const idx = year * 12 + (month - 1) + delta;
    return { year: Math.floor(idx / 12), month: (idx % 12) + 1 };
  });

  const remove = async () => {
    setBusy(true);
    try {
      await api.delete(`/budgets/${deleting.id}`);
      toast.success('Bütçe silindi.');
      reload();
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setBusy(false);
      setDeleting(null);
    }
  };

  return (
    <>
      <PageHeader
        title="Bütçeler"
        description="Kategori bazında aylık harcama limitleri. Harcamalarınız gider kayıtlarından otomatik hesaplanır."
        actions={<Button onClick={() => { setEditing(null); setFormOpen(true); }}>Bütçe ekle</Button>}
      />

      <div className="mb-6 flex items-center gap-2">
        <Button variant="secondary" size="sm" icon={ChevronLeft} onClick={() => shift(-1)} aria-label="Önceki ay" />
        <span className="min-w-[140px] text-center font-semibold text-slate-800">{MONTHS[period.month - 1]} {period.year}</span>
        <Button variant="secondary" size="sm" icon={ChevronRight} onClick={() => shift(1)} aria-label="Sonraki ay" />
      </div>

      {loading && !data ? <Spinner /> : error ? <ErrorBox message={error} onRetry={reload} /> : (
        <>
          <div className="mb-6 grid gap-4 sm:grid-cols-3">
            <StatCard label="Toplam limit" value={money(data.total_limit)} />
            <StatCard label="Harcanan" value={money(data.total_spent)} hint={`Limitin ${pctTr(data.usage_percentage)} kullanıldı`} />
            <StatCard label="Kalan" tone={data.total_remaining >= 0 ? 'positive' : 'negative'} value={money(data.total_remaining)}
              hint={data.exceeded_count || data.warning_count ? `${data.exceeded_count} aşıldı, ${data.warning_count} uyarı` : 'Tüm bütçeler kontrol altında'} />
          </div>

          {!data.budgets.length ? (
            <Card><EmptyState title="Bu ay için bütçe yok" description="Market, faturalar gibi kategoriler için aylık limit belirleyin." /></Card>
          ) : (
            <>
            <div className="mb-3"><ForecastLegend /></div>
            <div className="grid gap-4 md:grid-cols-2">
              {data.budgets.map((b) => (
                <div key={b.id} className="card p-5">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="font-semibold text-slate-900">{b.category_name}</p>
                      <p className="num mt-0.5 text-sm text-slate-500">{money(b.spent_amount)} / {money(b.limit_amount)}</p>
                    </div>
                    <Badge tone={BUDGET_TONE[b.status]}>{LABELS.budgetStatus[b.status]}</Badge>
                  </div>
                  <div className="mt-4"><ForecastBar spent={b.spent_amount} projected={b.projected_spent} limit={b.limit_amount} /></div>
                  <div className="mt-2 flex justify-between text-xs text-slate-500">
                    <span>{percent(b.usage_percentage, { sign: false })} kullanıldı</span>
                    <span className={b.remaining_amount < 0 ? 'font-medium text-red-600' : ''}>
                      {b.remaining_amount >= 0 ? `${money(b.remaining_amount)} kaldı` : `${money(-b.remaining_amount)} aşıldı`}
                    </span>
                  </div>
                  <p className={`mt-3 rounded-lg px-3 py-2 text-[13px] ${b.projected_status === 'EXCEEDED' ? 'bg-red-50 text-red-700' : 'bg-slate-50 text-slate-600'}`}>
                    {b.forecast_message}
                  </p>
                  <div className="mt-3 flex gap-1 border-t border-slate-100 pt-3">
                    <Button size="sm" variant="ghost" onClick={() => { setEditing(b); setFormOpen(true); }}>Düzenle</Button>
                    <Button size="sm" variant="ghost" icon={Trash2} className="ml-auto text-red-600 hover:bg-red-50" onClick={() => setDeleting(b)} aria-label="Sil" />
                  </div>
                </div>
              ))}
            </div>
            </>
          )}
        </>
      )}

      <BudgetForm open={formOpen} onClose={() => setFormOpen(false)} budget={editing} period={period} categories={categories} onSaved={reload} />
      <ConfirmDialog
        open={Boolean(deleting)}
        onClose={() => setDeleting(null)}
        onConfirm={remove}
        loading={busy}
        message={`"${deleting?.category_name}" bütçesi silinecek. Harcama kayıtlarınız etkilenmez.`}
      />
    </>
  );
}
