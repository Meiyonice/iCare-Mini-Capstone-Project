import { createContext, useCallback, useContext, useEffect, useState } from 'react';

import { api, clearSession, errorMessage, getSession, setSession } from '../api/client';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  const refreshUser = useCallback(async () => {
    const result = await api('/api/auth/me/');
    if (result.ok) {
      setUser(result.data);
      return result.data;
    }
    if (result.status === 401) {
      clearSession();
      setUser(null);
    }
    return null;
  }, []);

  useEffect(() => {
    (async () => {
      if (getSession().access) {
        await refreshUser();
      }
      setLoading(false);
    })();
  }, [refreshUser]);

  const login = useCallback(
    async (username, password) => {
      const result = await api('/api/auth/login/', {
        method: 'POST',
        body: { username, password },
      });
      if (!result.ok) {
        return { ok: false, error: errorMessage(result.data, 'Unable to sign in.') };
      }
      setSession({ access: result.data.access, refresh: result.data.refresh });
      setUser(result.data.user);
      return { ok: true };
    },
    [],
  );

  const logout = useCallback(async () => {
    const { refresh } = getSession();
    if (refresh) {
      await api('/api/auth/logout/', { method: 'POST', body: { refresh } });
    }
    clearSession();
    setUser(null);
  }, []);

  return (
    <AuthContext.Provider
      value={{ user, loading, login, logout, refreshUser, isAdmin: user?.role === 'admin' }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth must be used inside AuthProvider');
  return context;
}
