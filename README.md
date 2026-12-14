# iCare — You Share, I Care: School Concern Reporting and Case Management System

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

A report belongs to an **office**, not an individual staff member, so cases are never claimed, released, or transferred between people. School-wide oversight belongs to the administrator.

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
- **Staff-involved reports:** If `personnel-concerns` is selected or the staff-involved switch is enabled, the report routes **exclusively** to the **Dean's Office** (`DEANS`).
- **Coordination:** The owning office or an administrator can invite another office with a written reason (`pending` → `accepted`, `declined`, or `cancelled`). Invited offices cannot read the case until they accept. Accepting grants read and conversation access only—never ownership, status, or priority control.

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

> **Windows Command Prompt (`cmd.exe`) note:** All commands below use standard Windows Command Prompt (`cmd`) syntax. Always activate `backend\.venv` (`.venv\Scripts\activate.bat`) before running `python manage.py`.

---

## Setup and Run

Start the backend API first before signing in on either frontend.

### 1. Backend API (`backend/`)

```cmd
cd backend
python -m venv .venv
.venv\Scripts\activate.bat
pip install -r requirements.txt
copy .env.example .env
python manage.py migrate
python manage.py seed_dummy_sis --with-admin --with-department-staff --with-student
python manage.py seed_demo_reports
python manage.py runserver 0.0.0.0:8000
```

*(Note: `python manage.py seed_demo_reports` is optional and populates sample accounts and reports. On macOS/Linux, use `source .venv/bin/activate` and `cp .env.example .env`. You can choose to include just one role or two or all of them for `seed_dummy_sis`.)*

Open <http://127.0.0.1:8000/api/health/> to verify `"status": "ok"` and `"database": "ok"`. Binding to `0.0.0.0:8000` allows Expo Go on a phone over the same Wi-Fi to reach the API.

Django's raw back office lives at <http://127.0.0.1:8000/django-admin/> (superusers only). It is intentionally **not** under `/admin`, which is reserved for the iCare dashboard's administrator view.

### 2. Web Dashboard (`web/`)

```cmd
cd web
npm install
copy .env.example .env
npm run dev
```

*(Sets `VITE_API_URL`, defaulting to `http://127.0.0.1:8000`, and starts the web dashboard at `http://127.0.0.1:5173/login`.)*

### 3. Mobile App (`mobile/`)

```cmd
cd mobile
npm install
copy .env.example .env
npx expo start
```

*(Copying `.env.example` to `.env` is optional; Expo Go auto-detects the LAN host by default.)*

Scan the QR code with **Expo Go** on a phone connected to the same Wi-Fi, or press `w` to open the web preview.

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

```cmd
python manage.py check_email
python manage.py check_email --to another-inbox@example.com
```

The first command validates active mail settings with secrets redacted; the second sends a test email through the production delivery path.

---

## Deployment

The repository ships with the files the three apps need to deploy:

| File | Purpose |
|---|---|
| `render.yaml` | Render Blueprint: Django API + PostgreSQL + Key Value for live chat |
| `backend/Procfile`, `backend/runtime.txt` | Uvicorn/ASGI start command and Python version |
| `web/netlify.toml`, `web/public/_redirects` | Netlify build and SPA fallback |
| `mobile/eas.json` | EAS Build profiles (APK preview, AAB production) |

WhiteNoise serves the Django admin's static files from the app process, and the
same `/media/avatars/` route used in development is mounted in production
(evidence still only leaves through the permission-checked API endpoint).

The open student↔staff conversation is live: Django Channels serves
`wss://…/ws/reports/<id>/`, and `render.yaml` provisions the free Key Value
instance behind `REDIS_URL` so a broadcast reaches every uvicorn worker. The
socket only announces that a thread changed; message bodies still come from the
REST API, and a 10–20 second poll remains as the fallback. Locally no Redis is
needed — the in-memory channel layer is used for the single `runserver`
process.

### Backend → Render (API + PostgreSQL)

1. Push the repository to GitHub, then in Render choose **New → Blueprint** and
   select it. Render reads `render.yaml`, creates `icare-api`, `icare-db` and
   `icare-kv`, and asks for the values marked `sync: false`.
2. Set them to the real deployment:
   - `DJANGO_ALLOWED_HOSTS` — e.g. `icare-api.onrender.com`
   - `CORS_ALLOWED_ORIGINS` / `CSRF_TRUSTED_ORIGINS` — the Netlify URL, e.g. `https://icare-web.netlify.app`
   - `FRONTEND_BASE_URL` — the same Netlify URL (used in emailed links)
   - `EMAIL_*` / `DEFAULT_FROM_EMAIL` — the SMTP account (Gmail App Password)
   No `REDIS_URL` entry is needed: the Blueprint fills it from `icare-kv`.
3. Wait for the first deploy, then open a shell and create a superuser:
   ```bash
   python manage.py createsuperuser
   ```
4. Verify `https://icare-api.onrender.com/api/health/` returns `"status": "ok"`.
   The raw back office is at `/django-admin/`. The conversation socket uses the
   same host over `wss://`; open the Messages screen in two browsers, or the
   phone and the web app, to confirm a reply arrives without a refresh.
5. **Uploads:** the free plan has an ephemeral disk. To keep evidence and avatars
   across deploys, switch the service to `plan: starter`, uncomment the `disk:`
   block in `render.yaml`, and add `ICARE_MEDIA_ROOT=/var/data/media`.

Any Django host works the same way: run
`pip install -r requirements.txt && python manage.py collectstatic --noinput && python manage.py migrate`
as the build step and
`uvicorn config.asgi:application --host 0.0.0.0 --port $PORT --workers 3` as the
start step, with the production variables from `backend/.env.example`. A host
that terminates WebSockets at its proxy must be configured to pass the upgrade;
Render does this automatically.

### Web dashboard → Netlify

1. **New site from Git**, base directory `web`. `netlify.toml` sets the build
   command (`npm run build`) and publish directory (`dist`).
2. Add an environment variable `VITE_API_URL=https://icare-api.onrender.com`
   (no trailing slash) under **Site settings → Environment variables**.
3. Deploy. `_redirects` makes a refresh on `/reports` etc. serve the SPA instead
   of a 404. Re-deploy whenever `VITE_API_URL` changes, because Vite bakes it in
   at build time.

Cloudflare Pages and Vercel use the same build command and output directory; use
their rewrite rule instead of `_redirects`.

### Mobile → APK (EAS Build)

`mobile/app.json` already declares the Android package `ph.school.icare`.

1. In `mobile/eas.json`, replace `EXPO_PUBLIC_API_URL` in the `preview` profile
   with the deployed API URL (for example the Render URL above). It must be
   HTTPS: a release build cannot reach a phone-local `127.0.0.1` and Android
   blocks cleartext HTTP.
2. Build:
   ```cmd
   cd mobile
   npm install
   npx eas-cli@latest login
   npx eas-cli@latest init
   npx eas-cli@latest build -p android --profile preview
   ```
   `preview` produces a downloadable **APK**; `production` builds an **AAB** for
   the Play Store. Install the APK with `adb install icare.apk` or by copying it
   to the phone.
3. Remote push notifications also need Firebase (FCM) credentials uploaded with
   `npx eas-cli credentials` (create a Firebase Android app for
   `ph.school.icare`). Without them the APK still works; the in-app **Updates**
   screen shows everything and only lock-screen alerts are skipped.

To build locally instead of in the cloud:
```cmd
cd mobile
npx expo prebuild -p android
cd android
gradlew assembleRelease
```
The APK is written to `android/app/build/outputs/apk/release/`.

> A release APK must point at a public HTTPS API. Set `EXPO_PUBLIC_API_URL`
> before building; the default falls back to the development computer.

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

```cmd
REM Backend (from backend/ with .venv active)
.venv\Scripts\python.exe manage.py check
.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.venv\Scripts\python.exe manage.py test
.venv\Scripts\python.exe manage.py check_orphan_media

REM Web (from web/)
npx vite build

REM Mobile (from mobile/)
node_modules\.bin\eslint.cmd .
npx expo export --platform web
```

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `ModuleNotFoundError: No module named 'django'` | Activate `backend\.venv` (`.venv\Scripts\activate.bat`) or invoke `.venv\Scripts\python.exe` directly. |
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
