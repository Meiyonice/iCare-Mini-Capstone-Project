/**
 * Reports over time, drawn as an inline SVG line (no chart dependency).
 *
 * The figures come from /api/reports/analytics/, which applies the viewer's
 * scope and the selected period, so the line is the same data the report list
 * would show. The same component is used on the dashboard and inside the PDF
 * export path (server-side, drawn with reportlab), from the same series.
 */
export default function TrendChart({ points = [], label = '', height = 190 }) {
  if (!points.length) {
    return (
      <div className="trend-empty">
        <p className="muted">No reports were submitted in this period.</p>
      </div>
    );
  }

  const width = 720;
  const padding = { top: 16, right: 12, bottom: 26, left: 34 };
  const plotWidth = width - padding.left - padding.right;
  const plotHeight = height - padding.top - padding.bottom;
  const peak = Math.max(...points.map((point) => point.count), 1);
  const step = points.length > 1 ? plotWidth / (points.length - 1) : 0;

  const coordinates = points.map((point, index) => {
    const x = padding.left + index * step;
    const y = padding.top + plotHeight - (point.count / peak) * plotHeight;
    return { x, y, point };
  });

  const line = coordinates.map(({ x, y }) => `${x},${y}`).join(' ');
  const area = `${padding.left},${padding.top + plotHeight} ${line} ${padding.left + plotWidth},${padding.top + plotHeight}`;
  const ticks = [0, 0.5, 1].map((ratio) => Math.round(peak * ratio));
  const first = points[0];
  const middle = points[Math.floor(points.length / 2)];
  const last = points[points.length - 1];

  return (
    <figure className="trend" aria-label={label ? `Reports over time, ${label}` : 'Reports over time'}>
      <svg viewBox={`0 0 ${width} ${height}`} role="img" preserveAspectRatio="none">
        <title>{`Reports over time${label ? `, ${label}` : ''}`}</title>
        {ticks.map((tick) => {
          const y = padding.top + plotHeight - (tick / peak) * plotHeight;
          return (
            <g key={tick}>
              <line
                x1={padding.left}
                y1={y}
                x2={width - padding.right}
                y2={y}
                className="trend-grid"
              />
              <text x={padding.left - 6} y={y + 3} className="trend-axis" textAnchor="end">
                {tick}
              </text>
            </g>
          );
        })}

        <polygon points={area} className="trend-area" />
        <polyline points={line} className="trend-line" />

        {coordinates.length <= 62
          ? coordinates.map(({ x, y }, index) => (
              <circle key={index} cx={x} cy={y} r={2.4} className="trend-dot">
                <title>{`${points[index].date}: ${points[index].count}`}</title>
              </circle>
            ))
          : null}

        <text x={padding.left} y={height - 6} className="trend-axis">
          {first.date.slice(5)}
        </text>
        {points.length > 2 ? (
          <text
            x={padding.left + plotWidth / 2}
            y={height - 6}
            className="trend-axis"
            textAnchor="middle"
          >
            {middle.date.slice(5)}
          </text>
        ) : null}
        <text
          x={padding.left + plotWidth}
          y={height - 6}
          className="trend-axis"
          textAnchor="end"
        >
          {last.date.slice(5)}
        </text>
      </svg>

      {/* The same numbers for screen readers and for anyone who prefers a list. */}
      <figcaption className="trend-caption">
        <span>
          <strong>{points.reduce((total, point) => total + point.count, 0)}</strong> reports · peak{' '}
          <strong>{peak}</strong> in a day
        </span>
        <span className="muted">{label}</span>
      </figcaption>
      <table className="sr-only">
        <caption>{label || 'Reports over time'}</caption>
        <thead>
          <tr>
            <th scope="col">Date</th>
            <th scope="col">Reports</th>
          </tr>
        </thead>
        <tbody>
          {points.map((point) => (
            <tr key={point.date}>
              <th scope="row">{point.date}</th>
              <td>{point.count}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  );
}
