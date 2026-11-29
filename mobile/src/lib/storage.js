import * as SecureStore from 'expo-secure-store';
import { Platform } from 'react-native';

/**
 * Token storage.
 *
 * On a phone the tokens live in the OS keystore (expo-secure-store). In a
 * browser — `expo start --web`, used for quick UI checks — SecureStore does not
 * exist, so localStorage takes over. Every call is guarded: a storage failure
 * must never break sign-in, it only means the session is not persisted.
 */
const KEY = 'icare.session';

export async function readSession() {
  try {
    if (Platform.OS === 'web') {
      return globalThis.localStorage?.getItem(KEY) ?? null;
    }
    return await SecureStore.getItemAsync(KEY);
  } catch {
    return null;
  }
}

export async function writeSession(value) {
  try {
    if (Platform.OS === 'web') {
      globalThis.localStorage?.setItem(KEY, value);
      return;
    }
    await SecureStore.setItemAsync(KEY, value);
  } catch {
    // Not fatal: the user stays signed in for this app session only.
  }
}

export async function clearStoredSession() {
  try {
    if (Platform.OS === 'web') {
      globalThis.localStorage?.removeItem(KEY);
      return;
    }
    await SecureStore.deleteItemAsync(KEY);
  } catch {
    // Ignore — clearing memory state is what actually signs the user out.
  }
}
