// Ctrl + K (Mac'te ⌘ + K) ile açılan hızlı arama: sayfalar, işlemler ve piyasa fiyatları.
import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Search } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useMarket } from '../context/MarketContext';
import { price } from '../utils/format';
import { TrendPill, friendlyName } from './invest';

const fold = (s) => s.toLocaleLowerCase('tr-TR')
  .replace(/ı/g, 'i').replace(/ş/g, 's').replace(/ğ/g, 'g').replace(/ü/g, 'u').replace(/ö/g, 'o').replace(/ç/g, 'c');

const PAGES = [
  ['Özet', '/', 'ana sayfa net varlık dashboard'], ['Hesaplar', '/hesaplar', 'banka nakit kart bakiye'],
  ['İşlemler', '/islemler', 'gelir gider harcama'], ['Bütçeler', '/butceler', 'limit aylık'],
  ['Hedefler', '/hedefler', 'birikim tasarruf'], ['Yatırımlar', '/yatirimlar', 'portföy hisse kripto'],
  ['Piyasa', '/piyasa', 'fiyat döviz altın borsa'], ['Fiyat alarmları', '/alarmlar', 'bildirim'], ['Raporlar', '/raporlar', 'grafik analiz para akışı'],
  ['Kategoriler', '/kategoriler', ''], ['Profil ve güvenlik', '/profil', 'şifre hesap'],
];
const ACTIONS = [
  ['Gelir veya gider ekle', '/islemler?yeni=1', 'harcama ekle yeni işlem para'],
  ['Varlık al', '/yatirimlar?al=1', 'hisse kripto altın döviz satın al yatırım yap'],
  ['Fiyat alarmı kur', '/alarmlar?yeni=1', 'alarm bildirim haber ver hedef fiyat'],
  ['Bu ayın PDF raporu', '/raporlar', 'pdf excel indir dışa aktar rapor'],
  ['Yeni hesap aç', '/hesaplar?yeni=1', 'banka kart cüzdan'],
  ['Yeni bütçe belirle', '/butceler?yeni=1', 'limit'],
  ['Yeni hedef oluştur', '/hedefler?yeni=1', 'birikim tatil araba'],
];

export function useCommandPaletteShortcut(setOpen) {
  useEffect(() => {
    const onKey = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); setOpen((o) => !o); }
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [setOpen]);
}

export default function CommandPalette({ open, onClose }) {
  const navigate = useNavigate();
  const market = useMarket();
  const { isAdmin } = useAuth();
  const [query, setQuery] = useState('');
  const [active, setActive] = useState(0);
  const inputRef = useRef(null);
  const listRef = useRef(null);

  useEffect(() => { if (open) { setQuery(''); setActive(0); setTimeout(() => inputRef.current?.focus(), 0); } }, [open]);

  const items = useMemo(() => {
    const all = [
      ...ACTIONS.map(([label, to, kw]) => ({ group: 'Hızlı işlemler', label, kw, run: () => navigate(to) })),
      ...PAGES.concat(isAdmin ? [['Yönetim paneli', '/yonetim', 'admin']] : [])
        .map(([label, to, kw]) => ({ group: 'Sayfalar', label, kw, run: () => navigate(to) })),
      ...(market?.tickers || []).map((q) => ({
        group: 'Piyasa', label: friendlyName(q), kw: `${q.symbol} ${q.name} fiyat`, q, run: () => market.openDetail(q.symbol),
      })),
    ];
    const f = fold(query.trim());
    if (!f) return all.filter((i) => i.group !== 'Piyasa').concat(all.filter((i) => i.group === 'Piyasa').slice(0, 6));
    return all.filter((i) => fold(`${i.label} ${i.kw}`).includes(f)).slice(0, 14);
  }, [query, market, navigate, isAdmin]);

  useEffect(() => { setActive(0); }, [query]);
  useEffect(() => { listRef.current?.querySelector(`[data-idx="${active}"]`)?.scrollIntoView({ block: 'nearest' }); }, [active]);

  if (!open) return null;
  const choose = (i) => { onClose(); i?.run(); };
  const onKey = (e) => {
    if (e.key === 'ArrowDown') { e.preventDefault(); setActive((a) => Math.min(items.length - 1, a + 1)); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setActive((a) => Math.max(0, a - 1)); }
    else if (e.key === 'Enter') { e.preventDefault(); choose(items[active]); }
    else if (e.key === 'Escape') onClose();
  };

  let lastGroup = null;
  return (
    <div className="fixed inset-0 z-[60] flex items-start justify-center px-4 pt-[12vh]" role="dialog" aria-modal="true" aria-label="Hızlı arama">
      <div className="anim-fade absolute inset-0 bg-ink/50 backdrop-blur-[2px]" onClick={onClose} />
      <div className="anim-pop relative w-full max-w-xl overflow-hidden rounded-2xl bg-surface shadow-2xl ring-1 ring-slate-900/10">
        <div className="flex items-center gap-3 border-b border-slate-100 px-4">
          <Search className="h-5 w-5 text-slate-400" />
          <input
            ref={inputRef} value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={onKey}
            placeholder="Sayfa, işlem ya da fiyat arayın… (ör. bitcoin, gider, bütçe)"
            className="h-14 flex-1 bg-transparent text-[16px] text-slate-900 outline-none placeholder:text-slate-400"
            role="combobox" aria-expanded="true" aria-controls="palette-list" aria-activedescendant={`pal-${active}`}
          />
          <kbd className="rounded-md border border-slate-200 px-1.5 py-0.5 text-[11px] text-slate-500">Esc</kbd>
        </div>
        <ul id="palette-list" ref={listRef} role="listbox" className="max-h-[52vh] overflow-y-auto p-2">
          {!items.length && <li className="px-3 py-6 text-center text-sm text-slate-500">"{query}" için sonuç yok.</li>}
          {items.map((it, idx) => {
            const header = it.group !== lastGroup ? it.group : null;
            lastGroup = it.group;
            return (
              <li key={`${it.group}-${it.label}`}>
                {header && <p className="px-3 pb-1 pt-3 text-[12px] font-medium text-slate-400">{header}</p>}
                <button
                  id={`pal-${idx}`} data-idx={idx} role="option" aria-selected={idx === active}
                  onMouseEnter={() => setActive(idx)} onClick={() => choose(it)}
                  className={`flex w-full items-center justify-between gap-3 rounded-xl px-3 py-2.5 text-left text-[15px] ${idx === active ? 'bg-accent-soft text-accent' : 'text-slate-700'}`}
                >
                  <span>{it.label}</span>
                  {it.q ? (
                    <span className="flex items-center gap-2">
                      <span className="num text-[14px] font-semibold text-slate-800">{price(it.q.price, it.q.currency, it.q.asset_type)}</span>
                      <TrendPill value={it.q.change_24h} size="sm" />
                    </span>
                  ) : idx === active && <span className="text-[12px] text-slate-400">Enter</span>}
                </button>
              </li>
            );
          })}
        </ul>
        <p className="border-t border-slate-100 px-4 py-2 text-[12px] text-slate-400">↑ ↓ ile gezinin, Enter ile açın. Her yerden Ctrl + K ile açılır.</p>
      </div>
    </div>
  );
}
