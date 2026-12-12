import { fetch as expoFetch } from 'expo/fetch';
import { Platform } from 'react-native';

import { API_URL } from './config';
import { getSession, setSession } from './session';

let refreshInFlight = null;

// A phone on the wrong Wi-Fi can wait minutes on a TCP connect before fetch
// gives up, which left screens spinning forever. Fail the request instead.
const REQUEST_TIMEOUT_MS = 15000;
// Evidence uploads send a photo, video or recording over Wi-Fi, so they need
// much more time than a JSON call. The old 15 s limit aborted an upload that
// was still running and reported it as "cannot reach the server".
const UPLOAD_TIMEOUT_MS = 120000;

async function rawRequest(path, { method = 'GET', body, token, timeoutMs } = {}) {
  const isForm = typeof FormData !== 'undefined' && body instanceof FormData;
  const limit = timeoutMs || (isForm ? UPLOAD_TIMEOUT_MS : REQUEST_TIMEOUT_MS);

  let response;
  let text = '';
  let timedOut = false;
  const controller = typeof AbortController !== 'undefined' ? new AbortController() : null;
  const timer = controller
    ? setTimeout(() => {
        timedOut = true;
        controller.abort();
      }, limit)
    : null;
  // The standard fetch cannot send a picked photo or recording on Android: it
  // fails with "Network request failed" before the phone sends anything. Expo's
  // fetch reads the file objects in the form data directly.
  const send = isForm && Platform.OS !== 'web' ? expoFetch : fetch;

  try {
    response = await send(`${API_URL}${path}`, {
      method,
      headers: {
        ...(body && !isForm ? { 'Content-Type': 'application/json' } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: isForm ? body : body ? JSON.stringify(body) : undefined,
      signal: controller?.signal,
    });
    // Read the body inside the same guard: an abort during the download must
    // come back as a failed request, never as a thrown error.
    text = await response.text();
  } catch {
    return {
      ok: false,
      status: 0,
      data: {
        detail: timedOut
          ? `The iCare server at ${API_URL} did not answer in time. Check your connection and try again.`
          : `Cannot reach the iCare server at ${API_URL}. Check that the phone is on the same Wi-Fi and that Django was started with "python manage.py runserver 0.0.0.0:8000".`,
      },
    };
  } finally {
    if (timer) clearTimeout(timer);
  }

  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = { detail: text };
  }
  return { ok: response.ok, status: response.status, data };
}

/** Call the API. Retries once after refreshing an expired access token. */
export async function api(path, options = {}) {
  const { access, refresh } = getSession();
  let result = await rawRequest(path, { ...options, token: access });

  if (result.status === 401 && refresh) {
    if (!refreshInFlight) {
      refreshInFlight = rawRequest('/api/auth/refresh/', {
        method: 'POST',
        body: { refresh },
      }).finally(() => {
        refreshInFlight = null;
      });
    }
    const refreshed = await refreshInFlight;
    if (refreshed.ok && refreshed.data?.access) {
      const next = {
        access: refreshed.data.access,
        refresh: refreshed.data.refresh || refresh,
      };
      setSession(next);
      // Held in memory only (the app signs out when it is closed), so the
      // rotated token has nowhere to be written back to.
      result = await rawRequest(path, { ...options, token: next.access });
    }
  }
  return result;
}

/** Turn DRF error payloads into one readable sentence. */
export function errorMessage(data, fallback = 'Something went wrong. Please try again.') {
  if (!data) return fallback;
  if (typeof data === 'string') return data;
  if (data.detail) return data.detail;
  if (Array.isArray(data)) return data.join(' ');
  const first = Object.values(data)[0];
  if (Array.isArray(first)) return first.join(' ');
  if (typeof first === 'string') return first;
  return fallback;
}
