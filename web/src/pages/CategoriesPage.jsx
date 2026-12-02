import { useCallback, useEffect, useState } from 'react';

import { api, errorMessage } from '../api/client';
import { EmptyState, ErrorBanner, Modal } from '../components/ui';

const ICONS = ['megaphone', 'people', 'alert', 'chat'];

export default function CategoriesPage() {
  const [categories, setCategories] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [modalOpen, setModalOpen] = useState(false);
  const [form, setForm] = useState({ name: '', icon: 'chat', order: '' });
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    const result = await api('/api/reports/staff/categories/');
    if (result.ok) setCategories(result.data);
    else setError(errorMessage(result.data, 'Could not load categories.'));
    setLoading(false);
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const create = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError('');
    const result = await api('/api/reports/staff/categories/', {
      method: 'POST',
      body: {
        name: form.name,
        icon: form.icon,
        order: form.order ? Number(form.order) : undefined,
      },
    });
    setBusy(false);
    if (result.ok) {
      setModalOpen(false);
      setForm({ name: '', icon: 'chat', order: '' });
      setNotice(`${result.data.name} added.`);
      load();
    } else {
      setError(errorMessage(result.data, 'Could not add the category.'));
    }
  };

  const patch = async (category, body, message) => {
    const result = await api(`/api/reports/staff/categories/${category.id}/`, {
      method: 'PATCH',
      body,
    });
    if (result.ok) {
      setNotice(message);
      load();
    } else {
      setError(errorMessage(result.data, 'Could not update the category.'));
    }
  };

  const remove = async (category) => {
    if (
      !window.confirm(
        `Delete “${category.name}”? Categories already used by reports are hidden instead of removed.`,
      )
    ) {
      return;
    }
    const result = await api(`/api/reports/staff/categories/${category.id}/`, {
      method: 'DELETE',
    });
    if (result.ok) {
      setNotice(
        result.status === 204
          ? `${category.name} deleted.`
          : 'Category was in use and has been deactivated instead.',
      );
      load();
    } else {
      setError(errorMessage(result.data, 'Could not delete the category.'));
    }
  };

  return (
    <>
      <div className="filters">
        <button className="btn" type="button" onClick={() => setModalOpen(true)}>
          + Add category
        </button>
      </div>

      <ErrorBanner message={error} />
      {notice ? <div className="success-banner">{notice}</div> : null}

      {loading ? (
        <EmptyState>Loading categories…</EmptyState>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Order</th>
                <th>Name</th>
                <th>Slug</th>
                <th>Icon</th>
                <th>Active</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {categories.map((category) => (
                <tr key={category.id} style={{ cursor: 'default' }}>
                  <td className="muted">{category.order}</td>
                  <td>
                    <strong>{category.name}</strong>
                  </td>
                  <td className="muted">{category.slug}</td>
                  <td className="muted">{category.icon}</td>
                  <td>
                    <span
                      className="pill"
                      style={
                        category.is_active
                          ? { background: 'var(--status-resolved-bg)', color: 'var(--status-resolved-fg)' }
                          : { background: 'var(--status-closed-bg)', color: 'var(--status-closed-fg)' }
                      }
                    >
                      {category.is_active ? 'Active' : 'Hidden'}
                    </span>
                  </td>
                  <td>
                    <div className="row" style={{ gap: 6 }}>
                      <button
                        type="button"
                        className="btn ghost small"
                        onClick={() =>
                          patch(
                            category,
                            { is_active: !category.is_active },
                            `${category.name} is now ${category.is_active ? 'hidden' : 'active'}.`,
                          )
                        }
                      >
                        {category.is_active ? 'Hide' : 'Show'}
                      </button>
                      <button
                        type="button"
                        className="btn ghost small"
                        onClick={() => remove(category)}
                      >
                        Delete
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {modalOpen ? (
        <Modal title="Add a category" onClose={() => setModalOpen(false)}>
          <form onSubmit={create} className="form-grid">
            <div className="field full">
              <label htmlFor="c-name">Name</label>
              <input
                id="c-name"
                className="input"
                value={form.name}
                onChange={(event) => setForm({ ...form, name: event.target.value })}
                required
              />
            </div>
            <div className="field">
              <label htmlFor="c-icon">Icon</label>
              <select
                id="c-icon"
                className="select"
                value={form.icon}
                onChange={(event) => setForm({ ...form, icon: event.target.value })}
              >
                {ICONS.map((icon) => (
                  <option key={icon} value={icon}>
                    {icon}
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="c-order">Order (optional)</label>
              <input
                id="c-order"
                className="input"
                type="number"
                min="0"
                value={form.order}
                onChange={(event) => setForm({ ...form, order: event.target.value })}
              />
            </div>
            <div className="full row" style={{ justifyContent: 'flex-end', gap: 8 }}>
              <button className="btn ghost" type="button" onClick={() => setModalOpen(false)}>
                Cancel
              </button>
              <button className="btn" type="submit" disabled={busy}>
                Add category
              </button>
            </div>
          </form>
        </Modal>
      ) : null}
    </>
  );
}
