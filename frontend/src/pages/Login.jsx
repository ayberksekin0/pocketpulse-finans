import { Link, useLocation, useNavigate } from 'react-router-dom';
import AuthShell from '../components/AuthShell';
import { Button, Field, FormError, Input } from '../components/ui';
import { useAuth } from '../context/AuthContext';
import useForm from '../hooks/useForm';

export default function Login() {
  const { login, sessionExpired, clearSessionExpired } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const form = useForm({ email: '', password: '' });

  const onSubmit = (e) => {
    e.preventDefault();
    form.submit(({ email, password }) => login(email.trim(), password), {
      onSuccess: () => {
        clearSessionExpired();
        navigate(location.state?.from || '/', { replace: true });
      },
    });
  };

  return (
    <AuthShell title="Giriş yap" subtitle="E-posta adresiniz ve şifrenizle devam edin.">
      {sessionExpired && !form.formError && (
        <div className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800">
          Oturumunuzun süresi doldu. Lütfen tekrar giriş yapın.
        </div>
      )}
      <FormError message={form.formError} />
      <form onSubmit={onSubmit} className="space-y-4" noValidate>
        <Field label="E-posta" error={form.errors.email} htmlFor="email">
          <Input id="email" type="email" autoComplete="email" value={form.values.email} onChange={form.set('email')} error={form.errors.email} required />
        </Field>
        <Field label="Şifre" error={form.errors.password} htmlFor="password">
          <Input id="password" type="password" autoComplete="current-password" value={form.values.password} onChange={form.set('password')} error={form.errors.password} required />
        </Field>
        <Button type="submit" className="w-full" size="lg" loading={form.submitting} >Giriş yap</Button>
      </form>
      <Button
        type="button"
        variant="secondary"
        className="mt-3 w-full"
        size="lg"
        disabled={form.submitting}
        onClick={() => {
          form.setValues({ email: 'demo@pocketpulse.com', password: 'password123' });
          form.submit(() => login('demo@pocketpulse.com', 'password123'), {
            onSuccess: () => { clearSessionExpired(); navigate('/', { replace: true }); },
          });
        }}
      >
        Demo hesabıyla dene
      </Button>
      <p className="mt-6 text-center text-sm text-slate-600">
        Hesabınız yok mu? <Link to="/kayit" className="link">Kayıt olun</Link>
      </p>
    </AuthShell>
  );
}
