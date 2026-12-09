import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';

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

function ago(value) {
  if (!value) return 'not yet';
  const then = new Date(value).getTime();
  if (Number.isNaN(then)) return 'not yet';
  const minutes = Math.max(0, Math.round((Date.now() - then) / 60000));
  if (minutes < 1) return 'just now';
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  return `${days} day${days === 1 ? '' : 's'} ago`;
}

function change(current, previous) {
  if (previous === null || previous === undefined) return '';
  if (current === previous) return 'Same as the day before';
  const difference = current - previous;
  const word = difference > 0 ? 'more' : 'fewer';
  return `${Math.abs(difference)} ${word} than the day before`;
}

const STATUS_LABEL = {
  operational: 'Operational',
  warning: 'Warning',
  error: 'Error',
  checking: 'Checking',
};

const STATUS_TONE = {
  operational: 'good',
  warning: 'warn',
  error: 'bad',
  checking: 'warn',
};

function StatusPill({ status }) {
  const tone = STATUS_TONE[status] || 'warn';
  return (
    <span className={`health-status ${tone}`}>
      <span className="health-dot" aria-hidden />
      {STATUS_LABEL[status] || 'Unknown'}
    </span>
  );
}

function Section({ title, hint, action, children }) {
  return (
    <section className="card system-section">
      <div className="system-section-head">
        <div>
          <h2>{title}</h2>
          {hint ? <p className="system-section-hint">{hint}</p> : null}
        </div>
        {action}
      </div>
      {children}
    </section>
  );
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

function HealthCard({ check }) {
  return (
    <div className={`health-card ${STATUS_TONE[check.status] || 'warn'}`}>
      <div className="health-top">
        <span className="health-name">{check.label}</span>
        <StatusPill status={check.status} />
      </div>
      <p className="health-summary">{check.summary}</p>
      <p className="health-detail">{check.detail}</p>
      <span className="health-meta">
        {check.latency_ms !== null && check.latency_ms !== undefined
          ? `${check.latency_ms} ms · `
          : ''}
        {check.checked_at
          ? `Checked ${ago(check.checked_at)}`
          : 'First check running in the background'}
      </span>
    </div>
  );
}

function Meter({ percent, tone, label }) {
  const width = Math.min(100, Math.max(0, percent ?? 0));
  return (
    <div
      className="storage-bar"
      role="img"
      aria-label={label}
    >
      <span className={tone} style={{ width: `${width}%` }} />
    </div>
  );
}

function DetailRow({ label, children }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}

export default function SystemPage() {
  const [metrics, setMetrics] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [mailPolls, setMailPolls] = useState(0);

  const load = useCallback(async ({ silent = false } = {}) => {
    if (!silent) setLoading(true);
    const result = await api('/api/system/metrics/');
    if (result.ok) {
      setMetrics(result.data);
      setError('');
    } else if (!silent) {
      setError(errorMessage(result.data, 'Could not load system metrics.'));
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  // The mail check runs on the server in the background. Ask again a few times
  // so its result appears without the reader pressing Refresh.
  useEffect(() => {
    const mail = metrics?.health?.find((check) => check.id === 'email');
    if (!mail?.checking || mailPolls >= 3) return undefined;
    const timer = setTimeout(() => {
      setMailPolls((count) => count + 1);
      load({ silent: true });
    }, 3000);
    return () => clearTimeout(timer);
  }, [metrics, mailPolls, load]);

  if (error && !metrics) return <ErrorBanner message={error} />;
  if (!metrics) return <EmptyState>Measuring the system…</EmptyState>;

  const health = metrics.health || [];
  const counts = metrics.counts || {};
  const activity = metrics.activity_24h || {};
  const security = metrics.security || {};
  const storage = metrics.storage || {};
  const disk = storage.disk || {};
  const evidence = storage.evidence || {};
  const database = metrics.database || {};
  const backup = metrics.backup || {};
  const runtime = metrics.runtime || {};
  const environment = metrics.environment || {};
  const envWarnings = environment.warnings || [];
  const email = health.find((check) => check.id === 'email') || {};

  const diskPercent = disk.used_percent;
  const diskTone =
    diskPercent === null || diskPercent === undefined
      ? 'warn'
      : diskPercent >= (disk.error_percent ?? 95)
        ? 'bad'
        : diskPercent >= (disk.warning_percent ?? 85)
          ? 'warn'
          : 'good';

  const securityConcerns = [];
  if (security.surge?.detected) securityConcerns.push(security.surge.detail);
  if (security.repeated_addresses > 0) {
    securityConcerns.push(
      `${security.repeated_addresses} network address${security.repeated_addresses === 1 ? '' : 'es'} had 5 or more failed sign-ins.`,
    );
  }
  if (security.repeated_accounts > 0) {
    securityConcerns.push(
      `${security.repeated_accounts} account ID${security.repeated_accounts === 1 ? '' : 's'} had 3 or more failed sign-ins.`,
    );
  }

  return (
    <>
      <div className="system-toolbar">
        <div className="system-toolbar-info">
          <span className={`env-badge ${environment.name === 'production' ? 'prod' : 'dev'}`}>
            {environment.label || 'Development'}
          </span>
          <span className="muted">
            Measured {formatDateTime(metrics.generated_at)} · {environment.debug ? 'debug on' : 'debug off'}
          </span>
        </div>
        <button type="button" className="btn ghost small" onClick={() => load()} disabled={loading}>
          <Icon name="restore" size={14} /> {loading ? 'Refreshing…' : 'Refresh'}
        </button>
      </div>

      <ErrorBanner message={error} />

      {envWarnings.length > 0 ? (
        <div className="env-warnings">
          {envWarnings.map((warning) => (
            <p key={warning.message} className={`env-warning ${warning.severity}`}>
              <Icon name="alert" size={14} /> {warning.message}
            </p>
          ))}
        </div>
      ) : null}

      <Section
        title="System health"
        hint="A live check of each service iCare needs. The mail check signs in but sends no message."
      >
        <div className="health-grid">
          {health.map((check) => (
            <HealthCard key={check.id} check={check} />
          ))}
        </div>
        {health.length === 0 ? <EmptyState compact>No checks are available.</EmptyState> : null}
      </Section>

      <Section
        title="System activity"
        hint="What changed in the last 24 hours, next to the 24 hours before it."
        action={
          <Link className="btn ghost small" to="/audit">
            <Icon name="audit" size={14} /> Audit log
          </Link>
        }
      >
        <div className="metric-grid">
          <MetricCard
            icon="reports"
            label="Total reports"
            value={counts.reports_total ?? '—'}
            hint={`${counts.reports_open ?? '—'} still open`}
          />
          <MetricCard
            icon="accounts"
            label="Active users"
            value={counts.users_active ?? '—'}
            hint={`${counts.students ?? 0} students · ${counts.personnel ?? 0} staff · ${counts.administrators ?? 0} admins`}
          />
          <MetricCard
            icon="bell"
            label="Unread notifications"
            value={counts.notifications_unread ?? '—'}
            hint="Across all accounts"
          />
          <MetricCard
            icon="activity"
            label="Process uptime"
            value={duration(runtime.process_uptime_seconds)}
            hint="Approximate, from API process start"
          />
        </div>
        <div className="mini-stats">
          <div>
            <span>Reports submitted</span>
            <strong>{activity.reports_created ?? '—'}</strong>
            <em>{change(activity.reports_created, activity.reports_created_previous)}</em>
          </div>
          <div>
            <span>Audit events</span>
            <strong>{activity.audit_events ?? '—'}</strong>
            <em>{change(activity.audit_events, activity.audit_events_previous)}</em>
          </div>
          <div>
            <span>Security events</span>
            <strong>{security.security_events_24h ?? '—'}</strong>
            <em>
              {change(security.security_events_24h, security.security_events_previous_24h)}
            </em>
          </div>
          <div>
            <span>Failed sign-ins</span>
            <strong>{security.failed_logins_24h ?? '—'}</strong>
            <em>{change(security.failed_logins_24h, security.failed_logins_previous_24h)}</em>
          </div>
        </div>
      </Section>

      <Section
        title="Storage monitoring"
        hint="Disk space, evidence files and the database are measured separately."
      >
        {storage.warnings?.length ? (
          <div className="storage-warnings">
            {storage.warnings.map((warning) => (
              <p key={warning} className={`env-warning ${diskTone === 'bad' ? 'error' : 'warning'}`}>
                <Icon name="alert" size={14} /> {warning}
              </p>
            ))}
          </div>
        ) : null}

        <div className="storage-grid">
          <div className="storage-block">
            <h3>Disk space</h3>
            <p className="storage-figure">
              {bytes(disk.used_bytes)} <span>of {bytes(disk.total_bytes)} used</span>
            </p>
            <Meter
              percent={diskPercent}
              tone={diskTone}
              label={`Disk use ${diskPercent ?? 0} percent`}
            />
            <p className="storage-note">
              {diskPercent === null || diskPercent === undefined
                ? 'Disk usage is not available.'
                : `${diskPercent}% used · ${bytes(disk.free_bytes)} free`}
            </p>
          </div>

          <div className="storage-block">
            <h3>Evidence storage</h3>
            <p className="storage-figure">
              {bytes(evidence.size_bytes)} <span>in {evidence.files ?? '—'} files</span>
            </p>
            <p className="storage-note">
              Folder: <code>{evidence.location_label || 'media/'}</code> ·{' '}
              {evidence.writable ? 'writable' : 'not writable'}
            </p>
          </div>

          <div className="storage-block">
            <h3>Database</h3>
            <p className="storage-figure">{bytes(database.size_bytes)}</p>
            <p className="storage-note">
              {database.latency_ms !== null && database.latency_ms !== undefined
                ? `${database.latency_ms} ms round trip · `
                : ''}
              Integrity: {database.integrity || 'not checked'}
            </p>
          </div>
        </div>
      </Section>

      <Section
        title="Security monitoring"
        hint="Sign-in failures, password recovery and account changes. The full record stays in the logs."
        action={
          <div className="system-links">
            <Link className="btn ghost small" to="/security">
              <Icon name="security" size={14} /> Security log
            </Link>
            <Link className="btn ghost small" to="/audit">
              <Icon name="audit" size={14} /> Audit log
            </Link>
          </div>
        }
      >
        <div className="mini-stats">
          <div>
            <span>Failed sign-ins (24 h)</span>
            <strong>{security.failed_logins_24h ?? '—'}</strong>
            <em>{security.failed_logins_1h ?? 0} in the last hour</em>
          </div>
          <div>
            <span>Password recoveries (24 h)</span>
            <strong>{security.password_recoveries_24h ?? '—'}</strong>
            <em>Reset links requested or used</em>
          </div>
          <div>
            <span>Account changes (24 h)</span>
            <strong>{security.account_changes_24h ?? '—'}</strong>
            <em>Created, edited or deleted accounts</em>
          </div>
          <div>
            <span>Security events (24 h)</span>
            <strong>{security.security_events_24h ?? '—'}</strong>
            <em>{change(security.security_events_24h, security.security_events_previous_24h)}</em>
          </div>
        </div>

        {securityConcerns.length > 0 ? (
          <ul className="system-alerts">
            {securityConcerns.map((concern) => (
              <li key={concern}>
                <Icon name="alert" size={14} /> {concern}
              </li>
            ))}
          </ul>
        ) : (
          <p className="metric-note">
            No repeated sign-in failures or unusual rise in security events in the last day.
          </p>
        )}
      </Section>

      <Section
        title="Backup and maintenance"
        hint="A backup is a consistent copy of the database, written by a separate command."
      >
        <div className="backup-grid">
          <div className="storage-block">
            <h3>Last backup</h3>
            <p className="storage-figure">
              {backup.last_backup_at ? formatDateTime(backup.last_backup_at) : 'None yet'}
              {backup.last_backup_size_bytes ? (
                <span> · {bytes(backup.last_backup_size_bytes)}</span>
              ) : null}
            </p>
            <div className="backup-line">
              <StatusPill status={backup.status} />
              <span className="storage-note">
                {backup.last_backup_at ? ago(backup.last_backup_at) : 'no copy found'}
              </span>
            </div>
            <p className="storage-note">{backup.detail}</p>
          </div>

          <div className="storage-block">
            <h3>Schedule</h3>
            <dl className="detail-list">
              <DetailRow label="Interval">{backup.interval_hours ?? '—'} hours</DetailRow>
              <DetailRow label="Next due">
                {backup.next_due_at ? formatDateTime(backup.next_due_at) : '—'}
              </DetailRow>
              <DetailRow label="Copies kept">{backup.count ?? 0}</DetailRow>
              <DetailRow label="Last attempt">
                {backup.last_attempt_status === 'unknown' ? 'Not recorded' : backup.last_attempt_status}
              </DetailRow>
            </dl>
            <p className="storage-note">
              Run <code>python manage.py backup_database</code> on a schedule.
            </p>
          </div>

          <div className="storage-block">
            <h3>Database health</h3>
            <dl className="detail-list">
              <DetailRow label="Connection">{database.status || 'unknown'}</DetailRow>
              <DetailRow label="Integrity">{database.integrity || 'not checked'}</DetailRow>
              <DetailRow label="Last maintenance check">
                {formatDateTime(metrics.generated_at)}
              </DetailRow>
            </dl>
            <p className="storage-note">{database.size_note}</p>
          </div>
        </div>
        <p className="metric-note">
          iCare does not delete old backups. Keep the backup folder on a separate disk or
          backup volume.
        </p>
      </Section>

      <details className="card diagnostics">
        <summary>
          <span>Technical diagnostics</span>
          <Icon name="chevron" size={16} />
        </summary>
        <div className="cols">
          <dl className="detail-list">
            <DetailRow label="Environment">{runtime.environment || environment.label}</DetailRow>
            <DetailRow label="Debug mode">{runtime.debug ? 'On' : 'Off'}</DetailRow>
            <DetailRow label="Django">{runtime.django}</DetailRow>
            <DetailRow label="Python">{runtime.python}</DetailRow>
            <DetailRow label="Database engine">{runtime.database_engine}</DetailRow>
            <DetailRow label="Time zone">{runtime.time_zone}</DetailRow>
            <DetailRow label="Server OS">{runtime.server}</DetailRow>
            <DetailRow label="Process uptime">
              {duration(runtime.process_uptime_seconds)}
            </DetailRow>
          </dl>
          <dl className="detail-list">
            <DetailRow label="Evidence folder">
              <code>{runtime.media_location_label || 'media/'}</code>
            </DetailRow>
            <DetailRow label="Backup folder">
              <code>{runtime.backup_location_label || 'backups/'}</code>
            </DetailRow>
            <DetailRow label="Database size">{bytes(database.size_bytes)}</DetailRow>
            <DetailRow label="Mail provider">{email.provider || 'not set'}</DetailRow>
            <DetailRow label="Mail check">{STATUS_LABEL[email.status] || 'Not checked'}</DetailRow>
            <DetailRow label="Audit entries">{security.events_total ?? '—'}</DetailRow>
          </dl>
        </div>
        <ul className="notes">
          {(metrics.notes || []).map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      </details>
    </>
  );
}
