import axios from 'axios';

/**
 * API istemcisi
 * - Tüm istekler /api altına gider (geliştirmede Vite proxy, yayında aynı sunucu).
 * - Oturum açıksa her isteğe "Authorization: Bearer <token>" başlığı eklenir.
 * - 401 (oturum süresi doldu / geçersiz token) gelirse oturum kapatılır ve giriş sayfasına dönülür.
 */
export const TOKEN_KEY = 'pocketpulse_token';

const api = axios.create({ baseURL: '/api', timeout: 20000 });

api.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_KEY);
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const status = error.response?.status;
    const url = error.config?.url || '';
    const isAuthCall = url.startsWith('/auth/login') || url.startsWith('/auth/register');
    if (status === 401 && !isAuthCall && localStorage.getItem(TOKEN_KEY)) {
      localStorage.removeItem(TOKEN_KEY);
      window.dispatchEvent(new CustomEvent('auth:expired'));
    }
    return Promise.reject(error);
  },
);

/** API hatasından kullanıcıya gösterilecek anlamlı mesajı çıkarır. */
export function errorMessage(error, fallback = 'Bir hata oluştu. Lütfen tekrar deneyin.') {
  if (!error) return fallback;
  if (error.code === 'ECONNABORTED') return 'Sunucu zamanında yanıt vermedi. Lütfen tekrar deneyin.';
  if (!error.response) return 'Sunucuya ulaşılamıyor. İnternet bağlantınızı veya sunucunun çalıştığını kontrol edin.';
  const data = error.response.data;
  if (data?.errors?.length) return data.errors.map((e) => e.message).join(' ');
  return data?.detail || fallback;
}

/** 422 doğrulama hatalarını { alan: mesaj } biçimine çevirir (form alanlarının altında göstermek için). */
export function fieldErrors(error) {
  const out = {};
  for (const e of error?.response?.data?.errors || []) out[e.field] = e.message;
  return out;
}

export default api;

/**
 * Dosya indirir (Excel / PDF). Oturum başlığı gerektiği için düz bir bağlantı yerine
 * istek atılır, gelen dosya tarayıcıya "indir" olarak verilir.
 */
export async function downloadFile(url, params, fallbackName) {
  try {
    const res = await api.get(url, { params, responseType: 'blob', timeout: 60000 });
    const disposition = res.headers['content-disposition'] || '';
    const name = /filename="?([^"]+)"?/.exec(disposition)?.[1] || fallbackName;
    const href = URL.createObjectURL(res.data);
    const a = document.createElement('a');
    a.href = href;
    a.download = name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(href), 2000);
    return name;
  } catch (err) {
    // Hata gövdesi de Blob olarak gelir; anlamlı mesajı okuyabilmek için JSON'a çevrilir
    if (err.response?.data instanceof Blob) {
      try { err.response.data = JSON.parse(await err.response.data.text()); } catch { /* boş */ }
    }
    throw err;
  }
}
