# iCare — School Anonymous and Confidential Reporting and Management System

Mini-capstone project. Three separate projects in one repository:

| Folder | Stack | Who uses it |
|---|---|---|
| `backend/` | Python, Django 6, Django REST Framework, SimpleJWT | both frontends |
| `web/` | React 19 + Vite | school personnel and administrators |
| `mobile/` | React Native (Expo SDK 58) | students, Android |
| `mobile/assets/brand/`, `web/src/assets/brand/` | the supplied logo and background artwork, copied into each app | — |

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

## 2. Web dashboard

```bash
cd web
npm install
npm run dev
```

Open <http://127.0.0.1:5173> and sign in as `admin` / `iCareAdmin@2026` (full
dashboard) or `personnel` / `Staff@2026` (dashboard and reports only).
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

Scan the QR code with Expo Go on the phone (same Wi-Fi). Screens live in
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

## Demo credentials (development only)

`python manage.py seed_dummy_sis --with-admin` prints the full table, including
each student's current access date. In short:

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
- **Progress:** backend, web dashboard and mobile app are all implemented and
  build clean: `manage.py check` passes, the dashboard builds with `npm run build`,
  and `npx expo export --platform android` produces an Android bundle.
