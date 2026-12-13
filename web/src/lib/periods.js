/**
 * Time periods offered wherever a list can be narrowed by date.
 *
 * These are the same presets the export dialog uses (the backend resolves them
 * in reports.analytics), so "This month" means the same dates on a log and in
 * an exported file. A log endpoint filters with date_from/date_to, so the
 * preset is turned into those two local dates here.
 */
export const PERIOD_OPTIONS = [
  ['today', 'Today'],
  ['this_week', 'This week'],
  ['last_week', 'Last week'],
  ['this_month', 'This month'],
  ['last_month', 'Last month'],
  ['this_year', 'This year'],
  ['last_year', 'Last year'],
  ['all_time', 'All time'],
  ['custom', 'Custom range'],
];

function isoDate(date) {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}

function startOfDay(date) {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate());
}

/**
 * Turn a preset into an inclusive pair of YYYY-MM-DD dates.
 *
 * "All time" has no lower bound, so both values are empty and the request is
 * sent without a date filter. A custom range passes through whichever bound is
 * filled in: one date is a real range ("from this day", "until this day"), not
 * an empty filter that still looks active.
 */
export function periodRange(period, dateFrom = '', dateTo = '', now = new Date()) {
  if (period === 'custom') {
    return { from: dateFrom || '', to: dateTo || '' };
  }
  if (!period || period === 'all_time') return { from: '', to: '' };

  const today = startOfDay(now);
  const weekday = (today.getDay() + 6) % 7; // Monday = 0, Sunday = 6

  if (period === 'today') return { from: isoDate(today), to: isoDate(today) };

  if (period === 'this_week') {
    const start = new Date(today);
    start.setDate(today.getDate() - weekday);
    return { from: isoDate(start), to: isoDate(today) };
  }

  if (period === 'last_week') {
    const end = new Date(today);
    end.setDate(today.getDate() - weekday - 1);
    const start = new Date(end);
    start.setDate(end.getDate() - 6);
    return { from: isoDate(start), to: isoDate(end) };
  }

  if (period === 'this_month') {
    return { from: isoDate(new Date(today.getFullYear(), today.getMonth(), 1)), to: isoDate(today) };
  }

  if (period === 'last_month') {
    const end = new Date(today.getFullYear(), today.getMonth(), 0);
    const start = new Date(end.getFullYear(), end.getMonth(), 1);
    return { from: isoDate(start), to: isoDate(end) };
  }

  if (period === 'this_year') {
    return { from: isoDate(new Date(today.getFullYear(), 0, 1)), to: isoDate(today) };
  }

  if (period === 'last_year') {
    const year = today.getFullYear() - 1;
    return { from: `${year}-01-01`, to: `${year}-12-31` };
  }

  return { from: '', to: '' };
}
