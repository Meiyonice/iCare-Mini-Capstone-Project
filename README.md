# iCare — School Reporting and Case Management System

iCare lets students report bullying, harassment, safety, and welfare concerns from a mobile app, and lets school offices manage those cases from a web dashboard. Both frontends share one Django REST API and database.

```text
mobile/  (Expo app, students)  ─┐
                                ├─ HTTP + JSON + JWT ─→ backend/ (Django REST) ─→ db.sqlite3 / PostgreSQL
web/     (React dashboard)     ─┘                              └─ media/ (evidence + avatars)
```

| Role | App | Main abilities |
|---|---|---|
| **Student** | `mobile/` | Verify with SIS, submit anonymous or confidential reports with evidence, track progress, chat with the handling office, read notifications and announcements |
| **Department personnel** (`personnel`) | `web/` | Work reports routed to their office: reply, add internal notes, update status and priority (owner/admin only), invite or respond to office coordination |
| **Administrator** (`admin`) | `web/` | Everything personnel can do, plus user & student access management, tag-to-department routing, announcements, system settings, audit/security logs, exports, and system metrics |

## Documentation

- [`docs/SRS.md`](docs/SRS.md) — Software Requirements Specification aligned with the implemented system.
- [`docs/Process Flowchart.mmd`](docs/Process%20Flowchart.mmd) and [`docs/Process Flowchart.svg`](docs/Process%20Flowchart.svg) — End-to-end report, routing, coordination, and closure workflow.
- [`docs/Technical Audit Report.md`](docs/Technical%20Audit%20Report.md) — Audit remediation summary and verification results.
- [`docs/Remaining Issues and Recommendations.md`](docs/Remaining%20Issues%20and%20Recommendations.md) — Open items and physical device verification checklist.

## Core Routing & Privacy Rules

- **Departments** (`backend/accounts/departments.py`): `GAD` (Gender and Development Office), `GUIDANCE` (Guidance Office), `REGISTRAR` (Registrar's Office), `OSAS` (Office of Student Affairs and Services), and `DEANS` (Dean's Office).
- **Tag routing** (`backend/reports/catalog.py`): The first office of the first selected tag owns the case (`owning_department`); any other tagged offices join as active coordinating offices (read & reply access only).
- **Staff-involved reports**: If `staff_involved` is enabled or `personnel-concerns` is selected, the report routes **exclusively** to the **Dean's Office** (`DEANS`).
- **Coordination**: The owning office or an administrator can invite another office (`pending` → `accepted` or `declined`). Coordinating offices can read and reply, but never change status or priority.
- **Anonymous vs. Confidential**:
  - **Anonymous** reports withhold the student's identity and follow-up parent links from all staff, admins, filenames, notifications, and audit payloads. A follow-up to a confidential report cannot be anonymous.
  - **Confidential** reports show the student's name and Student ID only to the owning office and administrators (coordinating offices see *Confidential student*).
- **Evidence**: Up to **10 files** per report, **100 MB** max per file. Mobile supports images, video, and audio (PDFs are accepted by the API). JPEG/PNG/WebP images are re-encoded with Pillow to strip EXIF/GPS/ICC metadata.
- **Mobile session**: Tokens are held in memory only (`mobile/src/lib/session.js`). Leaving the app clears the session, except while a native picker, permission dialog, or fullscreen video player is active (`mobile/src/lib/nativeActivity.js`).

## Requirements

- **Python** 3.12+ (tested on 3.14)
- **Node.js + npm** 20+ (tested on 24.13)
- **Expo Go** (optional, for testing on a physical phone)
- **PostgreSQL** (optional, used only when `POSTGRES_DB` is set)

> **Windows PowerShell note:** Use `npm.cmd` and `npx.cmd` if PowerShell blocks `.ps1` scripts. Always activate `backend\.venv` before running `python manage.py`.

## Setup and Run

Run the backend first, then start the web dashboard and/or mobile app.

### 1. Backend API (`backend/`)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python manage.py migrate
python manage.py seed_dummy_sis
python manage.py seed_demo_reports   # optional demo accounts & reports
python manage.py runserver           # use 0.0.0.0:8000 if testing from a phone on LAN
```

### 2. Web Dashboard (`web/`)

```powershell
cd web
npm.cmd install
Copy-Item .env.example .env   # sets VITE_API_URL (default http://127.0.0.1:8000)
npm.cmd run dev               # http://127.0.0.1:5173
```

### 3. Mobile App (`mobile/`)

```powershell
cd mobile
npm.cmd install
Copy-Item .env.example .env   # optional; auto-detects LAN host in Expo Go
npx.cmd expo start
```

## Testing & Verification

```powershell
# Backend (from backend/ with .venv active)
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py test
.\.venv\Scripts\python.exe manage.py check_orphan_media   # read-only orphan scan

# Web (from web/)
npx.cmd vite build

# Mobile (from mobile/)
.\node_modules\.bin\eslint.cmd .
```

## Project Structure

```text
iCare/
├── backend/       # Django REST API (accounts, sis, reports, announcements, audit)
├── web/           # React + Vite staff & administrator dashboard
├── mobile/        # Expo (SDK 58) + Expo Router student app
└── docs/          # SRS, Process Flowchart (.mmd / .svg), audit & progress reports
```
