# Module 2 — Finance Data Diagnostic (Read-Only)

**Date:** 2026-12-22  
**Mode:** Strictly read-only (no database records or source files modified)

---

## 1. Database File Path
- **Exact path:** `C:\Users\Yoga\OneDrive\Desktop\TravelSphere Ops\database\travelspere.db` (exists: `True`)
- Configured in `database/db_connection.py::DB_PATH` (and `.env.example`).

---

## 2. Relevant Table Row Counts
| Table | Row Count |
| :--- | ---: |
| `branches` | 5 |
| `franchises` | 3 |
| `performance_records` | 20 |
| `finance_expenses` | 0 |
| `finance_recommendations` | 0 |
| `finance_activity_log` | 0 |
| `bookings` | 5 |
| `tasks` | 4 |
| `users` | 6 |
| `registration_requests` | 2 |

---

## 3. Date Coverage
| Table.Column | Min Date | Max Date | Rows in `2026-12-01` to `2026-12-22` |
| :--- | :--- | :--- | ---: |
| `performance_records.record_date` | `2026-11-15` | `2026-11-18` | **0** |
| `finance_expenses.expense_date` | `None` | `None` | **0** |
| `bookings.travel_date` | `2026-11-28` | `2026-12-20` | 4 |
| `finance_recommendations.created_at` | `None` | `None` | **0** |
| `finance_activity_log.created_at` | `None` | `None` | **0** |

---

## 4. Branch & Franchise Financial Data

### `branches` ↔ `franchises`
- Branch `1` (`Mumbai`) → Franchise `1` (`West Coast Tourism Holdings`)
- Branch `2` (`Pune`) → Franchise `1` (`West Coast Tourism Holdings`)
- Branch `3` (`Hyderabad`) → Franchise `2` (`Deccan Travel Enterprises`)
- Branch `4` (`Nagpur`) → Franchise `3` (`Central India Tourism Group`)
- Branch `5` (`Bengaluru`) → Franchise `2` (`Deccan Travel Enterprises`)

### `performance_records` by Branch (`2026-11-15` to `2026-11-18`)
| Branch ID | Branch | Rows | Revenue (INR) | Target (INR) | Bookings | Cancellations |
| :---: | :--- | ---: | ---: | ---: | ---: | ---: |
| 1 | Mumbai | 4 | 1,670,000 | 1,600,000 | 775 | 43 |
| 2 | Pune | 4 | 1,400,000 | 1,600,000 | 655 | 34 |
| 3 | Hyderabad | 4 | 1,550,000 | 1,600,000 | 710 | 54 |
| 4 | Nagpur | 4 | 940,000 | 1,400,000 | 410 | 69 |
| 5 | Bengaluru | 4 | 1,850,000 | 1,680,000 | 605 | 26 |

### `finance_expenses` by Branch
- **0 rows** across all 5 branches (`amount = 0`).

### `bookings` by Branch
- Mumbai (Branch `1`): 4 rows, total ₹330,000
- Hyderabad (Branch `3`): 1 row, total ₹64,000
- Pune, Nagpur, Bengaluru: 0 rows

---

## 5. Finance API Query Analysis
- `backend/routes_finance.py` and `backend/numerical_verifier.py` filter financial performance on `performance_records.record_date` and expenses on `finance_expenses.expense_date` (they do **not** query `bookings.travel_date`).
- Branch ID (`1–5`) and Franchise ID (`1–3`) mappings match cleanly between SQLite and the Finance API.

---

## 6. Executive Dashboard Data Source Analysis
- **`frontend/src/pages/dashboard/SuperAdminDashboard.jsx`** (lines 35–41) uses a **hardcoded static demo array** `BRANCH_DATA` — it is **not** database-backed:
  - Revenue: 500k + 450k + 420k + 380k + 250k = **₹20,00,000 (₹20 lakh)**
  - Bookings: 160 + 210 + 190 + 175 + 110 = **845**
  - Cancellations: 7 + 12 + 15 + 9 + 18 = 61 → 61 / 845 = **7.2%**
- `DAILY_TRENDS` is also hardcoded for `15 Nov`–`18 Nov`.

---

## 7. Root Cause
Finance & Branch Performance shows *"No performance records for this period"* for `01-12-2026` to `22-12-2026` because:
1. **Date range mismatch:** All 20 `performance_records` rows in `database/travelspere.db` are dated **`2026-11-15` to `2026-11-18`**. Zero rows exist in December 2026.
2. **Empty secondary finance tables:** `finance_expenses`, `finance_recommendations`, and `finance_activity_log` each contain **0 rows**.
3. **Executive Dashboard mismatch:** The Executive Dashboard displays static hardcoded mock figures (`BRANCH_DATA`) rather than querying the live Finance API.

---

## 8. Recommended Fix (Not Implemented)
1. **Immediate verification:** Select **`2026-11-15` to `2026-11-18`** in the Finance & Branch Performance date filter to see the real seeded SQLite records for all permitted branches, Mumbai, Franchise Owner, and Super Admin views.
2. **Optional seed enhancement:** If December 2026 demo data is desired, update the dev-only seed script (`database/seed_data.py`) to include `performance_records` and `finance_expenses` for the current month.
3. **Dashboard alignment:** Replace hardcoded `BRANCH_DATA` / `DAILY_TRENDS` in `SuperAdminDashboard.jsx` with live `/api/v1/finance/branches` and `/api/v1/finance/trends` API calls.
