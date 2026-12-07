/**
 * The password rules, read once from the API.
 *
 * The server is still the authority (it validates every password with Django's
 * validators); this only lets a form explain the rules and refuse an obviously
 * short password before a round trip. If the endpoint is unreachable the form
 * falls back to the length the server would enforce anyway.
 */

const FALLBACK = {
  min_length: 12,
  version: 2,
  summary:
    'Use at least 12 characters with an uppercase letter, a lowercase letter, a number and a symbol.',
  rules: [
    { id: 'length', label: 'At least 12 characters', detail: '' },
    { id: 'upper', label: 'One uppercase letter', detail: '' },
    { id: 'lower', label: 'One lowercase letter', detail: '' },
    { id: 'digit', label: 'One number', detail: '' },
    { id: 'symbol', label: 'One symbol', detail: '' },
  ],
};

let cached = null;
let pending = null;

export async function loadPasswordPolicy() {
  if (cached) return cached;
  if (pending) return pending;
  pending = (async () => {
    try {
      const response = await fetch(`${import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000'}/api/auth/password-policy/`);
      if (!response.ok) throw new Error('policy');
      const data = await response.json();
      return data;
    } catch {
      return FALLBACK;
    }
  })();
  try {
    cached = await pending;
    return cached;
  } finally {
    pending = null;
  }
}

const SYMBOLS = /[^A-Za-z0-9]/;

/** Which rules a value does not satisfy yet, as rule ids. */
export function missingRules(value) {
  const text = value || '';
  const missing = [];
  if (text.length < (FALLBACK.min_length || 12)) missing.push('length');
  if (!/[A-Z]/.test(text)) missing.push('upper');
  if (!/[a-z]/.test(text)) missing.push('lower');
  if (!/[0-9]/.test(text)) missing.push('digit');
  if (!SYMBOLS.test(text)) missing.push('symbol');
  return missing;
}

export function isStrongPassword(value) {
  return missingRules(value).length === 0;
}
