import { createContext, useCallback, useContext, useEffect, useState } from 'react';
import api, { TOKEN_KEY } from '../api/client';

const AuthContext = createContext(null);

/**
 * Oturum yönetimi
 * - Token localStorage'da saklanır (sayfa yenilense de oturum devam eder).
 * - Uygulama açılırken token /auth/me ile doğrulanır; geçersizse oturum kapatılır.
 * - Herhangi bir istekte 401 alınırsa oturum otomatik kapatılır.
 */
export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [checking, setChecking] = useState(true);
  const [sessionExpired, setSessionExpired] = useState(false);

  const logout = useCallback(() => {
    localStorage.removeItem(TOKEN_KEY);
    setUser(null);
  }, []);

  const refreshUser = useCallback(async () => {
    const res = await api.get('/auth/me');
    setUser(res.data);
    return res.data;
  }, []);

  useEffect(() => {
    const token = localStorage.getItem(TOKEN_KEY);
    if (!token) {
      setChecking(false);
      return;
    }
    refreshUser()
      .catch(() => logout())
      .finally(() => setChecking(false));
  }, [refreshUser, logout]);

  useEffect(() => {
    const onExpired = () => {
      setUser(null);
      setSessionExpired(true);
    };
    window.addEventListener('auth:expired', onExpired);
    return () => window.removeEventListener('auth:expired', onExpired);
  }, []);

  const saveSession = (data) => {
    localStorage.setItem(TOKEN_KEY, data.access_token);
    setSessionExpired(false);
    setUser(data.user);
    return data.user;
  };

  const login = async (email, password) => saveSession((await api.post('/auth/login', { email, password })).data);
  const register = async (full_name, email, password) =>
    saveSession((await api.post('/auth/register', { full_name, email, password })).data);

  return (
    <AuthContext.Provider
      value={{
        user, setUser, checking, login, register, logout, refreshUser,
        isAdmin: user?.role === 'ADMIN', sessionExpired, clearSessionExpired: () => setSessionExpired(false),
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
