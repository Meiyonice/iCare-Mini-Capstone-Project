import { useCallback, useEffect, useMemo, useState } from 'react';

import { api, errorMessage } from '../api/client';
import Icon from '../components/Icon';
import { EmptyState, ErrorBanner, Modal } from '../components/ui';

const LOCKED = 'system.manage_permissions';

/**
 * Role permission matrix.
 *
 * These switches are data the backend reads on every request, not decoration:
 * turning "Claim reports" off for a role refuses the claim with a 403 even if
 * someone calls the API directly.
 *
 * Report-specific exclusions are a different system and are never affected by
 * anything on this page.
 */
export default function RolePermissionsPage() {
  const [payload, setPayload] = useState(null);
  const [role, setRole] = useState('personnel');
  const [draft, setDraft] = useState({});
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);

  const load = useCallback(async () => {
    const result = await api('/api/role-permissions/');
    if (result.ok) {
      setPayload(result.data);
      setDraft(result.data.matrix);
      setError('');
    } else {
      setError(errorMessage(result.data, 'Could not load role permissions.'));
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const changes = useMemo(() => {
    if (!payload) return [];
    const list = [];
    Object.entries(draft).forEach(([roleKey, permissions]) => {
      Object.entries(permissions).forEach(([codename, enabled]) => {
        if (payload.matrix[roleKey]?.[codename] !== enabled) {
          list.push({ role: roleKey, codename, enabled });
        }
      });
    });
    return list;
  }, [draft, payload]);

  const toggle = (roleKey, codename) => {
    if (roleKey === 'admin' && codename === LOCKED) return;
    setDraft((current) => ({
      ...current,
      [roleKey]: {
        ...current[roleKey],
        [codename]: !current[roleKey][codename],
      },
    }));
    setNotice('');
  };

  const save = async () => {
    setBusy(true);
    setError('');
    const result = await api('/api/role-permissions/', {
      method: 'POST',
      body: { changes },
    });
    setBusy(false);
    setConfirmOpen(false);
    if (result.ok) {
      setPayload(result.data);
      setDraft(result.data.matrix);
      const applied = result.data.applied?.length || 0;
      setNotice(
        applied === 0
          ? 'No changes were needed.'
          : `${applied} permission change${applied === 1 ? '' : 's'} saved and recorded in the audit log.`,
      );
    } else {
      setError(errorMessage(result.data, 'Could not save the permission changes.'));
    }
  };

  if (error && !payload) return <ErrorBanner message={error} />;
  if (!payload) return <EmptyState>Loading the permission matrix…</EmptyState>;

  const activeRole = payload.roles.find((entry) => entry.role === role);

  return (
    <>
      <ErrorBanner message={error} />
      {notice ? <div className="success-banner">{notice}</div> : null}

      <div className="info-note" style={{ marginBottom: 14 }}>
        <Icon name="lock" size={16} />
        <span>
          A role permission says what a role may generally do. A report exclusion says what
          one person may never see in one report, and it always wins — no combination of
          switches here lets an excluded person open that report. Student accounts have no
          staff capability by design, so only the three staff roles are configurable.
        </span>
      </div>

      <div className="filter-bar">
        <div className="tabs">
          {payload.roles.map((entry) => (
            <button
              key={entry.role}
              type="button"
              className={`tab${role === entry.role ? ' active' : ''}`}
              onClick={() => setRole(entry.role)}
            >
              {entry.label}
            </button>
          ))}
        </div>
        <span className="muted tiny">
          {changes.length} unsaved change{changes.length === 1 ? '' : 's'}
        </span>
        <button
          type="button"
          className="btn ghost small"
          onClick={() => {
            setDraft(payload.matrix);
            setNotice('');
          }}
          disabled={changes.length === 0 || busy}
        >
          Cancel changes
        </button>
        <button
          type="button"
          className="btn small"
          onClick={() => setConfirmOpen(true)}
          disabled={changes.length === 0 || busy}
        >
          Save {changes.length || ''} change{changes.length === 1 ? '' : 's'}
        </button>
      </div>

      {payload.categories.map((group) => (
        <section className="card" key={group.category} style={{ marginBottom: 16 }}>
          <h2>{group.category}</h2>
          <div className="stack">
            {group.permissions.map((permission) => {
              const checked = Boolean(draft[role]?.[permission.codename]);
              const locked = role === 'admin' && permission.codename === LOCKED;
              return (
                <label
                  key={permission.codename}
                  className="check-row"
                  style={{ alignItems: 'flex-start', opacity: locked ? 0.7 : 1 }}
                >
                  <input
                    type="checkbox"
                    checked={checked}
                    disabled={locked}
                    onChange={() => toggle(role, permission.codename)}
                  />
                  <span>
                    <strong>{permission.label}</strong>
                    <span className="muted tiny" style={{ display: 'block' }}>
                      {permission.description}
                    </span>
                    {locked ? (
                      <span className="muted tiny" style={{ display: 'block' }}>
                        Kept on so an administrator can always return to this page.
                      </span>
                    ) : null}
                  </span>
                </label>
              );
            })}
          </div>
        </section>
      ))}

      <p className="muted tiny">
        Permissions currently effective for {activeRole?.label}: {activeRole?.permissions.length}{' '}
        of {Object.keys(payload.matrix[role] || {}).length}.
      </p>

      {confirmOpen ? (
        <Modal
          title={`Apply ${changes.length} permission change${changes.length === 1 ? '' : 's'}?`}
          onClose={() => setConfirmOpen(false)}
        >
          <p className="muted" style={{ fontSize: 13 }}>
            These changes take effect immediately for everyone with the affected role, and
            are recorded in the audit log with the previous and new value.
          </p>
          <div className="stack" style={{ marginTop: 10, maxHeight: 260, overflowY: 'auto' }}>
            {changes.map((change) => {
              const roleLabel =
                payload.roles.find((entry) => entry.role === change.role)?.label || change.role;
              return (
                <div className="queue-row" key={`${change.role}:${change.codename}`}>
                  <span className="queue-copy">
                    <strong>{change.codename}</strong>
                    <span className="muted tiny">
                      {roleLabel} · {change.enabled ? 'enable' : 'disable'}
                    </span>
                  </span>
                </div>
              );
            })}
          </div>
          <div className="row" style={{ justifyContent: 'flex-end', gap: 8, marginTop: 14 }}>
            <button
              className="btn ghost"
              type="button"
              onClick={() => setConfirmOpen(false)}
              disabled={busy}
            >
              Keep editing
            </button>
            <button className="btn" type="button" onClick={save} disabled={busy}>
              {busy ? 'Saving…' : 'Apply changes'}
            </button>
          </div>
        </Modal>
      ) : null}
    </>
  );
}
