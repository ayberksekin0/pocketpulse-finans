import useApi from '../hooks/useApi';
import { price, timeAgo } from '../utils/format';
import ThemeToggle from './ThemeToggle';
import { BrandMark } from './Layout';
import { Change } from './ui';

const SHOW = [
  { symbol: 'USDTRY=X', label: 'Dolar' },
  { symbol: 'EURTRY=X', label: 'Euro' },
  { symbol: 'GRAMALTIN', label: 'Gram altın' },
  { symbol: 'BTCUSDT', label: 'Bitcoin' },
];

/** Giriş ve kayıt sayfalarının ortak çerçevesi: solda form, sağda o anki gerçek piyasa fiyatları. */
function MarketPanel() {
  const { data } = useApi('/market/tickers', { pollMs: 60000 });
  const rows = SHOW.map((s) => ({ ...s, q: (data || []).find((q) => q.symbol === s.symbol) })).filter((r) => r.q);
  const updated = rows.map((r) => r.q.updated_at).sort().pop();
  const live = rows.some((r) => r.q.is_live);

  return (
    <div className="on-dark relative hidden overflow-hidden bg-brand-700 text-white lg:flex lg:flex-col lg:justify-between lg:p-12">
      <svg className="pointer-events-none absolute -left-10 top-28 w-[140%] opacity-[0.12]" viewBox="0 0 600 120" aria-hidden="true">
        <path d="M0 70h150l22-48 34 86 26-60 18 22h350" fill="none" stroke="#fff" strokeWidth="3" strokeLinejoin="round" />
      </svg>
      <p className="max-w-sm text-[15px] leading-relaxed text-brand-100">
        Hesaplarınız, harcamalarınız ve yatırımlarınız tek yerde. Fiyatlar piyasalardan doğrudan gelir.
      </p>
      <div className="relative">
        <ul className="space-y-5">
          {rows.map(({ symbol, label, q }) => (
            <li key={symbol} className="flex items-end justify-between gap-6 border-b border-white/15 pb-4">
              <span className="text-[15px] text-brand-100">{label}</span>
              <span className="text-right">
                <span className="num block text-[40px] font-semibold leading-none tracking-tight">
                  {price(q.price, q.currency, q.asset_type === 'FOREX' ? 'FOREX' : undefined)}
                </span>
                <Change value={q.change_24h} className="text-[13px] !text-saffron-200" />
              </span>
            </li>
          ))}
        </ul>
        {rows.length > 0 && (
          <p className="mt-5 flex items-center gap-2 text-[13px] text-brand-100">
            <span className={`h-2 w-2 rounded-full ${live ? 'live-dot bg-saffron-400' : 'bg-white/40'}`} />
            {live ? `Canlı, ${timeAgo(updated)} güncellendi` : 'Son bilinen fiyatlar'}
          </p>
        )}
      </div>
    </div>
  );
}

export default function AuthShell({ title, subtitle, children }) {
  return (
    <div className="grid min-h-screen bg-surface lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)]">
      <div className="flex flex-col px-6 py-8 sm:px-12">
        <div className="flex items-center justify-between gap-2.5">
          <span className="flex items-center gap-2.5">
            <BrandMark />
            <span className="text-[17px] font-semibold tracking-tight">PocketPulse</span>
          </span>
          <ThemeToggle />
        </div>
        <div className="flex flex-1 items-center">
          <div className="w-full max-w-sm py-10">
            <h1 className="text-[30px] font-semibold leading-tight tracking-tight">{title}</h1>
            <p className="mb-8 mt-2 text-[15px] text-slate-500">{subtitle}</p>
            {children}
          </div>
        </div>
        <p className="text-[13px] text-slate-400">Web Tabanlı Teknolojiler dönem projesi</p>
      </div>
      <MarketPanel />
    </div>
  );
}
