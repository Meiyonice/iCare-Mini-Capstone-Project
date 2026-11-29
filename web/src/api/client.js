const BASE_URL = (import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');
const STORAGE_KEY = 'icare.web.session';

export function getSession() {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY)) || {};
  } catch {
    return {};
  }
}

export function setSession(session) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(session));
}

export function clearSession() {
  localStorage.removeItem(STORAGE_KEY);
}

async function rawRequest(path, { method = 'GET', body, token, isForm } = {}) {
  let response;
  try {
    response = await fetch(`${BASE_URL}${path}`, {
      method,
      headers: {
        ...(body && !isForm ? { 'Content-Type': 'application/json' } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: isForm ? body : body ? JSON.stringify(body) : undefined,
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

/** API call with one transparent token refresh on 401. */
export async function api(path, options = {}) {
  const { access, refresh } = getSession();
  let result = await rawRequest(path, { ...options, token: access });

  if (result.status === 401 && refresh) {
    const refreshed = await rawRequest('/api/auth/refresh/', {
      method: 'POST',
      body: { refresh },
    });
    if (refreshed.ok && refreshed.data?.access) {
      setSession({ access: refreshed.data.access, refresh: refreshed.data.refresh || refresh });
      result = await rawRequest(path, { ...options, token: refreshed.data.access });
    } else {
      clearSession();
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

export function attachmentUrl(path) {
  return path?.startsWith('http') ? path : `${BASE_URL}${path}`;
}
