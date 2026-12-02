/*
 * Appearance preference.
 *
 * The choice is stored per account on the server (User.theme_preference) and
 * mirrored in localStorage so the first paint after a refresh already uses the
 * right theme instead of flashing the light one.
 */

export const THEME_KEY = 'icare.theme';

export const THEMES = [
  {
    value: 'light',
    label: 'Light',
    description: 'Always use the light iCare theme.',
    icon: 'sun',
  },
  {
    value: 'dark',
    label: 'Dark',
    description: 'Always use the dark iCare theme.',
    icon: 'moon',
  },
  {
    value: 'system',
    label: 'System',
    description: 'Follow this device’s appearance setting.',
    icon: 'monitor',
  },
];

export function systemPrefersDark() {
  if (typeof window === 'undefined' || !window.matchMedia) return false;
  return window.matchMedia('(prefers-color-scheme: dark)').matches;
}

export function resolveTheme(preference) {
  if (preference === 'dark' || preference === 'light') return preference;
  return systemPrefersDark() ? 'dark' : 'light';
}

export function cachedThemePreference() {
  try {
    return localStorage.getItem(THEME_KEY) || 'system';
  } catch {
    return 'system';
  }
}

export function applyTheme(preference = 'system') {
  const theme = resolveTheme(preference);
  const root = document.documentElement;
  root.dataset.theme = theme;
  root.dataset.themePreference = preference;
  root.style.colorScheme = theme;
  try {
    localStorage.setItem(THEME_KEY, preference);
  } catch {
    /* storage can be blocked; the theme still applies for this session */
  }
  return theme;
}
