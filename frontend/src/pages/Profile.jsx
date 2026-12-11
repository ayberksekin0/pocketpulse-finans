import { useState } from 'react';
import api, { errorMessage } from '../api/client';
import { Badge, Button, Card, Field, FormError, Input, Modal, PageHeader } from '../components/ui';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import useForm from '../hooks/useForm';
import { LABELS, date } from '../utils/format';

export default function Profile() {
  const { user, setUser, logout } = useAuth();
  const toast = useToast();
  const profile = useForm({ full_name: user.full_name, email: user.email });
  const password = useForm({ current_password: '', new_password: '', new_password2: '' });
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [confirmText, setConfirmText] = useState('');
  const [deleting, setDeleting] = useState(false);

  const saveProfile = (e) => {
    e.preventDefault();
    profile.submit((v) => api.patch('/auth/me', { full_name: v.full_name, email: v.email }), {
      onSuccess: (res) => { setUser(res.data); toast.success('Profil bilgileriniz güncellendi.'); },
    });
  };

  const savePassword = (e) => {
    e.preventDefault();
    if (password.values.new_password !== password.values.new_password2) {
      password.setFormError('Yeni şifreler birbiriyle eşleşmiyor.');
      return;
    }
    password.submit((v) => api.post('/auth/change-password', { current_password: v.current_password, new_password: v.new_password }), {
      onSuccess: () => { password.reset(); toast.success('Şifreniz değiştirildi.'); },
    });
  };

  const deleteAccount = async () => {
    setDeleting(true);
    try {
      await api.delete('/auth/me');
      toast.success('Hesabınız ve tüm verileriniz silindi.');
      logout();
    } catch (err) {
      toast.error(errorMessage(err));
      setDeleting(false);
    }
  };

  return (
    <>
      <PageHeader title="Profil" description="Hesap bilgileriniz ve güvenlik ayarlarınız." />
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Kişisel bilgiler">
          <div className="mb-4 flex flex-wrap gap-2 text-sm text-slate-500">
            <Badge tone={user.role === 'ADMIN' ? 'violet' : 'gray'}>{LABELS.role[user.role]}</Badge>
            <span>Üyelik: {date(user.created_at)}</span>
          </div>
          <FormError message={profile.formError} />
          <form onSubmit={saveProfile} className="space-y-4">
            <Field label="Ad Soyad" error={profile.errors.full_name}><Input value={profile.values.full_name} onChange={profile.set('full_name')} error={profile.errors.full_name} /></Field>
            <Field label="E-posta" error={profile.errors.email}><Input type="email" value={profile.values.email} onChange={profile.set('email')} error={profile.errors.email} /></Field>
            <Button type="submit" loading={profile.submitting}>Kaydet</Button>
          </form>
        </Card>

        <Card title="Şifre değiştir">
          <FormError message={password.formError} />
          <form onSubmit={savePassword} className="space-y-4">
            <Field label="Mevcut şifre" error={password.errors.current_password}>
              <Input type="password" autoComplete="current-password" value={password.values.current_password} onChange={password.set('current_password')} />
            </Field>
            <Field label="Yeni şifre" error={password.errors.new_password} hint="En az 6 karakter">
              <Input type="password" autoComplete="new-password" value={password.values.new_password} onChange={password.set('new_password')} error={password.errors.new_password} />
            </Field>
            <Field label="Yeni şifre (tekrar)">
              <Input type="password" autoComplete="new-password" value={password.values.new_password2} onChange={password.set('new_password2')} />
            </Field>
            <Button type="submit" loading={password.submitting}>Şifreyi değiştir</Button>
          </form>
        </Card>

        <Card title="Hesabı sil" className="lg:col-span-2">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <p className="text-sm text-slate-600">Hesabınız ve tüm verileriniz (hesaplar, işlemler, bütçeler, hedefler, yatırımlar) kalıcı olarak silinir. Bu işlem geri alınamaz.</p>
            <Button variant="danger" onClick={() => { setConfirmText(''); setDeleteOpen(true); }}>Hesabımı sil</Button>
          </div>
        </Card>
      </div>

      <Modal
        open={deleteOpen}
        onClose={() => setDeleteOpen(false)}
        title="Hesabı kalıcı olarak sil"
        size="sm"
        footer={<><Button variant="secondary" onClick={() => setDeleteOpen(false)}>Vazgeç</Button><Button variant="danger" loading={deleting} disabled={confirmText !== 'SİL'} onClick={deleteAccount}>Kalıcı olarak sil</Button></>}
      >
        <p className="mb-3 text-sm text-slate-600">Onaylamak için aşağıya büyük harflerle <b>SİL</b> yazın.</p>
        <Input value={confirmText} onChange={(e) => setConfirmText(e.target.value)} aria-label="Onay" />
      </Modal>
    </>
  );
}
