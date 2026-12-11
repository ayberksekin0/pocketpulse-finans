import { Link, useNavigate } from 'react-router-dom';
import AuthShell from '../components/AuthShell';
import { Button, Field, FormError, Input } from '../components/ui';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import useForm from '../hooks/useForm';

export default function Register() {
  const { register } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const form = useForm({ full_name: '', email: '', password: '', password2: '' });

  const onSubmit = (e) => {
    e.preventDefault();
    if (form.values.password !== form.values.password2) {
      form.setFormError('Şifreler birbiriyle eşleşmiyor.');
      return;
    }
    form.submit(({ full_name, email, password }) => register(full_name.trim(), email.trim(), password), {
      onSuccess: (user) => {
        toast.success(`Hoş geldiniz ${user.full_name}! Hesabınız oluşturuldu.`);
        navigate('/', { replace: true });
      },
    });
  };

  return (
    <AuthShell title="Kayıt ol" subtitle="Hesabınız açıldığında bir nakit cüzdan ve bir yatırım portföyü hazır olur.">
      <FormError message={form.formError} />
      <form onSubmit={onSubmit} className="space-y-4" noValidate>
        <Field label="Ad Soyad" error={form.errors.full_name} htmlFor="full_name">
          <Input id="full_name" autoComplete="name" value={form.values.full_name} onChange={form.set('full_name')} error={form.errors.full_name} />
        </Field>
        <Field label="E-posta" error={form.errors.email} htmlFor="email">
          <Input id="email" type="email" autoComplete="email" value={form.values.email} onChange={form.set('email')} error={form.errors.email} />
        </Field>
        <Field label="Şifre" error={form.errors.password} hint="En az 6 karakter" htmlFor="password">
          <Input id="password" type="password" autoComplete="new-password" value={form.values.password} onChange={form.set('password')} error={form.errors.password} />
        </Field>
        <Field label="Şifre (tekrar)" htmlFor="password2">
          <Input id="password2" type="password" autoComplete="new-password" value={form.values.password2} onChange={form.set('password2')} />
        </Field>
        <Button type="submit" className="w-full" size="lg" loading={form.submitting} >Hesap oluştur</Button>
      </form>
      <p className="mt-6 text-center text-sm text-slate-600">
        Zaten hesabınız var mı? <Link to="/giris" className="link">Giriş yapın</Link>
      </p>
    </AuthShell>
  );
}
