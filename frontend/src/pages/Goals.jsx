import { useEffect, useState } from 'react';
import useOpenFromQuery from '../hooks/useOpenFromQuery';
import { fireConfetti } from '../components/motion';
import { Pencil, Trash2 } from 'lucide-react';
import api, { errorMessage } from '../api/client';
import { GOAL_TONE } from '../components/finance';
import {
  Badge, Button, ConfirmDialog, EmptyState, ErrorBox, Field, FormError, Input, Modal, PageHeader, ProgressBar, Select,
  Spinner, StatCard,
} from '../components/ui';
import { GoalRing, goalForecastText } from '../components/insight';
import { useToast } from '../context/ToastContext';
import useApi from '../hooks/useApi';
import useForm from '../hooks/useForm';
import { LABELS, date, money, percent, toDateInput } from '../utils/format';

function GoalForm({ open, onClose, goal, onSaved }) {
  const toast = useToast();
  const form = useForm({});
  const isEdit = Boolean(goal);
  const tomorrow = toDateInput(new Date(Date.now() + 86400000));

  useEffect(() => {
    if (!open) return;
    form.reset(goal
      ? { title: goal.title, target_amount: String(goal.target_amount), deadline: goal.deadline, notes: goal.notes || '' }
      : { title: '', target_amount: '', current_amount: '0', deadline: toDateInput(new Date(Date.now() + 180 * 86400000)), notes: '' });
  }, [open, goal]); // eslint-disable-line react-hooks/exhaustive-deps

  const save = (e) => {
    e.preventDefault();
    form.submit((v) => {
      const body = { title: v.title, target_amount: Number(v.target_amount), deadline: v.deadline, notes: v.notes || null };
      return isEdit ? api.patch(`/goals/${goal.id}`, body) : api.post('/goals', { ...body, current_amount: Number(v.current_amount || 0) });
    }, {
      onSuccess: () => {
        toast.success(isEdit ? 'Hedef güncellendi.' : 'Hedef oluşturuldu.');
        onSaved();
        onClose();
      },
    });
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={isEdit ? 'Hedefi düzenle' : 'Yeni hedef'}
      footer={<><Button variant="secondary" onClick={onClose}>Vazgeç</Button><Button type="submit" form="goal-form" loading={form.submitting}>Kaydet</Button></>}
    >
      <FormError message={form.formError} />
      <form id="goal-form" onSubmit={save} className="grid gap-4 sm:grid-cols-2">
        <div className="sm:col-span-2">
          <Field label="Hedef adı" error={form.errors.title}>
            <Input value={form.values.title ?? ''} onChange={form.set('title')} placeholder="Örn. Yaz tatili" error={form.errors.title} />
          </Field>
        </div>
        <Field label="Hedef tutar (TL)" error={form.errors.target_amount}>
          <Input type="number" step="0.01" min="0" value={form.values.target_amount ?? ''} onChange={form.set('target_amount')} error={form.errors.target_amount} />
        </Field>
        <Field label="Hedef tarihi" error={form.errors.deadline}>
          <Input type="date" min={tomorrow} value={form.values.deadline ?? ''} onChange={form.set('deadline')} error={form.errors.deadline} />
        </Field>
        {!isEdit && (
          <Field label="Şu ana kadar biriken (TL)" error={form.errors.current_amount} hint="Varsa daha önce ayırdığınız tutar">
            <Input type="number" step="0.01" min="0" value={form.values.current_amount ?? ''} onChange={form.set('current_amount')} error={form.errors.current_amount} />
          </Field>
        )}
        <div className="sm:col-span-2">
          <Field label="Not (isteğe bağlı)" error={form.errors.notes}>
            <Input value={form.values.notes ?? ''} onChange={form.set('notes')} />
          </Field>
        </div>
      </form>
    </Modal>
  );
}

function MoneyMoveForm({ state, onClose, accounts, onSaved }) {
  const toast = useToast();
  const form = useForm({ amount: '', account_id: '' });
  const goal = state?.goal;
  const isDeposit = state?.mode === 'deposit';

  useEffect(() => {
    if (state) form.reset({ amount: '', account_id: '' });
  }, [state]); // eslint-disable-line react-hooks/exhaustive-deps

  const save = (e) => {
    e.preventDefault();
    form.submit((v) => api.post(`/goals/${goal.id}/${isDeposit ? 'deposit' : 'withdraw'}`, {
      amount: Number(v.amount),
      account_id: v.account_id ? Number(v.account_id) : null,
    }), {
      onSuccess: (res) => {
        toast.success(res.data.detail);
        // Hedef bu yatırımla tamamlandıysa kutla
        if (isDeposit && res.data.goal?.status === 'COMPLETED') {
          fireConfetti({ count: 220 });
          toast.success(`Tebrikler! "${res.data.goal.name}" hedefinize ulaştınız.`);
        }
        onSaved();
        onClose();
      },
    });
  };

  return (
    <Modal
      open={Boolean(state)}
      onClose={onClose}
      title={isDeposit ? `"${goal?.title}" hedefine para ekle` : `"${goal?.title}" hedefinden para çek`}
      footer={<><Button variant="secondary" onClick={onClose}>Vazgeç</Button><Button type="submit" form="move-form" loading={form.submitting}>{isDeposit ? 'Ekle' : 'Çek'}</Button></>}
    >
      <FormError message={form.formError} />
      <form id="move-form" onSubmit={save} className="space-y-4">
        <Field label="Tutar (TL)" error={form.errors.amount} hint={!isDeposit && goal ? `Hedefte ${money(goal.current_amount)} birikim var` : undefined}>
          <Input type="number" step="0.01" min="0" value={form.values.amount} onChange={form.set('amount')} error={form.errors.amount} autoFocus />
        </Field>
        <Field
          label={isDeposit ? 'Hangi hesaptan? (isteğe bağlı)' : 'Hangi hesaba? (isteğe bağlı)'}
          hint={isDeposit ? 'Seçerseniz tutar bu hesaptan düşülür.' : 'Seçerseniz tutar bu hesaba eklenir.'}
        >
          <Select value={form.values.account_id} onChange={form.set('account_id')}>
            <option value="">Hesap seçmeden (yalnızca hedef tutarını güncelle)</option>
            {accounts.filter((a) => a.currency === 'TRY').map((a) => <option key={a.id} value={a.id}>{a.name} ({money(a.balance)})</option>)}
          </Select>
        </Field>
      </form>
    </Modal>
  );
}

export default function Goals() {
  const toast = useToast();
  const { data, loading, error, reload } = useApi('/goals');
  const accountsApi = useApi('/accounts');
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  useOpenFromQuery(() => { setEditing(null); setFormOpen(true); });
  const [moving, setMoving] = useState(null);
  const [deleting, setDeleting] = useState(null);
  const [busy, setBusy] = useState(false);

  const goals = data || [];
  const totalTarget = goals.reduce((s, g) => s + g.target_amount, 0);
  const totalSaved = goals.reduce((s, g) => s + g.current_amount, 0);

  const remove = async () => {
    setBusy(true);
    try {
      const force = deleting.current_amount > 0;
      await api.delete(`/goals/${deleting.id}`, { params: force ? { force: true } : {} });
      toast.success('Hedef silindi.');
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
        title="Hedefler"
        description="Birikim hedefleriniz, ilerlemeniz ve hedefe ulaşmak için ayda ne kadar biriktirmeniz gerektiği."
        actions={<Button onClick={() => { setEditing(null); setFormOpen(true); }}>Yeni hedef</Button>}
      />
      <div className="mb-6 grid gap-4 sm:grid-cols-3">
        <StatCard label="Toplam birikim" value={money(totalSaved)} />
        <StatCard label="Toplam hedef" value={money(totalTarget)} />
        <StatCard label="Genel ilerleme" value={percent(totalTarget ? (totalSaved / totalTarget) * 100 : 0, { sign: false })} />
      </div>

      {loading && !data ? <Spinner /> : error ? <ErrorBox message={error} onRetry={reload} /> : !goals.length ? (
        <div className="card"><EmptyState title="Henüz hedef yok" description="Tatil, araba veya acil durum fonu için bir hedef oluşturun." /></div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {goals.map((g) => (
            <div key={g.id} className="card flex flex-col p-5">
              <div className="flex items-start justify-between gap-2">
                <p className="font-semibold text-slate-900">{g.title}</p>
                <Badge tone={GOAL_TONE[g.status]}>{LABELS.goalStatus[g.status]}</Badge>
              </div>
              <div className="mt-4 flex items-center gap-4">
                <GoalRing percent={g.progress_percentage} tone={g.status === 'COMPLETED' ? 'done' : g.status === 'OVERDUE' || g.on_track === false ? 'late' : 'brand'}>
                  <span className="num text-[20px] font-semibold leading-none">%{Math.round(g.progress_percentage)}</span>
                  <span className="text-[11px] text-slate-500">tamam</span>
                </GoalRing>
                <div className="min-w-0">
                  <p className="num text-[22px] font-semibold leading-tight text-slate-900">{money(g.current_amount, 'TRY', { decimals: 0 })}</p>
                  <p className="num text-[13px] text-slate-500">hedef {money(g.target_amount, 'TRY', { decimals: 0 })}</p>
                  <p className="num text-[13px] text-slate-500">son tarih {date(g.deadline)}</p>
                </div>
              </div>
              {(() => {
                const f = goalForecastText(g);
                return (
                  <p className={`mt-4 rounded-lg px-3 py-2 text-[13px] ${f.tone === 'negative' ? 'bg-red-50 text-red-700' : f.tone === 'positive' ? 'bg-emerald-50 text-emerald-800' : 'bg-slate-50 text-slate-600'}`}>
                    {g.status === 'OVERDUE' ? `Hedef tarihi geçti; ${money(g.remaining_amount, 'TRY', { decimals: 0 })} eksik.` : f.text}
                  </p>
                );
              })()}
              {g.status === 'ACTIVE' && g.monthly_pace > 0 && (
                <p className="mt-2 text-[12.5px] text-slate-500">Şimdiye kadar ayda ortalama <b className="num text-slate-700">{money(g.monthly_pace, 'TRY', { decimals: 0 })}</b> biriktirdiniz.</p>
              )}
              {g.notes && <p className="mt-1 text-[12.5px] italic text-slate-500">{g.notes}</p>}
              <div className="mt-4 flex flex-wrap gap-1 border-t border-slate-100 pt-3">
                <Button size="sm" variant="ghost" disabled={g.status === 'COMPLETED'} onClick={() => setMoving({ goal: g, mode: 'deposit' })}>Ekle</Button>
                <Button size="sm" variant="ghost" disabled={g.current_amount <= 0} onClick={() => setMoving({ goal: g, mode: 'withdraw' })}>Çek</Button>
                <Button size="sm" variant="ghost" icon={Pencil} onClick={() => { setEditing(g); setFormOpen(true); }} aria-label="Düzenle" />
                <Button size="sm" variant="ghost" icon={Trash2} className="ml-auto text-red-600 hover:bg-red-50" onClick={() => setDeleting(g)} aria-label="Sil" />
              </div>
            </div>
          ))}
        </div>
      )}

      <GoalForm open={formOpen} onClose={() => setFormOpen(false)} goal={editing} onSaved={reload} />
      <MoneyMoveForm state={moving} onClose={() => setMoving(null)} accounts={(accountsApi.data || []).filter((a) => !a.is_archived)} onSaved={() => { reload(); accountsApi.reload(); }} />
      <ConfirmDialog
        open={Boolean(deleting)}
        onClose={() => setDeleting(null)}
        onConfirm={remove}
        loading={busy}
        message={deleting?.current_amount > 0
          ? `"${deleting.title}" hedefinde ${money(deleting.current_amount)} birikim var. Silmeden önce "Çek" ile hesabınıza aktarmanız önerilir. Yine de silinsin mi?`
          : `"${deleting?.title}" hedefi silinecek.`}
      />
    </>
  );
}
