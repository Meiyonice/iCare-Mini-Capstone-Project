import { useCallback, useEffect, useState } from 'react';

import { api, errorMessage } from '../api/client';
import Icon from '../components/Icon';
import { EmptyState, ErrorBanner, formatDateTime } from '../components/ui';

function bytes(value) {
  if (value === null || value === undefined) return 'Not available';
  if (value < 1024) return `${value} B`;
  const units = ['KB', 'MB', 'GB', 'TB'];
  let amount = value / 1024;
  let index = 0;
  while (amount >= 1024 && index < units.length - 1) {
    amount /= 1024;
    index += 1;
  }
  return `${amount.toFixed(amount >= 10 ? 1 : 2)} ${units[index]}`;
}

function duration(seconds) {
  if (seconds === null || seconds === undefined) return '—';
  const total = Math.round(seconds);
  const days = Math.floor(total / 86400);
  const hours = Math.floor((total % 86400) / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  if (days) return `${days}d ${hours}h`;
  if (hours) return `${hours}h ${minutes}m`;
  return `${minutes}m`;
}

function MetricCard({ icon, label, value, hint, tone }) {
  return (
    <div className={`metric-card${tone ? ` ${tone}` : ''}`}>
      <span className="metric-icon" aria-hidden>
        <Icon name={icon} size={18} />
      </span>
      <span className="metric-label">{label}</span>
      <strong className="metric-value">{value}</strong>
      {hint ? <span className="metric-hint">{hint}</span> : null}
    </div>
  );
}

export default function SystemPage() {
  const [metrics, setMetrics] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    const result = await api('/api/system/metrics/');
    if (result.ok) {
      setMetrics(result.data);
      setError('');
    } else {
      setError(errorMessage(result.data, 'Could not load system metrics.'));
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  if (error && !metrics) return <ErrorBanner message={error} />;
  if (!metrics) return <EmptyState>Measuring the system…</EmptyState>;

  const dbOk = metrics.database.status === 'ok';

  return (
    <>
      <div className="row between" style={{ marginBottom: 16 }}>
        <p className="muted" style={{ fontSize: 12 }}>
          Measured {formatDateTime(metrics.generated_at)} from this API process and its local files.
        </p>
        <button type="button" className="btn ghost small" onClick={load} disabled={loading}>
          <Icon name="restore" size={14} /> {loading ? 'Refreshing…' : 'Refresh'}
        </button>
      </div>

      <ErrorBanner message={error} />

      <div className="metric-grid">
        <MetricCard
          icon="activity"
          label="API status"
          value="Online"
          hint={`Uptime ≈ ${duration(metrics.runtime.process_uptime_seconds)}`}
          tone="good"
        />
        <MetricCard
          icon="database"
          label="Database"
          value={dbOk ? 'Connected' : 'Unavailable'}
          hint={`${metrics.runtime.database_engine} · ${metrics.database.latency_ms} ms round trip`}
          tone={dbOk ? 'good' : 'bad'}
        />
        <MetricCard
          icon="download"
          label="Evidence storage"
          value={bytes(metrics.storage.media_size_bytes)}
          hint={`${metrics.storage.media_files} file${metrics.storage.media_files === 1 ? '' : 's'} on disk`}
        />
        <MetricCard
          icon="reports"
          label="Reports"
          value={metrics.counts.reports_total}
          hint={`${metrics.counts.reports_open} still open`}
        />
        <MetricCard
          icon="accounts"
          label="Active users"
          value={metrics.counts.users_active}
          hint={`${metrics.counts.students} students · ${metrics.counts.personnel} staff · ${metrics.counts.administrators} admins`}
        />
        <MetricCard
          icon="bell"
          label="Unread notifications"
          value={metrics.counts.notifications_unread}
          hint="Across all accounts"
        />
      </div>

      <div className="cols">
        <section className="card">
          <h2>Runtime</h2>
          <dl className="detail-list">
            <div>
              <dt>Django</dt>
              <dd>{metrics.runtime.django}</dd>
            </div>
            <div>
              <dt>Python</dt>
              <dd>{metrics.runtime.python}</dd>
            </div>
            <div>
              <dt>Host</dt>
              <dd>{metrics.runtime.server}</dd>
            </div>
            <div>
              <dt>Database engine</dt>
              <dd>{metrics.runtime.database_engine}</dd>
            </div>
            <div>
              <dt>Time zone</dt>
              <dd>{metrics.runtime.time_zone}</dd>
            </div>
            <div>
              <dt>Debug mode</dt>
              <dd>{metrics.runtime.debug ? 'On (development)' : 'Off (production)'}</dd>
            </div>
            <div>
              <dt>Process uptime</dt>
              <dd>{duration(metrics.runtime.process_uptime_seconds)}</dd>
            </div>
          </dl>
          <p className="metric-note">{metrics.runtime.process_uptime_note}</p>
        </section>

        <section className="card">
          <h2>Storage</h2>
          <dl className="detail-list">
            <div>
              <dt>Media folder</dt>
              <dd className="mono" style={{ wordBreak: 'break-all' }}>
                {metrics.storage.media_root}
              </dd>
            </div>
            <div>
              <dt>Evidence size</dt>
              <dd>{bytes(metrics.storage.media_size_bytes)}</dd>
            </div>
            <div>
              <dt>Files</dt>
              <dd>{metrics.storage.media_files}</dd>
            </div>
            <div>
              <dt>Disk free</dt>
              <dd>{bytes(metrics.storage.disk_free_bytes)}</dd>
            </div>
            <div>
              <dt>Disk total</dt>
              <dd>{bytes(metrics.storage.disk_total_bytes)}</dd>
            </div>
            <div>
              <dt>Database size</dt>
              <dd>{bytes(metrics.database.size_bytes)}</dd>
            </div>
          </dl>
          <p className="metric-note">{metrics.database.size_note}</p>
        </section>
      </div>

      <section className="card" style={{ marginTop: 16 }}>
        <h2>Activity in the last 24 hours</h2>
        <div className="mini-stats">
          <div>
            <span>Reports submitted</span>
            <strong>{metrics.activity_24h.reports_created}</strong>
          </div>
          <div>
            <span>Audit events</span>
            <strong>{metrics.activity_24h.audit_events}</strong>
          </div>
          <div>
            <span>Security events</span>
            <strong>{metrics.activity_24h.security_events}</strong>
          </div>
          <div>
            <span>Failed sign-ins</span>
            <strong>{metrics.activity_24h.failed_logins}</strong>
          </div>
        </div>
        <ul className="notes">
          {metrics.notes.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      </section>
    </>
  );
}
