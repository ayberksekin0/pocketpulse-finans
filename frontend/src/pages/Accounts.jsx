import { useEffect, useState } from 'react';
import useOpenFromQuery from '../hooks/useOpenFromQuery';
import { Trash2 } from 'lucide-react';
import api, { errorMessage } from '../api/client';
import {
  Badge, Button, ConfirmDialog, EmptyState, ErrorBox, Field, FormError, Input, Modal, PageHeader, Select, Spinner, StatCard,
} from '../components/ui';
import { useToast } from '../context/ToastContext';
import useApi from '../hooks/useApi';
import useForm from '../hooks/useForm';
import { LABELS, money } from '../utils/format';

const EMPTY = { name: '', account_type: 'BANK', currency: 'TRY', opening_balance: '0', credit_limit: '0', description: '' };

function AccountForm({ open, onClose, account, onSaved }) {
  const toast = useToast();
  const form = useForm(EMPTY);
  const isEdit = Boolean(account);

  // Modal her açıldığında formu doldur (düzenlemede mevcut değerler, yenide boş form)
  useEffect(() => {
    if (!open) return;
    form.reset(account ? {
      name: account.name, account_type: account.account_type, currency: account.currency,
      opening_balance: String(account.opening_balance), credit_limit: String(account.credit_limit),
      description: account.description || '',
    } : EMPTY);
  }, [open, account]); // eslint-disable-line react-hooks/exhaustive-deps

  const v = form.values;
  const isCard = v.account_type === 'CREDIT_CARD';

  const save = (e) => {
    e.preventDefault();
    form.submit(async (values) => {
      const body = {
        name: values.name,
        account_type: values.account_type,
        currency: values.currency,
        opening_balance: Number(values.opening_balance || 0),
        credit_limit: isCard ? Number(values.credit_limit || 0) : 0,
        description: values.description || null,
      };
      return isEdit ? api.patch(`/accounts/${account.id}`, body) : api.post('/accounts', body);
    }, {
      onSuccess: () => {
        toast.success(isEdit ? 'Hesap güncellendi.' : 'Hesap oluşturuldu.');
        onSaved();
        onClose();
      },
    });
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={isEdit ? 'Hesabı düzenle' : 'Yeni hesap'}
      footer={<><Button variant="secondary" onClick={onClose}>Vazgeç</Button><Button type="submit" form="account-form" loading={form.submitting}>Kaydet</Button></>}
    >
      <FormError message={form.formError} />
      <form id="account-form" onSubmit={save} className="grid gap-4 sm:grid-cols-2">
        <div className="sm:col-span-2">
          <Field label="Hesap adı" error={form.errors.name}>
            <Input value={v.name} onChange={form.set('name')} placeholder="Örn. Ziraat Vadesiz" error={form.errors.name} />
          </Field>
        </div>
        <Field label="Hesap türü" error={form.errors.account_type}>
          <Select value={v.account_type} onChange={form.set('account_type')}>
            {Object.entries(LABELS.accountType).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </Select>
        </Field>
        <Field label="Para birimi" error={form.errors.currency} hint={isEdit && account.transaction_count ? 'İşlemi olan hesabın para birimi değiştirilemez' : undefined}>
          <Select value={v.currency} onChange={form.set('currency')} disabled={isEdit && account.transaction_count > 0}>
            {['TRY', 'USD', 'EUR', 'GBP'].map((c) => <option key={c}>{c}</option>)}
          </Select>
        </Field>
        <Field label="Açılış bakiyesi" error={form.errors.opening_balance} hint={isCard ? 'Kart borcu varsa eksi değer girin' : 'Hesaptaki mevcut para'}>
          <Input type="number" step="0.01" value={v.opening_balance} onChange={form.set('opening_balance')} error={form.errors.opening_balance} />
        </Field>
        {isCard && (
          <Field label="Kredi limiti" error={form.errors.credit_limit}>
            <Input type="number" step="0.01" min="0" value={v.credit_limit} onChange={form.set('credit_limit')} error={form.errors.credit_limit} />
          </Field>
        )}
        <div className="sm:col-span-2">
          <Field label="Açıklama (isteğe bağlı)" error={form.errors.description}>
            <Input value={v.description} onChange={form.set('description')} />
          </Field>
        </div>
      </form>
    </Modal>
  );
}

function TransferForm({ open, onClose, accounts, onSaved }) {
  const toast = useToast();
  const form = useForm({ from_account_id: '', to_account_id: '', amount: '', description: '' });
  const v = form.values;
  const from = accounts.find((a) => String(a.id) === String(v.from_account_id));

  const save = (e) => {
    e.preventDefault();
    if (!v.from_account_id || !v.to_account_id) {
      form.setFormError('Lütfen kaynak ve hedef hesabı seçin.');
      return;
    }
    form.submit((values) => api.post('/accounts/transfer', {
      from_account_id: Number(values.from_account_id),
      to_account_id: Number(values.to_account_id),
      amount: Number(values.amount),
      description: values.description || null,
    }), {
      onSuccess: () => {
        toast.success('Transfer yapıldı.');
        form.reset();
        onSaved();
        onClose();
      },
    });
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Hesaplar arası transfer"
      footer={<><Button variant="secondary" onClick={onClose}>Vazgeç</Button><Button type="submit" form="transfer-form" loading={form.submitting}>Transfer yap</Button></>}
    >
      <FormError message={form.formError} />
      <form id="transfer-form" onSubmit={save} className="space-y-4">
        <Field label="Gönderen hesap">
          <Select value={v.from_account_id} onChange={form.set('from_account_id')}>
            <option value="">Seçin…</option>
            {accounts.map((a) => <option key={a.id} value={a.id}>{a.name} ({money(a.balance, a.currency)})</option>)}
          </Select>
        </Field>
        <Field label="Alan hesap" hint="Yalnızca aynı para birimindeki hesaplar arasında transfer yapılabilir">
          <Select value={v.to_account_id} onChange={form.set('to_account_id')}>
            <option value="">Seçin…</option>
            {accounts.filter((a) => String(a.id) !== String(v.from_account_id) && (!from || a.currency === from.currency))
              .map((a) => <option key={a.id} value={a.id}>{a.name} ({a.currency})</option>)}
          </Select>
        </Field>
        <Field label={`Tutar${from ? ` (${from.currency})` : ''}`} error={form.errors.amount}>
          <Input type="number" step="0.01" min="0" value={v.amount} onChange={form.set('amount')} error={form.errors.amount} />
        </Field>
        <Field label="Açıklama (isteğe bağlı)">
          <Input value={v.description} onChange={form.set('description')} placeholder="Örn. ATM'den nakit çekim" />
        </Field>
      </form>
    </Modal>
  );
}

export default function Accounts() {
  const toast = useToast();
  const [showArchived, setShowArchived] = useState(false);
  const { data, loading, error, reload } = useApi('/accounts', { params: { include_archived: showArchived } });
  const [editing, setEditing] = useState(null);
  const [formOpen, setFormOpen] = useState(false);
  useOpenFromQuery(() => { setEditing(null); setFormOpen(true); });
  const [transferOpen, setTransferOpen] = useState(false);
  const [deleting, setDeleting] = useState(null);
  const [busy, setBusy] = useState(false);

  const accounts = data || [];
  const active = accounts.filter((a) => !a.is_archived);
  const total = active.reduce((s, a) => s + a.balance_in_base, 0);

  const toggleArchive = async (a) => {
    try {
      await api.patch(`/accounts/${a.id}`, { is_archived: !a.is_archived });
      toast.success(a.is_archived ? 'Hesap arşivden çıkarıldı.' : 'Hesap arşivlendi.');
      reload();
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  const remove = async () => {
    setBusy(true);
    try {
      await api.delete(`/accounts/${deleting.id}`);
      toast.success('Hesap silindi.');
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
        title="Hesaplar"
        description="Nakit, banka, birikim hesaplarınız ve kredi kartlarınız. Bakiyeler işlemlerinizden otomatik hesaplanır."
        actions={
          <>
            <Button variant="secondary" onClick={() => setTransferOpen(true)} disabled={active.length < 2}>Transfer</Button>
            <Button onClick={() => { setEditing(null); setFormOpen(true); }}>Yeni hesap</Button>
          </>
        }
      />

      <div className="mb-6 grid gap-4 sm:grid-cols-3">
        <StatCard label="Toplam bakiye (TL karşılığı)" value={money(total)} />
        <StatCard label="Aktif hesap" value={active.length} />
        <StatCard
          label="Kredi kartı borcu"
          tone="negative"
          value={money(active.filter((a) => a.account_type === 'CREDIT_CARD' && a.balance < 0).reduce((s, a) => s + a.balance_in_base, 0))}
        />
      </div>

      <label className="mb-4 inline-flex items-center gap-2 text-sm text-slate-600">
        <input type="checkbox" checked={showArchived} onChange={(e) => setShowArchived(e.target.checked)} className="rounded border-slate-300" />
        Arşivlenmiş hesapları da göster
      </label>

      {loading && !data ? <Spinner /> : error ? <ErrorBox message={error} onRetry={reload} /> : !accounts.length ? (
        <div className="card"><EmptyState title="Hesap yok" description="İlk hesabınızı ekleyin." /></div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {accounts.map((a) => (
            <div key={a.id} className={`card flex flex-col p-5 ${a.is_archived ? 'opacity-60' : ''}`}>
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="truncate font-semibold text-slate-900">{a.name}</p>
                  <p className="text-sm text-slate-500">{LABELS.accountType[a.account_type]}, {a.currency}</p>
                </div>
                {a.is_archived && <Badge>Arşivde</Badge>}
              </div>
              <p className={`num mt-4 text-2xl font-bold ${a.balance < 0 ? 'text-red-600' : 'text-slate-900'}`}>{money(a.balance, a.currency)}</p>
              <div className="mt-1 space-y-0.5 text-xs text-slate-500">
                {a.currency !== 'TRY' && <p>≈ {money(a.balance_in_base)} (güncel kur)</p>}
                {a.account_type === 'CREDIT_CARD' && <p>Limit {money(a.credit_limit, a.currency)}, kullanılabilir {money(a.available_balance, a.currency)}</p>}
                <p>{a.transaction_count} işlem</p>{a.description && <p>{a.description}</p>}
              </div>
              <div className="mt-4 flex gap-1 border-t border-slate-100 pt-3">
                <Button size="sm" variant="ghost" onClick={() => { setEditing(a); setFormOpen(true); }}>Düzenle</Button>
                <Button size="sm" variant="ghost" onClick={() => toggleArchive(a)}>
                  {a.is_archived ? 'Geri al' : 'Arşivle'}
                </Button>
                <Button size="sm" variant="ghost" icon={Trash2} className="ml-auto text-red-600 hover:bg-red-50" onClick={() => setDeleting(a)} aria-label="Sil" />
              </div>
            </div>
          ))}
        </div>
      )}

      <AccountForm open={formOpen} onClose={() => setFormOpen(false)} account={editing} onSaved={reload} />
      <TransferForm open={transferOpen} onClose={() => setTransferOpen(false)} accounts={active} onSaved={reload} />
      <ConfirmDialog
        open={Boolean(deleting)}
        onClose={() => setDeleting(null)}
        onConfirm={remove}
        loading={busy}
        message={`"${deleting?.name}" hesabı silinecek. İşlem geçmişi olan hesaplar silinemez; bunun yerine arşivleyebilirsiniz.`}
      />
    </>
  );
}
