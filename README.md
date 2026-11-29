# iCare — School Anonymous and Confidential Reporting and Management System

Mini-capstone project. Students report bullying, harassment, safety and welfare
concerns from a phone; school personnel and administrators triage them from a web
dashboard. Three separate projects share one API and one database.

## What the system does

A student verifies their identity against the school's Student Information
System (SIS), creates an iCare account, and submits a concern — **anonymous** or
**confidential** — with a description and optional photo evidence. The report
gets a tracking code, a status (`pending` → `in progress` → `resolved`) and a
conversation thread. Staff pick the report up in the dashboard, assign it to a
case handler, change its status, reply, and leave internal notes the student
never sees. Every action is written to an audit log.

| Role | Uses | Can |
|---|---|---|
| **Student** | `mobile/` | Register, submit anonymous or confidential reports, follow status, chat with staff, read notifications |
| **Personnel** | `web/` | See assigned and unassigned reports, reply, change status, write internal notes |
| **Administrator** | `web/` | Everything personnel can, plus assignment, people, categories, grace-period settings and the audit log |

Rules the backend enforces (the apps only display them):

- **Anonymous** — the report is stored with no link to the student at all.
  **Confidential** — the student is recorded for follow-up, but their identity is
  never included in any staff payload. Both look the same on the dashboard.
- **SIS verification** — only students whose enrollment status is `active` can
  register. The SIS is simulated in `backend/sis/` so the project runs offline.
- **Grace period** — after graduating, dropping or being expelled a student keeps
  access for a configurable number of days (30 graduated, 7 dropped/expelled by
  default). Sign-in is then refused, but no data is deleted.
- **Tracking code** — a short human-readable code for a report, resolvable only
  by the student who owns it.

## How the pieces fit together

```
mobile/ (Expo app, students)   ─┐
                                ├─ HTTP + JSON + JWT ─→ backend/ (Django REST) ─→ db.sqlite3
web/ (React dashboard, staff)  ─┘                              │
                                                               └─ media/ (photo evidence)
```

Both frontends talk only to `backend/`; neither touches the database directly.
Auth is JWT: a short-lived access token plus a rotating refresh token.

Stack: Django 6 + Django REST Framework + SimpleJWT · React 19 + Vite ·
React Native 0.88 on Expo SDK 58 (Android, with a browser build for quick UI
checks). Development uses SQLite; PostgreSQL is a configuration change.

| Path | What lives there |
|---|---|
| `backend/config/` | settings, root URLs, health check |
| `backend/accounts/` | user model, JWT auth, SIS registration, grace periods, people and settings admin |
| `backend/reports/` | reports, messages, categories, attachments, staff endpoints, statistics |
| `backend/audit/` | audit trail |
| `backend/sis/` | simulated Student Information System |
| `backend/requirements.txt` | pinned Python dependencies |
| `web/src/api/`, `web/src/auth/` | fetch wrapper and session context |
| `web/src/pages/`, `web/src/components/` | screens and shared UI |
| `web/src/styles/` | design tokens and layout CSS |
| `mobile/src/app/` | Expo Router screens — one file is one route |
| `mobile/src/lib/` | API client, session storage, formatting |
| `mobile/src/theme/`, `mobile/src/components/` | design tokens and shared UI |
| `mobile/assets/brand/`, `web/src/assets/brand/` | the logo and background artwork each app uses |

New to the codebase? Read these four files in order: `backend/config/settings.py`
(what is configured), `backend/reports/models.py` (the data everything is built
on), `web/src/App.jsx` (which dashboard page goes where), and
`mobile/src/app/_layout.jsx` (session handling and route guards).

## Contents

- [What the system does](#what-the-system-does) · [How the pieces fit together](#how-the-pieces-fit-together)
- [Prerequisites](#prerequisites) · [Cloning](#cloning) · [Fast path](#fast-path)
- [1. Backend](#1-backend) · [2. Web dashboard](#2-web-dashboard) · [3. Mobile app](#3-mobile-app)
- [Accounts and signing in](#accounts-and-signing-in) · [Demo credentials](#demo-credentials-development-only)
- [Auth endpoints](#auth-endpoints) · [Report endpoints](#report-endpoints) · [Dashboard and administration endpoints](#dashboard-and-administration-endpoints)
- [Demo credentials](#demo-credentials-development-only) · [Environment variables](#environment-variables)
- [Troubleshooting](#troubleshooting) · [Notes](#notes) · [Working together (Git)](#working-together-git)

## Prerequisites

Python 3.12+ (tested on 3.14), Node 20+ (tested on 24), npm, and the **Expo Go**
app on your Android phone for mobile testing.

## Cloning

```bash
git clone <repository-url> iCare
cd iCare
```

Nothing is generated at clone time except dependencies, the database and each
developer's own `backend/.env`. That file holds local secrets and is never
committed, so copy the example first (step 1) — the app falls back to safe
development defaults, but every developer should have their own file.

## Fast path

Three terminals, in this order. The seed command only works after `migrate`, and
both frontends need the API running.

```bash
# Terminal 1 — API on http://127.0.0.1:8000
cd backend
python -m venv .venv                                      # first time only
source .venv/Scripts/activate                             # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                                      # first time only
python manage.py migrate
python manage.py seed_dummy_sis --with-admin --with-staff
python manage.py runserver 127.0.0.1:8000

# Terminal 2 — staff dashboard on http://127.0.0.1:5173
cd web
npm install
npm run dev

# Terminal 3 — student app: scan the QR code in Expo Go, or press w for the browser
cd mobile
npm install
npx expo start
```

If something fails, see [Troubleshooting](#troubleshooting); the sections below
explain each step in detail.

## 1. Backend

```bash
cd backend
python -m venv .venv                 # first time only
source .venv/Scripts/activate        # Windows Git Bash / PowerShell
pip install -r requirements.txt
cp .env.example .env                 # first time only; .env is git-ignored
# Put a fresh value in DJANGO_SECRET_KEY:
python -c "import secrets;print(secrets.token_urlsafe(50))"
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver 127.0.0.1:8000

# Demo data: simulated SIS students + a demo administrator and personnel
python manage.py seed_dummy_sis --with-admin --with-staff

# Daily access/expiry job (cron or Windows Task Scheduler; safe to re-run)
python manage.py sync_student_access --dry-run
```

API health check: <http://127.0.0.1:8000/api/health/> · Admin: <http://127.0.0.1:8000/admin/>

One-liner without activating the venv:

```bash
cd backend && ./.venv/Scripts/python.exe manage.py runserver 127.0.0.1:8000
```

`backend/requirements.txt` pins every Python dependency (Django, Django REST
Framework, SimpleJWT, CORS headers, django-filter, python-dotenv, Pillow), so
everyone runs the same versions. Always install with `pip install -r
requirements.txt`; when you add a package, pin its version there and commit it.

After pulling a change that touches `backend/*/models.py`, run
`python manage.py migrate` again before starting the server.

## 2. Web dashboard

```bash
cd web
npm install
npm run dev
```

Open <http://127.0.0.1:5173> (or go straight to
<http://127.0.0.1:5173/login>) and sign in as `admin` / `iCareAdmin@2026` (full
dashboard) or `personnel` / `Staff@2026` (dashboard and reports only). This is a
staff-only app with no sign-up page: accounts are created by an administrator in
**People**, and the mobile app's student login is separate — see
[Accounts and signing in](#accounts-and-signing-in).
Production build: `npm run build`.

Sign-in is real JWT auth against the same Django API the phone uses — there is no
seeded report or statistics data, so the dashboard starts empty until a student
submits something through the app.

| Page | What it does |
|---|---|
| Dashboard | Totals, open/resolved, reports by status, type and category, recent activity |
| Reports | Search and filter by status, category, type and assignment; paginated |
| Report detail | Description and evidence, reporter payload, status history, status change, assignment (admin), conversation with internal notes |
| People | Personnel accounts (create/disable) and the student access monitor (active, grace, expired, disabled) |
| Categories | Add, hide or delete report categories |
| Audit log | Every login, view, export and change, with actor, target and IP |
| Settings | Grace days per enrollment status and access-expiration reminder days |

## 3. Mobile app

```bash
cd mobile
npm install
npx expo start
```

Scan the QR code with Expo Go on the phone (same Wi-Fi). The app starts on the
splash, then **Welcome Back!**; students register there with **Register** before
they can log in (steps in [Accounts and signing in](#accounts-and-signing-in)).
Staff do not use this app. Screens live in
`mobile/src/app/` (Expo Router — each file is a route):

| Route | Screen |
|---|---|
| `index.jsx` | Splash with the pale logo |
| `(auth)/login.jsx` | Student log in |
| `(auth)/verify.jsx` | SIS verification (student ID + SIS password) |
| `(auth)/create-account.jsx` | Choose the iCare username and password |
| `(tabs)/home.jsx` | Greeting, submit a concern, recent reports |
| `submit.jsx` | Step 1 type and category, step 2 description and evidence |
| `(tabs)/my-reports.jsx` | All / In Progress / Resolved |
| `reports/[id].jsx` | Report detail and conversation |
| `(tabs)/messages.jsx` | Updates across the student's reports |
| `(tabs)/profile.jsx` | Account details and access status |

For a quick UI check on the computer, `npx expo start --web` serves the same app
at <http://127.0.0.1:8081> (tokens then live in browser localStorage instead of
the phone keystore; `expo-secure-store` has no browser implementation).

The API base URL is taken from the Expo dev-server host, so a phone on the same
Wi-Fi reaches Django without configuration. Override it with
`EXPO_PUBLIC_API_URL` in `mobile/.env` (see `mobile/.env.example`) when using a
tunnel or an emulator alias. For a physical phone, start Django with
`runserver 0.0.0.0:8000` and add your computer's LAN IP to `ALLOWED_HOSTS` in
`backend/.env`.

## Auth endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/auth/sis/verify/` | Student ID + SIS password → 15-minute registration ticket |
| POST | `/api/auth/register/` | Ticket + username/password → iCare account + tokens |
| POST | `/api/auth/login/` | iCare username/password → tokens (refused once the grace period ends) |
| POST | `/api/auth/refresh/` | Rotate the access token |
| POST | `/api/auth/logout/` | Blacklist the refresh token |
| GET | `/api/auth/me/` | Own profile, role and access state |
| POST | `/api/auth/change-password/` | Change the iCare password |

## Report endpoints

| Surface | Endpoint | Purpose |
|---|---|---|
| Student | `GET/POST /api/reports/` | Own reports (filters: `status`, `category`, `search`) / submit with attachments |
| Student | `GET /api/reports/<id>/` | Own report detail |
| Student | `GET /api/reports/track/<code>/` | Resolve a tracking code (own reports only) |
| Student | `GET/POST /api/reports/<id>/messages/` | Conversation; internal notes are never returned |
| Staff | `GET /api/reports/staff/` | Scoped list (`assigned=me` or `unassigned`) |
| Staff | `GET /api/reports/staff/<id>/` | Detail, reporter payload, status history |
| Staff | `POST /api/reports/staff/<id>/status/` | Status change (assigned personnel or admin) |
| Staff | `POST /api/reports/staff/<id>/assign/` | Assign to personnel (administrator only) |
| Staff | `GET/POST /api/reports/staff/<id>/messages/` | Reply, or internal note with `is_internal: true` |
| Staff | `GET /api/reports/staff/<id>/history/` | Status trail |
| Both | `GET /api/reports/categories/` | Active report categories |
| Both | `GET /api/reports/attachments/<id>/` | Download evidence (permission-checked) |

## Dashboard and administration endpoints

| Endpoint | Who | Purpose |
|---|---|---|
| `GET /api/reports/stats/` | personnel, admin | Dashboard counts, scoped to the caller's reports |
| `GET/POST /api/reports/staff/categories/` | admin | List all categories / add one |
| `PATCH/DELETE /api/reports/staff/categories/<id>/` | admin | Rename or hide, delete (in-use categories are hidden instead) |
| `GET /api/manage/users/` | admin | Personnel and admin accounts (filters: `role`, `search`, `is_active`) |
| `POST /api/manage/users/` | admin | Create a personnel or admin account (students cannot be created here) |
| `PATCH /api/manage/users/<id>/` | admin | Change role, details or enable/disable sign-in |
| `GET /api/manage/students/` | admin | Student access monitor (filters: `access`, `search`) |
| `GET /api/manage/personnel/` | admin | Lightweight list for the assignment dropdown |
| `GET/PATCH /api/manage/settings/` | admin | Grace days per status and access-expiration reminder days |
| `GET /api/notifications/` | student | Own notifications (`?unread=1`), plus `POST …/<id>/read/` and `…/read-all/` |
| `GET /api/audit/` | admin | Audit trail (filters: `action`, `search`, paginated) |

## Accounts and signing in

Students and staff do **not** share a login page: they use two different apps,
and only students can register themselves. Both demo account types come from the
seed command, so run `python manage.py seed_dummy_sis --with-admin --with-staff`
once before trying either.

### Which login page?

| | Student | Staff / administrator |
|---|---|---|
| App | `mobile/` — Expo Go on the phone, or press `w` for the browser | `web/` — the browser dashboard |
| Login screen | **Welcome Back!**, the first screen after the splash (`mobile/src/app/(auth)/login.jsx`) | the `/login` route, <http://127.0.0.1:5173/login> (`web/src/pages/LoginPage.jsx`, headed **Staff sign in**) |
| Register | In the app: **Register** → Student Verification → Create Your Account | **No public sign-up.** An administrator creates staff accounts under **People** |
| Credentials | the iCare username chosen at registration + password | `admin` / `personnel` demo accounts, or accounts created in **People** |
| Password reset | no self-service reset yet | no self-service reset yet; `python manage.py changepassword <username>` |

Opening the dashboard while signed out — or any protected page such as
<http://127.0.0.1:5173/reports> — redirects to `/login`. Unknown paths also fall
back to the dashboard, which does the same, so the login page is always the way
in.

### Staff and administrators — web dashboard

1. Start the API and the dashboard as in the [fast path](#fast-path).
2. Open <http://127.0.0.1:5173>. The form is headed **Staff sign in**.
3. Use one of the demo accounts:

   | Username | Password | Role | Sees |
   |---|---|---|---|
   | `admin` | `iCareAdmin@2026` | Administrator | Dashboard, Reports, People, Categories, Audit log, Settings |
   | `personnel` | `Staff@2026` | School personnel | Dashboard and Reports only |

4. To add a real staff account: sign in as `admin` → **People** → **+ Add
   personnel**, then choose the role (personnel or administrator). A new account
   can sign in immediately; **Disable** on its row blocks sign-in without
   deleting anything.

`manage.py createsuperuser` only creates a Django admin login for
<http://127.0.0.1:8000/admin/> — it does **not** grant dashboard rights, because
the default role of a new account is `student`. Create dashboard accounts from
**People**, or re-run `seed_dummy_sis --with-admin` to restore the `admin`
account above.

### Students — mobile app

Registration is a one-time, two-stage flow. Afterwards the student signs in with
the iCare username they chose — not their student ID.

1. Start the mobile app and open it in Expo Go, or press `w` for the browser.
2. On **Welcome Back!** tap **Register** at the bottom of the screen.
3. **Student Verification** — enter a student ID and that student's *school*
   password, then tap **Verify Student**. Use an active record, for example
   `2023-00101` with `Sis@2026` (Ana Reyes); `2023-00102` and `2023-00103` work
   too. Graduated, dropped and expelled records are rejected on purpose.
4. **Create Your Account** — choose a username, a password of at least 8
   characters, and confirm it. The app signs you in straight away.
5. On later visits, sign in on **Welcome Back!** with that username and password.

The student ID is used only at verification: the school record and the iCare
account are separate, and one student ID can be registered once. To try
registration again, use another active ID (`2023-00102`, `2023-00103`). If a
demo student's school password stops working, restore it with
`python manage.py seed_dummy_sis --reset-passwords`; that resets SIS passwords
only and leaves registered iCare accounts alone.

### Why a student cannot sign in to the dashboard

Both apps call the same `/api/auth/login/`, but the dashboard is for staff: a
student account has no staff navigation or data, and every staff endpoint checks
the role and returns `403` for it. Likewise, staff accounts never appear in the
mobile app.

## Demo credentials (development only)

`python manage.py seed_dummy_sis --with-admin --with-staff` prints the full
table, including each student's current access date and any registered iCare
account. In short:

| Who | Credentials |
|---|---|
| Every simulated SIS student | SIS password `Sis@2026` (student IDs below) |
| Registrable students (Active only) | `2023-00101` Ana Reyes · `2023-00102` Mark Villanueva · `2023-00103` Grace Lim |
| Django admin (superuser) | `admin` / `iCareAdmin@2026` |
| School personnel (dashboard) | `personnel` / `Staff@2026` |

Enrollment cases for testing the grace rules: `2022-00205` graduated 10 days ago
(in grace), `2022-00206` graduated 45 days ago (already expired), `2024-00310`
dropped 3 days ago, `2024-00311` expelled 20 days ago, `2021-00401` other
termination today. Only Active students can register, so the non-active records
exist to prove the block and to test login/expiry behaviour.

SIS passwords are hashed, so they cannot be read back from the admin — this
command is the only place they appear in clear text.

## Environment variables

Each app reads its own file. All of them are git-ignored, and each has a
committed `.example` to copy:

| File | Variable | Meaning |
|---|---|---|
| `backend/.env` | `DJANGO_SECRET_KEY` | Signing key. Has an insecure development fallback; required to be real when `DJANGO_DEBUG=False` |
| | `DJANGO_DEBUG` | `True` in development |
| | `DJANGO_ALLOWED_HOSTS` | `127.0.0.1,localhost` — add your computer's LAN IP for a phone |
| | `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS` | Which dev-server origins may call the API (5173 dashboard, 8081 Expo web) |
| | `POSTGRES_DB` + user/password/host/port | Empty means SQLite |
| `web/.env` | `VITE_API_URL` | API address, default `http://127.0.0.1:8000` |
| `mobile/.env` | `EXPO_PUBLIC_API_URL` | API address; by default taken from the Expo dev-server host |

Only `VITE_*` and `EXPO_PUBLIC_*` values are readable by the browser or the app,
so never put a secret in those files.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `ModuleNotFoundError: No module named 'django'` | The virtualenv is not active — `source backend/.venv/Scripts/activate` |
| Dashboard says "Failed to fetch" or shows a CORS error | Django is not running, or the dashboard origin is missing from `CORS_ALLOWED_ORIGINS` in `backend/.env` |
| Phone can't reach the API | Start Django with `runserver 0.0.0.0:8000`, add your computer's LAN IP to `DJANGO_ALLOWED_HOSTS`, keep phone and laptop on the same Wi-Fi, and allow Python through the Windows firewall |
| Android emulator can't reach the API | `127.0.0.1` is the emulator itself — set `EXPO_PUBLIC_API_URL=http://10.0.2.2:8000` in `mobile/.env` |
| `Address already in use` | Another server is running. Use `runserver 127.0.0.1:8001`, `npm run dev -- --port 5174`, or `npx expo start --port 8082`, and point `VITE_API_URL` / `EXPO_PUBLIC_API_URL` at the new port |
| Phone rejects the demo login | Students sign in with the **iCare username** they chose at registration, not their student ID |
| A student cannot register | Only `active` enrollment records can register — use a `2023-001xx` record from the seed data |
| Login refused after graduating or dropping | The grace period expired by design. Check People → Student access, or re-run `seed_dummy_sis` |
| Dashboard is empty | Expected: no reports are seeded. Submit one from the app first |
| Starting over with a clean database | Delete `backend/db.sqlite3`, then `python manage.py migrate && python manage.py seed_dummy_sis --with-admin --with-staff` |
| Expo Go complains about the SDK version | `cd mobile && npm install`, then restart with `npx expo start -c` |
| Anything that works in the browser but fails on the phone | Almost always networking: see the LAN IP rows above |

## Notes

- Brand assets live with the apps that use them: `mobile/assets/brand/` and
  `web/src/assets/brand/`, holding `logo-pale.png`, `logo-purple.png`,
  `bg-splash.png` and `bg-app.png`. The mobile app also uses `bg-app-2.png`, the
  variation with the shallow top band for list and report-form screens. The root
  `logo/` and `bg/` folders they came
  from were removed, so the two apps are self-contained. App icons
  (`mobile/assets/icon.png`, `mobile/assets/adaptive-icon.png`,
  `web/public/favicon.png`) were generated from the same logo.
- Design tokens live in `web/src/styles/tokens.css` and
  `mobile/src/theme/tokens.js`; they are sampled from the supplied artwork.
- Two logos, two jobs: `logo-pale.png` is the **splash/start** mark only;
  `logo-purple.png` is used on every screen after it, and in the dashboard.
- Development uses SQLite; set `POSTGRES_DB` in `backend/.env` (and install
  `psycopg[binary]`) to switch to PostgreSQL.
- `.env`, `db.sqlite3`, `media/` and `node_modules/` are git-ignored.

## Working together (Git)

Everything needed to run the project is in the repository. Anything that is not
is either a per-developer file or generated output:

| Not committed | How each developer recreates it |
|---|---|
| `backend/.env` | `cp backend/.env.example backend/.env` |
| `backend/db.sqlite3` | `python manage.py migrate`, then `seed_dummy_sis --with-admin --with-staff` |
| `backend/media/` | created on the first evidence upload |
| `backend/.venv/` | `python -m venv .venv` + `pip install -r requirements.txt` |
| `web/node_modules/`, `mobile/node_modules/` | `npm install` in each folder |
| `web/dist/`, `mobile/dist/`, `mobile/.expo/` | build and dev-server output |

Day-to-day workflow:

```bash
git checkout -b feature/report-filters        # one branch per task
git add -A
git commit -m "Add a status filter to the reports table"
git pull --rebase origin main                 # replay your work on top of main
git push -u origin feature/report-filters     # then open a pull request
```

- Keep `main` runnable: pull before starting, push small commits, and open a
  pull request that a groupmate reviews before merging.
- Never commit `backend/.env`, the SQLite database or `node_modules/`; the
  ignores above already cover them.
- Likewise, `/api`-level changes should ship with a matching change in the
  frontend that consumes them, so nobody's checkout breaks mid-week.
- Line endings are normalised to LF by `.gitattributes`, so commits from Windows
  and macOS stay comparable.
- After a pull that changes a model or migration, run `python manage.py migrate`
  and restart the server; the API and both apps must run against the same schema.
- **Progress:** backend, web dashboard and mobile app are all implemented and
  build clean: `manage.py check` passes, the dashboard builds with `npm run build`,
  and `npx expo export --platform android` produces an Android bundle.
