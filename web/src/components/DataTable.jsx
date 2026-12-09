import { Fragment, useMemo } from 'react';

/**
 * A table with a sticky header, a generously scrollable body and optional date
 * separator rows.
 *
 * Grouping happens in the browser's local time zone, so a report submitted at
 * 11:50 pm in Manila is grouped under the date the reader saw on the clock —
 * not the UTC date stored in the database.
 */
function dayKey(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'unknown';
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}

function dayLabel(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'Unknown date';
  const today = new Date();
  const yesterday = new Date();
  yesterday.setDate(today.getDate() - 1);

  const key = dayKey(date);
  const prefix =
    key === dayKey(today) ? 'Today' : key === dayKey(yesterday) ? 'Yesterday' : null;

  const formatted = date.toLocaleDateString('en-US', {
    weekday: 'long',
    month: 'long',
    day: 'numeric',
    year: 'numeric',
  });
  return prefix ? `${prefix} · ${formatted}` : formatted;
}

export default function DataTable({
  columns,
  rows,
  renderRow,
  groupByDate = false,
  dateKey: dateField = 'created_at',
  minWidth = 760,
  maxHeight = '62vh',
  className = '',
}) {
  const items = useMemo(() => {
    if (!groupByDate) return rows.map((row) => ({ row }));
    const output = [];
    let current = null;
    rows.forEach((row) => {
      const key = dayKey(row[dateField]);
      if (key !== current) {
        current = key;
        output.push({ day: dayLabel(row[dateField]), key });
      }
      output.push({ row });
    });
    return output;
  }, [rows, groupByDate, dateField]);

  return (
    <>
      <p className="table-scroll-hint">Swipe the table sideways to see every column →</p>
      <div className={`table-wrap table-scroll ${className}`} style={{ maxHeight }}>
        <table style={{ minWidth }}>
          <thead>
            <tr>
              {columns.map((column) => (
                <th key={column.key} className={column.className || ''} style={column.style}>
                  {column.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {items.map((item, index) =>
              item.day ? (
                <tr className="date-row" key={`day-${item.key}`}>
                  <td colSpan={columns.length}>
                    <span>{item.day}</span>
                  </td>
                </tr>
              ) : (
                <Fragment key={item.row.id || `row-${index}`}>
                  {renderRow(item.row, index)}
                </Fragment>
              ),
            )}
          </tbody>
        </table>
      </div>
    </>
  );
}
