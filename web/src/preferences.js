/*
 * Device preferences.
 *
 * These describe how iCare behaves in this browser only. Account-level choices
 * (name, contact details, appearance) live on the server; nothing here leaves
 * the device. Every read tolerates blocked or unavailable storage.
 */

const SIDEBAR_STATE_KEY = 'icare.sidebar.collapsed';
const SIDEBAR_REMEMBER_KEY = 'icare.sidebar.remember';
const REMEMBER_FILTERS_KEY = 'icare.filters.remember';
const MOTION_KEY = 'icare.motion.reduced';
const FILTER_STORE = 'icare.filters.';

function read(key, fallback) {
  try {
    const value = localStorage.getItem(key);
    return value === null ? fallback : value;
  } catch {
    return fallback;
  }
}

function write(key, value) {
  try {
    localStorage.setItem(key, value);
  } catch {
    /* storage can be blocked; the choice still applies for this visit */
  }
}

function remove(key) {
  try {
    localStorage.removeItem(key);
  } catch {
    /* nothing to clean up */
  }
}

/* --- sidebar rail --------------------------------------------------------- */

/*
 * The rail is not a fixed "always collapsed" or "always expanded" choice. The
 * switch below only says whether the device should remember the state the
 * person left the rail in. With remembering off, each visit starts expanded and
 * the in-session toggle still works normally.
 */

export function rememberSidebar() {
  return read(SIDEBAR_REMEMBER_KEY, '1') === '1';
}

export function setRememberSidebar(value) {
  write(SIDEBAR_REMEMBER_KEY, value ? '1' : '0');
  // Turning remembering off forgets the saved rail state, so the next visit
  // opens the full sidebar instead of an old collapsed choice.
  if (!value) remove(SIDEBAR_STATE_KEY);
  window.dispatchEvent(new CustomEvent('icare:sidebar-remember', { detail: value }));
}

export function sidebarState() {
  if (!rememberSidebar()) return 'expanded';
  return read(SIDEBAR_STATE_KEY, '0') === '1' ? 'collapsed' : 'expanded';
}

export function setSidebarState(value) {
  if (!rememberSidebar()) return;
  write(SIDEBAR_STATE_KEY, value === 'collapsed' ? '1' : '0');
}

/* --- remembered report filters ------------------------------------------- */

export function rememberFilters() {
  return read(REMEMBER_FILTERS_KEY, '0') === '1';
}

export function setRememberFilters(value) {
  write(REMEMBER_FILTERS_KEY, value ? '1' : '0');
  // Turning the preference off forgets whatever was already stored.
  if (!value) remove(FILTER_STORE + 'reports');
}

export function readFilters(scope) {
  if (!rememberFilters()) return null;
  try {
    const raw = localStorage.getItem(FILTER_STORE + scope);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function writeFilters(scope, value) {
  if (!rememberFilters()) return;
  write(FILTER_STORE + scope, JSON.stringify(value));
}

/* --- reduced motion ------------------------------------------------------- */

export function reducedMotion() {
  return read(MOTION_KEY, '0') === '1';
}

export function applyMotionPreference(value = reducedMotion()) {
  document.documentElement.dataset.motion = value ? 'reduced' : 'full';
}

export function setReducedMotion(value) {
  write(MOTION_KEY, value ? '1' : '0');
  applyMotionPreference(value);
}
