/**
 * Small cross-screen refresh flags.
 *
 * Tab screens keep their state between switches now, so a report submitted from
 * the form has to tell My Reports that its list is stale. A module-level flag
 * is enough: the list reads and clears it the next time it gains focus.
 */

let reportsDirty = false;

export function markReportsDirty() {
  reportsDirty = true;
}

export function reportsNeedRefresh() {
  return reportsDirty;
}

export function clearReportsDirty() {
  reportsDirty = false;
}
