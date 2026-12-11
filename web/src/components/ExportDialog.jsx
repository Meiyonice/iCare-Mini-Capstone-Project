import { useEffect, useMemo, useState } from 'react';

import { api, errorMessage, BASE_URL, getSession } from '../api/client';
import { ErrorBanner, Modal } from './ui';
import Icon from './Icon';

/**
 * Choose what an export contains before it is written.
 *
 * The dialog is deliberately one column of four short blocks — period, records,
 * fields, filters — and only asks for what the selected data set uses. The
 * counts shown here come from the same endpoint that builds the file, so the
 * "X of Y records" promise is the server's answer, not a guess.
 */
export default function ExportDialog({
  open,
  onClose,
  defaultKind = 'reports',
  // The screen the dialog was opened from passes its active period and search,
  // so an export starts on the same rows the reader is looking at.
  initialPeriod = 'this_month',
  initialFrom = '',
  initialTo = '',
  initialSearch = '',
}) {
  const [options, setOptions] = useState(null);
  const [error, setError] = useState('');
  const [preview, setPreview] = useState(null);
  const [busy, setBusy] = useState(false);
  const [downloading, setDownloading] = useState(false);

  const [kind, setKind] = useState(defaultKind);
  const [period, setPeriod] = useState(initialPeriod || 'this_month');
  const [dateFrom, setDateFrom] = useState(initialFrom);
  const [dateTo, setDateTo] = useState(initialTo);
  const [limit, setLimit] = useState('100');
  const [customLimit, setCustomLimit] = useState('');
  const [order, setOrder] = useState('newest');
  const [columns, setColumns] = useState([]);
  const [filters, setFilters] = useState(
    initialSearch ? { search: initialSearch } : {},
  );
  const [fileFormat, setFileFormat] = useState('pdf');

  useEffect(() => {
    if (!open) return;
    setError('');
    (async () => {
      const result = await api('/api/exports/options/');
      if (!result.ok) {
        setError(errorMessage(result.data, 'Could not open the export options.'));
        return;
      }
      setOptions(result.data);
      const first = result.data.kinds.find((entry) => entry.key === defaultKind) || result.data.kinds[0];
      if (first) {
        setKind(first.key);
        setColumns(first.default_columns);
      }
    })();
  }, [open, defaultKind]);

  const spec = useMemo(
    () => (options?.kinds || []).find((entry) => entry.key === kind),
    [options, kind],
  );

  // A new data set has its own fields and filters; start them from defaults
  // rather than carrying the previous set's selection across.
  useEffect(() => {
    if (!spec) return;
    setColumns(spec.default_columns);
    setFilters((current) => {
      const next = { ...current };
      Object.keys(next).forEach((key) => {
        if (!spec.filters.includes(key)) delete next[key];
      });
      // Keep the same object when nothing was removed, so this effect does not
      // trigger a second preview request just because the dialog opened.
      return Object.keys(next).length === Object.keys(current).length ? current : next;
    });
  }, [spec]);

  const params = useMemo(() => {
    const query = {
      kind,
      period,
      limit: limit === 'custom' ? customLimit : limit,
      order,
      columns: columns.join(','),
      ...filters,
    };
    if (period === 'custom') {
      query.date_from = dateFrom;
      query.date_to = dateTo;
    }
    return query;
  }, [kind, period, limit, customLimit, order, columns, filters, dateFrom, dateTo]);

  // Preview on a short debounce: every change re-counts, but typing a custom
  // limit does not fire a request per keystroke.
  useEffect(() => {
    if (!open || !spec) return undefined;
    // A half-filled custom range is not an error worth a request: wait until
    // both dates are present, then count.
    if (period === 'custom' && (!dateFrom || !dateTo)) {
      setBusy(false);
      setPreview(null);
      setError('');
      return undefined;
    }
    let cancelled = false;
    const timer = setTimeout(async () => {
      setBusy(true);
      const result = await api('/api/exports/preview/', { method: 'POST', body: params });
      // A slower, older request must not overwrite the answer to a newer one.
      if (cancelled) return;
      setBusy(false);
      if (result.ok) {
        setPreview(result.data);
        setError('');
      } else {
        setPreview(null);
        setError(errorMessage(result.data, 'Could not count the matching records.'));
      }
    }, 260);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [open, spec, params, period, dateFrom, dateTo]);

  const toggleColumn = (key) => {
    setColumns((current) =>
      current.includes(key) ? current.filter((item) => item !== key) : [...current, key],
    );
  };

  const download = async () => {
    setError('');
    setDownloading(true);
    const query = new URLSearchParams({ ...params, file_format: fileFormat });
    const { access } = getSession();
    try {
      const response = await fetch(`${BASE_URL}/api/exports/download/?${query.toString()}`, {
        headers: access ? { Authorization: `Bearer ${access}` } : {},
      });
      if (!response.ok) {
        const data = await response.json().catch(() => null);
        setError(errorMessage(data, 'The export could not be generated.'));
        return;
      }
      const blob = await response.blob();
      const disposition = response.headers.get('Content-Disposition') || '';
      const match = /filename="?([^"]+)"?/.exec(disposition);
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = match ? match[1] : `icare-export.${fileFormat}`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch {
      setError('The download was interrupted. Check your connection and try again.');
    } finally {
      setDownloading(false);
    }
  };

  return (
    <Modal title="Export data" onClose={onClose}>
      {error ? <ErrorBanner message={error} /> : null}
      {!options ? (
        <p className="muted">Loading export options…</p>
      ) : !options.kinds.length ? (
        <p className="muted">Your role has no exportable data.</p>
      ) : (
        <div className="export-grid">
          <section className="export-block">
            <h4>Data set</h4>
            <div className="export-chips" role="radiogroup" aria-label="Data set">
              {options.kinds.map((entry) => (
                <button
                  key={entry.key}
                  type="button"
                  role="radio"
                  aria-checked={kind === entry.key}
                  className={`chip${kind === entry.key ? ' on' : ''}`}
                  onClick={() => setKind(entry.key)}
                >
                  {entry.label}
                </button>
              ))}
            </div>
            {spec ? <p className="muted export-copy">{spec.description}</p> : null}
          </section>

          <section className="export-block">
            <h4>Period</h4>
            <div className="export-period">
              <label className="field">
                <span className="sr-only">Time period</span>
                <select
                  className="input"
                  value={period}
                  onChange={(event) => setPeriod(event.target.value)}
                >
                  {options.periods.map((entry) => (
                    <option key={entry.key} value={entry.key}>
                      {entry.label}
                    </option>
                  ))}
                </select>
              </label>
              {period === 'custom' ? (
                <div className="export-dates">
                  <label className="field">
                    <span>From</span>
                    <input
                      className="input"
                      type="date"
                      value={dateFrom}
                      max={dateTo || undefined}
                      onChange={(event) => setDateFrom(event.target.value)}
                    />
                  </label>
                  <label className="field">
                    <span>To</span>
                    <input
                      className="input"
                      type="date"
                      value={dateTo}
                      min={dateFrom || undefined}
                      onChange={(event) => setDateTo(event.target.value)}
                    />
                  </label>
                </div>
              ) : null}
              <p className="muted export-copy">
                Dates use the {spec?.date_label.toLowerCase() || 'submitted'} date, in the school's
                time zone (Asia/Manila).
              </p>
            </div>
          </section>

          <section className="export-block">
            <h4>Records</h4>
            <div className="export-records">
              <label className="field">
                <span>Show at most</span>
                <select
                  className="input"
                  value={limit}
                  onChange={(event) => setLimit(event.target.value)}
                >
                  {options.limits.map((value) => (
                    <option key={value} value={String(value)}>
                      {value} records
                    </option>
                  ))}
                  <option value="all">All matching records</option>
                  <option value="custom">Custom…</option>
                </select>
              </label>
              {limit === 'custom' ? (
                <label className="field">
                  <span>Custom count</span>
                  <input
                    className="input"
                    type="number"
                    min={1}
                    max={options.max_rows}
                    value={customLimit}
                    onChange={(event) => setCustomLimit(event.target.value)}
                  />
                </label>
              ) : null}
              <label className="field">
                <span>Order</span>
                <select
                  className="input"
                  value={order}
                  onChange={(event) => setOrder(event.target.value)}
                >
                  <option value="newest">Newest first</option>
                  <option value="oldest">Oldest first</option>
                </select>
              </label>
            </div>
            <p className="export-count" aria-live="polite" aria-busy={busy}>
              {preview ? (
                <>
                  <strong>{preview.total.toLocaleString()}</strong> matching ·{' '}
                  <strong>{preview.will_export.toLocaleString()}</strong> in the file
                  {preview.truncated ? ' (limited by the record count above)' : ''}
                  {/* Keep the last count while a new one is pending, instead of
                      replacing it with a loading sentence for a split second. */}
                  {busy ? <span className="export-updating"> · updating…</span> : null}
                </>
              ) : period === 'custom' && (!dateFrom || !dateTo) ? (
                'Choose a From and To date to count.'
              ) : error ? (
                'Count unavailable.'
              ) : (
                'Counting matching records…'
              )}
            </p>
          </section>

          {spec && spec.key !== 'dashboard' ? (
            <section className="export-block">
              <h4>Fields</h4>
              <div className="export-columns">
                {spec.columns.map((column) => (
                  <label key={column.key} className="check-filter">
                    <input
                      type="checkbox"
                      checked={columns.includes(column.key)}
                      onChange={() => toggleColumn(column.key)}
                    />
                    {column.label}
                  </label>
                ))}
              </div>
              {kind === 'audit' ? (
                <p className="muted export-copy">
                  IP addresses are only included when that field is ticked.
                </p>
              ) : null}
            </section>
          ) : null}

          {spec && spec.filters.length ? (
            <section className="export-block">
              <h4>Filters</h4>
              <div className="export-filters">
                {spec.filters.includes('department') ? (
                  <label className="field">
                    <span>Office</span>
                    <select
                      className="input"
                      value={filters.department || ''}
                      onChange={(event) =>
                        setFilters({ ...filters, department: event.target.value })
                      }
                    >
                      <option value="">All offices</option>
                      {options.departments.map((entry) => (
                        <option key={entry.code} value={entry.code}>
                          {entry.name}
                        </option>
                      ))}
                    </select>
                  </label>
                ) : null}
                {spec.filters.includes('status') ? (
                  <label className="field">
                    <span>Status</span>
                    <select
                      className="input"
                      value={filters.status || ''}
                      onChange={(event) => setFilters({ ...filters, status: event.target.value })}
                    >
                      <option value="">Any status</option>
                      {options.statuses.map((entry) => (
                        <option key={entry.key} value={entry.key}>
                          {entry.label}
                        </option>
                      ))}
                    </select>
                  </label>
                ) : null}
                {spec.filters.includes('category') ? (
                  <label className="field">
                    <span>Audit category</span>
                    <select
                      className="input"
                      value={filters.category || ''}
                      onChange={(event) => setFilters({ ...filters, category: event.target.value })}
                    >
                      <option value="">Every category</option>
                      {options.audit_categories.map((entry) => (
                        <option key={entry.key} value={entry.key}>
                          {entry.label}
                        </option>
                      ))}
                    </select>
                  </label>
                ) : null}
                {spec.filters.includes('search') ? (
                  <label className="field">
                    <span>Search</span>
                    <input
                      className="input"
                      value={filters.search || ''}
                      onChange={(event) => setFilters({ ...filters, search: event.target.value })}
                      placeholder="Reference, title or action"
                    />
                  </label>
                ) : null}
              </div>
            </section>
          ) : null}

          {preview?.sample?.length ? (
            <section className="export-block wide">
              <h4>Preview</h4>
              <div className="export-preview">
                {preview.sample.slice(0, 3).map((row, index) => (
                  <dl key={index}>
                    {prefixKeys(row).map(([label, value]) => (
                      <div key={label}>
                        <dt>{label}</dt>
                        <dd>{formatValue(value)}</dd>
                      </div>
                    ))}
                  </dl>
                ))}
              </div>
              <p className="muted export-copy">
                {preview.notes.join(' ')} {preview.filters}.
              </p>
            </section>
          ) : null}

          <footer className="export-actions">
            <div className="export-format" role="radiogroup" aria-label="File format">
              <button
                type="button"
                role="radio"
                aria-checked={fileFormat === 'pdf'}
                className={`chip${fileFormat === 'pdf' ? ' on' : ''}`}
                onClick={() => setFileFormat('pdf')}
              >
                PDF
              </button>
              <button
                type="button"
                role="radio"
                aria-checked={fileFormat === 'xlsx'}
                className={`chip${fileFormat === 'xlsx' ? ' on' : ''}`}
                onClick={() => setFileFormat('xlsx')}
              >
                Excel
              </button>
            </div>
            <button className="btn ghost" type="button" onClick={onClose}>
              Cancel
            </button>
            <button
              className="btn"
              type="button"
              onClick={download}
              disabled={downloading || !preview}
            >
              <Icon name="download" size={16} />
              {downloading ? 'Preparing…' : `Download ${fileFormat === 'pdf' ? 'PDF' : 'Excel'}`}
            </button>
          </footer>
        </div>
      )}
    </Modal>
  );
}

const LABELS = {
  reference: 'Reference',
  submitted: 'Submitted',
  title: 'Title',
  tags: 'Tags',
  report_type: 'Type',
  status: 'Status',
  priority: 'Priority',
  office: 'Office',
  offices: 'Offices',
  staff_involved: 'Staff involved',
  last_activity: 'Last activity',
  resolved: 'Resolved',
  changed_at: 'Changed at',
  from_status: 'From',
  to_status: 'To',
  changed_by: 'Changed by',
  created_at: 'Recorded',
  actor: 'Actor',
  category: 'Category',
  action: 'Action',
  target: 'Target',
  detail: 'Details',
  ip_address: 'IP address',
  metric: 'Metric',
  value: 'Value',
  personnel: 'Personnel',
  total: 'Reports received',
  open: 'Still open',
  closed: 'Closed',
  coordinating: 'Coordinating elsewhere',
};

function prefixKeys(row) {
  return Object.entries(row).map(([key, value]) => [LABELS[key] || key, value]);
}

function formatValue(value) {
  if (value === null || value === undefined || value === '') return '—';
  if (typeof value === 'string' && /^\d{4}-\d{2}-\d{2}T/.test(value)) {
    return new Date(value).toLocaleString('en-US', {
      month: 'short',
      day: 'numeric',
      hour: 'numeric',
      minute: '2-digit',
    });
  }
  return String(value);
}
