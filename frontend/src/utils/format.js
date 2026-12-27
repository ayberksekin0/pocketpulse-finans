// Sayı, para ve tarih biçimlendirme yardımcıları (Türkçe)

const currencyFormatters = {};

export function money(value, currency = 'TRY', { decimals } = {}) {
  const v = Number(value ?? 0);
  const key = `${currency}-${decimals}`;
  if (!currencyFormatters[key]) {
    currencyFormatters[key] = new Intl.NumberFormat('tr-TR', {
      style: 'currency',
      currency,
      minimumFractionDigits: decimals ?? 2,
      maximumFractionDigits: decimals ?? 2,
    });
  }
  return currencyFormatters[key].format(v);
}

/**
 * Fiyatlar için: 1'in altındaki değerlerde ve döviz kurlarında 4 ondalık, diğerlerinde 2 ondalık.
 * (Türkçede virgül ondalık ayırıcıdır; "41,80" = kırk bir lira seksen kuruş.)
 */
export function price(value, currency = 'USD', assetType) {
  const v = Math.abs(Number(value ?? 0));
  const decimals = assetType === 'FUND' ? 6 : (v > 0 && v < 1) || assetType === 'FOREX' ? 4 : 2;
  return money(value, currency, { decimals });
}

export function number(value, maxDecimals = 2) {
  return new Intl.NumberFormat('tr-TR', { maximumFractionDigits: maxDecimals }).format(Number(value ?? 0));
}

export function percent(value, { sign = true } = {}) {
  const v = Number(value ?? 0);
  const s = new Intl.NumberFormat('tr-TR', { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(Math.abs(v));
  if (!sign) return `%${s}`;
  return `${v > 0 ? '+' : v < 0 ? '−' : ''}%${s}`;
}

const ONES = ['ı', 'i', 'si', 'ü', 'ü', 'i', 'sı', 'si', 'i', 'u'];
const TENS = ['', 'u', 'si', 'u', 'ı', 'si', 'ı', 'i', 'i', 'ı'];

/** Yüzdeyi Türkçe iyelik ekiyle yazar: 32 → "%32'si", 40 → "%40'ı", 53 → "%53'ü" */
export function pctTr(value) {
  const n = Math.round(Math.abs(Number(value || 0)));
  const suffix = n % 10 ? ONES[n % 10] : n % 100 ? TENS[(n % 100) / 10] : n === 0 ? 'ı' : n % 1000 ? 'ü' : 'i';
  return `%${n}'${suffix}`;
}

export function date(value) {
  if (!value) return '-';
  return new Date(value).toLocaleDateString('tr-TR', { day: '2-digit', month: 'short', year: 'numeric' });
}

export function dateTime(value) {
  if (!value) return '-';
  return new Date(value).toLocaleString('tr-TR', {
    day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit',
  });
}

/** "2 dk önce" gibi göreli zaman */
export function timeAgo(value) {
  if (!value) return '-';
  const diff = Math.max(0, (Date.now() - new Date(value).getTime()) / 1000);
  if (diff < 60) return 'az önce';
  if (diff < 3600) return `${Math.floor(diff / 60)} dk önce`;
  if (diff < 86400) return `${Math.floor(diff / 3600)} sa önce`;
  return `${Math.floor(diff / 86400)} gün önce`;
}

/** <input type="datetime-local"> için yerel saat değeri */
export function toLocalInput(d = new Date()) {
  const pad = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function toDateInput(d = new Date()) {
  const pad = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export const MONTHS = ['Ocak', 'Şubat', 'Mart', 'Nisan', 'Mayıs', 'Haziran', 'Temmuz', 'Ağustos', 'Eylül', 'Ekim', 'Kasım', 'Aralık'];

export const LABELS = {
  accountType: { CASH: 'Nakit', BANK: 'Banka', SAVINGS: 'Birikim', CREDIT_CARD: 'Kredi Kartı' },
  txType: { INCOME: 'Gelir', EXPENSE: 'Gider', TRANSFER: 'Transfer', BUY: 'Alış', SELL: 'Satış' },
  assetType: { CRYPTO: 'Kripto', STOCK: 'Hisse', FOREX: 'Döviz', COMMODITY: 'Emtia / Altın', FUND: 'Yatırım fonu' },
  budgetStatus: { NORMAL: 'Normal', WARNING: 'Uyarı', EXCEEDED: 'Aşıldı' },
  goalStatus: { ACTIVE: 'Devam ediyor', COMPLETED: 'Tamamlandı', OVERDUE: 'Süresi geçti' },
  role: { USER: 'Kullanıcı', ADMIN: 'Yönetici' },
  source: {
    BINANCE: 'Binance', YAHOO_FINANCE: 'Yahoo Finance', TEFAS: 'TEFAS', DERIVED: 'Hesaplanan',
    OFFLINE_REFERENCE: 'Referans (çevrimdışı)', COST: 'Maliyet fiyatı',
  },
};
