// Uygulama genelinde kullanılan arayüz bileşenleri
import { useEffect } from 'react';
import { AlertCircle, Loader2, X } from 'lucide-react';
import clsx from 'clsx';
import { percent } from '../utils/format';

export function Button({ variant = 'primary', size = 'md', loading, icon: Icon, children, className, ...props }) {
  const variants = {
    primary: 'bg-brand-600 text-white hover:bg-brand-700 active:bg-brand-800 dark:bg-brand-500 dark:hover:bg-brand-400',
    secondary: 'bg-surface text-slate-800 border border-slate-300 hover:border-slate-400 hover:bg-slate-50',
    danger: 'bg-red-600 text-white hover:bg-red-700',
    ghost: 'text-slate-600 hover:bg-slate-100 hover:text-slate-900',
  };
  const sizes = {
    sm: 'h-8 px-2.5 text-[13px]',
    md: 'h-10 px-4 text-sm',
    lg: 'h-11 px-5 text-[15px]',
  };
  return (
    <button
      className={clsx(
        'inline-flex shrink-0 items-center justify-center gap-2 rounded-lg font-medium transition-colors',
        'disabled:cursor-not-allowed disabled:opacity-50',
        variants[variant], sizes[size], className,
      )}
      disabled={loading || props.disabled}
      {...props}
    >
      {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : Icon ? <Icon className="h-4 w-4" strokeWidth={2} /> : null}
      {children}
    </button>
  );
}

export function Card({ title, description, actions, children, className, bodyClass = 'p-5' }) {
  return (
    <section className={clsx('card', className)}>
      {(title || actions) && (
        <header className="flex flex-wrap items-start justify-between gap-3 px-5 pt-4">
          <div>
            {title && <h2 className="text-base font-semibold">{title}</h2>}
            {description && <p className="mt-0.5 text-sm text-slate-500">{description}</p>}
          </div>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={bodyClass}>{children}</div>
    </section>
  );
}

export function PageHeader({ title, description, actions }) {
  return (
    <div className="mb-7 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
      <div className="max-w-2xl">
        <h1 className="text-[28px] font-semibold leading-tight tracking-tight">{title}</h1>
        {description && <p className="mt-1.5 text-[15px] text-slate-500">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

export function StatCard({ label, value, hint, tone = 'default' }) {
  const tones = {
    default: 'text-slate-900', positive: 'text-emerald-700', negative: 'text-red-600', info: 'text-accent',
  };
  return (
    <div className="card px-5 py-4">
      <p className="text-[13px] font-medium text-slate-500">{label}</p>
      <p className={clsx('num mt-1 text-[28px] font-semibold leading-tight', tones[tone])}>{value}</p>
      {hint && <div className="mt-1 text-[13px] text-slate-500">{hint}</div>}
    </div>
  );
}

export function Field({ label, error, hint, children, htmlFor }) {
  return (
    <div>
      {label && <label className="label" htmlFor={htmlFor}>{label}</label>}
      {children}
      {error ? <p className="mt-1.5 text-[13px] text-red-600">{error}</p> : hint ? <p className="mt-1.5 text-[13px] text-slate-500">{hint}</p> : null}
    </div>
  );
}

export function Input({ error, className, ...props }) {
  return <input className={clsx('input', error && 'input-error', className)} {...props} />;
}

export function Select({ error, className, children, ...props }) {
  return <select className={clsx('input', error && 'input-error', className)} {...props}>{children}</select>;
}

export function Badge({ tone = 'gray', children }) {
  const tones = {
    gray: 'bg-slate-100 text-slate-700',
    green: 'bg-emerald-50 text-emerald-800',
    red: 'bg-red-50 text-red-700',
    amber: 'bg-saffron-50 text-saffron-800',
    blue: 'bg-accent-soft text-accent',
    violet: 'bg-[#F1ECF6] text-[#55407A] dark:bg-[#2A2235] dark:text-[#CDBDE6]',
  };
  return <span className={clsx('inline-flex items-center whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium', tones[tone])}>{children}</span>;
}

export function Change({ value, className }) {
  const v = Number(value || 0);
  return (
    <span className={clsx('num font-medium', v > 0 ? 'text-emerald-700' : v < 0 ? 'text-red-600' : 'text-slate-500', className)}>
      {percent(v)}
    </span>
  );
}

export function ProgressBar({ value, tone = 'green' }) {
  const tones = { green: 'bg-brand-500', blue: 'bg-brand-500', amber: 'bg-saffron-500', red: 'bg-red-500' };
  const width = Math.max(0, Math.min(100, Number(value || 0)));
  return (
    <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100" role="progressbar" aria-valuenow={Math.round(width)} aria-valuemin={0} aria-valuemax={100}>
      <div className={clsx('h-full rounded-full transition-[width] duration-500', tones[tone])} style={{ width: `${width}%` }} />
    </div>
  );
}

export function Spinner({ label = 'Yükleniyor' }) {
  return (
    <div className="flex items-center justify-center gap-2 py-14 text-sm text-slate-500" role="status">
      <Loader2 className="h-5 w-5 animate-spin text-accent" /> {label}
    </div>
  );
}

export function ErrorBox({ message, onRetry }) {
  return (
    <div className="flex flex-col items-center gap-3 rounded-panel border border-red-200 bg-red-50 px-4 py-8 text-center text-sm text-red-700">
      <AlertCircle className="h-6 w-6" />
      <p>{message}</p>
      {onRetry && <Button variant="secondary" size="sm" onClick={() => onRetry()}>Tekrar dene</Button>}
    </div>
  );
}

export function EmptyState({ title, description, action }) {
  return (
    <div className="flex flex-col items-center px-4 py-10 text-center">
      <p className="font-medium text-slate-800">{title}</p>
      {description && <p className="mt-1 max-w-sm text-sm text-slate-500">{description}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function Modal({ open, title, onClose, children, footer, size = 'md' }) {
  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => e.key === 'Escape' && onClose?.();
    document.addEventListener('keydown', onKey);
    document.body.style.overflow = 'hidden';
    return () => {
      document.removeEventListener('keydown', onKey);
      document.body.style.overflow = '';
    };
  }, [open, onClose]);
  if (!open) return null;
  const widths = { sm: 'sm:max-w-sm', md: 'sm:max-w-lg', lg: 'sm:max-w-2xl' };
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-ink/40 sm:items-center sm:p-4" onMouseDown={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className={clsx('max-h-[92vh] w-full overflow-y-auto rounded-t-[20px] bg-surface shadow-2xl sm:rounded-[18px]', widths[size])}
        onMouseDown={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between px-6 pb-2 pt-5">
          <h3 className="text-lg font-semibold">{title}</h3>
          <button onClick={onClose} className="-mr-2 rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700" aria-label="Kapat">
            <X className="h-5 w-5" />
          </button>
        </div>
        <div className="px-6 py-3">{children}</div>
        {footer && <div className="flex justify-end gap-2 px-6 pb-5 pt-3">{footer}</div>}
      </div>
    </div>
  );
}

export function ConfirmDialog({ open, title = 'Emin misiniz?', message, confirmText = 'Sil', onConfirm, onClose, loading }) {
  return (
    <Modal
      open={open}
      title={title}
      onClose={onClose}
      size="sm"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Vazgeç</Button>
          <Button variant="danger" onClick={onConfirm} loading={loading}>{confirmText}</Button>
        </>
      }
    >
      <p className="text-sm text-slate-600">{message}</p>
    </Modal>
  );
}

export function FormError({ message }) {
  if (!message) return null;
  return (
    <div className="mb-4 flex items-start gap-2 rounded-lg bg-red-50 px-3 py-2.5 text-sm text-red-700" role="alert">
      <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
      <span>{message}</span>
    </div>
  );
}

export function LiveDot({ live, label }) {
  return (
    <span className={clsx('inline-flex items-center gap-1.5 text-xs font-medium', live ? 'text-slate-700' : 'text-slate-500')}>
      <span className={clsx('h-2 w-2 rounded-full', live ? 'live-dot bg-saffron-500' : 'bg-slate-300')} />
      {label ?? (live ? 'Canlı' : 'Gecikmeli')}
    </span>
  );
}
