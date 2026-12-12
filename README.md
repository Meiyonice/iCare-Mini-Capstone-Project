# iCare — School Reporting and Case Management System

iCare lets students report bullying, harassment, safety, and welfare concerns from a mobile app, and lets school offices manage those cases from a web dashboard. Students submit reports **anonymously** or **confidentially**, attach evidence, track progress, and message the handling office. Every staff action is recorded in an append-only audit log.

The repository contains three applications that share one Django REST API and database:

```text
mobile/  (Expo app, students)  ─┐
                                ├─ HTTP + JSON + JWT ─→ backend/ (Django REST) ─→ db.sqlite3 / PostgreSQL
web/     (React dashboard)     ─┘                              └─ media/ (evidence + avatars)
```

| Role | App | Main abilities |
|---|---|---|
| **Student** | `mobile/` | Verify with SIS, submit anonymous or confidential reports with evidence, track progress, chat with the handling office, read notifications and announcements |
| **Department personnel** (`personnel`) | `web/` | Work reports routed to their office: reply, add internal notes, update status and priority (owning office only), invite or respond to office coordination |
| **Administrator** (`admin`) | `web/` | Everything personnel can do, plus staff & student access management, department directory, announcements, system settings, audit/security logs, exports, and system metrics |

There is no separate coordinator role. A report belongs to an **office**, not an individual staff member, so cases are never claimed, released, or transferred between people. School-wide oversight belongs to the administrator.

---

## Documentation

- [`docs/SRS.md`](docs/SRS.md) — Software Requirements Specification aligned with the implemented system.
- [`docs/Process Flowchart.mmd`](docs/Process%20Flowchart.mmd) and [`docs/Process Flowchart.svg`](docs/Process%20Flowchart.svg) — End-to-end report, routing, coordination, and closure workflow.
- [`docs/Technical Audit Report.md`](docs/Technical%20Audit%20Report.md) — Audit remediation summary and verification results.
- [`docs/Remaining Issues and Recommendations.md`](docs/Remaining%20Issues%20and%20Recommendations.md) — Open items and physical device verification checklist.

---

## Core Routing & Privacy Rules

### Departments and Tag Routing

Offices are defined as immutable codes in `backend/accounts/departments.py`: Gender and Development (`GAD`), Guidance Office (`GUIDANCE`), Registrar's Office (`REGISTRAR`), Office of Student Affairs and Services (`OSAS`), and Dean's Office (`DEANS`).

Reports are routed automatically by the **tags** selected by the student (`backend/reports/catalog.py`):

| Tag | Offices (first listed owns the case) |
|---|---|
| Bullying | Guidance, OSAS |
| Harassment | GAD, Guidance |
| Discrimination | GAD, OSAS |
| Violence or Threats | OSAS, Guidance |
| Academic Concerns | Registrar, Dean's Office |
| Teacher or Personnel Concerns | Dean's Office |
| Facility and Safety Concerns | OSAS |
| Other School-Related Concerns | OSAS |

- **Ownership:** The first office of the first selected tag owns the report (`owning_department`) and is the only office (alongside administrators) permitted to change its status or priority. Any additional offices listed by the selected tags join automatically as active coordinating offices with read and reply access.
- **Staff-involved reports:** If **Is there staff involved?** (`staff_involved`) is enabled or `personnel-concerns` is selected, the report routes **exclusively** to the **Dean's Office** (`DEANS`).
- **Coordination:** The owning office or an administrator can invite another office with a written reason (`pending` → `accepted` or `declined`). Invited offices cannot read the case until they accept. Accepting grants read and conversation access only—never ownership, status, or priority control.

### Privacy & Security Enforcement

Enforced on the backend API (`backend/accounts/permissions.py`), not only in the UI:

- **Anonymous reports:** There is no identity escrow, reveal workflow, or lookup endpoint. Student name, Account ID, and Student ID—as well as follow-up parent links—are omitted from all staff/admin responses, filenames, notifications, and audit payloads. Replies appear as *Student*.
- **Confidential reports:** The student's name and Student ID are visible only to the owning office and administrators. Coordinating offices see *Confidential student*. A follow-up to a confidential report cannot be anonymous.
- **Strict office scoping:** Offices only see reports routed to them or accepted via coordination. Unauthorized requests receive `403` or empty lists.
- **Evidence sanitization:** Up to **10 files** per report, **100 MB** max per file. Mobile supports images, video, and audio (PDFs are also accepted by the API). Uploaded JPEG, PNG, and WebP images are re-encoded with Pillow before storage to strip EXIF, GPS, ICC profiles, and comment markers; undecodable files are rejected.
- **In-memory mobile session:** Tokens are kept in memory only (`mobile/src/lib/session.js`). Leaving the app clears the session, except while a native picker, permission dialog, or fullscreen video player is active (`mobile/src/lib/nativeActivity.js`).

---

## Requirements

| Tool | Version | Check with |
|---|---|---|
| Python | 3.12+ (tested on 3.14) | `python --version` |
| Node.js + npm | Node 20+ (tested on 24.13) | `node --version`, `npm --version` |
| Expo Go (optional) | Latest on iOS / Android | For testing on a physical phone |
| PostgreSQL (optional) | Only when `POSTGRES_DB` is set | `psql --version` |

> **Windows PowerShell note:** Use `npm.cmd` and `npx.cmd` if PowerShell blocks `.ps1` execution scripts, or run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` in the active terminal. Always activate `backend\.venv` before running `python manage.py`.

---

## Setup and Run

Start the backend API first before signing in on either frontend.

### 1. Backend API (`backend/`)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1       # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
Copy-Item .env.example .env        # cp .env.example .env on macOS/Linux
python manage.py migrate
python manage.py seed_dummy_sis
python manage.py seed_demo_reports # optional sample accounts & reports
python manage.py runserver 0.0.0.0:8000
```

Open <http://127.0.0.1:8000/api/health/> to verify `"status": "ok"` and `"database": "ok"`. Binding to `0.0.0.0:8000` allows Expo Go on a phone over the same Wi-Fi to reach the API.

### 2. Web Dashboard (`web/`)

```powershell
cd web
npm.cmd install
Copy-Item .env.example .env        # sets VITE_API_URL (default [http://127.0.0.1:8000](http://127.0.0.1:8000))
npm.cmd run dev                    # [http://127.0.0.1:5173/login](http://127.0.0.1:5173/login)
```

### 3. Mobile App (`mobile/`)

```powershell
cd mobile
npm.cmd install
Copy-Item .env.example .env        # optional; auto-detects LAN host in Expo Go
npx.cmd expo start
```

Scan the QR code with **Expo Go** on a phone connected to the same Wi-Fi, or press `w` to open the web preview.

### Windows Convenience Scripts

Two helper scripts at the repository root manage all three servers at once (assumes `backend\.venv` already exists):

- `.\start-icare.ps1` — Launches Django (`8000`), Vite (`5173`), and Expo (`8081`) in separate PowerShell windows.
- `.\stop-icare.ps1` — Stops processes listening on those three ports.

---

## Demo Accounts & Walkthrough

When `DEBUG=True` (`DEMO_ACCOUNTS` enabled), both sign-in screens display available demonstration accounts fetched from `GET /api/auth/demo-accounts/`:

| Role | Account ID | Password | App | Scope |
|---|---|---|---|---|
| **Administrator** | `ADM-2026-001` | `iCare-Admin#2026` | Web | Full school-wide access & system tools |
| **Personnel** | `STF-2026-0001` | `iCare-Staff#2026` | Web | Guidance Office |
| **Personnel** | `STF-2026-0002` | `iCare-Staff#2026` | Web | Gender and Development (GAD) Office |
| **Personnel** | `STF-2026-0003` | `iCare-Staff#2026` | Web | Registrar's Office |
| **Personnel** | `STF-2026-0004` | `iCare-Staff#2026` | Web | Office of Student Affairs and Services (OSAS) |
| **Personnel** | `STF-2026-0005` | `iCare-Staff#2026` | Web | Dean's Office |
| **Student** | `2023-00101` | `iCare-Student#2026` | Mobile | Linked to simulated SIS record (Ana Reyes) |

New student registration can be tested using an unlinked active SIS record such as Student ID `2023-00102` (Mark Villanueva) with SIS password `Sis@2026`.

> **Development only:** Remove or change demo credentials and set `DJANGO_DEBUG=False` before any real deployment.

### Quick End-to-End Walkthrough

1. Sign in to the web dashboard as `ADM-2026-001` and review **Dashboard** and **Departments**.
2. On mobile, sign in as `2023-00101`, tap **+**, choose **Anonymous**, select **Bullying**, and submit.
3. Sign in on web as `STF-2026-0001` (Guidance). The case appears with the reporter masked as *Anonymous student*.
4. Sign in as `STF-2026-0003` (Registrar)—the report is hidden from their caseload.
5. As Guidance, reply to the student, update the status, and send a **Coordination** request to Registrar; accept it from the Registrar account.
6. Submit a second mobile report with **Is there staff involved?** enabled and confirm it routes exclusively to the Dean's Office (`STF-2026-0005`).

---

## Key Workflows & Administration

- **Case Lifecycle:** Reports move through `Submitted`, `In Review`, `In Progress`, `Awaiting Additional Information`, `Resolved`, and `Closed` with priorities `Critical`, `High`, `Normal`, and `Low` (priority changes require a written reason). Resolved/closed reports lock new messages and coordination requests. Staff can toggle between public replies and staff-only **Internal Notes**.
- **Password Policy & Staff Invitations:** Passwords require at least 12 characters with uppercase, lowercase, number, and symbol (`GET /api/auth/password-policy/`). Administrators never set or reset user passwords:
  - **New staff accounts** are created without a password and send a single-use, SHA-256-hashed activation link to `/staff-invitation` valid for `STAFF_INVITATION_TTL_DAYS` (default 7 days).
  - **Staff/admin recovery** emails a 15-minute single-use reset link to the account's verified email address.
  - **Student recovery** re-verifies Student ID + school SIS password directly on mobile.
- **Official Info Change Requests:** Users can update their own avatar, phone number, appearance theme, and password, or verify a new contact email. Changes to full name, department, or position require an administrator-approved change request (self-approval is blocked).
- **Announcements:** Administrators compose `Announcement` or `Maintenance` notices targeted to any combination of `students`, `staff`, and `administrators`, with draft, publish, archive, and revoke states.
- **Exports (PDF & Excel):** Personnel and administrators can export scoped `reports`, `status-history`, `dashboard` summaries (including the SVG trend chart), `audit` logs, and `departments` activity in A4 PDF or multi-sheet `.xlsx` format (`file_format=pdf|xlsx`, up to 50,000 rows). Sensitive fields and reporter identities are stripped, and every export is logged.
- **System Metrics & Backups:** `/system/metrics` monitors live API, database, SMTP, disk storage, security counters, and backup status. Run `python manage.py backup_database` (via Task Scheduler or cron) to create consistent online SQLite backups in `ICARE_BACKUP_DIR`. Run `python manage.py sync_student_access` daily to enforce post-graduation/drop grace periods.

---

## Environment Variables & Email Verification

Each app uses a git-ignored `.env` copied from `.env.example`. Never place secrets in `VITE_*` or `EXPO_PUBLIC_*` variables.

| File | Variable | Purpose |
|---|---|---|
| `backend/.env` | `DJANGO_SECRET_KEY` | Cryptographic signing key (required when `DJANGO_DEBUG=False`) |
| | `DJANGO_DEBUG` | `True` for local development; auto-allows LAN IPv4 hosts for Expo Go |
| | `DJANGO_ALLOWED_HOSTS` | Comma-separated allowed hosts (`127.0.0.1,localhost`) |
| | `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS` | Allowed web dashboard and Expo origins |
| | `EMAIL_PROVIDER` | `smtp` or `console` (`console` allowed only when `DJANGO_DEBUG=True`) |
| | `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `EMAIL_USE_SSL` | SMTP settings (for Gmail: `smtp.gmail.com`, port `587`, `EMAIL_USE_TLS=True`, and a 16-character Google App Password) |
| | `DEFAULT_FROM_EMAIL` | Sender address (for Gmail, must match `EMAIL_HOST_USER`) |
| | `FRONTEND_BASE_URL` | Base URL used in emailed reset/verification/invitation links (default `http://127.0.0.1:5173`; set to LAN IP when testing links on a phone) |
| | `ICARE_ENVIRONMENT` | `development`, `staging`, or `production` (flags unsafe settings on System Metrics) |
| | `ICARE_BACKUP_DIR`, `ICARE_BACKUP_INTERVAL_HOURS` | Backup directory (`backend/backups/`) and overdue threshold (`24` hours) |
| | `ICARE_STORAGE_WARNING_PERCENT`, `ICARE_STORAGE_ERROR_PERCENT` | Disk usage alert thresholds (`85` and `95`) |
| | `POSTGRES_DB` (+ user/password/host/port) | Uses SQLite when `POSTGRES_DB` is empty |
| `web/.env` | `VITE_API_URL` | Backend API base URL (default `http://127.0.0.1:8000`) |
| `mobile/.env` | `EXPO_PUBLIC_API_URL` | Optional API override; auto-detects Expo dev-server host by default |

### Verifying Email Delivery

```powershell
python manage.py check_email
python manage.py check_email --to another-inbox@example.com
```

The first command validates active mail settings with secrets redacted; the second sends a test email through the production delivery path.

---

## API Overview

Base URL: `http://127.0.0.1:8000`. Authenticated endpoints require `Authorization: Bearer <access_token>`. Collections paginate at 20 items per page.

### Authentication & Profile

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/api/auth/sis/verify/` | Verify Student ID + SIS password → 15-minute registration ticket |
| `POST` | `/api/auth/register/` | Register student account (`Account ID = Student ID`) |
| `POST` | `/api/auth/login/` | Sign in with Account ID + password → JWT access & refresh tokens |
| `POST` | `/api/auth/refresh/`, `/api/auth/logout/` | Rotate access token / blacklist refresh token |
| `POST` | `/api/auth/password/reset/`, `.../confirm/` | Student SIS-verified password reset |
| `POST` | `/api/auth/recovery/request/`, `.../confirm/` | Staff/admin email password recovery |
| `POST` | `/api/auth/email/change/`, `/api/auth/email/verify/` | Request and verify recovery email address |
| `GET/PATCH` | `/api/auth/me/` | Read or update signed-in user profile |
| `POST` | `/api/auth/change-password/` | Change password while signed in |
| `POST/DELETE` | `/api/auth/avatar/` | Upload or remove staff/admin profile picture |
| `GET/POST` | `/api/auth/change-requests/` | List or submit official name/department/position change requests |
| `GET` | `/api/auth/password-policy/` | Active password complexity rules |
| `GET` | `/api/auth/demo-accounts/` | Demo credentials (`DEBUG=True` only; `404` otherwise) |

### Student Reports

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/reports/categories/`, `/api/reports/departments/` | Active tags with routing offices and department list |
| `GET/POST` | `/api/reports/` | List own reports or submit a new report with attachments |
| `GET` | `/api/reports/<id>/` | View own report detail, tags, status, and attachments |
| `GET/POST` | `/api/reports/<id>/messages/` | Read or send messages (internal notes excluded) |
| `GET` | `/api/reports/attachments/<id>/` | Permission-checked evidence download |

### Staff Casework & Coordination

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/reports/staff/` | Office-scoped report list with search & filters |
| `GET` | `/api/reports/staff/<id>/` | Case detail, masked reporter, involved offices, and permissions |
| `POST` | `/api/reports/staff/<id>/status/`, `.../priority/` | Update status or priority (owning office or admin) |
| `GET/POST` | `/api/reports/staff/<id>/coordination/` | View involved offices or invite another office |
| `GET` | `/api/reports/staff/coordination/` | List incoming/sent coordination requests |
| `POST` | `/api/reports/staff/coordination/<id>/<action>/` | `accept`, `decline`, or `cancel` coordination |
| `GET/POST` | `/api/reports/staff/<id>/messages/` | Send public reply or `is_internal: true` note |
| `GET` | `/api/reports/staff/<id>/history/` | Status and priority audit timeline |
| `GET` | `/api/reports/staff/conversations/` | Unified message hub across accessible cases |
| `GET` | `/api/reports/analytics/` | Time-series report trend for dashboard and PDF export |

### Administration, Announcements, Metrics & Exports

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/reports/stats/`, `/api/reports/overview/` | Scoped dashboard counts and admin school-wide overview |
| `GET` | `/api/manage/departments/` | Office directory, personnel, and caseload counts |
| `GET/POST/PATCH/DELETE` | `/api/manage/users/`, `/api/manage/users/<id>/` | Staff/user management, soft delete, and `.../restore/` |
| `GET` | `/api/manage/students/` | Student SIS enrollment & grace-period access monitor |
| `GET/PATCH` | `/api/manage/settings/` | Grace periods, reminder offsets, and response targets |
| `GET/POST` | `/api/manage/change-requests/`, `.../<id>/decision/` | Review official profile change requests |
| `GET/POST/PATCH` | `/api/announcements/`, `.../<id>/` | Read or manage announcements (`publish/`, `archive/`, `revoke/`) |
| `GET/POST` | `/api/notifications/`, `.../read/`, `.../read-all/` | In-app notification feed and unread counters |
| `GET` | `/api/audit/`, `/api/security/`, `/api/system/metrics/` | Admin audit trail, security events, and live system health |
| `GET/POST` | `/api/exports/options/`, `.../preview/`, `.../download/`, `.../history/` | Export configuration, row count preview, PDF/XLSX download, and history |

---

## Testing & Verification

```powershell
# Backend (from backend/ with .venv active)
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe manage.py test
.\.venv\Scripts\python.exe manage.py check_orphan_media   # read-only orphan scan

# Web (from web/)
npx.cmd vite build

# Mobile (from mobile/)
.\node_modules\.bin\eslint.cmd .
npx.cmd expo export --platform web
```

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `ModuleNotFoundError: No module named 'django'` | Activate `backend\.venv` (`.\.venv\Scripts\Activate.ps1`) or invoke `.\.venv\Scripts\python.exe` directly. |
| Web dashboard shows network / CORS error | Confirm Django is running on port `8000` and check `CORS_ALLOWED_ORIGINS` in `backend/.env`. |
| Phone cannot connect to API in Expo Go | Start Django with `runserver 0.0.0.0:8000`, keep both devices on the same Wi-Fi, and allow Python through Windows Firewall. |
| Android emulator cannot reach localhost API | Set `EXPO_PUBLIC_API_URL=http://10.0.2.2:8000` in `mobile/.env`. |
| `Address already in use` | Run on alternate ports (`8001`, `5174`, `8082`) and update `VITE_API_URL` / `EXPO_PUBLIC_API_URL` to match. |
| Invited office cannot see a report | The coordination invitation is still `pending`; accept it from that office's dashboard first. |
| Student sign-in or registration fails | Sign in using the Student ID as Account ID. Only active, unlinked SIS records (e.g., `2023-00102` / `Sis@2026`) can register. |
| Forgot-password or invite email not arriving | Run `python manage.py check_email`, verify the account's email in **Account → Profile**, check spam, and ensure `FRONTEND_BASE_URL` is reachable from the target device. |
| Reset local database cleanly | Delete `backend/db.sqlite3`, then re-run `python manage.py migrate`, `seed_dummy_sis`, and `seed_demo_reports`. |

---

## Project Structure

```text
iCare/
├── backend/
│   ├── config/          # Django settings, root URLs, health endpoint
│   ├── accounts/        # Custom User model, department codes, permissions, JWT, SIS auth, metrics
│   ├── sis/             # Simulated Student Information System & enrollment grace rules
│   ├── reports/         # Reports, tag routing catalog, coordination, messages, analytics, exports
│   ├── announcements/   # Multi-audience notices, publishing, archiving, revocation
│   └── audit/           # Append-only audit and security logs
├── web/                 # React + Vite staff & administrator dashboard
└── mobile/              # Expo + Expo Router student app
```
````[cite: 1, 2]