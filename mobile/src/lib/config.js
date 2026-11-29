import Constants from 'expo-constants';

/**
 * Where the Django API lives.
 *
 * Set EXPO_PUBLIC_API_URL in mobile/.env to override. Otherwise the host is
 * taken from the Expo dev server, so a physical phone on the same Wi-Fi reaches
 * your computer without any edits (Expo reports e.g. 192.168.1.5:8081).
 */
function resolveApiUrl() {
  if (process.env.EXPO_PUBLIC_API_URL) {
    return process.env.EXPO_PUBLIC_API_URL.replace(/\/$/, '');
  }
  const hostUri =
    Constants.expoConfig?.hostUri ||
    Constants.expoGoConfig?.debuggerHost ||
    Constants.manifest?.debuggerHost ||
    '';
  const host = hostUri.split(':')[0];
  return host ? `http://${host}:8000` : 'http://127.0.0.1:8000';
}

export const API_URL = resolveApiUrl();
