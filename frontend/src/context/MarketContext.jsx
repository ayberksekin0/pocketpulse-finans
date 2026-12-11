import { createContext, lazy, Suspense, useCallback, useContext, useMemo, useState } from 'react';
import useApi from '../hooks/useApi';

// Uygulama genelinde tek bir fiyat kaynağı: borsa bandı, piyasa sayfası, komut paleti ve
// detay paneli aynı veriyi kullanır. Böylece sunucuya tek bir periyodik istek gider.
const MarketContext = createContext(null);
const AssetDrawer = lazy(() => import('../components/AssetDrawer'));

export function MarketProvider({ children }) {
  // Fiyatlar sunucuda arka planda yenilenir; burada 30 sn'de bir okunur (sekme gizliyken durur)
  const tickers = useApi('/market/tickers', { pollMs: 30000 });
  // Mini grafikler sunucuda 10 dk'da bir yenilenir
  const sparks = useApi('/market/sparklines', { pollMs: 300000 });
  const [detail, setDetail] = useState(null);

  const list = tickers.data || [];
  const bySymbol = useMemo(() => Object.fromEntries(list.map((q) => [q.symbol, q])), [list]);
  const openDetail = useCallback((symbol) => setDetail(symbol), []);

  const value = useMemo(() => ({
    tickers: list,
    bySymbol,
    sparks: sparks.data || {},
    loading: tickers.loading && !tickers.data,
    error: tickers.error,
    reload: tickers.reload,
    live: list.some((q) => q.is_live),
    lastUpdate: list.filter((q) => q.source !== 'OFFLINE_REFERENCE').map((q) => q.updated_at).sort().pop(),
    openDetail,
  }), [list, bySymbol, sparks.data, tickers.loading, tickers.data, tickers.error, tickers.reload, openDetail]);

  return (
    <MarketContext.Provider value={value}>
      {children}
      {detail && (
        <Suspense fallback={null}>
          <AssetDrawer symbol={detail} onClose={() => setDetail(null)} />
        </Suspense>
      )}
    </MarketContext.Provider>
  );
}

export function useMarket() {
  return useContext(MarketContext);
}

/** Bir sembol için mini grafik serisi: sunucudaki 1 günlük seri + anlık fiyat */
export function useSpark(symbol) {
  const m = useMarket();
  const base = m?.sparks?.[symbol];
  const q = m?.bySymbol?.[symbol];
  if (!base || base.length < 2) return null;
  return q ? [...base, q.price] : base;
}
