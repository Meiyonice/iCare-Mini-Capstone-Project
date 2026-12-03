import { API_URL } from './config';
import { getSession, setSession } from './session';
import { writeSession } from './storage';

let refreshInFlight = null;

// A phone on the wrong Wi-Fi can wait minutes on a TCP connect before fetch
// gives up, which left screens spinning forever. Fail the request instead.
const REQUEST_TIMEOUT_MS = 15000;

async function rawRequest(path, { method = 'GET', body, token } = {}) {
  const isForm = typeof FormData !== 'undefined' && body instanceof FormData;

  let response;
  let text = '';
  const controller = typeof AbortController !== 'undefined' ? new AbortController() : null;
  const timer = controller ? setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS) : null;
  try {
    response = await fetch(`${API_URL}${path}`, {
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
        detail: `Cannot reach the iCare server at ${API_URL}. Check that Django is running and that the phone is on the same Wi-Fi.`,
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
      // The server blacklists a rotated refresh token, so the new one has to be
      // stored too; otherwise the next app start reuses the dead token and the
      // student is signed out.
      writeSession(JSON.stringify(next));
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
