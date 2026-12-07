# iCare — School Reporting and Case Management System

iCare lets students report bullying, harassment, safety and welfare concerns from a
phone, and lets the school offices that handle those concerns work them from a web
dashboard. Students report **anonymously** or **confidentially**, attach evidence,
follow the case, and talk to the office handling it. Every staff action is written to
an audit log.

The repository contains three projects that share one Django API and one database:

```
mobile/  (Expo app, students)  ─┐
                                ├─ HTTP + JSON + JWT ─→ backend/ (Django REST) ─→ db.sqlite3
web/     (React dashboard)     ─┘                              └─ media/ (evidence + avatars)
```

| Role | App | Main abilities |
|---|---|---|
| **Student** | `mobile/` | Register with the school SIS, submit anonymous or confidential reports, track progress, read notifications and announcements, chat with the office handling the case |
| **Department personnel** (`personnel`) | `web/` | Work the reports routed to their own office: reply, add internal notes, change status and priority, ask another office to coordinate |
| **Administrator** | `web/` | Everything personnel can do, plus people and access, the department directory, announcements, settings, the audit and security logs and system metrics |

There is no separate coordinator role. Each office has one or two personnel, so a
report belongs to an **office**, not to a person: nobody claims, releases or transfers
case work. Oversight that used to need a coordinator — the whole caseload, handling
targets, the audit trail — belongs to the administrator.

## How a report is routed

Reports are classified by **tags** the student picks, and every tag belongs to one or
two offices. Routing is defined in code, in `backend/reports/catalog.py`:

| Tag | Offices (the first one owns the case) |
|---|---|
| Bullying | Guidance, OSAS |
| Harassment | GAD, Guidance |
| Discrimination | GAD, OSAS |
| Violence or Threats | OSAS, Guidance |
| Academic Concerns | Registrar, Dean's Office |
| Teacher or Personnel Concerns | Dean's Office |
| Facility and Safety Concerns | OSAS |
| Other School-Related Concerns | OSAS |

- The **first office of the first selected tag** owns the report: it is the only office
  that can change the status or priority, and it stays responsible for the case.
- Every other office a tag names is **involved from the start** and can read the report
  and reply to the student. A concern that genuinely spans two offices (bullying is both
  welfare and student affairs) therefore reaches both without anybody requesting it.
- **"Is there staff involved?"** is a single toggle. When it is on, the **Dean's Office**
  owns the report whatever its tags, and the tagged offices work alongside it. The
  student never identifies anybody, and no staff member is excluded from, or named in,
  the report.
- **Coordination** is how an office adds another office later. The owner picks an office
  and a reason; the invitation is **pending** until the invited office accepts or
  declines. Accepting grants read and conversation access — never ownership, status or
  priority. A declined, withdrawn or duplicate request is handled explicitly, and every
  request and decision is in the audit log.

Departments are code too (`backend/accounts/departments.py`): Gender and Development
(GAD) Office, Guidance Office, Registrar's Office, Office of Student Affairs and
Services (OSAS), and the Dean's Office. They are stored as short codes, so renaming one
never rewrites reports, accounts or audit entries.

## Privacy rules

Enforced by the API, not only by the UI:

- **Anonymous means anonymous.** There is no identity escrow, reveal workflow, lookup
  endpoint or "safeguarding approver" flag anywhere in the system. No administrator,
  department or staff member can recover who submitted an anonymous report: the name,
  Account ID and Student ID are never serialised into any staff response, any filename,
  any notification or any audit entry. Replies from the reporter are labelled *Student*.
- **Confidential reports** name the student to the office responsible for the case, and
  only to that office. A merely coordinating office sees *Confidential student*.
- **Routing is the only way in.** A report is readable by the offices it was routed to.
  Everyone else — other offices, other students — gets a `403` or an empty list.
- **Evidence sanitisation.** Uploaded JPEG, PNG and WebP images are fully re-encoded
  before storage: EXIF, GPS, ICC profiles and even JPEG comment markers are dropped, so
  a photo cannot silently identify an anonymous reporter. A file that claims to be an
  image but cannot be decoded is refused. GIF, video, audio and PDF files are validated
  but passed through.
- **Permissions are code.** `backend/accounts/permissions.py` holds one readable table
  of what each role may do. There is no permission switchboard in the dashboard, so a
  capability cannot drift between environments, and nothing is decided in the browser.
- **One sign-in name per student.** The verified Student ID is the Account ID. A report
  is tracked under **My reports** by its reference; there is no second tracking
  credential to enter, screenshot or share.

---

## Requirements

Install these first:

| Tool | Version used | Check with |
|---|---|---|
| Python | 3.12+ (this checkout uses 3.14) | `python --version` |
| Node.js + npm | Node 20+ (this checkout uses 24.13) | `node --version`, `npm --version` |
| Expo Go (phone) | latest from the app store | — |
| Git | any recent version | `git --version` |
| PostgreSQL (optional) | only when `POSTGRES_DB` is set | `psql --version` |

Python packages come from `backend/requirements.txt` (`pip install -r requirements.txt`):
Django REST framework, SimpleJWT, CORS headers, django-filter, Pillow, and the two export
libraries — `reportlab` for PDF and `openpyxl` for `.xlsx`. The mobile app gets
`react-native-svg` from its own `package.json`; `npm install` in `mobile/` is enough, and
`npx expo install react-native-svg` keeps it on the SDK-compatible version.

Windows users: use **PowerShell**. Run `npm.cmd` instead of `npm` if PowerShell blocks
`npm.ps1`; the commands below work either way when you activate the Python virtual
environment first.

---

## Setup and run — step by step

Run the three parts in this order. The API must be running before either frontend can
sign in.

### Part 1 — Backend API

1. Open a terminal at the repository root and go to the backend folder:

   ```powershell
   cd backend
   ```

2. Create a Python virtual environment (first time only):

   ```powershell
   python -m venv .venv
   ```

3. Activate it.

   PowerShell:

   ```powershell
   .\.venv\Scripts\Activate.ps1
   ```

   macOS / Linux:

   ```bash
   source .venv/bin/activate
   ```

   If PowerShell refuses to run the activation script, either allow it for the
   current window or skip activation and prefix later commands with
   `.\.venv\Scripts\python.exe`.

4. Install the Python packages:

   ```powershell
   pip install -r requirements.txt
   ```

5. Create your local environment file (first time only):

   ```powershell
   Copy-Item .env.example .env
   ```

   Development defaults work without editing it. For anything beyond local testing,
   put a fresh secret in `DJANGO_SECRET_KEY`:

   ```powershell
   python -c "import secrets;print(secrets.token_urlsafe(50))"
   ```

6. Create or update the database:

   ```powershell
   python manage.py migrate
   ```

   The same command also synchronises the tag catalog: it creates any tags added to
   `reports/catalog.py` and deactivates removed ones. Existing reports keep their tags.

7. Load demo data, including one ready-to-use account per role:

   ```powershell
   python manage.py seed_dummy_sis --with-admin --with-department-staff --with-student
   ```

   This is safe to re-run. It prints the demo Account IDs and passwords — one personnel
   account per office — plus the simulated SIS student records and their enrollment
   status.

8. Start the API:

   ```powershell
   python manage.py runserver 127.0.0.1:8000
   ```

9. Confirm it is alive. Open <http://127.0.0.1:8000/api/health/>. You should see
   `"status": "ok"` and `"database": "ok"`.

Leave this terminal running. Django's admin site is at
<http://127.0.0.1:8000/admin/> (it is separate from the iCare dashboard).

> Not activating the virtual environment? Run the same commands as
> `.\backend\.venv\Scripts\python.exe manage.py <command>`.

**Optional daily job.** Student access is re-checked at sign-in and on every
authenticated request, so nobody keeps access they should have lost. To recompute
expiry dates and create the advance reminders, schedule this once a day (cron or
Windows Task Scheduler):

```powershell
python manage.py sync_student_access
```

### Part 2 — Web dashboard (department personnel and administrators)

1. Open a **second** terminal and go to the web folder:

   ```powershell
   cd web
   ```

2. Install the JavaScript packages (first time only):

   ```powershell
   npm install
   ```

3. Start the development server:

   ```powershell
   npm run dev
   ```

4. Open <http://127.0.0.1:5173/login> and sign in with one of the demo accounts below
   using its **Account ID** (for example `ADM-2026-001`).

5. Optional production check:

   ```powershell
   npm run build
   ```

   The dashboard is staff-only. There is no sign-up page; an administrator creates
   accounts under **People & access**.

### Part 3 — Mobile app (students)

1. Open a **third** terminal and go to the mobile folder:

   ```powershell
   cd mobile
   ```

2. Install the JavaScript packages (first time only):

   ```powershell
   npm install
   ```

3. Start Expo:

   ```powershell
   npx expo start
   ```

4. Scan the QR code with **Expo Go** on a phone connected to the same Wi-Fi, or press
   `w` to open the browser preview.

5. Sign in with the demo student Account ID below, or tap **Register** to create a new
   student account with a simulated SIS ID.

The phone finds the API automatically from the Expo dev-server host. If it cannot,
see [Troubleshooting](#troubleshooting).

### Start and stop everything at once (Windows)

The repository root has two convenience scripts. They assume the backend virtual
environment already exists.

- `.\start-icare.ps1` opens Django on port 8000, the Vite dashboard on 5173 and Expo on
  8081, each in its own PowerShell window.
- `.\stop-icare.ps1` forcefully stops whatever is listening on those three ports. Make
  sure no unrelated application is using them.

If PowerShell blocks script execution, run
`Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` in that window first.

---

## Demo accounts

These accounts are created by step 7 above. Use the **Account ID** and the password.

| Role | Account ID | Password | Where to sign in | Sees |
|---|---|---|---|---|
| **Administrator** | `ADM-2026-001` | `iCare-Admin#2026` | Web dashboard | Everything |
| **Department personnel** | `STF-2026-0001` | `iCare-Staff#2026` | Web dashboard | Guidance Office reports |
| | `STF-2026-0002` | `iCare-Staff#2026` | Web dashboard | Gender and Development (GAD) Office |
| | `STF-2026-0003` | `iCare-Staff#2026` | Web dashboard | Registrar's Office |
| | `STF-2026-0004` | `iCare-Staff#2026` | Web dashboard | Office of Student Affairs and Services (OSAS) |
| | `STF-2026-0005` | `iCare-Staff#2026` | Web dashboard | Dean's Office |
| **Student** | `2023-00101` | `iCare-Student#2026` | Mobile app | Their own reports, messages and announcements |

Both sign-in screens list these accounts themselves: the web login page shows them
grouped by office, and the mobile login screen shows the student account plus one
account per office. The list comes from `GET /api/auth/demo-accounts/`, which exists
only while `DEMO_ACCOUNTS` is on (`DEBUG=True` by default), so a deployment never
publishes credentials that are meant for a presentation.

The demo student is linked to the simulated SIS record of Ana Reyes, and the seed command
sets the password shown above. Registration sets the iCare Account ID to the Student ID,
which is why the two are the same.

New students can register with any active, unlinked SIS record — for example Student ID
`2023-00102` (Mark Villanueva) and SIS password `Sis@2026`. Only currently enrolled
records may register.

> **Demo data is for development only.** Change or remove these accounts before
> deploying the system anywhere real.

### First things to try

1. Sign in to the web dashboard as `ADM-2026-001` and open **Dashboard**.
2. In the mobile app, sign in as `2023-00101` / `iCare-Student#2026`, tap **Submit a concern**,
   choose **Anonymous**, tag it **Bullying**, and submit. Note the reference shown on the
   confirmation.
3. Sign in as `STF-2026-0001` (Guidance). The report is there because bullying routes to
   Guidance and OSAS. The reporter appears as *Anonymous student* — no name, Account ID
   or Student ID anywhere on the page.
4. Sign in as `STF-2026-0003` (Registrar). That report is not in their list at all.
5. Back as Guidance, open the report, change the status and reply. Then use **Ask
   another office to coordinate** to invite the Registrar, and decide the invitation from
   the Registrar account.
6. Submit a second report with **Is there staff involved?** switched on. It is owned by
   the Dean's Office (`STF-2026-0005`), and the tagged offices work alongside it.
7. Sign back in as `2023-00101` to see the replies and status changes.
8. As `ADM-2026-001`, open **Departments** to see each office's personnel, caseload and
   routed tags, then explore **People & access**, **Audit log**, **Security log**,
   **System metrics** and **Settings**.

---

## Passwords and account security

Authentication is Django's own: the custom `accounts.User` model stores passwords with
`set_password` (PBKDF2), SimpleJWT issues the access/refresh pair, and
`django.contrib.auth.password_validation.validate_password` runs on every path that sets
a password. Neither frontend hashes, compares or invents passwords; they post to the API
and render what it answers.

The policy is one list in `accounts/password_policy.py`, served by
`GET /api/auth/password-policy/` so the web and mobile forms show the same checklist the
server enforces:

| Rule | Detail |
|---|---|
| At least 12 characters | `AUTH_PASSWORD_VALIDATORS` `min_length` |
| Uppercase and lowercase letters | added `ComplexityValidator` |
| At least one number | `ComplexityValidator` |
| At least one symbol | `ComplexityValidator` |
| Not common, not all-numeric, not similar to the account | Django's `CommonPasswordValidator`, `NumericPasswordValidator`, `UserAttributeSimilarityValidator` |

Every account records `password_policy_version` when a password is set. Existing accounts
whose hash predates the current policy are flagged `must_change_password` (migration
`accounts/0011`); their stored hash is never read, rewritten or reset. The flag is
enforced by the API — such a token may only reach the password-change endpoint — and by
both frontends, which route the person to a change-password screen before the app.

Administrator resets issue a random temporary password (`iCare-…-#9`) and set the same
flag, so a reset can never become a permanent password someone else knows.

---

## Using iCare

### Students (mobile)

- **Welcome** — the first launch opens a short introduction; after that the app opens on
  sign-in. Every screen shares one code-drawn background (layered purple waves, drifting
  rings) instead of a static picture, and the splash adds the school illustration.
- **Register** — verify the Student ID and school password against the simulated SIS,
  then choose an iCare password of at least 8 characters. The Account ID becomes the
  Student ID.
- **Private by exit** — the app keeps the session in memory only, so closing it signs
  the student out. Every launch asks for the Student ID and password again, and the
  phone keeps nothing that could reopen the account.
- **Home** — greets the student, shows recent reports and unread notifications, and
  offers a direct route to submit a concern.
- **Submit** — choose Anonymous or Confidential, pick **one or more tags**, answer **Is
  there staff involved?**, then write a title and description and attach up to 10 files.
  The tags decide which office receives the report; the student never picks a person.
  The **+** in the middle of the tab bar opens the same form from any tab.
- **My reports** — every report, anonymous or confidential, is listed under **My
  reports** with its reference and status. Filters cover All, Active, Resolved and
  Closed; opening a report shows its tags, conversation and status history. Internal
  staff notes are never returned.
- **Notifications** — office replies, report updates and administrator announcements
  arrive in one list, with unread indicators.
- **Forgot password** — verify the Student ID with the school password, then choose a
  new iCare password. This also signs the account out on any other device.
- **Profile** — shows the student's SIS details, access state and notification count,
  and offers **Change password** (current password required, then sign in again).

### Department personnel (web)

Personnel work one office's caseload. There is no pool to claim from and no transfer
queue: the report arrives already routed.

- **Dashboard** — counts for the reports your office may see: open, awaiting reply,
  staff-involved, resolved, overdue first response, plus reports by status, tag, office
  and priority, and recent activity.
- **Reports** — search by reference, title or text; filter by status, priority, tag,
  report type, staff-involved and date. Administrators can also filter by responsible
  office. Filters are remembered between visits.
- **Report detail** — read the concern, its tags and evidence; see who the reporter is
  (or that they are anonymous), which offices are on the case and why. The responsible
  office can change status and priority (a priority change needs a reason); an office
  that accepted coordination can read and reply, and nothing more. Status history is on
  the page.
- **Coordination** — the responsible office invites another office with a written
  reason from the report's *Offices on this case* card. The invitation sits **pending**
  until the invited office answers it: the case is not readable before acceptance, so
  the request appears on that office's dashboard under *Coordination requests for your
  office* with **Accept** and **Decline**. After accepting, the office reads the case and
  replies from the report page, which also lists declined invitations and who asked.
  Ownership never moves.
- **Messages** — a conversation hub across the reports the viewer may access, with
  Active, Closed and All filters, search, pagination, and a reply box that can be
  switched to an internal note. Internal notes are invisible to students.
- **Announcements** — personnel have a read-only inbox at `/notices`; composing and
  revoking remain administrator actions.
- **Account** — **Profile** (picture, contact details, official-information change
  requests), **Personalization** (light, dark or system appearance) and **Security**
  (password).

**Case lifecycle.** Statuses are Submitted, In Review, In Progress, Awaiting Additional
Information, Resolved and Closed. Priorities are Critical, High, Normal and Low. A
resolved or closed report keeps its conversation as history but accepts no new messages
or coordination requests.

### Administrators (web)

Everything personnel can do (an administrator may act on any office's report), plus:

- **People & access** — tabs for **Staff**, **Student access**, **Change requests** and
  **Deleted**. Create personnel and administrator accounts, choose the office a person
  belongs to, edit details, disable or delete accounts (soft delete; reports and audit
  history are preserved), restore them, reset a password, and monitor student access
  (active, grace, expired, disabled). Account IDs are issued automatically in the school
  format (`STF-2026-0001` for personnel, `ADM-2026-001` for administrators). The
  **Change requests** tab reviews official name, department and position changes, and no
  administrator can approve their own.
- **Departments** — the five offices, the tags routed to each, their personnel, and how
  many reports each owns, coordinates or still has open. The list is code, not data: an
  administrator can see the structure but cannot invent a sixth office, because routing
  for every tag points at a fixed set of codes.
- **Announcements** — compose a notice or a maintenance notice, choose one or more
  audience groups, save a draft or publish, edit the audience after publishing, archive,
  or revoke.
- **Audit log / Security log** — every login, change, failed sign-in, coordination
  request and decision, filterable by action, category, date and free text. Only
  administrators can read either log, and an anonymous report's entries never carry the
  reporter.
- **System metrics** — real local measurements only: API/database health, database
  round-trip latency, storage and media usage, record counts, runtime versions and
  recent activity. Unavailable measurements are shown as unavailable, not invented.
- **Settings** — grace periods per enrollment status, access-expiration reminder
  offsets, and case targets (first response, follow-up).

When an administrator resets a password, the account receives a temporary password and
must choose a new one at the next sign-in. The API refuses every other endpoint until
the password is changed, so the rule cannot be skipped by ignoring the UI.

### Announcements

Announcements appear in each account's notification bell and on the personnel
**Announcements** page (`/notices`). Administrators compose them and manage them after
publishing. Recipients outside the selected groups cannot open one.

- **Audiences** — Students, Department personnel and Administrators. Select any
  combination; all three is shown as **All users**, and at least one group is required.
  Recipients are resolved from account roles on the server, never from a browser list.
- **Composing** — choose **Announcement** or **Maintenance**. Maintenance notices can
  include a start time, expected completion time and affected services; times are
  estimates. **Publish now** delivers immediately; **Save draft** keeps it unpublished.
- **List tabs** — Everything, Published, Drafts, Archived and Revoked.
- **Editing and delivery** — content edits do not notify recipients again. Changing the
  audience after publishing takes effect immediately: newly included accounts receive a
  notification and removed accounts lose theirs.
- **Archiving and revoking** — archiving hides the notice from active lists but keeps its
  history and existing notifications. Revoking withdraws a published notice, removes
  recipients' notifications and prevents them from opening it; the administrator record
  is kept, and a revoked notice cannot be edited or republished.

Delivery writes one notification per recipient, keyed by announcement and account, so
publishing again never creates duplicates.

### Account information policy

| What | Can the account holder change it? |
|---|---|
| Profile picture, contact email, mobile number, password | Yes, immediately, after validation |
| Appearance (light / dark / system) | Yes, saved per account |
| Full name, department, position | Only through a change request an administrator approves |
| Account ID, role, permissions, account status | No — administrator only |
| Suspending, restoring or deleting an account | No — administrator only, and never your own |

A change request records the field, its current value, the requested value, the reason
and the timestamp. The official value stays unchanged while the request is pending.
Approval applies the value, rejection leaves it alone, and both notify the requester and
write an audit entry. Duplicate pending requests for the same field are refused, and
nobody can review their own request.

### Help and support

Both apps carry the same guidance, written for students and for school personnel.

- **Web** — **Help & support** sits in the sidebar footer beside **Account**, not inside
  Settings, because personnel have no Settings page and the content is guidance for
  everyone. The page covers how a report travels from submission to closure, what each
  status means, exactly what anonymity does and does not hide, answers to the questions
  students ask most, and where to go for help. Links at the end lead to the reports,
  account or (administrators only) the directory pages.
- **Mobile** — **Help & Support** is a row in **Profile** and opens a full screen with the
  same content, laid out for a phone. The FAQ entries expand and collapse.

The status wording comes from `reports/status_text.py`, so the student timeline, the help
screens and any export describe a status in the same words.

### Backgrounds (code, not artwork)

Every mobile screen and the web sign-in pane draw the same purple artwork as vector
paths instead of shipping a PNG:

- `mobile/src/components/background.jsx` — `WaveBackdrop` (used by `ScreenBackground` and
  `SplashArt`) draws the art with `react-native-svg` paths measured from the original
  bitmaps: the deep purple arch across the top, the lavender band under it, two faint
  arcs, and the two waves along the bottom edge. `variant="app"` is the tall arch,
  `variant="app2"` the shallower one for content-heavy screens, and `variant="splash"` the
  deep purple field with its pale arc. The waves drift on the native driver (transforms
  and opacity only), the loops stop on unmount, and everything freezes when the device
  asks for reduced motion. The splash keeps the pale `school-campus.png` illustration on
  top, which is why that variant stays deep purple.
- `web/src/components/AnimatedWaves.jsx` plus the `.login-waves` rules — the same
  composition for the dashboard sign-in pane: the pale arc, the top-left fold and the two
  bottom waves, with slow CSS transforms that stop under `prefers-reduced-motion`.

No background PNG remains in either app. Colours come from the design tokens, so a brand
change is a one-line edit.

### Keyboard use on the web

Every form is reachable and operable without a mouse: Tab and Shift+Tab follow the visual
order, the sidebar drawer closes with Escape, dialogs trap focus and return it to the
control that opened them, and `:focus-visible` outlines are drawn on links, buttons,
inputs, selects, textareas and the FAQ summaries. Enter does not submit a half-filled
form: `web/src/lib/keyboard.js` moves focus to the next field while the current one is
valid, and lets the last field (or the submit button) submit. Textareas, date pickers,
checkboxes and modified key presses are left to their own behaviour.

## Dashboard analytics

`GET /api/reports/analytics/?period=…` returns a report trend for the signed-in person:
one point per day for `this_week`, `this_month`, `last_month` and `all_time`, grouped by
month for `this_year`, trimmed on both ends so a quiet month does not read as an empty
chart. It also takes `date_from`/`date_to` (custom), `department`, `status`,
`priority` and `report_type`.

- The queryset is the same one the report list uses, so an office sees its own caseload
  and an administrator sees the school; nobody can ask for another office's numbers.
- The summary gives the total and the percentage change between the first and second half
  of the range, which is how the dashboard states an increase or a decrease.
- The dashboard renders it with `web/src/components/TrendChart.jsx`, an inline SVG line
  chart with no charting dependency, and the same series is drawn into the PDF dashboard
  export with reportlab.

## Exports (PDF and Excel)

Administrators and personnel can download the data they are already allowed to read, as
a **PDF** or an **Excel workbook**:

| Data set | Who | Date field used |
|---|---|---|
| Reports (`reports`) | personnel and administrators, scoped to their office | submission date |
| Status history (`status-history`) | personnel and administrators | status-change date |
| Audit log (`audit`) | administrators | event date |
| Department activity (`departments`) | administrators | — (current caseload) |
| Dashboard summary (`dashboard`) | personnel and administrators | submission date, and the trend graph |

### Configuring an export

`web/src/components/ExportDialog.jsx` is one dialog shared by the reports list, the audit
log, the departments page and the dashboard. It offers:

- **Period** — today, yesterday, this week, last week, this month, last month, this year,
  last year, all time, or a custom From/To range. Dates are interpreted in the
  application's configured timezone, and a range where From is after To is refused before
  the request is made (and again on the server).
- **Record limit** — 10, 25, 50, 100, 500, all matching, or a custom number, with the
  matching total, the number that will be exported, and an explicit note when the limit
  cuts the result short.
- **Ordering** — newest first or oldest first.
- **Columns** — checkboxes for the fields to include. Sensitive columns (IP address,
  internal notes, staff identity) are not offered at all.
- **Filters** — department, status, priority and report type, shown only for the data
  sets they apply to.
- **Preview** — the dialog asks the API for the matching count and a sample of rows
  before the file is generated.

### What the files look like

- **PDF** — A4 portrait with the iCare band and wordmark, the data set title, the period
  and applied filters, the matching and exported counts, the dashboard graph where it
  applies, a zebra-striped table that repeats its header on every page, and
  "Page n of m" footers, in the purple palette.
- **Excel** — a **Summary** sheet with the export metadata (who, what, when, which
  filters, how many rows) and a **Data** sheet with a frozen, filterable header row, real
  dates and numbers (never text that looks like a number), sensible column widths, and
  the iCare colours on the header.

Both formats contain exactly the rows the filters and the limit selected: there is no
separate smaller cap for one format, and no silent truncation — the ceiling is 50,000 rows
per file, reported in the dialog when it applies.

### Security

The backend validates everything the dialog can send (`reports/exports.py`):
permissions per data set, the caller's office scope, the date range, the row limit and
the requested columns. Requesting a column that is not allowed is refused, not ignored.
Exports never contain reporter identity (anonymous or confidential has been masked
already by the same serialisers the app uses), conversations, internal notes or other
offices' cases. Each download is written to the audit log with the data set, format,
period, row count and filters, and the dialog keeps a short recent-history list from
`GET /api/exports/history/`.

Exports are generated synchronously, which is what makes the preview counts exact. The
largest requested export (all rows, 50,000 ceiling) is the slowest case and takes a few
seconds on SQLite; the dialog shows a working state and surfaces any failure with the
server's message.

## Testing

Run the backend test suite from `backend/`:

```powershell
python manage.py test
```

The suite covers login and failed-login auditing, forced password changes, profile
updates, avatar processing, soft deletion/restore, role demotion, self-edit guards,
department routing per tag, the staff-involved rule, cross-office access denial,
anonymous redaction across lists, details, messages and audit entries, confidential
identity visibility for the owning office only, evidence sanitisation, coordination
(request, accept, decline, withdraw, duplicates, closed cases, audit and notifications),
status/priority permissions, notification creation, metrics access, announcement
audiences and delivery, and audit privacy.

Two suites cover the review work specifically:

- `accounts/tests_password_policy.py` — the rule list, the validator, the policy endpoint,
  the demo-account endpoint (present in demo mode, 404 without it), and that a reset
  stamps the policy version without touching the stored hash.
- `reports/tests_exports.py` — option lists per role, permission and office scoping, the
  date-range and limit validation, column refusal, anonymous/confidential masking, the
  PDF and workbook structure, the analytics series and the audit entry written per
  download.

Run the project checks:

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
cd ../web
npm run build
cd ../mobile
npx expo export --platform web
```

`makemigrations --check` should answer "No changes detected"; the Expo export is the
quickest way to prove every mobile screen still bundles.

---

## API overview

All endpoints are under `http://127.0.0.1:8000`. Protected endpoints need
`Authorization: Bearer <access token>`. Collections are paginated at 20 rows per page
unless stated otherwise.

### Authentication and profile

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/auth/sis/verify/` | Student ID + SIS password → 15-minute registration ticket |
| POST | `/api/auth/register/` | Ticket + password → iCare account (Account ID = Student ID) + tokens |
| POST | `/api/auth/password/reset/` | Student ID + SIS password → 15-minute single-use reset ticket |
| POST | `/api/auth/password/reset/confirm/` | Reset ticket + new password → new password, other sessions revoked |
| POST | `/api/auth/login/` | Account ID + password → access/refresh tokens |
| POST | `/api/auth/refresh/` | Rotate the access token |
| POST | `/api/auth/logout/` | Blacklist the refresh token |
| GET/PATCH | `/api/auth/me/` | Read or update the signed-in profile |
| POST | `/api/auth/change-password/` | Change the account password |
| POST/DELETE | `/api/auth/avatar/` | Upload (cropped server-side) or remove a profile picture |
| GET/POST | `/api/auth/change-requests/` | List the account's official-information requests, or submit one |
| GET | `/api/auth/password-policy/` | The current password rules, so both clients show the same checklist |
| GET | `/api/auth/demo-accounts/` | Demonstration credentials, grouped by office; 404 unless `DEMO_ACCOUNTS` is on |

### Student reports

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/reports/categories/` | Active tags, each with the offices it routes to |
| GET | `/api/reports/departments/` | The five offices, as codes and names |
| GET/POST | `/api/reports/` | Own reports / submit with `categories` (one or more ids), `staff_involved` and up to 10 attachments |
| GET | `/api/reports/<id>/` | Own report detail, including tags, status and attachments |
| GET/POST | `/api/reports/<id>/messages/` | Conversation; internal notes are never returned |
| GET | `/api/reports/attachments/<id>/` | Download evidence (permission-checked, neutral filename when anonymous) |

### Staff casework and coordination

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/reports/staff/` | Scoped list; filters `status`, `priority`, `category`, `report_type`, `department`, `staff_involved`, `date_from`, `date_to`, `search` |
| GET | `/api/reports/staff/<id>/` | Detail, masked reporter, offices on the case, histories and permission flags |
| GET | `/api/reports/staff/capabilities/` | What the signed-in person may do right now |
| POST | `/api/reports/staff/<id>/status/` | Status change (owning office or administrator) |
| POST | `/api/reports/staff/<id>/priority/` | Change priority with a required reason |
| GET/POST | `/api/reports/staff/<id>/coordination/` | Read the offices on the case, or invite another office |
| GET | `/api/reports/staff/coordination/` | Invitations by `direction` (`incoming`, `sent`, `active`, `all`) |
| POST | `/api/reports/staff/coordination/<id>/<action>/` | `accept`, `decline` or `cancel` an invitation |
| GET/POST | `/api/reports/staff/<id>/messages/` | Reply, or internal note with `is_internal: true` |
| GET | `/api/reports/staff/<id>/history/` | Status and priority timeline |
| GET | `/api/reports/staff/conversations/` | Message hub list, filtered by `state` (active/closed) and search |
| GET | `/api/reports/analytics/` | Reports over time for the caller's scope: `period` (`this_week`, `this_month`, `last_month`, `this_year`, `all_time`, `custom` with `date_from`/`date_to`), plus `department`, `status`, `priority`, `report_type` |

### Administration and monitoring

| Endpoint | Who | Purpose |
|---|---|---|
| `GET /api/reports/stats/` | personnel, admin | Dashboard counts scoped to the caller |
| `GET /api/reports/overview/` | admin | Whole-school oversight queues and handling targets |
| `GET /api/manage/departments/` | personnel, admin | The offices with personnel, caseload and routed tags |
| `GET/POST /api/manage/users/` | admin | Accounts; filters include `scope=staff`, `role`, `search`, `is_active`, `include_deleted` |
| `PATCH/DELETE /api/manage/users/<id>/` | admin | Edit, disable, soft-delete |
| `POST /api/manage/users/<id>/restore/` | admin | Restore a deleted account |
| `POST /api/manage/users/<id>/reset-password/` | admin | Issue a temporary password and force a change |
| `GET /api/manage/students/` | admin | Student access monitor (`access`, `search`) |
| `GET/PATCH /api/manage/settings/` | admin | Grace periods, reminders and case-handling targets |
| `GET /api/notifications/` | signed-in | Own notifications (`?unread=1`), plus `POST /api/notifications/<id>/read/` and `read-all/` |
| `GET /api/notifications/unread-count/` | signed-in | Unread badge count |
| `GET /api/manage/change-requests/` | admin | Review queue (`status=pending`, `approved`, `rejected`, `all`) |
| `POST /api/manage/change-requests/<id>/decision/` | admin | Approve or reject with an optional note; self-review is refused |
| `GET/POST /api/announcements/` | any signed-in | Read your audience's announcements; administrators create with an `audiences` array and `publish: true` |
| `GET/PATCH /api/announcements/<id>/` | any signed-in | Read one announcement (audience-checked); administrators correct it or change `audiences` |
| `POST /api/announcements/<id>/publish/` | admin | Publish a draft and deliver its notifications |
| `POST /api/announcements/<id>/archive/` | admin | Archive without deleting history |
| `POST /api/announcements/<id>/revoke/` | admin | Withdraw a published notice; recipient notifications are removed |
| `GET /api/audit/` | admin | Audit trail (`action`, `category`, `search`, date filters) |
| `GET /api/security/` | admin | Security subset of the audit trail |
| `GET /api/system/metrics/` | admin | Measured system health, storage, counts and activity |

Notifications are refreshed by polling about once a minute; there is no WebSocket
connection. Audience keys are `students`, `staff` and `administrators`.

### Exports

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/exports/options/` | The data sets the caller may export, their columns and the allowed limits |
| POST | `/api/exports/preview/` | Validate a configuration → matching count, exported count, sample rows and the resolved period |
| GET | `/api/exports/download/` | Build and stream the file: `kind`, `file_format=pdf\|xlsx`, `period`, `date_from`, `date_to`, `limit`/`limit_value`, `order`, `columns`, `department`, `status`, `priority`, `report_type` |
| GET | `/api/exports/history/` | The caller's recent exports, from the audit log |

`file_format` is named that way on purpose: DRF reserves `?format=` for content
negotiation, so an export requested with `?format=pdf` never reached the view.

---

## Environment variables

Each app has its own git-ignored `.env` and a committed `.env.example`.

| File | Variable | Meaning |
|---|---|---|
| `backend/.env` | `DJANGO_SECRET_KEY` | Signing key. Development has a fallback; a real value is required when `DJANGO_DEBUG=False` |
| | `DJANGO_DEBUG` | `True` for development |
| | `DJANGO_ALLOWED_HOSTS` | `127.0.0.1,localhost`; add the computer's LAN IP for a phone |
| | `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS` | Allowed dashboard/Expo origins |
| | `POSTGRES_DB` + user/password/host/port | Empty `POSTGRES_DB` means SQLite |
| | `DJANGO_SECURE_SSL_REDIRECT`, `DJANGO_HSTS_SECONDS` | Applied only when `DJANGO_DEBUG=False`; TLS is terminated in front of Django |
| `web/.env` | `VITE_API_URL` | API address, default `http://127.0.0.1:8000` |
| `mobile/.env` | `EXPO_PUBLIC_API_URL` | Optional API address; defaults to the Expo dev-server host |

Only `VITE_*` and `EXPO_PUBLIC_*` values reach the browser or phone, so never put a
secret in those files.

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `ModuleNotFoundError: No module named 'django'` | Activate the virtual environment (Part 1, step 3) or use `.\.venv\Scripts\python.exe` |
| Dashboard says the API cannot be reached / CORS error | Start Django and check `CORS_ALLOWED_ORIGINS` in `backend/.env` |
| Phone cannot reach the API | Run `python manage.py runserver 0.0.0.0:8000`, add the computer's LAN IP to `DJANGO_ALLOWED_HOSTS`, keep phone and computer on the same Wi-Fi, allow Python through the firewall |
| Android emulator cannot reach the API | `127.0.0.1` is the emulator itself; set `EXPO_PUBLIC_API_URL=http://10.0.2.2:8000` in `mobile/.env` |
| `Address already in use` | Use another port: `runserver 127.0.0.1:8001`, `npm run dev -- --port 5174`, `npx expo start --port 8082`, then update the matching `VITE_API_URL` / `EXPO_PUBLIC_API_URL` |
| A report is missing from an office's list | Routing is by tag. Check which offices the tags name in `reports/catalog.py`, and whether the report is still open for coordination |
| An invited office cannot open the report yet | The invitation is pending. It can read the report only after accepting |
| Student rejects the login | Sign in with the Account ID, which is the Student ID chosen at registration |
| A student cannot register | Only active enrollment records can register; use an unlinked record such as `2023-00102` / `Sis@2026` |
| Login refused after graduating or dropping | The grace period expired by design; check **People & access → Student access** |
| Dashboard is empty | Expected — no reports are seeded. Submit one from the mobile app |
| Start over with a clean database | Delete `backend/db.sqlite3`, then run `migrate` and the seed command again |
| Expo Go reports an SDK mismatch | `cd mobile`, run `npm install`, then `npx expo start -c` |
| Password reset by an administrator | Sign in with the temporary password and choose a new one when prompted |

---

## Project structure

| Path | Contents |
|---|---|
| `backend/config/` | Settings, root URLs, health check |
| `backend/accounts/` | User model, departments (code), permissions (code), JWT auth, SIS registration, grace periods, notifications, people/settings administration |
| `backend/reports/` | Reports, tags and routing catalog, office involvements, coordination, messages, attachments, staff endpoints and statistics |
| `backend/announcements/` | Announcements, multi-group audiences, delivery, archiving and revocation |
| `backend/audit/` | Append-only audit and security logs |
| `backend/sis/` | Simulated Student Information System and enrollment rules |
| `web/src/pages/`, `web/src/components/` | Dashboard screens, the departments directory, the code-drawn login background and shared UI |
| `web/src/api/`, `web/src/auth/` | Fetch wrapper and session context |
| `web/src/styles/` | Design tokens and layout CSS |
| `mobile/src/app/` | Expo Router screens (one file = one route) |
| `mobile/src/lib/` | API client, in-memory session, on-device flags, formatting |
| `mobile/src/theme/`, `mobile/src/components/` | Design tokens, shared UI and `background.jsx` |
| `start-icare.ps1`, `stop-icare.ps1` | Windows helpers that start or stop all three development servers |

New to the codebase? Read these in order: `backend/accounts/departments.py`,
`backend/reports/catalog.py`, `backend/reports/models.py`,
`backend/reports/permissions.py`, `web/src/App.jsx`, `mobile/src/components/background.jsx`.

---

## Upgrading an older database

`manage.py migrate` is not destructive; it carries existing reports into the new
structure:

- a report's single category becomes its first tag, and the owning office is derived from
  that tag (a staff-involved report is moved to the Dean's Office);
- reports, messages, attachments, notifications and audit entries are kept;
- accounts stored before departments were codes are mapped to their office code;
- coordinator accounts become department personnel in their office, because the role no
  longer exists; oversight duties are the administrator's;
- the removed assignment, transfer, disclosure and role-permission tables are dropped
  along with their models. Take a copy of `db.sqlite3` first if you need that history.

`accounts/0011_password_policy_version` is additive and touches no stored password: it adds
`password_policy_version` and flags accounts whose password predates the current policy
with `must_change_password`. Their hashes are unchanged; each person sets a new password
once at their next sign-in (the API only lets that session reach the change-password
endpoint). Re-running the seed command stamps the demo accounts so they keep working.

## Notes and limitations

- Development uses SQLite. Set `POSTGRES_DB` and install `psycopg[binary]` to switch to
  PostgreSQL.
- Two offices accepting coordination at once is safe: the invitation is decided by one
  conditional update, and a losing decision is answered with `409 Conflict`.
- Students reset their own password from the mobile sign-in screen by re-verifying their
  Student ID with the school (SIS) password; no email is sent. An administrator can still
  issue a temporary password for a personnel account from **People & access**.
- Evidence is limited to 10 files per report and 10 MB per file, and to images, video,
  audio and PDF. The mobile app can attach images and videos; audio and PDF are supported
  by the API but have no picker in the app yet. There is no app-passcode lock.
- Profile pictures are supported for personnel and administrators; students keep an
  initials avatar.
- System metrics report only values this process can measure locally. Metrics such as
  CPU and RAM are intentionally omitted rather than estimated.
- The audit log is append-only and account deletion is a soft delete, so reports,
  messages and history survive staff turnover.
- Background animations are decoration: they are aria-hidden, ignore touches, animate
  only transforms/opacity, and stop when the operating system asks for reduced motion.
- Revoked announcements are kept for administrators but removed from recipients'
  notifications and detail views; they cannot be edited or republished.
- `.env`, `db.sqlite3`, `media/`, `node_modules/` and build output are git-ignored.
- Run the backend tests (`python manage.py test`) after changing the API; the web build
  passes with `npm run build` and the mobile bundle with `npx expo export --platform web`.
- Exports are built synchronously. A very large "all matching records" export is answered
  on the same request (50,000-row ceiling) rather than queued in the background, because
  the preview has to know the exact row count before the file exists.
- The demonstration account list on both sign-in screens comes from the API and only
  exists while `DEMO_ACCOUNTS` is on. With `DEBUG=False` the endpoint answers 404 and the
  screens simply show no demo block.
- The backgrounds are drawn from measured SVG paths, not the original PNGs. They match the
  composition (arch, arc, folds, waves) and scale to any screen; the PNGs are no longer
  used by either app.
