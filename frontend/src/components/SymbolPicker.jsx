// Sembol kutusu + yazarken açılan öneri listesi. "dolar", "altın", "bitcoin", "thy" gibi adlar da çalışır.
import { useEffect, useRef, useState } from 'react';
import api from '../api/client';
import { price } from '../utils/format';
import { TrendPill, friendlyName, unitText } from './invest';
import { Input } from './ui';

export default function SymbolPicker({ value, onChange, autoFocus, placeholder = 'Ad ya da sembol yazın: dolar, altın, bitcoin, THY, apple', id }) {
  const [items, setItems] = useState([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const picked = useRef(false);
  const boxRef = useRef(null);

  useEffect(() => {
    const q = value.trim();
    if (!q || picked.current) { picked.current = false; setItems([]); return undefined; }
    const t = setTimeout(async () => {
      try {
        const res = await api.get('/market/search', { params: { q } });
        setItems(res.data);
        setActive(0);
        // Yazılan zaten tam bir sembolse liste açılmaz (ör. "THYAO.IS")
        setOpen(!res.data.some((x) => x.symbol.toUpperCase() === q.toUpperCase()));
      } catch {
        setItems([]);
      }
    }, 220);
    return () => clearTimeout(t);
  }, [value]);

  useEffect(() => {
    const onDown = (e) => { if (!boxRef.current?.contains(e.target)) setOpen(false); };
    document.addEventListener('mousedown', onDown);
    return () => document.removeEventListener('mousedown', onDown);
  }, []);

  const pick = (q) => {
    picked.current = true;
    onChange(q.symbol);
    setOpen(false);
  };

  const onKey = (e) => {
    if (!open || !items.length) return;
    if (e.key === 'ArrowDown') { e.preventDefault(); setActive((a) => Math.min(items.length - 1, a + 1)); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setActive((a) => Math.max(0, a - 1)); }
    else if (e.key === 'Enter') { e.preventDefault(); pick(items[active]); }
    else if (e.key === 'Escape') { e.stopPropagation(); setOpen(false); }
  };

  return (
    <div className="relative" ref={boxRef}>
      <Input
        id={id} value={value} autoFocus={autoFocus} placeholder={placeholder} autoComplete="off"
        onChange={(e) => onChange(e.target.value)} onKeyDown={onKey} onFocus={() => items.length && setOpen(true)}
        role="combobox" aria-expanded={open} aria-autocomplete="list"
      />
      {open && items.length > 0 && (
        <ul role="listbox" className="anim-pop absolute inset-x-0 top-full z-20 mt-1 max-h-72 overflow-y-auto rounded-xl border border-slate-200 bg-surface p-1 shadow-xl">
          {items.map((q, i) => (
            <li key={q.symbol}>
              <button
                type="button" role="option" aria-selected={i === active}
                onMouseEnter={() => setActive(i)} onMouseDown={(e) => e.preventDefault()} onClick={() => pick(q)}
                className={`flex w-full items-center justify-between gap-3 rounded-lg px-3 py-2 text-left ${i === active ? 'bg-accent-soft' : ''}`}
              >
                <span className="min-w-0">
                  <span className="block truncate text-[14px] font-medium text-slate-900">{friendlyName(q)} <span className="font-normal text-slate-400">{q.symbol}</span></span>
                  <span className="block truncate text-[12px] text-slate-500">{unitText(q)}</span>
                </span>
                <span className="flex shrink-0 items-center gap-2">
                  <span className="num text-[13px] font-semibold text-slate-800">{price(q.price, q.currency, q.asset_type)}</span>
                  <TrendPill value={q.change_24h} size="sm" />
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
