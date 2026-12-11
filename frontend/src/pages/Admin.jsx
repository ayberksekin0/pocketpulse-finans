import { useState } from 'react';
import { Trash2 } from 'lucide-react';
import api, { errorMessage } from '../api/client';
import { Badge, Button, Card, ConfirmDialog, ErrorBox, Field, FormError, Input, Modal, PageHeader, Select, Spinner, StatCard } from '../components/ui';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import useApi from '../hooks/useApi';
import useForm from '../hooks/useForm';
import { LABELS, date, dateTime } from '../utils/format';

function SystemCategoryForm({ open, onClose }) {
  const toast = useToast();
  const form = useForm({ name: '', category_type: 'EXPENSE', color: '#64748B' });
  const save = (e) => {
    e.preventDefault();
    form.submit((v) => api.post('/admin/categories', v), {
      onSuccess: () => { toast.success('Sistem kategorisi oluşturuldu; tüm kullanıcılar görebilir.'); form.reset(); onClose(); },
    });
  };
  return (
    <Modal open={open} onClose={onClose} size="sm" title="Sistem kategorisi ekle"
      footer={<><Button variant="secondary" onClick={onClose}>Vazgeç</Button><Button type="submit" form="sys-cat" loading={form.submitting}>Kaydet</Button></>}>
      <FormError message={form.formError} />
      <form id="sys-cat" onSubmit={save} className="space-y-4">
        <Field label="Ad" error={form.errors.name}><Input value={form.values.name} onChange={form.set('name')} error={form.errors.name} /></Field>
        <Field label="Tür">
          <Select value={form.values.category_type} onChange={form.set('category_type')}>
            <option value="EXPENSE">Gider</option><option value="INCOME">Gelir</option>
          </Select>
        </Field>
      </form>
    </Modal>
  );
}

export default function Admin() {
  const toast = useToast();
  const { user: me } = useAuth();
  const stats = useApi('/admin/stats');
  const users = useApi('/admin/users');
  const backups = useApi('/admin/backups');
  const [catOpen, setCatOpen] = useState(false);
  const [deleting, setDeleting] = useState(null);
  const [busy, setBusy] = useState(false);

  const updateUser = async (u, changes, message) => {
    try {
      await api.patch(`/admin/users/${u.id}`, changes);
      toast.success(message);
      users.reload({ silent: true });
      stats.reload({ silent: true });
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  const removeUser = async () => {
    setBusy(true);
    try {
      await api.delete(`/admin/users/${deleting.id}`);
      toast.success('Kullanıcı ve tüm verileri silindi.');
      users.reload();
      stats.reload();
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setBusy(false);
      setDeleting(null);
    }
  };

  const createBackup = async () => {
    try {
      const res = await api.post('/admin/backups');
      toast.success(`Yedek alındı: ${res.data.file}`);
      backups.reload();
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  const s = stats.data;
  return (
    <>
      <PageHeader title="Yönetim" description="Yalnızca yönetici rolündeki kullanıcılar bu sayfayı görebilir."
        actions={<><Button variant="secondary" onClick={createBackup}>Şimdi yedek al</Button><Button onClick={() => setCatOpen(true)}>Sistem kategorisi</Button></>} />

      {s && (
        <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <StatCard label="Kullanıcılar" value={s.total_users} hint={`${s.active_users} aktif, ${s.admin_users} yönetici`} />
          <StatCard label="İşlemler" value={s.total_transactions} hint={`${s.total_accounts} hesap`} />
          <StatCard label="Bütçe / Hedef" value={`${s.total_budgets} / ${s.total_goals}`} />
          <StatCard label="Portföy / Varlık" value={`${s.total_portfolios} / ${s.total_assets}`} hint={`${s.system_category_count} sistem kategorisi`} />
        </div>
      )}

      <Card title="Kullanıcılar" bodyClass="p-0">
        {users.loading && !users.data ? <Spinner /> : users.error ? <div className="p-4"><ErrorBox message={users.error} onRetry={users.reload} /></div> : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-100">
              <thead className="bg-slate-50">
                <tr>
                  <th className="table-th">Kullanıcı</th>
                  <th className="table-th">Rol</th>
                  <th className="table-th">Durum</th>
                  <th className="table-th text-right">Kayıt</th>
                  <th className="table-th text-right">Hesap / İşlem</th>
                  <th className="table-th text-right"><span className="sr-only">İşlemler</span></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {users.data.map((u) => {
                  const self = u.id === me.id;
                  return (
                    <tr key={u.id}>
                      <td className="table-td"><p className="font-medium text-slate-800">{u.full_name}{self && ' (siz)'}</p><p className="text-xs text-slate-500">{u.email}</p></td>
                      <td className="table-td"><Badge tone={u.role === 'ADMIN' ? 'violet' : 'gray'}>{LABELS.role[u.role]}</Badge></td>
                      <td className="table-td"><Badge tone={u.is_active ? 'green' : 'red'}>{u.is_active ? 'Aktif' : 'Askıda'}</Badge></td>
                      <td className="table-td text-right text-slate-500">{date(u.created_at)}</td>
                      <td className="table-td num text-right">{u.account_count} / {u.transaction_count}</td>
                      <td className="table-td">
                        {!self && (
                          <div className="flex justify-end gap-1">
                            <Button size="sm" variant="secondary" onClick={() => updateUser(u, { is_active: !u.is_active }, u.is_active ? 'Kullanıcı askıya alındı.' : 'Kullanıcı aktifleştirildi.')}>
                              {u.is_active ? 'Askıya al' : 'Aktifleştir'}
                            </Button>
                            <Button size="sm" variant="secondary" onClick={() => updateUser(u, { role: u.role === 'ADMIN' ? 'USER' : 'ADMIN' }, 'Rol güncellendi.')}>
                              {u.role === 'ADMIN' ? 'Yöneticiliği kaldır' : 'Yönetici yap'}
                            </Button>
                            <Button size="sm" variant="ghost" icon={Trash2} className="text-red-600 hover:bg-red-50" onClick={() => setDeleting(u)} aria-label="Sil" />
                          </div>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card title="Veritabanı yedekleri" className="mt-6" bodyClass="p-0">
        <p className="px-5 pt-3 text-sm text-slate-500">SQLite ile çalışırken sistem her gün otomatik yedek alır ve son 7 yedeği saklar. PostgreSQL ile yayında yedekleri veritabanı sağlayıcısı (ör. Render) alır.</p>
        {backups.data?.length ? (
          <ul className="divide-y divide-slate-100">
            {backups.data.map((b) => (
              <li key={b.file} className="flex justify-between px-5 py-2.5 text-sm">
                <span className="font-mono text-slate-700">{b.file}</span>
                <span className="text-slate-500">{dateTime(b.created_at)}, {(b.size_bytes / 1024).toFixed(0)} KB</span>
              </li>
            ))}
          </ul>
        ) : <p className="px-5 py-4 text-sm text-slate-500">Henüz yedek yok.</p>}
      </Card>

      <SystemCategoryForm open={catOpen} onClose={() => setCatOpen(false)} />
      <ConfirmDialog open={Boolean(deleting)} onClose={() => setDeleting(null)} onConfirm={removeUser} loading={busy}
        message={`${deleting?.full_name} (${deleting?.email}) ve tüm verileri kalıcı olarak silinecek.`} />
    </>
  );
}
