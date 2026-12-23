# TravelSphere Ops — Security Cleanup Report

**Branch:** `feature/module-2-finance-agent`  
**Date:** 2026-12-22

---

## 1. Credentials Removed or Isolated
- **`backend/routes_auth.py`**: Removed the hardcoded plaintext `DEMO_ACCOUNTS` dictionary and the fallback authentication block in `POST /auth/login`. Authentication now relies exclusively on bcrypt-hashed records stored in SQLite (`users` table).
- **`.env.example`**: Added `ALLOWED_ORIGINS` and `VITE_ENABLE_DEV_DEMO_FALLBACK=false` as safe configuration defaults.

---

## 2. Frontend Mock Fallbacks Corrected
- **`frontend/src/api/authApi.js`**: Added `rethrowAuthOrHttpError()` so HTTP `401`, `403`, and backend error responses are never swallowed or replaced with local mock data. Replaced silent `console.warn(...)` fallback paths in `fetchRegistrationRequests`, `fetchWorkforceTasks`, `fetchScopedBookings`, `sendAssistantChat`, `fetchAllUsers`, `toggleUserActive`, and `fetchFranchiseDirectory` with explicit error propagation.

---

## 3. AI Authorization Verification (`backend/routes_data.py`)
- `assistant_chat` requires a valid JWT (`get_auth_user`) and rejects missing/invalid tokens with `401`.
- Uses only authenticated JWT claims (`role`, `userId`, `franchiseId`, `branchId`); never trusts prompt-provided identity.
- Unsafe fallback IDs (`franchise_id or 1`, `branch_id or 1`, `user_id or 4`) were removed; missing scope claims return `403`.
- Hardcoded demo narratives were replaced with live parameterized SQLite queries (`is_demo=False`).

---

## 4. Test Execution Results
- **`python test_security_stage1.py`**: **PASSED** (28/28 checks).
- **`python test_finance_api.py`**: **PASSED** (19/19 tests in 0.443s after installing `httpx==0.29.0`).
- **`node frontend/test_runner.mjs`**: **PASSED** (72/72 tests, 0 failed).
- **`cd frontend && npm run build`**: **PASSED** (`dist/` built in 8.63s; note Vite chunk size warning for bundle > 500 kB).

---

## 5. Remaining Considerations
- `test_api_direct.py` calls `routes_admin.py` functions directly without `current_user` (written prior to Stage 1 auth enforcement); update it if you continue running direct Python calls outside FastAPI DI.
- `frontend/src/api/authApi.js` still retains `DEMO_ACCOUNTS` for UI quick-demo convenience during local development; remove before public production launch.
- Database uses local SQLite (`database/travelspere.db`). Plan a persistent volume or PostgreSQL migration before cloud deployment.
