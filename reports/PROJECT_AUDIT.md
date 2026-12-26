# TravelSphere Ops — Rapid Architecture & Security Audit

**Branch:** `feature/module-2-finance-agent`  
**Audit Date:** 2026-12-22  
**Scope:** Rapid architecture, security, and implementation audit across backend, frontend, database, AI assistant, and tests.

---

## 1. Repository & Branch Overview

Current branch `feature/module-2-finance-agent` is 1 commit ahead of `origin/main` (`fd72003 feat: complete module 2 finance and branch performance agent`), adding/updating 28 files (+3,246 / -915 lines) primarily implementing Module 2 (`backend/routes_finance.py`, `backend/finance_agent.py`, `frontend/src/api/financeApi.js`, Finance UI components, and `test_finance_api.py`).

- **Backend:** FastAPI + Uvicorn + SQLite3 (`database/travelspere.db`), PyJWT, Bcrypt, `python-dotenv`, `requests`.
- **Frontend:** React 18 + Vite + Tailwind CSS + Recharts + Axios (`VITE_API_URL` defaulting to `/api/v1`).
- **Legacy/Secondary:** Streamlit `app.py` and `agents/performance_agent.py`.

---

## 2. Findings by Category

### Implemented and Verified
- **Four-role authentication & login** (`backend/routes_auth.py`): Public registration blocks `Super Admin` and `Staff`, validates invitation codes for `Branch Manager`, enforces password complexity, hashes with `bcrypt`, and issues signed JWTs (`HS256`).
- **Workforce tasks & bookings scoping** (`backend/routes_data.py`): `query_scoped_tasks` and `query_scoped_bookings` enforce 4-level RBAC (`Super Admin`, `Franchise Owner`, `Branch Manager`, `Staff`) with `403` on cross-branch/cross-franchise queries.
- **Module 2 Finance Agent & endpoints** (`backend/routes_finance.py`, `backend/finance_agent.py`): Parameterized SQL aggregates, date range validation, branch/franchise scoping via `_finance_scope`, Gemini integration with rule-based fallback, recommendation lifecycle.
- **Baseline backend direct test** (`test_api_direct.py`): Passes 100% when run directly against Python functions.

### Implemented but Not Fully Verified
- **`test_finance_api.py`**: Comprehensive Finance API test suite exists (601 lines) using `starlette.testclient.TestClient`, but **cannot execute** in this environment because `httpx` is not installed.
- **`frontend/test_runner.mjs`**: Exists in `frontend/`; frontend unit/capability tests and `npm run build` have not yet been verified against hardened backend.

### Partially Implemented
- **Central AI Assistant** (`backend/routes_data.py::assistant_chat`): Routes finance questions to `backend/finance_agent.py::answer_finance_question`, **but** non-finance responses contain hardcoded demo strings:
  - Super Admin: hardcoded `5 regional hubs` and `Bengaluru (112.5% target achievement)`.
  - Franchise Owner: hardcoded `Principal Vennela Eddum`, `West Coast Tourism Holdings`, `104.2%` / `91.8%`, `3 pending operational tasks`, `license active through 2028`.
  - Branch Manager: hardcoded `Manager Utkarsh`, `Mumbai Branch`, `Coastal bus service reconfirmed`.
  - Staff: hardcoded `Sneha`, `Verify Visa Documents for Swiss Alps Tour`, `09:30 AM - 06:30 PM`.
- **Frontend API layer** (`frontend/src/api/authApi.js`): Silently falls back to mock data when backend calls fail or return errors on several admin/data functions.

### Missing
- Automated HTTP-level RBAC & security regression tests covering missing/invalid/expired JWTs, forged roles, and unauthorized admin/cross-scope access (now added in this phase).
- Login rate limiting and production database migration tooling (deferred beyond 6–7h sprint).
- Production deployment files (Dockerfile, CI workflow).

### Security Critical
1. **Super Admin Authentication Fallback (`backend/routes_admin.py` lines 10–22):** `get_current_user()` returns `{"role": "Super Admin", "userId": 1, "franchiseId": None, "branchId": None}` whenever `Authorization` header is missing, malformed, or invalid/expired.
2. **Unprotected Administrative Endpoints (`backend/routes_admin.py`):** **None** of the `/admin/*` endpoints (`/registrations`, `/approve`, `/reject`, `/users`, `/toggle-status`, `/users/create-staff`, `/franchises`) enforce `get_current_user()` or role checks. Any unauthenticated caller can approve/reject registrations, list all users, toggle account status, and create staff accounts.
3. **Client-Supplied Identity Trust (`backend/routes_admin.py`):** `approve_registration` and `reject_registration` trust client-supplied `payload.reviewed_by` instead of the authenticated user's identity.
4. **Unscoped Staff Provisioning (`backend/routes_admin.py::create_staff_user`):** Does not verify caller role or restrict `branchId` to the caller's authorized branch/franchise.
5. **Public Invitation Code Exposure (`backend/routes_auth.py::get_available_branches`):** `/auth/branches` returns active `invitation_codes` (`sampleInvitations`) without authentication.
6. **Unsafe Fallback IDs in AI Assistant (`backend/routes_data.py::assistant_chat`):** Uses `franchise_id or 1`, `branch_id or 1`, and `user_id or 4`, which could expose another tenant's/user's records if claims are missing.
7. **Duplicate Route Definition (`backend/routes_data.py` lines 32–45):** Dead `get_workforce_tasks` stub shadows the path before the real handler at line 113.
8. **Permissive CORS Configuration (`backend/server.py` lines 48–54):** `allow_origins=["*"]` combined with `allow_credentials=True`.

### Deployment Blockers
1. **Silent Database Initialization Failure (`backend/server.py::lifespan`):** Catches all exceptions during DB setup/migration and only prints a warning instead of failing fast.
2. **Ephemeral JWT Secret in Development (`backend/auth_utils.py`):** Generates a random `SECRET_KEY` per restart when `JWT_SECRET_KEY` is unset; correctly raises `RuntimeError` when `ENVIRONMENT` is `prod`/`production`.
3. **SQLite File Persistence:** Local `database/travelspere.db` (note typo in filename) is unsuitable for ephemeral hosting storage without a persistent volume or PostgreSQL migration.
4. **Missing `httpx` in `requirements.txt`:** Prevents `TestClient`-based test suites from running in clean environments.

---

## 3. Summary Assessments

1. **Overall Project Completion:** ~65–70% functional prototype; core RBAC, Finance Module 2, and UI scaffolding exist, but critical auth holes in `routes_admin.py` and hardcoded AI responses in `routes_data.py` prevent production readiness.
2. **Module-wise Implementation Status:**
   - Module 1 (Platform Foundation / Auth / Admin): Partial — auth login/register works, admin endpoints lacked auth enforcement (fixing in Stage 1).
   - Module 2 (Finance & Branch Performance): Substantially implemented on current branch (`routes_finance.py`, `finance_agent.py`, Finance UI).
   - Module 3 (Booking & Travel Resources): Partial — `/bookings` GET endpoint exists with scoping; full CRUD uses frontend mock data.
   - Module 4 (Workforce & Task Management): Partial — `/workforce/tasks` GET endpoint exists with scoping; UI uses mock data fallback.
   - Module 5 (Customer Engagement & Marketing): UI-only with mock data (`frontend/src/mock/`).
   - Module 6 (Franchise Intelligence & Orchestration): Partial — central AI assistant partially backed by DB, rest hardcoded/mocked.
3. **Critical Security Defects:** See items 1–8 above.
4. **Finance Module 2 Status:** Strongest backend module; scoped queries, parameterized SQL, date validation, and Gemini fallback exist. Requires `httpx` for full automated HTTP test execution.
5. **Deployment Readiness:** Not ready until CORS, DB startup fail-fast, admin auth enforcement, and persistent DB configuration are addressed.
6. **Recommended Implementation Sequence:**
   1. Fix critical backend auth/RBAC/CORS/DB-startup issues (this stage).
   2. Replace hardcoded AI Assistant replies in `routes_data.py` with live scoped DB queries (this stage).
   3. Add and run focused security test suite (this stage).
   4. Install `httpx` and verify `test_finance_api.py` + `frontend/test_runner.mjs` + `npm run build`.
   5. Defer full Postgres migration, rate limiting, and UI mock-data replacement until post-security hardening.
