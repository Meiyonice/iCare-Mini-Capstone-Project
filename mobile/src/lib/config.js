import Constants from 'expo-constants';
import { Platform } from 'react-native';

/**
 * Where the Django API lives.
 *
 * The URL is resolved in this order:
 *
 * 1. `EXPO_PUBLIC_API_URL` from `mobile/.env` (or the shell). Use this for a
 *    tunnel, a deployed backend, or any host the Expo dev server cannot infer.
 * 2. The host the Expo dev server reports. A phone running Expo Go on the same
 *    Wi-Fi therefore reaches the computer's LAN address with no edits, even
 *    when DHCP changes it between sessions.
 * 3. Android emulator alias (10.0.2.2) when Expo reports localhost, because
 *    127.0.0.1 inside the emulator is the emulator itself.
 * 4. `http://127.0.0.1:8000`, which only works for the web preview on the
 *    computer. A release build must provide `EXPO_PUBLIC_API_URL`.
 *
 * The API port defaults to 8000 and can be overridden with
 * `EXPO_PUBLIC_API_PORT`; the production URL should still be supplied in full
 * through `EXPO_PUBLIC_API_URL`.
 */

const DEFAULT_PORT = '8000';

function cleanUrl(value) {
  return value.trim().replace(/\/+$/, '');
}

/** The dev-server host, e.g. "192.168.1.5" or "localhost". */
function devServerHost() {
  const hostUri =
    Constants.expoConfig?.hostUri ||
    Constants.expoGoConfig?.debuggerHost ||
    Constants.manifest?.debuggerHost ||
    '';
  // Defensive: some Expo versions report "exp://host:port" instead of bare
  // "host:port".
  const withoutScheme = String(hostUri).trim().replace(/^[a-z][a-z0-9+.-]*:\/\//i, '');
  return withoutScheme.split(':')[0].trim();
}

function reachableHost(host) {
  if (!host) return '';
  // 127.0.0.1 inside an Android emulator is the emulated device, not the
  // development computer. 10.0.2.2 is the host loopback alias.
  if (Platform.OS === 'android' && (host === 'localhost' || host === '127.0.0.1')) {
    return '10.0.2.2';
  }
  return host;
}

export function resolveApiUrl() {
  const configured = process.env.EXPO_PUBLIC_API_URL;
  if (configured && configured.trim()) return cleanUrl(configured);

  const port = (process.env.EXPO_PUBLIC_API_PORT || DEFAULT_PORT).trim() || DEFAULT_PORT;
  const host = reachableHost(devServerHost());
  if (host) return `http://${host}:${port}`;

  // No dev server (a release build) and no configured API URL. The local
  // fallback keeps the web preview usable; a real build must set the variable.
  if (__DEV__) {
    console.warn(
      'EXPO_PUBLIC_API_URL is not set and the Expo dev server host is unknown. ' +
        `Falling back to http://127.0.0.1:${port}.`,
    );
  }
  return `http://127.0.0.1:${port}`;
}

export const API_URL = resolveApiUrl();
