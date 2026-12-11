import { Suspense, useEffect, useRef, useState } from 'react';
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { ArrowLeftRight, LayoutGrid, LineChart, Menu, Plus, Search, Wallet, X } from 'lucide-react';
import clsx from 'clsx';
import { useAuth } from '../context/AuthContext';
import { MarketProvider } from '../context/MarketContext';
import CommandPalette, { useCommandPaletteShortcut } from './CommandPalette';
import AlertBell from './AlertBell';
import ThemeToggle from './ThemeToggle';
import TickerTape from './TickerTape';
import { Spinner } from './ui';

// Ana bölümler (üst menü). Kategoriler, profil ve yönetim kullanıcı menüsündedir.
const NAV = [
  { to: '/', label: 'Özet', end: true },
  { to: '/hesaplar', label: 'Hesaplar' },
  { to: '/islemler', label: 'İşlemler' },
  { to: '/butceler', label: 'Bütçeler' },
  { to: '/hedefler', label: 'Hedefler' },
  { to: '/yatirimlar', label: 'Yatırımlar' },
  { to: '/piyasa', label: 'Piyasa' },
  { to: '/alarmlar', label: 'Alarmlar' },
  { to: '/raporlar', label: 'Raporlar' },
];

// Mobilde alt menüde görünen bölümler; geri kalanlar "Menü" sayfasında
const MOBILE_TABS = [
  { to: '/', label: 'Özet', icon: LayoutGrid, end: true },
  { to: '/islemler', label: 'İşlemler', icon: ArrowLeftRight },
  { to: '/yatirimlar', label: 'Yatırımlar', icon: Wallet },
  { to: '/piyasa', label: 'Piyasa', icon: LineChart },
];

export function BrandMark({ className = 'h-8 w-8' }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true">
      <rect width="32" height="32" rx="9" fill="#0F5562" />
      <path d="M5 17.5h5.2l2.6-6.5 4.4 12 2.9-7.5H24" fill="none" stroke="#fff" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="26.2" cy="15.5" r="2.2" fill="#E5992B" />
    </svg>
  );
}

function initials(name = '') {
  return name.split(' ').filter(Boolean).slice(0, 2).map((p) => p[0]?.toLocaleUpperCase('tr-TR')).join('');
}

function UserMenu() {
  const { user, logout, isAdmin } = useAuth();
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  const location = useLocation();

  useEffect(() => setOpen(false), [location.pathname]);
  useEffect(() => {
    if (!open) return undefined;
    const onDown = (e) => { if (!ref.current?.contains(e.target)) setOpen(false); };
    const onKey = (e) => e.key === 'Escape' && setOpen(false);
    document.addEventListener('mousedown', onDown);
    document.addEventListener('keydown', onKey);
    return () => { document.removeEventListener('mousedown', onDown); document.removeEventListener('keydown', onKey); };
  }, [open]);

  const item = 'block rounded-lg px-3 py-2 text-sm text-slate-700 hover:bg-slate-100';
  return (
    <div className="relative" ref={ref}>
      <button
        onClick={() => setOpen((o) => !o)}
        className="flex h-9 w-9 items-center justify-center rounded-full bg-accent-soft text-[13px] font-semibold text-accent ring-1 ring-accent-line hover:ring-accent"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label="Kullanıcı menüsü"
      >
        {initials(user?.full_name)}
      </button>
      {open && (
        <div role="menu" className="absolute right-0 z-40 mt-2 w-60 rounded-xl border border-slate-200 bg-surface p-1.5 shadow-xl">
          <div className="px-3 pb-2 pt-1.5">
            <p className="truncate text-sm font-medium text-slate-900">{user?.full_name}</p>
            <p className="truncate text-[13px] text-slate-500">{user?.email}</p>
          </div>
          <div className="my-1 h-px bg-slate-100" />
          <Link role="menuitem" to="/kategoriler" className={item}>Kategoriler</Link>
          <Link role="menuitem" to="/profil" className={item}>Profil ve güvenlik</Link>
          {isAdmin && <Link role="menuitem" to="/yonetim" className={item}>Yönetim paneli</Link>}
          <div className="my-1 h-px bg-slate-100" />
          <button role="menuitem" onClick={logout} className={clsx(item, 'w-full text-left text-red-600 hover:bg-red-50')}>Çıkış yap</button>
        </div>
      )}
    </div>
  );
}

function MobileMore({ open, onClose }) {
  const { isAdmin, logout } = useAuth();
  if (!open) return null;
  const links = [
    { to: '/hesaplar', label: 'Hesaplar' },
    { to: '/butceler', label: 'Bütçeler' },
    { to: '/hedefler', label: 'Hedefler' },
    { to: '/alarmlar', label: 'Fiyat alarmları' },
    { to: '/raporlar', label: 'Raporlar' },
    { to: '/kategoriler', label: 'Kategoriler' },
    { to: '/profil', label: 'Profil ve güvenlik' },
    ...(isAdmin ? [{ to: '/yonetim', label: 'Yönetim paneli' }] : []),
  ];
  return (
    <div className="fixed inset-0 z-50 md:hidden">
      <div className="absolute inset-0 bg-ink/40" onClick={onClose} />
      <div className="absolute inset-x-0 bottom-0 rounded-t-[20px] bg-surface px-4 pb-8 pt-4 shadow-2xl">
        <div className="mb-2 flex items-center justify-between">
          <p className="font-semibold">Menü</p>
          <button onClick={onClose} className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100" aria-label="Kapat"><X className="h-5 w-5" /></button>
        </div>
        <nav className="grid grid-cols-2 gap-2" aria-label="Diğer bölümler">
          {links.map((l) => (
            <NavLink key={l.to} to={l.to} onClick={onClose}
              className={({ isActive }) => clsx('rounded-xl border px-4 py-3 text-sm font-medium', isActive ? 'border-accent-line bg-accent-soft text-accent' : 'border-slate-200 text-slate-700')}>
              {l.label}
            </NavLink>
          ))}
        </nav>
        <button onClick={logout} className="mt-3 w-full rounded-xl border border-slate-200 px-4 py-3 text-sm font-medium text-red-600">Çıkış yap</button>
      </div>
    </div>
  );
}

const IS_MAC = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);

export default function Layout() {
  const [moreOpen, setMoreOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();
  useEffect(() => setMoreOpen(false), [location.pathname]);
  useCommandPaletteShortcut(setPaletteOpen);

  return (
    <MarketProvider>
    <div className="min-h-screen pb-20 md:pb-0">
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-surface/95 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-6xl items-center justify-between gap-4 px-4 sm:px-6">
          <Link to="/" className="flex items-center gap-2.5" aria-label="PocketPulse ana sayfa">
            <BrandMark />
            <span className="text-[17px] font-semibold tracking-tight text-slate-900">PocketPulse</span>
          </Link>
          <div className="flex items-center gap-3">
            <button
              onClick={() => setPaletteOpen(true)}
              className="flex h-9 items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-2.5 text-sm text-slate-500 hover:border-slate-300 hover:text-slate-800 sm:w-56 sm:px-3"
              aria-label="Hızlı arama"
            >
              <Search className="h-4 w-4" />
              <span className="hidden flex-1 text-left sm:inline">Ara…</span>
              <kbd className="hidden rounded border border-slate-200 bg-surface px-1.5 text-[11px] font-medium text-slate-500 sm:inline">{IS_MAC ? '⌘' : 'Ctrl'} K</kbd>
            </button>
            <button
              onClick={() => navigate('/islemler?yeni=1')}
              className="hidden h-9 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-lg bg-brand-600 dark:bg-brand-500 dark:hover:bg-brand-400 px-3.5 text-sm font-medium text-white hover:bg-brand-700 sm:inline-flex"
            >
              <Plus className="h-4 w-4" /> Gelir / gider
            </button>
            <AlertBell />
            <ThemeToggle />
            <UserMenu />
          </div>
        </div>
        <nav className="mx-auto hidden max-w-6xl gap-1 overflow-x-auto px-4 sm:px-6 md:flex" aria-label="Ana menü">
          {NAV.map(({ to, label, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) => clsx(
                'relative whitespace-nowrap px-3 pb-3 pt-1 text-[14px] font-medium transition-colors',
                isActive
                  ? 'text-accent after:absolute after:inset-x-3 after:bottom-0 after:h-[3px] after:rounded-t-full after:bg-saffron-500'
                  : 'text-slate-500 hover:text-slate-900',
              )}
            >
              {label}
            </NavLink>
          ))}
        </nav>
        <TickerTape />
      </header>

      <main className="mx-auto max-w-6xl px-4 py-7 sm:px-6 lg:py-9">
        <Suspense fallback={<Spinner />}>
          <Outlet />
        </Suspense>
      </main>

      {/* Mobil alt menü */}
      <nav className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-5 border-t border-slate-200 bg-surface pb-[env(safe-area-inset-bottom)] md:hidden" aria-label="Alt menü">
        {MOBILE_TABS.map(({ to, label, icon: Icon, end }) => (
          <NavLink key={to} to={to} end={end}
            className={({ isActive }) => clsx('flex flex-col items-center gap-0.5 py-2 text-[11px] font-medium', isActive ? 'text-accent' : 'text-slate-500')}>
            <Icon className="h-5 w-5" strokeWidth={1.8} />
            {label}
          </NavLink>
        ))}
        <button onClick={() => setMoreOpen(true)} className="flex flex-col items-center gap-0.5 py-2 text-[11px] font-medium text-slate-500">
          <Menu className="h-5 w-5" strokeWidth={1.8} /> Menü
        </button>
      </nav>
      <MobileMore open={moreOpen} onClose={() => setMoreOpen(false)} />
      <CommandPalette open={paletteOpen} onClose={() => setPaletteOpen(false)} />
    </div>
    </MarketProvider>
  );
}
