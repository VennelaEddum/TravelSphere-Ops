const CATEGORY_COLORS = ['#0d9488', '#3b82f6', '#8b5cf6', '#f59e0b', '#10b981', '#f43f5e', '#64748b'];

export const aggregateExpenseCategories = (expenses = []) => {
  const totals = new Map();
  expenses.forEach((expense) => {
    const category = expense.category || 'Uncategorized';
    totals.set(category, (totals.get(category) || 0) + Number(expense.amount || 0));
  });
  return [...totals.entries()]
    .map(([name, amount], index) => ({ name, amount, fill: CATEGORY_COLORS[index % CATEGORY_COLORS.length] }))
    .sort((left, right) => right.amount - left.amount);
};

export const getTargetAchievement = (revenue, target) => {
  const numericTarget = Number(target || 0);
  return numericTarget > 0 ? (Number(revenue || 0) / numericTarget) * 100 : null;
};

/**
 * Sanitize a date input value before it is sent to the finance API.
 * `<input type="date">` only guarantees the YYYY-MM-DD shape — a manually
 * typed year segment can still produce absurd-but-well-formed values such as
 * "0002-11-18" or "0202-11-18", which the backend rejects with HTTP 422.
 * Returns the value only when it is a strict, real calendar date with a
 * plausible year; otherwise returns '' so the param is omitted entirely.
 */
export const toApiDateParam = (value) => {
  if (typeof value !== 'string') return '';
  const match = value.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (!match) return '';
  const year = Number(match[1]);
  if (year < 1900 || year > 2200) return '';
  const date = new Date(year, Number(match[2]) - 1, Number(match[3]));
  const isRealDate =
    date.getFullYear() === year &&
    date.getMonth() === Number(match[2]) - 1 &&
    date.getDate() === Number(match[3]);
  return isRealDate ? value : '';
};

/**
 * Build the query/body params sent to the finance API. IDs are only included
 * when set, and are always transmitted as numbers so the backend scope checks
 * receive the exact values the user selected. Dates pass through
 * toApiDateParam so malformed values never reach the backend.
 */
export const buildFinanceQueryParams = ({ branchId = '', franchiseId = '', startDate = '', endDate = '', category = '' } = {}) => ({
  ...(branchId ? { branch_id: Number(branchId) } : {}),
  ...(franchiseId ? { franchise_id: Number(franchiseId) } : {}),
  ...(toApiDateParam(startDate) ? { start_date: startDate } : {}),
  ...(toApiDateParam(endDate) ? { end_date: endDate } : {}),
  ...(category ? { category } : {}),
});

/** Unique franchise options derived from role-scoped branch records. */
export const deriveFranchiseOptions = (branches = []) =>
  [...new Map(branches.map((branch) => [String(branch.franchise_id), branch.franchise_name])).entries()]
    .filter(([id, name]) => id && id !== 'null' && name)
    .map(([id, name]) => ({ id, name }));

/** Branch options narrowed to the selected franchise (all when unset). */
export const filterBranchesByFranchise = (branches = [], franchiseId = '') =>
  branches.filter((branch) => !franchiseId || String(branch.franchise_id) === String(franchiseId));

/**
 * Financial What-If Simulator (hypothetical only — never persisted).
 * Returns nulls for metrics that cannot be computed from the inputs so the UI
 * can show "—" instead of fabricating figures. A blank expenses input yields
 * net_after_expenses: null rather than assuming zero-cost profit.
 */
export const simulateFinancialScenario = ({ revenue, target, expenses } = {}) => {
  const rev = revenue === '' || revenue == null ? NaN : Number(revenue);
  const tgt = target === '' || target == null ? NaN : Number(target);
  const exp = expenses === '' || expenses == null ? null : Number(expenses);

  const hasRevenue = Number.isFinite(rev) && rev >= 0;
  const hasTarget = Number.isFinite(tgt) && tgt > 0;
  const hasExpenses = exp !== null && Number.isFinite(exp) && exp >= 0;

  return {
    revenue: hasRevenue ? rev : null,
    target: hasTarget ? tgt : null,
    expenses: hasExpenses ? exp : null,
    targetAchievementPercent: hasRevenue && hasTarget ? (rev / tgt) * 100 : null,
    // Positive = remaining gap, negative = surplus above target.
    targetGap: hasRevenue && hasTarget ? tgt - rev : null,
    netAfterExpenses: hasRevenue && hasExpenses ? rev - exp : null,
  };
};

/**
 * Chart rows for the What-If Simulator. Null means "no data" — the chart must
 * not render a bar or a ₹0 tooltip for missing inputs/records.
 * `expensesUnverifiable` marks actual expense evidence as missing so the
 * Expenses and Net bars stay empty instead of showing a fabricated zero.
 */
export const buildSimulatorChartData = ({ summary, simulated, actualNet = null, expensesUnverifiable = false } = {}) => {
  // summary/simulated may be null while the dashboard request is in flight —
  // treat null the same as missing fields, never as zero.
  const s = summary || {};
  const sim = simulated || {};
  return [
    { metric: 'Revenue', actual: s.revenue ?? null, simulated: sim.revenue ?? null },
    { metric: 'Target', actual: s.target ?? null, simulated: sim.target ?? null },
    {
      metric: 'Expenses',
      actual: expensesUnverifiable ? null : (s.expenses ?? null),
      simulated: sim.expenses ?? null,
    },
    {
      metric: 'Net after expenses',
      actual: expensesUnverifiable ? null : actualNet,
      simulated: sim.netAfterExpenses ?? null,
    },
  ];
};

/**
 * Human-readable description of the active finance filter scope, used to label
 * the What-If Simulator's "Actual" comparison so it is always clear which
 * period and branch/franchise scope the recorded figures cover.
 */
export const describeFinanceScope = ({ startDate = '', endDate = '', branchId = '', franchiseId = '', branches } = {}) => {
  const branchList = branches || [];
  const parts = [];
  if (startDate && endDate) parts.push(`${startDate} → ${endDate}`);
  else if (startDate) parts.push(`from ${startDate}`);
  else if (endDate) parts.push(`until ${endDate}`);
  else parts.push('all dates');

  const branch = branchList.find((b) => String(b.branch_id) === String(branchId));
  const franchise = branchList.find((b) => String(b.franchise_id) === String(franchiseId));
  if (branchId) parts.push(branch ? branch.branch_name : `branch #${branchId}`);
  if (franchiseId) parts.push(franchise ? franchise.franchise_name : `franchise #${franchiseId}`);
  if (!branchId && !franchiseId) parts.push('all permitted branches');
  return parts.join(' · ');
};

const EXPENSE_EVIDENCE_UNVERIFIABLE = ['UNVERIFIABLE', 'NO_RECORDED_EXPENSES'];

/** Net-after-expenses CSV cell: never emits a fabricated profit figure. */
export const financeNetCsvCell = (branch) =>
  branch.net_after_expenses == null || EXPENSE_EVIDENCE_UNVERIFIABLE.includes(branch.expense_evidence_status)
    ? 'UNVERIFIABLE'
    : branch.net_after_expenses;

/** Finance report CSV headers and rows for the Reports & Analytics export. */
export const getFinanceReportCsv = (branches = []) => ({
  headers: ['Branch', 'Revenue (INR)', 'Recorded Expenses (INR)', 'Net After Recorded Expenses (INR)', 'Expense Evidence Status', 'Target (INR)', 'Target Achievement (%)'],
  rows: branches.map((branch) => [
    branch.branch_name,
    branch.revenue,
    branch.expenses,
    financeNetCsvCell(branch),
    branch.expense_evidence_status || 'UNVERIFIABLE',
    branch.target,
    branch.target_achievement_percent ?? '',
  ]),
});

export const getReportDateRange = (preset, today = new Date()) => {
  const end = new Date(today.getFullYear(), today.getMonth(), today.getDate());
  const start = new Date(end);
  if (preset === 'Last 7 Days') start.setDate(start.getDate() - 6);
  else if (preset === 'Last 30 Days') start.setDate(start.getDate() - 29);
  else if (preset === 'Current Quarter') start.setMonth(Math.floor(start.getMonth() / 3) * 3, 1);
  else if (preset === 'Year to Date') start.setMonth(0, 1);
  else start.setDate(1);

  const toDateInput = (value) => {
    const local = new Date(value.getTime() - value.getTimezoneOffset() * 60000);
    return local.toISOString().slice(0, 10);
  };
  return { startDate: toDateInput(start), endDate: toDateInput(end) };
};
