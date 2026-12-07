import * as SecureStore from 'expo-secure-store';
import { Platform } from 'react-native';

/**
 * What the app keeps on the device.
 *
 * Account tokens are deliberately NOT stored: they live in memory only, so
 * closing the app ends the session (see lib/auth.jsx). A phone handed around a
 * classroom then cannot open the last student's account without signing in
 * again. The one value written here is the "welcome screen already shown" flag,
 * which carries no personal data.
 *
 * On a phone values live in the OS keystore (expo-secure-store); in a browser —
 * `expo start --web`, used for quick UI checks — localStorage takes over. Every
 * call is guarded: a storage failure must never break sign-in, it only means
 * the flag is forgotten and the welcome screen appears again.
 */
const WELCOME_KEY = 'icare.welcomeSeen';

// Written by earlier builds that memorised the session; erased on launch so an
// upgraded install does not leave a usable refresh token in the keystore.
const LEGACY_SESSION_KEY = 'icare.session';

async function read(key) {
  try {
    if (Platform.OS === 'web') {
      return globalThis.localStorage?.getItem(key) ?? null;
    }
    return await SecureStore.getItemAsync(key);
  } catch {
    return null;
  }
}

async function write(key, value) {
  try {
    if (Platform.OS === 'web') {
      globalThis.localStorage?.setItem(key, value);
      return;
    }
    await SecureStore.setItemAsync(key, value);
  } catch {
    // Not fatal: the worst case is a welcome screen shown one extra time.
  }
}

async function remove(key) {
  try {
    if (Platform.OS === 'web') {
      globalThis.localStorage?.removeItem(key);
      return;
    }
    await SecureStore.deleteItemAsync(key);
  } catch {
    // Ignore — the token is gone from memory either way.
  }
}

/** Has this device already shown the first-run welcome screen? */
export async function hasSeenWelcome() {
  return (await read(WELCOME_KEY)) === '1';
}

export async function markWelcomeSeen() {
  await write(WELCOME_KEY, '1');
}

/** Drop a session token left behind by a build that persisted it. */
export async function clearLegacySession() {
  await remove(LEGACY_SESSION_KEY);
}
