// Yatırım ve piyasa ekranlarında ortak kullanılan, "hiç bilmeyen biri de anlasın" diye tasarlanmış parçalar.
// Kural: yükseliş/kazanç her yerde yeşil ve ▲, düşüş/kayıp her yerde kırmızı ve ▼.
import clsx from 'clsx';
import { money, percent } from '../utils/format';

export function direction(v) {
  const n = Number(v || 0);
  return n > 0.000001 ? 'up' : n < -0.000001 ? 'down' : 'flat';
}

const PILL = {
  up: 'bg-emerald-50 text-emerald-700 ring-emerald-200',
  down: 'bg-red-50 text-red-700 ring-red-200',
  flat: 'bg-slate-100 text-slate-600 ring-slate-200',
};
const TEXT = { up: 'text-emerald-700', down: 'text-red-600', flat: 'text-slate-600' };
const ARROW = { up: '▲', down: '▼', flat: '■' };

/** Yüzde değişimi renkli bir hap içinde, okla birlikte gösterir: ▲ %1,85 */
export function TrendPill({ value, size = 'md', suffix, className }) {
  const d = direction(value);
  return (
    <span className={clsx(
      'num inline-flex items-center gap-1 whitespace-nowrap rounded-full font-semibold ring-1 ring-inset',
      size === 'lg' ? 'px-3 py-1 text-[15px]' : size === 'sm' ? 'px-2 py-0.5 text-[12px]' : 'px-2.5 py-0.5 text-[13px]',
      PILL[d], className,
    )}>
      <span aria-hidden="true" className="text-[0.8em]">{ARROW[d]}</span>
      {percent(Math.abs(Number(value || 0)), { sign: false })}
      {suffix && <span className="font-medium opacity-80">{suffix}</span>}
      <span className="sr-only">{d === 'up' ? 'artış' : d === 'down' ? 'düşüş' : 'değişim yok'}</span>
    </span>
  );
}

/** Para farkını işaretli ve renkli yazar: +₺65.542 / −₺1.200 */
export function SignedMoney({ value, currency = 'TRY', decimals, className }) {
  const d = direction(value);
  const v = Math.abs(Number(value || 0));
  return (
    <span className={clsx('num', TEXT[d], className)}>
      {d === 'up' ? '+' : d === 'down' ? '−' : ''}{money(v, currency, { decimals })}
    </span>
  );
}

export function trendText(v) {
  return TEXT[direction(v)];
}

/** Kazanç / kayıp kelimesi */
export function gainWord(v) {
  const d = direction(v);
  return d === 'up' ? 'Kazanç' : d === 'down' ? 'Kayıp' : 'Değişim yok';
}

// ---------------------------------------------------------------- Piyasa adları
const FRIENDLY = {
  'USDTRY=X': 'Dolar', 'EURTRY=X': 'Euro', 'GBPTRY=X': 'İngiliz sterlini', 'EURUSD=X': 'Euro / Dolar paritesi',
  GRAMALTIN: 'Gram altın', 'GC=F': 'Ons altın', 'SI=F': 'Gümüş', 'CL=F': 'Ham petrol',
};
const UNIT = {
  'USDTRY=X': '1 doların TL karşılığı', 'EURTRY=X': '1 euronun TL karşılığı', 'GBPTRY=X': '1 sterlinin TL karşılığı',
  'EURUSD=X': '1 euronun dolar karşılığı', GRAMALTIN: '1 gram altının fiyatı', 'GC=F': '1 ons (31,1 g) altın, dolar',
  'SI=F': '1 ons gümüş, dolar', 'CL=F': '1 varil petrol, dolar',
};

export function friendlyName(q) {
  return FRIENDLY[q.symbol] || q.name;
}

export function unitText(q) {
  if (UNIT[q.symbol]) return UNIT[q.symbol];
  if (q.asset_type === 'STOCK') return q.currency === 'TRY' ? '1 hisse, Borsa İstanbul' : '1 hisse, ABD borsası (dolar)';
  if (q.asset_type === 'CRYPTO') return '1 adet, dolar';
  return q.currency === 'TRY' ? 'Birim fiyat' : `Birim fiyat (${q.currency})`;
}

export const KIND = { CRYPTO: 'Kripto para', STOCK: 'Hisse senedi', FOREX: 'Döviz', COMMODITY: 'Altın / emtia' };
