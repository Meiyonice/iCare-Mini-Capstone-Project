import Icon from './Icon';

/**
 * The tags one office receives, edited in place on its card.
 *
 * The first office of a tag handles it; the other offices on the tag
 * coordinate. A change applies to reports submitted from now on, and the
 * backend audits it. A tag never ends up with no office: the last one on a tag
 * has no remove control. The Dean's Office handles its own tags alone, so an
 * office cannot join a tag the Dean's Office leads — the backend refuses that
 * change, and the card does not offer it.
 */
export default function OfficeTagEditor({ office, rows, options, saving, onSave }) {
  // A tag the Dean's Office leads only reaches the Dean's Office, so offering it
  // here would save a row that never does anything.
  const free = options.filter(
    (option) =>
      !rows.some((row) => row.slug === option.slug) && option.departments[0] !== 'DEANS',
  );

  return (
    <>
      {rows.length ? (
        <ul className="routing-rows">
          {rows.map((row) => {
            const lead = row.departments[0] === office.code;
            const deanOnly = !lead && row.departments[0] === 'DEANS';
            return (
              <li className="routing-row" key={row.slug}>
                <span className={`routing-tag${lead ? ' lead' : ''}`}>
                  {lead ? <Icon name="check" size={11} /> : null}
                  {row.name}
                </span>
                {deanOnly ? (
                  <span className="routing-note">Dean&apos;s Office only</span>
                ) : (
                  <select
                    className="select routing-role"
                    aria-label={`What ${office.name} does for ${row.name}`}
                    value={lead ? 'lead' : 'coordinate'}
                    disabled={saving}
                    onChange={(event) => {
                      const others = row.departments.filter((code) => code !== office.code);
                      onSave(
                        row.slug,
                        event.target.value === 'lead' ? [office.code, ...others] : [...others, office.code],
                      );
                    }}
                  >
                    <option value="lead">Handles it</option>
                    <option value="coordinate">Coordinates</option>
                  </select>
                )}
                {row.departments.length > 1 ? (
                  <button
                    type="button"
                    className="routing-remove"
                    title={`Remove ${office.name} from ${row.name}`}
                    aria-label={`Remove ${office.name} from ${row.name}`}
                    disabled={saving}
                    onClick={() =>
                      onSave(
                        row.slug,
                        row.departments.filter((code) => code !== office.code),
                      )
                    }
                  >
                    <Icon name="close" size={12} />
                  </button>
                ) : null}
              </li>
            );
          })}
        </ul>
      ) : (
        <p className="muted tiny">No tag routes here yet.</p>
      )}

      {free.length ? (
        <div className="row" style={{ marginTop: 10, flexWrap: 'wrap' }}>
          <select
            className="select routing-add"
            aria-label={`Add a tag to ${office.name}`}
            value=""
            disabled={saving}
            onChange={(event) => {
              const chosen = free.find((row) => row.slug === event.target.value);
              if (chosen) onSave(chosen.slug, [...chosen.departments, office.code]);
            }}
          >
            <option value="">{saving ? 'Saving…' : 'Add tag…'}</option>
            {free.map((row) => (
              <option value={row.slug} key={row.slug}>
                {row.name}
              </option>
            ))}
          </select>
        </div>
      ) : null}
    </>
  );
}
