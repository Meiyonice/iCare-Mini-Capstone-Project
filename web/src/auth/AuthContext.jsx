import { createContext, useCallback, useContext, useEffect, useState } from 'react';

import { api, clearSession, errorMessage, getSession, setSession } from '../api/client';
import { applyTheme, cachedThemePreference } from '../theme';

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

  // The saved preference wins as soon as the account is known; before that the
  // cached value painted by index.html is already in place.
  const preference = user?.theme_preference || cachedThemePreference();
  useEffect(() => {
    applyTheme(preference);
  }, [preference]);

  // "System" follows the device while the page stays open.
  useEffect(() => {
    if (preference !== 'system' || !window.matchMedia) return undefined;
    const media = window.matchMedia('(prefers-color-scheme: dark)');
    const onChange = () => applyTheme('system');
    media.addEventListener('change', onChange);
    return () => media.removeEventListener('change', onChange);
  }, [preference]);

  const login = useCallback(async (username, password, remember = true) => {
    const result = await api('/api/auth/login/', {
      method: 'POST',
      body: { username, password },
    });
    if (!result.ok) {
      return { ok: false, error: errorMessage(result.data, 'Unable to sign in.') };
    }
    setSession({ access: result.data.access, refresh: result.data.refresh }, remember);
    setUser(result.data.user);
    return { ok: true, user: result.data.user };
  }, []);

  const logout = useCallback(async () => {
    const { refresh } = getSession();
    if (refresh) {
      await api('/api/auth/logout/', { method: 'POST', body: { refresh } });
    }
    clearSession();
    setUser(null);
  }, []);

  const updateProfile = useCallback(async (body) => {
    const result = await api('/api/auth/me/', { method: 'PATCH', body });
    if (result.ok) setUser(result.data);
    return result;
  }, []);

  const uploadAvatar = useCallback(async (file) => {
    const form = new FormData();
    form.append('avatar', file, file.name || 'avatar.jpg');
    const result = await api('/api/auth/avatar/', { method: 'POST', body: form, isForm: true });
    if (result.ok) setUser(result.data);
    return result;
  }, []);

  const removeAvatar = useCallback(async () => {
    const result = await api('/api/auth/avatar/', { method: 'DELETE' });
    if (result.ok) setUser(result.data);
    return result;
  }, []);

  const changePassword = useCallback(async (body) => {
    return api('/api/auth/change-password/', { method: 'POST', body });
  }, []);

  const setThemePreference = useCallback(
    async (themePreference) => {
      // Apply immediately so the switch feels instant, then persist it to the
      // account. A failed save rolls the interface back to the saved value.
      const previous = user?.theme_preference || 'system';
      applyTheme(themePreference);
      const result = await api('/api/auth/me/', {
        method: 'PATCH',
        body: { theme_preference: themePreference },
      });
      if (result.ok) {
        setUser(result.data);
      } else {
        applyTheme(previous);
      }
      return result;
    },
    [user?.theme_preference],
  );

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        login,
        logout,
        refreshUser,
        updateProfile,
        uploadAvatar,
        removeAvatar,
        changePassword,
        setThemePreference,
        isAdmin: user?.role === 'admin',
        isCoordinator: user?.role === 'coordinator',
        isStaff: ['personnel', 'coordinator', 'admin'].includes(user?.role),
        isApprover: Boolean(user?.safeguarding_approver) &&
          ['coordinator', 'admin'].includes(user?.role),
      }}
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
