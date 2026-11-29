import { createContext, useCallback, useContext, useEffect, useState } from 'react';

import { api, errorMessage } from './api';
import { getSession, setSession } from './session';
import { clearStoredSession, readSession, writeSession } from './storage';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  const persist = useCallback(async (access, refresh) => {
    setSession({ access, refresh });
    await writeSession(JSON.stringify({ access, refresh }));
  }, []);

  const clear = useCallback(async () => {
    setSession({ access: null, refresh: null });
    await clearStoredSession();
    setUser(null);
  }, []);

  const refreshUser = useCallback(async () => {
    const result = await api('/api/auth/me/');
    if (result.ok) {
      setUser(result.data);
      return result.data;
    }
    if (result.status === 401) await clear();
    return null;
  }, [clear]);

  useEffect(() => {
    (async () => {
      try {
        const stored = await readSession();
        if (stored) {
          const parsed = JSON.parse(stored);
          setSession(parsed);
          const me = await api('/api/auth/me/');
          if (me.ok) setUser(me.data);
          else await clear();
        }
      } catch {
        await clear();
      } finally {
        setLoading(false);
      }
    })();
  }, [clear]);

  const signIn = useCallback(
    async (username, password) => {
      const result = await api('/api/auth/login/', {
        method: 'POST',
        body: { username: username.trim(), password },
      });
      if (!result.ok) {
        return { ok: false, error: errorMessage(result.data, 'Unable to sign in.') };
      }
      await persist(result.data.access, result.data.refresh);
      setUser(result.data.user);
      return { ok: true };
    },
    [persist],
  );

  const signUp = useCallback(
    async (payload) => {
      const result = await api('/api/auth/register/', { method: 'POST', body: payload });
      if (!result.ok) {
        return { ok: false, error: errorMessage(result.data, 'Unable to create the account.') };
      }
      await persist(result.data.access, result.data.refresh);
      setUser(result.data.user);
      return { ok: true };
    },
    [persist],
  );

  const signOut = useCallback(async () => {
    const { refresh } = getSession();
    if (refresh) {
      // Best effort: the server blacklists the refresh token, but local
      // credentials are dropped even when the call fails (offline sign-out).
      await api('/api/auth/logout/', { method: 'POST', body: { refresh } });
    }
    await clear();
  }, [clear]);

  return (
    <AuthContext.Provider
      value={{ user, loading, signIn, signUp, signOut, refreshUser, setUser }}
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
