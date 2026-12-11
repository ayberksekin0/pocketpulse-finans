import { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { ChevronLeft, ChevronRight, Pencil, Search, Trash2 } from 'lucide-react';
import api, { errorMessage } from '../api/client';
import { TxAmount, TxTypeBadge, txSubtitle } from '../components/finance';
import {
  Button, Card, ConfirmDialog, EmptyState, ErrorBox, Field, FormError, Input, Modal, PageHeader, Select, Spinner, StatCard,
} from '../components/ui';
import { useToast } from '../context/ToastContext';
import useApi from '../hooks/useApi';
import useForm from '../hooks/useForm';
import { LABELS, dateTime, money, toLocalInput } from '../utils/format';

const PAGE_SIZE = 20;

function TransactionForm({ open, onClose, tx, accounts, categories, onSaved }) {
  const toast = useToast();
  const form = useForm({});
  const isEdit = Boolean(tx);

  useEffect(() => {
    if (!open) return;
    form.reset(tx ? {
      transaction_type: tx.transaction_type,
      account_id: String(tx.account_id),
      category_id: String(tx.category_id),
      amount: String(tx.amount),
      transaction_date: toLocalInput(new Date(tx.transaction_date)),
      description: tx.description || '',
    } : {
      transaction_type: 'EXPENSE',
      account_id: accounts[0] ? String(accounts[0].id) : '',
      category_id: '',
      amount: '',
      transaction_date: toLocalInput(),
      description: '',
    });
  }, [open, tx]); // eslint-disable-line react-hooks/exhaustive-deps

  const v = form.values;
  const typeCategories = categories.filter((c) => c.category_type === v.transaction_type);
  const account = accounts.find((a) => String(a.id) === String(v.account_id));

  const save = (e) => {
    e.preventDefault();
    if (!v.account_id || !v.category_id) {
      form.setFormError('Lütfen hesap ve kategori seçin.');
      return;
    }
    form.submit((values) => {
      const body = {
        transaction_type: values.transaction_type,
        account_id: Number(values.account_id),
        category_id: Number(values.category_id),
        amount: Number(values.amount),
        transaction_date: values.transaction_date || null,
        description: values.description || null,
      };
      // Düzenleme PUT (kaydın tamamı), ekleme POST ile yapılır
      return isEdit ? api.put(`/transactions/${tx.id}`, body) : api.post('/transactions', body);
    }, {
      onSuccess: (res) => {
        toast.success(isEdit ? 'İşlem güncellendi.' : `${LABELS.txType[v.transaction_type]} kaydedildi.`);
        (res.data.warnings || []).forEach((w) => toast.warning(w));
        onSaved();
        onClose();
      },
    });
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={isEdit ? 'İşlemi düzenle' : 'Gelir / gider ekle'}
      footer={<><Button variant="secondary" onClick={onClose}>Vazgeç</Button><Button type="submit" form="tx-form" loading={form.submitting}>Kaydet</Button></>}
    >
      <FormError message={form.formError} />
      <form id="tx-form" onSubmit={save} className="grid gap-4 sm:grid-cols-2">
        <div className="sm:col-span-2">
          <div className="grid grid-cols-2 gap-2 rounded-lg bg-slate-100 p-1" role="radiogroup" aria-label="İşlem türü">
            {['EXPENSE', 'INCOME'].map((t) => (
              <button
                key={t}
                type="button"
                role="radio"
                aria-checked={v.transaction_type === t}
                onClick={() => form.setValues((x) => ({ ...x, transaction_type: t, category_id: '' }))}
                className={`rounded-md py-2 text-sm font-medium transition ${v.transaction_type === t
                  ? (t === 'EXPENSE' ? 'bg-surface text-red-600 shadow-sm' : 'bg-surface text-emerald-700 shadow-sm')
                  : 'text-slate-500 hover:text-slate-700'}`}
              >
                {t === 'EXPENSE' ? 'Gider' : 'Gelir'}
              </button>
            ))}
          </div>
        </div>
        <Field label={`Tutar${account ? ` (${account.currency})` : ''}`} error={form.errors.amount}>
          <Input type="number" step="0.01" min="0" inputMode="decimal" value={v.amount ?? ''} onChange={form.set('amount')} error={form.errors.amount} autoFocus />
        </Field>
        <Field label="Tarih" error={form.errors.transaction_date}>
          <Input type="datetime-local" value={v.transaction_date ?? ''} max={toLocalInput()} onChange={form.set('transaction_date')} error={form.errors.transaction_date} />
        </Field>
        <Field label="Hesap" error={form.errors.account_id}>
          <Select value={v.account_id ?? ''} onChange={form.set('account_id')}>
            <option value="">Seçin…</option>
            {accounts.map((a) => <option key={a.id} value={a.id}>{a.name} ({money(a.balance, a.currency)})</option>)}
          </Select>
        </Field>
        <Field label="Kategori" error={form.errors.category_id}>
          <Select value={v.category_id ?? ''} onChange={form.set('category_id')}>
            <option value="">Seçin…</option>
            {typeCategories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </Select>
        </Field>
        <div className="sm:col-span-2">
          <Field label="Açıklama (isteğe bağlı)" error={form.errors.description}>
            <Input value={v.description ?? ''} onChange={form.set('description')} placeholder="Örn. Haftalık market alışverişi" />
          </Field>
        </div>
      </form>
    </Modal>
  );
}

export default function Transactions() {
  const toast = useToast();
  const [filters, setFilters] = useState({ transaction_type: '', account_id: '', category_id: '', start_date: '', end_date: '' });
  const [searchInput, setSearchInput] = useState('');
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(0);
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [deleting, setDeleting] = useState(null);
  const [busy, setBusy] = useState(false);

  // Arama kutusu: her tuşta değil, yazmayı bıraktıktan 400 ms sonra arar
  useEffect(() => {
    const id = setTimeout(() => { setSearch(searchInput.trim()); setPage(0); }, 400);
    return () => clearTimeout(id);
  }, [searchInput]);

  const params = useMemo(() => {
    const p = { limit: PAGE_SIZE, offset: page * PAGE_SIZE };
    Object.entries(filters).forEach(([k, v]) => { if (v) p[k] = v; });
    if (search) p.search = search;
    return p;
  }, [filters, search, page]);
  const summaryParams = useMemo(() => {
    const p = {};
    if (filters.start_date) p.start_date = filters.start_date;
    if (filters.end_date) p.end_date = filters.end_date;
    return p;
  }, [filters.start_date, filters.end_date]);

  const { data, loading, error, reload } = useApi('/transactions', { params });
  const summary = useApi('/transactions/summary', { params: summaryParams });
  const accountsApi = useApi('/accounts');
  const categoriesApi = useApi('/categories');
  const accounts = accountsApi.data || [];
  const categories = categoriesApi.data || [];

  // Üst menüdeki "Gelir / gider" butonu bu sayfayı ?yeni=1 ile açar → form doğrudan açılır
  const [searchParams, setSearchParams] = useSearchParams();
  useEffect(() => {
    if (searchParams.get('yeni') && accountsApi.data) {
      setEditing(null);
      setFormOpen(true);
      setSearchParams({}, { replace: true });
    }
  }, [searchParams, accountsApi.data, setSearchParams]);

  const setFilter = (k) => (e) => { setFilters((f) => ({ ...f, [k]: e.target.value })); setPage(0); };
  const refreshAll = () => { reload(); summary.reload(); accountsApi.reload(); };

  const remove = async () => {
    setBusy(true);
    try {
      await api.delete(`/transactions/${deleting.id}`);
      toast.success('İşlem silindi.');
      refreshAll();
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setBusy(false);
      setDeleting(null);
    }
  };

  const total = data?.total || 0;
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const s = summary.data;

  return (
    <>
      <PageHeader
        title="Gelir & Gider"
        description="Tüm para hareketleriniz. Yatırım alım/satımları ve transferler ilgili sayfalardan otomatik kaydedilir."
        actions={<Button onClick={() => { setEditing(null); setFormOpen(true); }} disabled={!accounts.length}>Yeni işlem</Button>}
      />

      {s && (
        <div className="mb-6 grid gap-4 sm:grid-cols-3">
          <StatCard label="Toplam gelir" tone="positive" value={money(s.total_income)} hint={filters.start_date || filters.end_date ? 'Seçili tarih aralığı' : 'Tüm zamanlar'} />
          <StatCard label="Toplam gider" tone="negative" value={money(s.total_expense)} />
          <StatCard label="Net nakit akışı" tone={s.net_cash_flow >= 0 ? 'positive' : 'negative'} value={money(s.net_cash_flow)} />
        </div>
      )}

      <Card bodyClass="p-0">
        <div className="grid gap-3 border-b border-slate-100 p-4 sm:grid-cols-2 lg:grid-cols-6">
          <div className="relative lg:col-span-2">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <Input className="pl-9" placeholder="Açıklamada ara…" value={searchInput} onChange={(e) => setSearchInput(e.target.value)} aria-label="Ara" />
          </div>
          <Select value={filters.transaction_type} onChange={setFilter('transaction_type')} aria-label="İşlem türü">
            <option value="">Tüm türler</option>
            {Object.entries(LABELS.txType).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </Select>
          <Select value={filters.account_id} onChange={setFilter('account_id')} aria-label="Hesap">
            <option value="">Tüm hesaplar</option>
            {accounts.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
          </Select>
          <Input type="date" value={filters.start_date} onChange={setFilter('start_date')} aria-label="Başlangıç tarihi" />
          <Input type="date" value={filters.end_date} onChange={setFilter('end_date')} aria-label="Bitiş tarihi" />
        </div>

        {loading && !data ? <Spinner /> : error ? <div className="p-4"><ErrorBox message={error} onRetry={reload} /></div> : !data.items.length ? (
          <EmptyState title="İşlem bulunamadı" description="Filtreleri değiştirin veya yeni bir gelir/gider ekleyin." />
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-100">
              <thead className="bg-slate-50">
                <tr>
                  <th className="table-th">Tarih</th>
                  <th className="table-th">Açıklama</th>
                  <th className="table-th">Tür</th>
                  <th className="table-th text-right">Tutar</th>
                  <th className="table-th w-24"><span className="sr-only">İşlemler</span></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.items.map((t) => {
                  const editable = t.transaction_type === 'INCOME' || t.transaction_type === 'EXPENSE';
                  const deletable = editable || (t.transaction_type === 'TRANSFER' && !t.goal_id);
                  return (
                    <tr key={t.id} className="hover:bg-slate-50/60">
                      <td className="table-td whitespace-nowrap text-slate-500">{dateTime(t.transaction_date)}</td>
                      <td className="table-td">
                        <p className="font-medium text-slate-800">{t.description || '—'}</p>
                        <p className="text-xs text-slate-500">{txSubtitle(t)}</p>
                      </td>
                      <td className="table-td"><TxTypeBadge type={t.transaction_type} /></td>
                      <td className="table-td whitespace-nowrap text-right"><TxAmount tx={t} /></td>
                      <td className="table-td">
                        <div className="flex justify-end gap-1">
                          {editable && (
                            <button className="rounded p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800" onClick={() => { setEditing(t); setFormOpen(true); }} aria-label="Düzenle" title="Düzenle">
                              <Pencil className="h-4 w-4" />
                            </button>
                          )}
                          {deletable && (
                            <button className="rounded p-1.5 text-slate-500 hover:bg-red-50 hover:text-red-600" onClick={() => setDeleting(t)} aria-label="Sil" title="Sil">
                              <Trash2 className="h-4 w-4" />
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {data && total > 0 && (
          <div className="flex items-center justify-between border-t border-slate-100 px-4 py-3 text-sm text-slate-600">
            <span>{total} kayıttan {page * PAGE_SIZE + 1}–{Math.min(total, (page + 1) * PAGE_SIZE)} arası</span>
            <div className="flex items-center gap-2">
              <Button size="sm" variant="secondary" icon={ChevronLeft} disabled={page === 0} onClick={() => setPage((p) => p - 1)} aria-label="Önceki sayfa" />
              <span>{page + 1} / {pages}</span>
              <Button size="sm" variant="secondary" icon={ChevronRight} disabled={page + 1 >= pages} onClick={() => setPage((p) => p + 1)} aria-label="Sonraki sayfa" />
            </div>
          </div>
        )}
      </Card>

      <TransactionForm
        open={formOpen}
        onClose={() => setFormOpen(false)}
        tx={editing}
        accounts={accounts.filter((a) => !a.is_archived)}
        categories={categories}
        onSaved={refreshAll}
      />
      <ConfirmDialog
        open={Boolean(deleting)}
        onClose={() => setDeleting(null)}
        onConfirm={remove}
        loading={busy}
        message={`"${deleting?.description || 'Bu işlem'}" (${deleting ? money(deleting.amount, deleting.currency) : ''}) silinecek ve hesap bakiyesi buna göre güncellenecek.`}
      />
    </>
  );
}
