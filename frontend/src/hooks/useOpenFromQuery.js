import { useEffect, useRef } from 'react';
import { useSearchParams } from 'react-router-dom';

/**
 * Sayfa "?yeni=1" ile açıldıysa (komut paletinden veya bir kısayoldan) ilgili formu açar
 * ve adres çubuğunu temizler.
 */
export default function useOpenFromQuery(open, ready = true) {
  const [params, setParams] = useSearchParams();
  const openRef = useRef(open);
  openRef.current = open;
  useEffect(() => {
    if (ready && params.get('yeni')) {
      openRef.current();
      setParams({}, { replace: true });
    }
  }, [params, ready, setParams]);
}
