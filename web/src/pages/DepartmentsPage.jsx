import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';

import { api, errorMessage } from '../api/client';
import ExportDialog from '../components/ExportDialog';
import Icon from '../components/Icon';
import { EmptyState, ErrorBanner } from '../components/ui';

/**
 * The five offices reports are routed to.
 *
 * The list itself is code (accounts/departments.py): an administrator can see
 * who staffs an office and how much work it is carrying, but cannot invent a
 * sixth office or delete one, because routing for every tag points at a fixed
 * set of codes.
 */
export default function DepartmentsPage() {
  const [offices, setOffices] = useState(null);
  const [error, setError] = useState('');
  const [exporting, setExporting] = useState(false);

  useEffect(() => {
    (async () => {
      const result = await api('/api/manage/departments/');
      if (result.ok) setOffices(result.data);
      else setError(errorMessage(result.data, 'Could not load the department directory.'));
    })();
  }, []);

  if (error) return <ErrorBanner message={error} />;
  if (!offices) return <EmptyState>Loading departments…</EmptyState>;

  return (
    <>
      <div className="page-tools">
        <span className="muted tiny">Caseload figures follow each office's reports.</span>
        <button className="btn ghost small" type="button" onClick={() => setExporting(true)}>
          <Icon name="download" size={14} /> Export activity
        </button>
      </div>

      {exporting ? (
        <ExportDialog open defaultKind="departments" onClose={() => setExporting(false)} />
      ) : null}

      <div className="info-note" style={{ marginBottom: 16 }}>
        <Icon name="lock" size={16} />
        <span>
          Offices and their routing are defined in the application code, not configured here.
          A report reaches an office through the tags the student chose; personnel only ever see
          the reports routed to their own office.
        </span>
      </div>

      <div className="dept-grid">
        {offices.map((office) => (
          <section className="card dept-card" key={office.code}>
            <div className="row between">
              <h2 style={{ margin: 0 }}>{office.name}</h2>
              <span className="pill" style={{ background: 'var(--lav-200)', color: 'var(--brand-800)' }}>
                {office.code}
              </span>
            </div>
            <p className="muted" style={{ fontSize: 12, marginTop: 6 }}>
              {office.description || 'Receives the reports routed to it by tag.'}
            </p>

            <div className="dept-stats">
              <div>
                <strong>{office.personnel_count}</strong>
                <span className="muted tiny">personnel</span>
              </div>
              <div>
                <strong>{office.owned_reports}</strong>
                <span className="muted tiny">responsible</span>
              </div>
              <div>
                <strong>{office.coordinating_reports}</strong>
                <span className="muted tiny">coordinating</span>
              </div>
              <div>
                <strong>{office.open_reports}</strong>
                <span className="muted tiny">open</span>
              </div>
            </div>

            <h3 style={{ fontSize: 13, marginTop: 14 }}>Personnel</h3>
            {office.personnel.length ? (
              <ul className="plain-list">
                {office.personnel.map((person) => (
                  <li key={person.id}>
                    <span>{person.full_name}</span>
                    <span className="muted tiny">{person.username}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="muted tiny">
                Nobody is assigned to this office yet.{' '}
                <Link to="/people">Create a personnel account</Link>.
              </p>
            )}

            <h3 style={{ fontSize: 13, marginTop: 14 }}>Tags routed here</h3>
            <div className="row" style={{ gap: 6, flexWrap: 'wrap' }}>
              {(office.tags || []).map((tag) => (
                <span className="pill" key={tag.slug} style={{ background: 'var(--lav-100)' }}>
                  {tag.name}
                </span>
              ))}
            </div>

            <Link
              className="btn ghost small"
              to={`/reports?department=${office.code}`}
              style={{ marginTop: 14, display: 'inline-flex' }}
            >
              View its reports
            </Link>
          </section>
        ))}
      </div>
    </>
  );
}
