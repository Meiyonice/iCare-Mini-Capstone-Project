const BASE_URL = (import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');
const STORAGE_KEY = 'icare.web.session';

function readStore(store) {
  try {
    return JSON.parse(store.getItem(STORAGE_KEY)) || null;
  } catch {
    return null;
  }
}

export function getSession() {
  return readStore(localStorage) || readStore(sessionStorage) || {};
}

export function setSession(session, remember = true) {
  const store = remember ? localStorage : sessionStorage;
  const other = remember ? sessionStorage : localStorage;
  store.setItem(STORAGE_KEY, JSON.stringify(session));
  other.removeItem(STORAGE_KEY);
}

export function clearSession() {
  localStorage.removeItem(STORAGE_KEY);
  sessionStorage.removeItem(STORAGE_KEY);
}

export function isRemembered() {
  return Boolean(localStorage.getItem(STORAGE_KEY));
}

async function rawRequest(path, { method = 'GET', body, token, isForm } = {}) {
  const form = isForm || (typeof FormData !== 'undefined' && body instanceof FormData);
  let response;
  try {
    response = await fetch(`${BASE_URL}${path}`, {
      method,
      headers: {
        ...(body && !form ? { 'Content-Type': 'application/json' } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: form ? body : body ? JSON.stringify(body) : undefined,
    });
  } catch {
    return {
      ok: false,
      status: 0,
      data: { detail: `Cannot reach the iCare server at ${BASE_URL}. Is it running?` },
    };
  }

  const text = await response.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = { detail: text };
  }
  return { ok: response.ok, status: response.status, data };
}

/** Exchange a refresh token for a new access token, storing it. */
async function refreshAccessToken(refresh, remember) {
  const refreshed = await rawRequest('/api/auth/refresh/', {
    method: 'POST',
    body: { refresh },
  });
  if (refreshed.ok && refreshed.data?.access) {
    setSession(
      { access: refreshed.data.access, refresh: refreshed.data.refresh || refresh },
      remember,
    );
    return refreshed.data.access;
  }
  clearSession();
  return null;
}

/** API call with one transparent token refresh on 401. */
export async function api(path, options = {}) {
  const { access, refresh } = getSession();
  const remember = isRemembered();
  let result = await rawRequest(path, { ...options, token: access });

  if (result.status === 401 && refresh) {
    const access = await refreshAccessToken(refresh, remember);
    if (access) {
      result = await rawRequest(path, { ...options, token: access });
    }
  }
  return result;
}

export function errorMessage(data, fallback = 'Something went wrong.') {
  if (!data) return fallback;
  if (typeof data === 'string') return data;
  if (data.detail) return data.detail;
  const first = Object.values(data)[0];
  if (Array.isArray(first)) return first.join(' ');
  if (typeof first === 'string') return first;
  return fallback;
}

export function djangoAdminUrl() {
  const base = /^https?:\/\//i.test(BASE_URL) ? BASE_URL : window.location.origin;
  // The back office lives outside `/admin`, which the dashboard reserves.
  return new URL('/django-admin/', base).href;
}

async function rawFetch(path, { token, signal } = {}) {
  const url = path.startsWith('http') ? path : `${BASE_URL}${path}`;
  try {
    return await fetch(url, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      signal,
    });
  } catch {
    return null;
  }
}

/**
 * Fetch with the session's token and one transparent refresh on 401.
 * Used for endpoints that return a file (or a download) instead of JSON.
 */
export async function authorizedFetch(path, options = {}) {
  const { access, refresh } = getSession();
  const remember = isRemembered();
  let response = await rawFetch(path, { token: access, signal: options.signal });
  if (response && response.status === 401 && refresh) {
    const access = await refreshAccessToken(refresh, remember);
    if (access) {
      response = await rawFetch(path, { token: access, signal: options.signal });
    }
  }
  return response;
}

export { BASE_URL };
