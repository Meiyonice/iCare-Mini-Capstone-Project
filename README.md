# iCare — School Reporting and Case Management System

iCare lets students report bullying, harassment, safety and welfare concerns from a
phone, and lets school staff and administrators review those concerns from a web
dashboard. Students can report **anonymously** or **confidentially**, attach photo
evidence, follow the case, and chat with staff. Every staff action is written to an
audit log.

The repository contains three projects that share one Django API and one database:

```
mobile/  (Expo app, students)  ─┐
                                ├─ HTTP + JSON + JWT ─→ backend/ (Django REST) ─→ db.sqlite3
web/     (React dashboard)     ─┘                              └─ media/ (evidence + avatars)
```

| Role | App | Main abilities |
|---|---|---|
| **Student** | `mobile/` | Register with the school SIS, submit anonymous/confidential reports, track progress, chat, read notifications |
| **Staff** | `web/` | See assigned and unassigned reports, reply, change status, write internal notes |
| **Coordinator** | `web/` | Triage the whole caseload, approve assignments and reassignments, set priority, monitor acknowledgement and follow-up targets, escalate, and manage identity disclosure |
| **Administrator** | `web/` | Everything coordinators and personnel can do, plus people and access management, categories, audit log, security log, system metrics and settings |

Privacy rules are enforced by the API, not only by the UI:

- **Anonymous reports** never show the student's name, Account ID or student ID to
  staff. The identity is retained internally so the report cannot be lost, but it is
  never included in a staff response. The single exception is a recorded, two-person
  safeguarding disclosure: one administrator or coordinator requests it, a different
  one approves it, access is time-limited and revocable, and every reveal is logged.
- **Confidential reports** reveal the student only after the report is assigned to a
  case handler; the unassigned queue shows a non-identifying summary.
- **Conflict of interest** — a report can list the staff members it is about. Those
  staff members cannot see, open, be assigned to, or administer that report.
- **Anonymous tracking** — when an anonymous report is submitted, the student gets a
  one-time **secret code** in addition to the reference. Reference + secret code lets
  them check the report later without signing in.

---

## Requirements

Install these first:

| Tool | Version used | Check with |
|---|---|---|
| Python | 3.12+ (tested on 3.14) | `python --version` |
| Node.js + npm | Node 20+ (tested on 24) | `node --version`, `npm --version` |
| Expo Go (phone) | latest from the app store | — |
| Git | any recent version | `git --version` |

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

7. Load demo data, including one ready-to-use account per role:

   ```powershell
   python manage.py seed_dummy_sis --with-admin --with-coordinator --with-staff --with-student
   ```

   This is safe to re-run. It prints the demo Account IDs and passwords, plus the
   simulated SIS student records.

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

### Part 2 — Web dashboard (staff and administrators)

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

---

## Demo accounts

These accounts are created by step 7 above. Use the **Account ID** and the password.

| Role | Account ID | Password | Where to sign in | Sees |
|---|---|---|---|---|
| **Administrator** | `ADM-2026-001` | `iCareAdmin@2026` | Web dashboard | Everything |
| **Coordinator** | `CRD-2026-001` | `Coordinator@2026` | Web dashboard | Triage, assignment, priority, disclosure |
| **Staff** | `STF-2026-0001` | `Staff@2026` | Web dashboard | Dashboard and reports in their scope |
| **Student** | `STU-2026-0001` | `Student@2026` | Mobile app | Their own reports and messages |

The student account already has an active simulated SIS record. New students can also
register with an active SIS record, for example Student ID `2023-00101` and SIS
password `Sis@2026` (Ana Reyes), as long as that record is not already linked to an
iCare account.

> **Demo data is for development only.** Change or remove these accounts before
> deploying the system anywhere real.

### First things to try

1. Sign in to the web dashboard as `ADM-2026-001` and open **Dashboard**.
2. In the mobile app, sign in as `STU-2026-0001`, tap **Submit a concern**, choose
   **Anonymous**, and submit a report. Copy the one-time secret code shown on the
   confirmation dialog.
3. Back in the dashboard, open **Reports**. The anonymous reporter appears as
   *Anonymous student*; no name or Account ID is exposed.
4. As an administrator, open the report and assign it to `STF-2026-0001`. Coordinators
   can also assign from **Triage**, which shows unassigned work, acknowledgement and
   follow-up targets, critical reports and staff workload.
5. Sign out and sign in as `STF-2026-0001`. Open the assigned report, acknowledge it,
   change its status, and send a reply.
6. Sign back in as `STU-2026-0001` to see the reply and the status change.
7. To try identity disclosure, sign in as `CRD-2026-001` and open an anonymous report.
   Request disclosure with a reason; sign in as `ADM-2026-001` to approve it. The
   identity becomes readable to both for the configured window, and every reveal is
   logged under **Security log**.
8. As `ADM-2026-001`, open **People & access**, **Audit log**, **Security log** and
   **System metrics** to see account management, logged activity and measured service
   health.

---

## Using iCare

### Students (mobile)

- **Submit** — choose Anonymous or Confidential, pick a category, write a title and
  description, attach a photo, then submit.
- **Track** — confidential reports are visible under **My reports**; anonymous reports
  also return a reference and one-time secret code. Keep the secret code: it is shown
  once and is required (with the reference) to check the report later without signing
  in.
- **Conversation** — replies from staff appear in the report thread. Internal staff
  notes are never shown to students.
- **Profile** — shows the student's SIS details, access state and notification count.
  Students keep an initials avatar.

### Staff (web)

- **Dashboard** — counts scoped to reports the user may see.
- **Reports** — search by reference, title or text; filter by status, category, type,
  assignment, department and date. Tables have sticky headers, a scrollable body and
  date separator rows grouped by the browser's local date.
- **Report detail** — read the concern and evidence, acknowledge an assignment, reply to
  the student, add an internal note, and change status. A report can only be managed by
  its assigned handler or an administrator; coordinators gain the same case-handler
  powers only while they are the assigned handler.
- **Account** — one page with three sections: **Profile** (picture, contact
  details, official-information change requests), **Personalization** (light,
  dark or system appearance) and **Security** (password). The profile menu and
  the sidebar link both open this page; there is no second settings dialog.
- **Audit log** — coordinators get the report-workflow slice of the trail
  (creation, status, assignment, escalation, case messages). Account, security
  and configuration events stay with administrators, and reporter identities
  are never exposed through the log.

### Coordinators (web)

Coordinators see the whole caseload so they can balance it. Their oversight powers are
separate from case-handler powers:

- **Triage** — unassigned reports, acknowledgement and follow-up targets, critical and
  escalated reports, recent assignment activity and per-staff workload.
- **Assignment** — choose a case handler from ranked recommendations (department match,
  availability, open cases and time since the last assignment). Recommendations never
  auto-assign; the coordinator approves every assignment, and reassignment requires a
  reason and is kept in an append-only history.
- **Priority** — set low, normal, high or critical with a required reason. Escalations
  are recorded in their own history and notify the coordinator group.
- **Case handling** — a coordinator can also be assigned a report, and only then can
  change its status or reply to the student.
- **Identity disclosure** — see the safeguarding section below.

### Administrators (web)

Everything coordinators and staff can do, plus:

- **Assignment and conflict of interest** — assign or reassign a report, and record the
  people involved so a conflict of interest is enforced.
- **People & access** — create staff accounts, edit roles and details, grant the
  separate `safeguarding_approver` permission to administrators or coordinators,
  disable or delete accounts (soft delete; reports and audit history are preserved),
  restore deleted accounts, reset a password, and monitor student access (active,
  grace, expired, disabled). Account IDs are issued automatically in the school format
  (`STF-2026-0001` for staff, `CRD-2026-001` for coordinators, `ADM-2026-001` for
  administrators) when left blank. A contact email (institutional preferred) and an
  optional mobile number can be stored for staff and coordinators; sign-in still uses
  the Account ID, not the email address. The **Change requests** tab reviews official
  name, department and position changes, and no administrator can approve their own.
- **Announcements** — compose a notice or a maintenance notice, choose the audience
  (all users, students, staff or coordinators), save it as a draft or publish it. The
  API resolves recipients from their roles and writes one notification per account.
- **Categories** — add, rename, hide or delete report categories, and set a default
  department used only as an assignment recommendation signal.
- **Audit log / Security log** — every login, view, change, failed sign-in, disclosure
  request, decision, reveal and revocation, filterable by action, category, date and
  free text. Coordinators may open the audit log but only receive report-workflow
  entries; the security log remains administrator-only.
- **System metrics** — real local measurements only: API/database health, database
  round-trip latency, storage and media usage, record counts, runtime versions and
  recent activity. Unavailable measurements are shown as unavailable, not invented.
- **Settings** — grace periods per enrollment status, access-expiration reminders, and
  case targets (acknowledgement, follow-up, disclosure window, recommendation count).
- **Account** — the same three sections every account gets, plus the ability to
  review pending official-information requests from other administrators. An
  administrator can change their own contact details and password here; their own
  name, department and position still need another administrator's approval, and
  resetting another staff account is done in **People & access**.

When an administrator resets a password, the account receives a temporary password
and must choose a new one at the next sign-in. The API refuses every other endpoint
until the password is changed, so the rule cannot be skipped by ignoring the UI.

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
nobody can review their own request. Contact details are visible to the account holder
and to administrators; coordinators do not receive another person's contact details in
case lists.

### Anonymous identity disclosure

Anonymity is enforced by the application, not by cryptography: the database keeps the
submitting account so a credible safeguarding risk can be acted on. That link is never
exposed without this workflow:

1. An administrator or coordinator who holds the `safeguarding_approver` permission
   requests disclosure for an anonymous report, with a written reason.
2. A **different** approver approves or denies it. The requester can never decide their
   own request.
3. Approval opens the reporter's name, Student ID and Account ID to the requester and
   the approver for the configured window (72 hours by default). Access can be revoked
   early.
4. Every request, decision, reveal and revocation is written to the security log; each
   reveal is also stored against the disclosure and the other party is notified.

The permission is explicit and auditable. Being an administrator or coordinator does
not grant it automatically, and nobody can grant it to their own account.

---

## Testing

Run the backend test suite from `backend/`:

```powershell
python manage.py test
```

The suite covers login and failed-login auditing, forced password changes, profile
updates, avatar processing and replacement, soft deletion/restore, role demotion,
self-edit guards, coordinator assignment and acknowledgement, priority history,
recommendations, coordinator overview scoping, report scoping, anonymous identity
redaction, the two-person disclosure workflow (including expiry and revocation),
conflict of interest, status permissions, secret-code lookup, notification creation,
metrics access and audit privacy.

Run the project checks:

```powershell
python manage.py check
cd ../web
npm run build
```

---

## API overview

All endpoints are under `http://127.0.0.1:8000`. Protected endpoints need
`Authorization: Bearer <access token>`.

### Authentication

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/auth/sis/verify/` | Student ID + SIS password → 15-minute registration ticket |
| POST | `/api/auth/register/` | Ticket + Account ID/password → iCare account + tokens |
| POST | `/api/auth/login/` | Account ID + password → access/refresh tokens |
| POST | `/api/auth/refresh/` | Rotate the access token |
| POST | `/api/auth/logout/` | Blacklist the refresh token |
| GET/PATCH | `/api/auth/me/` | Read or update the signed-in profile |
| POST | `/api/auth/change-password/` | Change the account password |
| POST/DELETE | `/api/auth/avatar/` | Upload (cropped server-side) or remove a profile picture |

### Reports

| Surface | Endpoint | Purpose |
|---|---|---|
| Student | `GET/POST /api/reports/` | Own reports / submit with attachments (`?secret_code` is returned once) |
| Student | `GET /api/reports/<id>/` | Own report detail |
| Student | `GET /api/reports/track/<code>/` | Resolve one of the student's own tracking codes |
| Public | `POST /api/reports/lookup/` | Reference + secret code → anonymous report summary and thread |
| Student | `GET/POST /api/reports/<id>/messages/` | Conversation; internal notes are never returned |
| Staff | `GET /api/reports/staff/` | Scoped list; filters `status`, `priority`, `category`, `report_type`, `assigned_to`, `department`, `position`, `date_from`, `date_to`, `search` |
| Staff | `GET /api/reports/staff/<id>/` | Detail, masked reporter payload, status/assignment/priority history, `can_manage`, `can_acknowledge` |
| Staff | `POST /api/reports/staff/<id>/status/` | Status change (assigned handler or administrator) |
| Coordinator | `POST /api/reports/staff/<id>/assign/` | Assign or reassign a case handler; reassignment requires a reason |
| Coordinator | `POST /api/reports/staff/<id>/acknowledge/` | Assignee confirms receipt of the report |
| Coordinator | `POST /api/reports/staff/<id>/priority/` | Change priority with a required reason |
| Coordinator | `GET /api/reports/staff/<id>/recommendations/` | Ranked assignee suggestions (never auto-assigns) |
| Coordinator | `GET /api/reports/coordinator/overview/` | Triage queues, overdue targets and workload |
| Coordinator | `POST /api/reports/staff/<id>/involved/` | Record people involved (conflict of interest) |
| Staff | `GET/POST /api/reports/staff/<id>/messages/` | Reply, or internal note with `is_internal: true` |
| Both | `GET /api/reports/categories/` | Active report categories |
| Both | `GET /api/reports/attachments/<id>/` | Download evidence (permission-checked) |

### Identity disclosure

Every endpoint requires the `safeguarding_approver` permission **and** an administrator
or coordinator role.

| Method | Endpoint | Purpose |
|---|---|---|
| GET/POST | `/api/disclosure/requests/` | List visible requests / request disclosure for an anonymous report |
| GET | `/api/disclosure/requests/<id>/` | One request and its history |
| POST | `/api/disclosure/requests/<id>/approve/` | Second approver approves; starts the access window |
| POST | `/api/disclosure/requests/<id>/deny/` | Second approver denies |
| POST | `/api/disclosure/requests/<id>/revoke/` | Requester, approver or administrator closes access |
| POST | `/api/disclosure/requests/<id>/identity/` | Reveal the reporter; writes an access log and audit entry |
| GET | `/api/disclosure/report/<report_id>/` | Disclosure state for one report, without the identity |

### Administration and monitoring

| Endpoint | Who | Purpose |
|---|---|---|
| `GET /api/reports/stats/` | staff, coordinator, admin | Dashboard counts scoped to the caller |
| `GET/POST /api/reports/staff/categories/` | admin | List or add categories |
| `PATCH/DELETE /api/reports/staff/categories/<id>/` | admin | Rename, hide or delete |
| `GET/POST /api/manage/users/` | admin | Staff accounts; filters include `scope=staff`, `role`, `search`, `is_active`, `include_deleted` |
| `PATCH/DELETE /api/manage/users/<id>/` | admin | Edit, disable or soft-delete |
| `POST /api/manage/users/<id>/restore/` | admin | Restore a deleted account |
| `POST /api/manage/users/<id>/reset-password/` | admin | Issue a temporary password and force a change |
| `GET /api/manage/students/` | admin | Student access monitor (`access`, `search`) |
| `GET /api/manage/personnel/` | coordinator, admin | Lightweight list for assignment and conflict-of-interest controls |
| `GET/PATCH /api/manage/settings/` | admin | Grace periods, reminders and case-handling targets |
| `GET /api/notifications/` | signed-in | Own notifications (`?unread=1`), plus `POST /api/notifications/<id>/read/` and `POST /api/notifications/read-all/` |
| `GET /api/notifications/unread-count/` | signed-in | Unread badge count |
| `GET/POST /api/auth/change-requests/` | signed-in | Own official-information requests; `POST` submits one (`field`, `requested_value`, `reason`) |
| `GET /api/manage/change-requests/` | admin | Review queue (`status=pending`, `approved`, `rejected`, `all`; `field`, `search`) |
| `POST /api/manage/change-requests/<id>/decision/` | admin | Approve or reject with an optional note; self-review is refused |
| `GET/POST /api/announcements/` | staff / admin | Read your audience's announcements; administrators create (`publish: true` sends immediately) |
| `GET/PATCH /api/announcements/<id>/` | staff / admin | Read one announcement (audience-checked); administrators correct it |
| `POST /api/announcements/<id>/publish/` | admin | Publish a draft and deliver its notifications |
| `POST /api/announcements/<id>/archive/` | admin | Archive without deleting history |
| `GET /api/audit/` | admin, coordinator | Audit trail (`action`, `category`, `search`, date filters); coordinators receive report-workflow entries only |
| `GET /api/security/` | admin | Security subset of the audit trail |
| `GET /api/system/metrics/` | admin | Measured system health, storage, counts and activity |

Notifications are refreshed by polling about once a minute; there is no WebSocket
connection. Announcement delivery writes one notification per recipient, keyed by
announcement and account, so publishing again never creates duplicates. There is a
`django_filters` entry in `DEFAULT_FILTER_BACKENDS` but the package is not in
`INSTALLED_APPS`; the views here filter explicitly and do not rely on it.

---

## Environment variables

Each app has its own git-ignored `.env` and a committed `.env.example`.

| File | Variable | Meaning |
|---|---|---|
| `backend/.env` | `DJANGO_SECRET_KEY` | Signing key. Development has a fallback; use a real value when `DJANGO_DEBUG=False` |
| | `DJANGO_DEBUG` | `True` for development |
| | `DJANGO_ALLOWED_HOSTS` | `127.0.0.1,localhost`; add the computer's LAN IP for a phone |
| | `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS` | Allowed dashboard/Expo origins |
| | `POSTGRES_DB` + user/password/host/port | Empty means SQLite |
| `web/.env` | `VITE_API_URL` | API address, default `http://127.0.0.1:8000` |
| `mobile/.env` | `EXPO_PUBLIC_API_URL` | API address; defaults to the Expo dev-server host |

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
| Student rejects the login | Sign in with the iCare **Account ID** chosen at registration, not the Student ID |
| A student cannot register | Only active enrollment records can register; use `2023-00101` / `Sis@2026` |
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
| `backend/accounts/` | User model, JWT auth, SIS registration, grace periods, notifications, people/settings administration |
| `backend/reports/` | Reports, messages, categories, attachments, staff endpoints, statistics |
| `backend/audit/` | Append-only audit and security logs |
| `backend/sis/` | Simulated Student Information System |
| `web/src/pages/`, `web/src/components/` | Dashboard screens and shared UI |
| `web/src/api/`, `web/src/auth/` | Fetch wrapper and session context |
| `web/src/styles/` | Design tokens and layout CSS |
| `mobile/src/app/` | Expo Router screens (one file = one route) |
| `mobile/src/lib/` | API client, session storage, formatting |
| `mobile/src/theme/`, `mobile/src/components/` | Design tokens and shared UI |

New to the codebase? Read these in order: `backend/config/settings.py`,
`backend/reports/models.py`, `web/src/App.jsx`, `mobile/src/app/_layout.jsx`.

---

## Notes and limitations

- Development uses SQLite. Set `POSTGRES_DB` and install `psycopg[binary]` to switch
  to PostgreSQL.
- **Concurrent report claiming.** Claiming is decided by one conditional `UPDATE`
  (`WHERE assigned_to IS NULL`) plus a partial unique index that allows a single
  active `ReportAssignment` per report, so two claimants can never both succeed.
  On SQLite that statement runs under the database write lock and a competing
  writer may be refused with `database is locked`; the service retries briefly and
  then answers `409 Conflict`, exactly like any other losing claimant.
  SQLite tests prove the *logic* (one winner, one 409, one active assignment row).
  They do **not** prove PostgreSQL behaviour, so run the simultaneous-claim test
  against PostgreSQL on staging before relying on it in production.
  `reports.tests_workflow.SimultaneousClaimTests` is that test.
- Student self-service password reset and email delivery are not implemented; an
  administrator resets staff passwords from **People & access**.
- Profile pictures are supported for staff and administrators; students keep an
  initials avatar.
- System metrics report only values this process can measure locally. Metrics such
  as CPU and RAM are intentionally omitted rather than estimated.
- The audit log is append-only and account deletion is a soft delete, so reports,
  messages, assignments and history survive staff turnover.
- `.env`, `db.sqlite3`, `media/`, `node_modules/` and build output are git-ignored.
- Assignment permissions (claim, release, transfer, oversight) and report-specific
  exclusions are separate systems: an exclusion always wins, including for
  administrators. Both are enforced in the API, never in the interface alone.
- Run the backend tests (`python manage.py test`) after changing the API; the web
  build passes with `npm run build`.
