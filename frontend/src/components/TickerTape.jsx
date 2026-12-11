// Ekranın üstünde sürekli akan borsa bandı. Üzerine gelince durur, tıklanınca detay paneli açılır.
import { useMarket } from '../context/MarketContext';
import { price } from '../utils/format';
import { direction, friendlyName } from './invest';
import { AnimatedNumber } from './motion';

function Item({ q, onOpen, hidden }) {
  const d = direction(q.change_24h);
  return (
    <button
      type="button"
      onClick={() => onOpen(q.symbol)}
      tabIndex={hidden ? -1 : 0}
      className="flex shrink-0 items-baseline gap-2 rounded-md px-3 py-1 text-[13px] transition hover:bg-white/10"
      title={`${friendlyName(q)}: ayrıntılar ve grafik`}
    >
      <span className="text-brand-100">{friendlyName(q)}</span>
      <span className="num font-semibold text-white">
        <AnimatedNumber value={q.price} format={(v) => price(v, q.currency, q.asset_type)} flash />
      </span>
      <span className={`num text-[12px] font-semibold ${d === 'up' ? 'text-emerald-300' : d === 'down' ? 'text-red-300' : 'text-brand-200'}`}>
        {d === 'up' ? '▲' : d === 'down' ? '▼' : '■'} %{Math.abs(q.change_24h).toLocaleString('tr-TR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
      </span>
    </button>
  );
}

export default function TickerTape() {
  const m = useMarket();
  if (!m?.tickers.length) return null;
  const items = m.tickers;
  return (
    <div className="on-dark flex h-9 items-center border-t border-brand-800 bg-brand-900 text-white">
      <div className="flex h-full shrink-0 items-center gap-2 border-r border-white/10 bg-brand-900 px-3 sm:px-4">
        <span className={`h-2 w-2 rounded-full ${m.live ? 'live-dot bg-saffron-400' : 'bg-brand-300'}`} aria-hidden="true" />
        <span className="hidden text-[12px] font-medium text-brand-100 sm:inline">{m.live ? 'Canlı' : 'Son fiyatlar'}</span>
      </div>
      <div className="marquee-wrap relative h-full flex-1 overflow-hidden" aria-label="Canlı piyasa bandı">
        <div className="marquee flex h-full w-max items-center" style={{ '--marquee-duration': `${items.length * 4}s` }}>
          {items.map((q) => <Item key={q.symbol} q={q} onOpen={m.openDetail} />)}
          <div aria-hidden="true" className="flex items-center">
            {items.map((q) => <Item key={`b-${q.symbol}`} q={q} onOpen={m.openDetail} hidden />)}
          </div>
        </div>
        <div className="pointer-events-none absolute inset-y-0 left-0 w-8 bg-gradient-to-r from-brand-900 to-transparent" />
        <div className="pointer-events-none absolute inset-y-0 right-0 w-8 bg-gradient-to-l from-brand-900 to-transparent" />
      </div>
    </div>
  );
}
