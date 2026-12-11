// Üst menüdeki zil: gerçekleşen fiyat alarmlarını gösterir. Yeni bildirim gelince zil sallanır ve
// ekranda bir bildirim çıkar. Sunucuya 30 sn'de bir sorulur (sekme gizliyken durur).
import { useEffect, useRef, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { Bell } from 'lucide-react';
import api from '../api/client';
import { useToast } from '../context/ToastContext';
import useApi from '../hooks/useApi';
import { dateTime } from '../utils/format';

export default function AlertBell() {
  const toast = useToast();
  const location = useLocation();
  const { data, reload } = useApi('/alerts/notifications', { pollMs: 30000 });
  const [open, setOpen] = useState(false);
  const [ring, setRing] = useState(false);
  const seenIds = useRef(null);
  const ref = useRef(null);
  const items = data || [];

  // Yeni gelen bildirimler için ekranda kısa bir duyuru
  useEffect(() => {
    if (!data) return;
    const ids = new Set(data.map((a) => a.id));
    if (seenIds.current) {
      const fresh = data.filter((a) => !seenIds.current.has(a.id));
      fresh.forEach((a) => toast.success(`Fiyat alarmı: ${a.message}`));
      if (fresh.length) { setRing(true); setTimeout(() => setRing(false), 1600); }
    } else if (data.length) {
      setRing(true); setTimeout(() => setRing(false), 1600);
    }
    seenIds.current = ids;
  }, [data, toast]);

  useEffect(() => setOpen(false), [location.pathname]);
  useEffect(() => {
    if (!open) return undefined;
    const onDown = (e) => { if (!ref.current?.contains(e.target)) setOpen(false); };
    const onKey = (e) => e.key === 'Escape' && setOpen(false);
    document.addEventListener('mousedown', onDown);
    document.addEventListener('keydown', onKey);
    return () => { document.removeEventListener('mousedown', onDown); document.removeEventListener('keydown', onKey); };
  }, [open]);

  const markRead = async () => {
    try { await api.post('/alerts/notifications/read'); } catch { /* sessiz */ }
    reload({ silent: true });
  };

  return (
    <div className="relative" ref={ref}>
      <button
        type="button" onClick={() => setOpen((o) => !o)}
        className="relative flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 bg-surface text-slate-600 hover:text-slate-900"
        aria-label={items.length ? `${items.length} yeni alarm bildirimi` : 'Alarm bildirimleri'} aria-expanded={open} aria-haspopup="dialog"
      >
        <Bell className={`h-[18px] w-[18px] ${ring ? 'bell-ring' : ''}`} />
        {items.length > 0 && (
          <span className="num absolute -right-1.5 -top-1.5 flex h-5 min-w-[20px] items-center justify-center rounded-full bg-saffron-500 px-1 text-[11px] font-bold text-ink ring-2 ring-surface">
            {items.length}
          </span>
        )}
      </button>
      {open && (
        <div role="dialog" aria-label="Alarm bildirimleri" className="anim-pop absolute right-0 z-40 mt-2 w-80 rounded-xl border border-slate-200 bg-surface p-2 shadow-xl">
          <div className="flex items-center justify-between px-2 pb-2 pt-1">
            <p className="text-sm font-semibold">Bildirimler</p>
            {items.length > 0 && <button onClick={markRead} className="text-[12px] font-medium text-accent hover:underline">Tümünü okundu say</button>}
          </div>
          {items.length ? (
            <ul className="max-h-80 space-y-1 overflow-y-auto">
              {items.map((a) => (
                <li key={a.id} className="rounded-lg bg-saffron-50 px-3 py-2">
                  <p className="text-[13.5px] font-medium text-slate-900">{a.name} {a.condition === 'ABOVE' ? '▲ hedefin üstünde' : '▼ hedefin altında'}</p>
                  <p className="text-[12.5px] text-slate-600">{a.message}</p>
                  <p className="text-[11.5px] text-slate-400">{dateTime(a.triggered_at)}</p>
                </li>
              ))}
            </ul>
          ) : <p className="px-2 py-4 text-center text-[13px] text-slate-500">Yeni bildirim yok.</p>}
          <Link to="/alarmlar" className="mt-1 block rounded-lg px-2 py-2 text-center text-[13px] font-medium text-accent hover:bg-slate-50">Alarmları yönet</Link>
        </div>
      )}
    </div>
  );
}
