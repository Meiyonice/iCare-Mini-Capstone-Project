import { api } from './api';

/**
 * The password policy, mirrored from the backend.
 *
 * The rule list is served by /api/auth/password-policy/ so the app can show the
 * same checklist the server enforces; the local copy below is only the fallback
 * for a cold start with no network, and it matches accounts/password_policy.py.
 */

export const MIN_LENGTH = 12;

const LETTER_UPPER = /[A-Z]/;
const LETTER_LOWER = /[a-z]/;
const DIGIT = /[0-9]/;
// Everything outside letters and digits counts as a symbol, as on the server.
const SYMBOL = /[^A-Za-z0-9]/;

const FALLBACK_RULES = [
  { id: 'length', label: `At least ${MIN_LENGTH} characters` },
  { id: 'upper', label: 'One uppercase letter' },
  { id: 'lower', label: 'One lowercase letter' },
  { id: 'digit', label: 'One number' },
  { id: 'symbol', label: 'One symbol' },
];

export const FALLBACK_POLICY = {
  version: 2,
  min_length: MIN_LENGTH,
  rules: FALLBACK_RULES,
  summary:
    'Use at least 12 characters with an uppercase letter, a lowercase letter, a number and a symbol.',
};

/** Rule ids a password does not satisfy yet, in display order. */
export function missingRules(value = '') {
  const missing = [];
  if (value.length < MIN_LENGTH) missing.push('length');
  if (!LETTER_UPPER.test(value)) missing.push('upper');
  if (!LETTER_LOWER.test(value)) missing.push('lower');
  if (!DIGIT.test(value)) missing.push('digit');
  if (!SYMBOL.test(value)) missing.push('symbol');
  return missing;
}

/** True when the password satisfies every rule the server will check. */
export function isStrongPassword(value = '') {
  return missingRules(value).length === 0;
}

let cached = null;

export async function loadPasswordPolicy() {
  if (cached) return cached;
  const result = await api('/api/auth/password-policy/');
  if (result.ok && Array.isArray(result.data?.rules) && result.data.rules.length) {
    cached = result.data;
    return cached;
  }
  return FALLBACK_POLICY;
}
