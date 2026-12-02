import { useEffect, useState } from 'react';

import { api, errorMessage } from '../api/client';
import { EmptyState, ErrorBanner } from '../components/ui';

const FIELDS = [
  ['grace_days_graduated', 'Graduated — grace days', 'After the graduation date'],
  ['grace_days_dropped', 'Dropped — grace days', 'After the withdrawal date'],
  ['grace_days_expelled', 'Expelled — grace days', 'After the expulsion date'],
  ['grace_days_other_termination', 'Other termination — grace days', 'After the effective date'],
];

const TARGETS = [
  ['acknowledge_within_hours', 'Acknowledge within (hours)', 'New assignment acknowledgement target'],
  ['followup_within_hours', 'Follow up within (hours)', 'No-activity follow-up target'],
  ['disclosure_access_hours', 'Disclosure access window (hours)', 'How long an approved identity reveal stays open'],
  ['recommendation_count', 'Recommendations per report', 'Assignees suggested to the coordinator'],
];

export default function SettingsPage() {
  const [form, setForm] = useState(null);
  const [notify, setNotify] = useState('');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    (async () => {
      const result = await api('/api/manage/settings/');
      if (result.ok) {
        setForm(result.data);
        setNotify((result.data.notify_days_before || []).join(', '));
      } else {
        setError(errorMessage(result.data, 'Could not load settings.'));
      }
    })();
  }, []);

  const save = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError('');
    setNotice('');
    const payload = {
      ...Object.fromEntries(
        FIELDS.map(([key]) => [key, Number(form[key])]),
      ),
      ...Object.fromEntries(
        TARGETS.map(([key]) => [key, Number(form[key])]),
      ),
      notify_days_before: notify
        .split(',')
        .map((value) => Number(value.trim()))
        .filter((value) => Number.isInteger(value) && value > 0),
    };

    const result = await api('/api/manage/settings/', { method: 'PATCH', body: payload });
    setBusy(false);
    if (result.ok) {
      setForm(result.data);
      setNotify((result.data.notify_days_before || []).join(', '));
      setNotice('Settings saved. Existing students pick this up on the next access sync.');
    } else {
      setError(errorMessage(result.data, 'Could not save settings.'));
    }
  };

  if (error && !form) return <ErrorBanner message={error} />;
  if (!form) return <EmptyState>Loading settings…</EmptyState>;

  return (
    <form onSubmit={save} className="settings-form">
      <div className="settings-banners">
        <ErrorBanner message={error} />
        {notice ? <div className="success-banner">{notice}</div> : null}
      </div>

      <div className="settings-pair">
        <section className="card">
          <h2>Grace periods</h2>
          <p className="muted" style={{ fontSize: 12, marginBottom: 16 }}>
            Days a student keeps access after their enrollment status takes effect.
            Active students have no expiry.
          </p>

          <div className="form-grid">
            {FIELDS.map(([key, label, hint]) => (
              <div className="field" key={key}>
                <label htmlFor={key}>{label}</label>
                <input
                  id={key}
                  className="input"
                  type="number"
                  min="0"
                  max="365"
                  value={form[key]}
                  onChange={(event) => setForm({ ...form, [key]: event.target.value })}
                />
                <span className="muted" style={{ fontSize: 11 }}>
                  {hint}
                </span>
              </div>
            ))}
          </div>
        </section>

        <section className="card">
          <h2>Case handling targets</h2>
          <p className="muted" style={{ fontSize: 12, marginBottom: 16 }}>
            Used by the coordinator triage dashboard. Targets never change a report&apos;s
            priority automatically.
          </p>
          <div className="form-grid">
            {TARGETS.map(([key, label, hint]) => (
              <div className="field" key={key}>
                <label htmlFor={key}>{label}</label>
                <input
                  id={key}
                  className="input"
                  type="number"
                  min="1"
                  max="8760"
                  value={form[key]}
                  onChange={(event) => setForm({ ...form, [key]: event.target.value })}
                />
                <span className="muted" style={{ fontSize: 11 }}>
                  {hint}
                </span>
              </div>
            ))}
          </div>
        </section>
      </div>

      <section className="card settings-reminders">
        <div className="settings-reminder-copy">
          <h2>Access-expiration notifications</h2>
          <p className="muted">
            Days before expiry at which students are reminded, comma separated.
            Students on a 7-day grace period only receive the reminders that apply.
          </p>
        </div>
        <div className="field">
          <label htmlFor="notify">Reminder days</label>
          <input
            id="notify"
            className="input"
            value={notify}
            onChange={(event) => setNotify(event.target.value)}
            placeholder="30, 7"
          />
        </div>
      </section>

      <div className="settings-actions">
        <button className="btn" type="submit" disabled={busy}>
          {busy ? 'Saving…' : 'Save settings'}
        </button>
      </div>
    </form>
  );
}
