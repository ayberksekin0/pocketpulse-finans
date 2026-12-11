// "Ne olurdu?" hesapları için geçmiş tarih seçici (koyu panellerde kullanılır).
// Bugün ve gelecek seçilemez; en fazla 2 yıl öncesi (backend kuralıyla aynı).
import { CalendarDays } from 'lucide-react';
import { toDateInput } from '../utils/format';

export const MAX_LOOKBACK_DAYS = 730;

export function daysAgo(n) {
  const d = new Date();
  d.setDate(d.getDate() - n);
  return toDateInput(d);
}

const long = new Intl.DateTimeFormat('tr-TR', { day: 'numeric', month: 'long', year: 'numeric' });

/** "2026-03-14" → "14 Mart 2026" */
export function dayLabel(iso) {
  if (!iso) return '';
  const [y, m, d] = iso.split('-').map(Number);
  return long.format(new Date(y, m - 1, d));
}

/** Seçilen tarih geçerli mi? (boş, bugün/gelecek ya da 2 yıldan eski değil) */
export function isValidPastDate(iso) {
  return Boolean(iso) && iso <= daysAgo(1) && iso >= daysAgo(MAX_LOOKBACK_DAYS);
}

export default function PastDateInput({ value, onChange, id, label = 'Alış tarihi', className = '' }) {
  return (
    <label className={`relative inline-flex items-center ${className}`}>
      <span className="sr-only">{label}</span>
      <CalendarDays size={16} className="pointer-events-none absolute left-3 text-saffron-300" aria-hidden="true" />
      <input
        id={id} type="date" value={value} min={daysAgo(MAX_LOOKBACK_DAYS)} max={daysAgo(1)}
        onChange={(e) => onChange(e.target.value)}
        style={{ colorScheme: 'dark' }}
        className="num h-10 rounded-lg border border-white/20 bg-white/10 pl-9 pr-2 text-[15px] font-semibold text-white outline-none focus:border-saffron-300"
      />
    </label>
  );
}
