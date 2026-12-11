import { useCallback, useEffect, useRef, useState } from 'react';
import api, { errorMessage } from '../api/client';

/**
 * Bir GET isteğini çalıştırır ve sonucunu yönetir.
 *
 *   const { data, loading, error, reload } = useApi('/accounts', { params, pollMs: 60000 });
 *
 * pollMs verilirse veri bu aralıkla otomatik yenilenir. Sistemi yormamak için:
 *  - sekme arka plandayken (kullanıcı başka sekmedeyken) yenileme durur,
 *  - sekmeye geri dönüldüğünde veri hemen yenilenir.
 */
export default function useApi(url, { params, pollMs, enabled = true } = {}) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(Boolean(url && enabled));
  const [error, setError] = useState(null);
  const paramsKey = JSON.stringify(params || {});
  const mounted = useRef(true);

  const load = useCallback(
    async ({ silent = false } = {}) => {
      if (!url || !enabled) return;
      if (!silent) setLoading(true);
      try {
        const res = await api.get(url, { params: JSON.parse(paramsKey) });
        if (mounted.current) {
          setData(res.data);
          setError(null);
        }
      } catch (err) {
        if (mounted.current) setError(errorMessage(err));
      } finally {
        if (mounted.current) setLoading(false);
      }
    },
    [url, paramsKey, enabled],
  );

  useEffect(() => {
    mounted.current = true;
    load();
    return () => {
      mounted.current = false;
    };
  }, [load]);

  useEffect(() => {
    if (!pollMs) return undefined;
    const tick = () => {
      if (!document.hidden) load({ silent: true });
    };
    const id = setInterval(tick, pollMs);
    const onVisible = () => {
      if (!document.hidden) load({ silent: true });
    };
    document.addEventListener('visibilitychange', onVisible);
    return () => {
      clearInterval(id);
      document.removeEventListener('visibilitychange', onVisible);
    };
  }, [pollMs, load]);

  return { data, loading, error, reload: load, setData };
}
