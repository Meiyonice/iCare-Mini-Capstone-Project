import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';

import { api, errorMessage } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import ExportDialog from '../components/ExportDialog';
import Icon from '../components/Icon';
import OfficeTagEditor from '../components/OfficeTagEditor';
import { EmptyState, ErrorBanner } from '../components/ui';

/**
 * The five offices reports are routed to.
 *
 * The offices themselves are code (accounts/departments.py): an administrator
 * cannot invent a sixth office or delete one. Which tag belongs to which office
 * is data, and an administrator changes it on the office cards below; each
 * change goes through the backend and is audited.
 */
export default function DepartmentsPage() {
  const { isAdmin } = useAuth();
  const [offices, setOffices] = useState(null);
  const [error, setError] = useState('');
  const [exporting, setExporting] = useState(false);
  const [routing, setRouting] = useState(null);
  const [routingError, setRoutingError] = useState('');
  const [tagNotice, setTagNotice] = useState('');
  const [savingSlug, setSavingSlug] = useState('');

  useEffect(() => {
    (async () => {
      const result = await api('/api/manage/departments/');
      if (result.ok) setOffices(result.data);
      else setError(errorMessage(result.data, 'Could not load the department directory.'));
    })();
  }, []);

  // Which tags reach which office is configuration, so only an administrator
  // may read it. Everyone else keeps the tag chips the directory already has.
  useEffect(() => {
    if (!isAdmin) return;
    (async () => {
      const result = await api('/api/reports/categories/manage/');
      if (result.ok) setRouting(result.data);
      else setRoutingError(errorMessage(result.data, 'Could not load tag routing.'));
    })();
  }, [isAdmin]);

  const saveTag = async (slug, departments) => {
    setSavingSlug(slug);
    setRoutingError('');
    setTagNotice('');
    const result = await api(`/api/reports/categories/manage/${slug}/`, {
      method: 'PUT',
      body: { departments },
    });
    setSavingSlug('');
    if (!result.ok) {
      setRoutingError(errorMessage(result.data, 'Could not save that tag.'));
      return;
    }
    setRouting((current) => ({
      ...current,
      categories: current.categories.map((row) =>
        row.slug === slug ? { ...row, ...result.data } : row,
      ),
    }));
    setTagNotice(
      `${result.data.name} now routes to ${result.data.department_names.join(', ')}.`,
    );
  };

  if (error) return <ErrorBanner message={error} />;
  if (!offices) return <EmptyState>Loading departments…</EmptyState>;

  return (
    <>
      <div className="page-tools">
        <span className="muted tiny">Counts include every report, regardless of date.</span>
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
          The offices are defined in the application code. A report reaches an office through the
          tags the student chose; personnel only ever see the reports routed to their own office.
          A case the Dean&apos;s Office owns goes to the Dean&apos;s Office alone. On the cards,{' '}
          <strong>Reports owned</strong> were routed to that office,{' '}
          <strong>Coordinating</strong> is work it joined on another office&apos;s report, and{' '}
          <strong>Still open</strong> means owned reports not yet resolved or closed.
        </span>
      </div>

      {isAdmin ? (
        <div className="page-tools" style={{ marginBottom: 12 }}>
          <span className="muted tiny">
            Change a tag on an office card. The office that handles a tag takes its reports; the
            other offices on it coordinate. Changes apply to reports submitted from now on.
          </span>
          {tagNotice ? (
            <span className="muted tiny" role="status">
              {tagNotice}
            </span>
          ) : null}
        </div>
      ) : null}

      <ErrorBanner message={routingError} />

      <div className="dept-grid">
        {offices.map((office) => {
          const tagRows = routing
            ? routing.categories.filter((row) => row.departments.includes(office.code))
            : null;
          return (
            <section className="card dept-card" key={office.code}>
              <div className="row between">
                <h2 style={{ margin: 0 }}>{office.name}</h2>
                <span
                  className="pill"
                  style={{ background: 'var(--lav-200)', color: 'var(--brand-800)' }}
                >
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
                  <span className="muted tiny">reports owned</span>
                </div>
                <div>
                  <strong>{office.coordinating_reports}</strong>
                  <span className="muted tiny">coordinating</span>
                </div>
                <div>
                  <strong>{office.open_reports}</strong>
                  <span className="muted tiny">still open</span>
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
                  No personnel account belongs to this office yet.{' '}
                  <Link to="/people">Create a personnel account</Link>.
                </p>
              )}

              <h3 style={{ fontSize: 13, marginTop: 14 }}>Tags routed here</h3>
              {isAdmin && tagRows ? (
                <>
                  <OfficeTagEditor
                    office={office}
                    rows={tagRows}
                    options={routing.categories}
                    saving={Boolean(savingSlug)}
                    onSave={saveTag}
                  />
                  {office.code === 'DEANS' ? (
                    <p className="muted tiny" style={{ marginTop: 8 }}>
                      A tag the Dean&apos;s Office handles sends its reports here only. No other
                      office can join that tag.
                    </p>
                  ) : null}
                </>
              ) : (
                <div className="row" style={{ gap: 6, flexWrap: 'wrap' }}>
                  {(office.tags || []).length ? (
                    office.tags.map((tag) => (
                      <span
                        className="pill"
                        key={tag.slug}
                        style={{ background: 'var(--lav-100)' }}
                      >
                        {tag.name}
                      </span>
                    ))
                  ) : (
                    <span className="muted tiny">No tag routes here yet.</span>
                  )}
                </div>
              )}

              <div className="dept-card-link">
                <Link
                  className="btn ghost small"
                  to={`/reports?department=${office.code}`}
                  style={{ display: 'inline-flex' }}
                >
                  View its reports
                </Link>
              </div>
            </section>
          );
        })}
      </div>
    </>
  );
}
