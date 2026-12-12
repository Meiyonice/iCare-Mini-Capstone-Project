import { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { AppState } from 'react-native';

import { api, errorMessage } from './api';
import { releasePush } from './push';
import { getSession, setSession } from './session';
import { clearLegacySession } from './storage';
import { isNativeActivityActive } from './nativeActivity';

const AuthContext = createContext(null);

/**
 * The signed-in account for this run of the app.
 *
 * Tokens are held in memory only (`lib/session.js`) and never written to the
 * device, so closing the app signs the user out: the next launch starts at the
 * welcome or sign-in screen and nothing on the phone can be replayed later.
 * That also removes the "restore the stored session before the first screen"
 * problem the provider used to work around.
 */
export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    // Nothing to restore; this only erases a token an older build may have
    // kept in the keystore. The splash waits for it so the launch is ordered.
    clearLegacySession().finally(() => {
      if (active) setLoading(false);
    });
    return () => {
      active = false;
    };
  }, []);

  /**
   * Leaving the app ends the session.
   *
   * A student hands the phone back or puts it in a bag, and the next person to
   * open iCare must not see the last student's reports. The tokens live in
   * memory only, so clearing them here is enough: there is nothing on the
   * device to restore, and the sign-in screen is the only way back in.
   *
   * Only "background" counts as leaving: on iOS "inactive" also fires for the
   * notification shade or a phone call, and signing out for those would punish
   * a student who never left the app.
   *
   * While a native activity (image/document picker) is open Android also
   * reports "background", so that is ignored here. See lib/nativeActivity.js.
   */
  useEffect(() => {
    const subscription = AppState.addEventListener('change', (state) => {
      if (state === 'active') return;
      // A native activity (image/document picker) also reports "background"
      // while it covers the app. The session is released only when the
      // activity is over.
      if (isNativeActivityActive()) return;
      setUser((current) => {
        if (!current) return current;
        // Release the phone while the token is still valid, then drop it. A
        // shared phone must not keep receiving the last student's alerts.
        releasePush();
        setSession({ access: null, refresh: null });
        return null;
      });
    });
    return () => subscription.remove();
  }, []);

  const persist = useCallback((access, refresh) => {
    setSession({ access, refresh });
  }, []);

  const clear = useCallback(() => {
    setSession({ access: null, refresh: null });
    setUser(null);
  }, []);

  const refreshUser = useCallback(async () => {
    const result = await api('/api/auth/me/');
    if (result.ok) {
      setUser(result.data);
      return result.data;
    }
    if (result.status === 401) clear();
    return null;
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
      persist(result.data.access, result.data.refresh);
      setUser(result.data.user);
      // The caller needs the account to decide where to land: an account whose
      // password predates the current policy must set a new one first.
      return { ok: true, user: result.data.user };
    },
    [persist],
  );

  const signUp = useCallback(
    async (payload) => {
      const result = await api('/api/auth/register/', { method: 'POST', body: payload });
      if (!result.ok) {
        return { ok: false, error: errorMessage(result.data, 'Unable to create the account.') };
      }
      persist(result.data.access, result.data.refresh);
      setUser(result.data.user);
      // The caller needs the account to decide where to land: an account whose
      // password predates the current policy must set a new one first.
      return { ok: true, user: result.data.user };
    },
    [persist],
  );

  const signOut = useCallback(async () => {
    await releasePush();
    const { refresh } = getSession();
    if (refresh) {
      // Best effort: the server blacklists the refresh token, but the local
      // credentials are dropped even when the call fails (offline sign-out).
      await api('/api/auth/logout/', { method: 'POST', body: { refresh } });
    }
    clear();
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
