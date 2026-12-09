import { useState } from 'react';
import { Link } from 'react-router-dom';

import Icon from '../components/Icon';
import { useAuth } from '../auth/AuthContext';

const STATUSES = [
  ['Submitted', 'The report is received and waiting for the responsible office to open it.'],
  ['In Review', 'The office is reading the report and deciding what to do next.'],
  ['In Progress', 'The office is acting on the concern.'],
  ['Awaiting Additional Information', 'The office needs more detail from the student in the conversation.'],
  ['Resolved', 'The office considers the concern addressed.'],
  ['Closed', 'The case is closed; its conversation stays readable as a record.'],
];

const FAQ = [
  [
    'Can anyone find out who sent an anonymous report?',
    'No. An anonymous report is stored without a name, Account ID or Student ID in every staff screen, notification, export and audit line. There is no disclosure request, no administrator override and no identity escrow to unlock. If a student needs a reply, staff answer in the report conversation.',
  ],
  [
    'Which office receives a report?',
    'The tags chosen when submitting decide that: each tag belongs to one or two offices, and the first office for the first tag takes responsibility. Tagging a concern that involves more than one office puts all of them on the case.',
  ],
  [
    'What changes when the student says staff are involved?',
    'The report is routed to the Dean’s Office, and the offices for the chosen tags stay involved. The reporter is never asked to name the staff member.',
  ],
  [
    'How does one office ask another for help?',
    'The responsible office sends a coordination request with a reason. The other office accepts or declines from its dashboard. Until it accepts it cannot read the case; ownership never moves.',
  ],
  [
    'Why can two offices see different amounts of detail?',
    'Only the responsible office sees a confidential reporter’s name. A coordinating office sees that a student reported, without learning who. Anonymous reports show no identity to anyone.',
  ],
  [
    'What happens to a report when a student graduates?',
    'Reports and conversations are kept. Sign-in ends when the grace period after graduation finishes, and a removed account only loses access — its history stays readable.',
  ],
];

export default function HelpPage() {
  const { isAdmin } = useAuth();
  // One answer at a time: opening a question closes the one before it.
  const [openFaq, setOpenFaq] = useState(null);

  return (
    <div className="help-page">
      <section className="card help-intro">
        <h2>How iCare works</h2>
        <p>
          iCare is the school’s channel for student concerns. A student writes what happened,
          picks the tags that describe it, and the report goes straight to the office that can
          act on it — anonymously, if that is what the student chooses.
        </p>
        <div className="help-steps">
          {[
            ['Submit', 'Choose confidential or anonymous, add tags, describe the concern and attach evidence if it helps.'],
            ['Route', 'The tags decide the office. Staff involved sends it to the Dean’s Office.'],
            ['Coordinate', 'If another office is needed, the responsible office asks and that office accepts or declines.'],
            ['Track', 'The student follows the status timeline and the conversation in the app.'],
          ].map(([title, body], index) => (
            <div key={title} className="help-step">
              <span className="help-step-number">{index + 1}</span>
              <div>
                <strong>{title}</strong>
                <p>{body}</p>
              </div>
            </div>
          ))}
        </div>
      </section>

      <div className="cols top">
        <section className="card">
          <h2>What each status means</h2>
          <dl className="help-statuses">
            {STATUSES.map(([label, meaning]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>{meaning}</dd>
              </div>
            ))}
          </dl>
        </section>

        <section className="card">
          <h2>Anonymity, precisely</h2>
          <ul className="plain-list plain-list-icons">
            <li>
              <Icon name="lock" size={16} /> Anonymous reports carry no name, Account ID or
              Student ID to any staff screen.
            </li>
            <li>
              <Icon name="lock" size={16} /> Confidential reports name the student only to the
              responsible office and administrators.
            </li>
            <li>
              <Icon name="lock" size={16} /> Evidence images are re-encoded, which strips EXIF and
              location metadata.
            </li>
            <li>
              <Icon name="lock" size={16} /> Internal staff notes are never shown to students and
              never exported to them.
            </li>
          </ul>
          <p className="muted help-note">
            Exports follow the same rules: no reporter identity, no conversations, and only the
            reports your office may open.
          </p>
        </section>
      </div>

      <section className="card">
        <h2>Frequently asked questions</h2>
        <div className="help-faq">
          {FAQ.map(([question, answer], index) => {
            const open = openFaq === index;
            return (
              <div key={question} className={`faq-item${open ? ' open' : ''}`}>
                <button
                  type="button"
                  className="faq-question"
                  aria-expanded={open}
                  aria-controls={`faq-panel-${index}`}
                  onClick={() => setOpenFaq(open ? null : index)}
                >
                  <span>{question}</span>
                  <Icon name="chevron" size={18} className="faq-chevron" />
                </button>
                <div
                  className="faq-panel"
                  id={`faq-panel-${index}`}
                  aria-hidden={!open}
                >
                  <div className="faq-panel-inner">
                    <p>{answer}</p>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </section>

      <section className="card">
        <h2>Getting help</h2>
        <p>
          For a problem with a report, reply inside the report’s conversation, which reaches the
          office handling the case. For an account problem, contact an iCare administrator — the
          Guidance Office handles student reports, not account management.
        </p>
        <div className="help-links">
          {isAdmin ? (
            <>
              <Link className="btn ghost small" to="/departments">
                <Icon name="categories" size={15} /> Departments
              </Link>
              <Link className="btn ghost small" to="/people">
                <Icon name="accounts" size={15} /> People &amp; access
              </Link>
            </>
          ) : (
            <Link className="btn ghost small" to="/reports">
              <Icon name="reports" size={15} /> Open reports
            </Link>
          )}
          <Link className="btn ghost small" to="/account">
            <Icon name="user" size={15} /> Your account
          </Link>
        </div>
      </section>
    </div>
  );
}
