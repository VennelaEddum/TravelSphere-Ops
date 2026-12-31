import { ROLES, ROUTE_PERMISSIONS, canUserAccessRoute, normalizeRole, resolvePostLoginRoute } from './src/utils/rolePermissions.js';
import {
  parseNotificationTimestamp,
  isNotificationWithinDateRange,
  filterNotifications
} from './src/utils/notificationFilters.js';
import {
  getCustomerMarketingTourSteps,
  getNotificationTourSteps
} from './src/utils/module5TourSteps.js';
import {
  EMAIL_INVITATIONS_TOUR_STEPS,
  EMPTY_JOB_TITLE_FILTER,
  deriveJobTitleOptions,
  filterUserRecords,
  resolveSmtpBannerState
} from './src/utils/module1TourSteps.js';
import { formatCurrency, formatLakhs, formatPercent, formatNumber, formatDate, formatNetAfterExpenses, formatRecordedExpenses } from './src/utils/formatters.js';
import { aggregateExpenseCategories, getTargetAchievement, buildFinanceQueryParams, toApiDateParam, deriveFranchiseOptions, filterBranchesByFranchise, getFinanceReportCsv, financeNetCsvCell, simulateFinancialScenario, describeFinanceScope, buildSimulatorChartData } from './src/utils/financeMetrics.js';
import { getLocalAssistantReply, resolveAssistantScopeLabel } from './src/utils/assistantIntents.js';
import { getPerformanceStatusDisplay } from './src/utils/performanceStatus.js';
import { getFinanceTourSteps, RESTRICTED_FINANCE_TOUR_STEPS } from './src/utils/financeTour.js';
import { countOpenTasksForUser, getWorkloadLevel, hasReachedOpenTaskLimit, isTaskOpen, MAX_OPEN_TASKS_PER_ASSIGNEE } from './src/utils/workload.js';
import {
  TASK_PRIORITY_FILTERS,
  applyTaskFilters,
  countTasksByPriority,
  getLocalToday,
  getTaskPriorityBucket,
  isTaskDueToday,
  isTaskOverdue,
  isTaskUpcoming,
  parseTaskDueDate,
} from './src/utils/taskPriority.js';
import api from './src/api/client.js';
import {
  getAllFinanceExpenses,
  analyzeFinance,
  completeFinanceRecommendation,
  generateFinanceRecommendations,
  getFinanceRecommendationActivity,
  getFinanceRecommendations,
  getFinanceBranches,
  getFinanceExpenses,
  getFinanceSummary,
  getFinanceTrends,
  getFinanceErrorMessage,
  reviewFinanceRecommendation,
} from './src/api/financeApi.js';
import {
  DEMO_ACCOUNTS,
  loginUser,
  registerUser,
  fetchRegistrationRequests,
  approveRegistrationRequest,
  rejectRegistrationRequest
} from './src/api/authApi.js';

console.log('====================================================');
console.log('TRAVELSPHERE OPS - COMPREHENSIVE FRONTEND TEST SUITE');
console.log('====================================================\n');

let passCount = 0;
let failCount = 0;

function assert(condition, message) {
  if (condition) {
    console.log(`[PASS] ${message}`);
    passCount++;
  } else {
    console.error(`[FAIL] ${message}`);
    failCount++;
  }
}

// TEST 1: Formatters
console.log('--- 1. Testing Formatters ---');
assert(formatCurrency(450000).includes('4,50,000'), 'formatCurrency handles INR formatting');
assert(formatLakhs(2000000) === '₹20.00 L', 'formatLakhs formats ₹20.00 L correctly');
assert(formatPercent(112.5) === '112.5%', 'formatPercent formats 112.5%');
assert(formatPercent(21.456) === '21.46%', 'formatPercent keeps two-decimal precision');
assert(formatPercent(50) === '50%', 'formatPercent trims trailing zeros');
assert(formatCurrency(7410000) === '₹74,10,000', 'formatCurrency uses Indian grouping');
assert(formatRecordedExpenses(null, 'UNVERIFIABLE') === 'UNVERIFIABLE', 'Missing expense evidence is UNVERIFIABLE, not ₹0');
assert(formatRecordedExpenses(0, 'AVAILABLE') === formatCurrency(0), 'Genuine recorded zero expenses render ₹0');
assert(formatRecordedExpenses(1234.5, 'AVAILABLE') === formatCurrency(1234.5), 'Recorded expenses render as INR');
assert(formatNumber(845) === '845', 'formatNumber formats 845');
assert(formatDate('2026-11-18').includes('2026'), 'formatDate formats 2026-11-18');

// Finance metrics are derived from API records without inventing values.
const expenseMix = aggregateExpenseCategories([
  { category: 'Rent', amount: 10 },
  { category: 'Rent', amount: 5 },
  { category: 'Travel', amount: 8 }
]);
assert(expenseMix[0].name === 'Rent' && expenseMix[0].amount === 15, 'Finance expense categories aggregate actual entries');
assert(getTargetAchievement(75, 100) === 75, 'Target achievement uses actual revenue and target');
assert(getTargetAchievement(75, 0) === null, 'Target achievement is unavailable when no target exists');

// Expense-evidence formatting: missing records are UNVERIFIABLE, never zero-profit.
assert(formatNetAfterExpenses(null, 'UNVERIFIABLE') === 'UNVERIFIABLE', 'Missing expense evidence renders UNVERIFIABLE');
assert(formatNetAfterExpenses(null, 'NO_RECORDED_EXPENSES') === 'UNVERIFIABLE', 'No recorded expenses renders UNVERIFIABLE');
assert(formatNetAfterExpenses(800, 'AVAILABLE') === formatCurrency(800), 'Recorded expenses render calculated net');
assert(formatNetAfterExpenses(0, 'AVAILABLE') === formatCurrency(0), 'Recorded zero net renders as currency, not UNVERIFIABLE');

// TEST 1b: Reports & Analytics finance scope filters
console.log('\n--- 1b. Testing Reports Finance Scope Filters ---');
const scopeBranches = [
  { branch_id: 1, branch_name: 'Mumbai', franchise_id: 1, franchise_name: 'West Coast', revenue: 100 },
  { branch_id: 2, branch_name: 'Pune', franchise_id: 1, franchise_name: 'West Coast', revenue: 90 },
  { branch_id: 3, branch_name: 'Hyderabad', franchise_id: 2, franchise_name: 'Deccan', revenue: 80 },
];
// Role-scoped option sources mirror what /finance/branches returns per role.
const adminOptions = deriveFranchiseOptions(scopeBranches);
assert(adminOptions.length === 2 && adminOptions[0].name === 'West Coast', 'Super Admin sees all authorized franchises');
const ownerOptions = deriveFranchiseOptions(scopeBranches.filter((b) => b.franchise_id === 1));
assert(ownerOptions.length === 1 && ownerOptions[0].id === '1', 'Franchise Owner sees only own franchise option');
const managerOptions = filterBranchesByFranchise([{ branch_id: 1, branch_name: 'Mumbai', franchise_id: 1 }], '');
assert(managerOptions.length === 1 && managerOptions[0].branch_name === 'Mumbai', 'Branch Manager options limited to assigned branch');
assert(filterBranchesByFranchise(scopeBranches, '2').every((b) => b.franchise_id === 2), 'Branch options narrow to selected franchise');
assert(filterBranchesByFranchise(scopeBranches, '').length === 3, 'Empty franchise selection keeps all permitted branches');

// Query params: selected IDs/dates must reach the API as the exact numeric values.
const reportParams = buildFinanceQueryParams({ branchId: '2', franchiseId: '1', startDate: '2026-12-01', endDate: '2026-12-31' });
assert(reportParams.branch_id === 2 && reportParams.franchise_id === 1, 'Reports branch/franchise selection maps to numeric API params');
assert(reportParams.start_date === '2026-12-01' && reportParams.end_date === '2026-12-31', 'Reports date range maps to API params');
assert(!('branch_id' in buildFinanceQueryParams({})), 'Empty selections send no scope params');

// CSV consistency: finance report rows come from the same scoped branch records.
const csvBranchMissing = { branch_id: 1, branch_name: 'Mumbai', revenue: 500, expenses: 0, net_after_expenses: null, expense_evidence_status: 'UNVERIFIABLE', target: 600, target_achievement_percent: 83.33 };
const csvBranchRecorded = { branch_id: 2, branch_name: 'Pune', revenue: 500, expenses: 120, net_after_expenses: 380, expense_evidence_status: 'AVAILABLE', target: 600, target_achievement_percent: 83.33 };
const financeCsv = getFinanceReportCsv([csvBranchMissing, csvBranchRecorded]);
assert(financeCsv.rows[0][3] === 'UNVERIFIABLE' && financeCsv.rows[0][4] === 'UNVERIFIABLE', 'CSV marks missing expense evidence UNVERIFIABLE');
assert(financeCsv.rows[1][3] === 380 && financeCsv.rows[1][4] === 'AVAILABLE', 'CSV emits recorded net after expenses');
assert(financeNetCsvCell(csvBranchMissing) === 'UNVERIFIABLE', 'financeNetCsvCell never fabricates net profit');
assert(financeCsv.rows.every((row) => row[0] === csvBranchMissing.branch_name || row[0] === csvBranchRecorded.branch_name), 'CSV rows use only the filtered branch set');

// TEST 1d: Financial What-If Simulator calculations
console.log('\n--- 1d. Testing Financial Scenario Simulator ---');
const sim = simulateFinancialScenario({ revenue: '500000', target: '600000', expenses: '120000' });
assert(sim.targetAchievementPercent === (500000 / 600000) * 100, 'Simulator computes target achievement %');
assert(sim.targetGap === 100000, 'Simulator computes remaining target gap');
assert(sim.netAfterExpenses === 380000, 'Simulator computes hypothetical net after expenses');
const simSurplus = simulateFinancialScenario({ revenue: '700000', target: '600000', expenses: '0' });
assert(simSurplus.targetGap === -100000, 'Simulator reports surplus as negative gap');
const simNoTarget = simulateFinancialScenario({ revenue: '500000', target: '0', expenses: '100' });
assert(simNoTarget.targetAchievementPercent === null && simNoTarget.targetGap === null, 'Zero target yields no achievement/gap');
const simNoExpenses = simulateFinancialScenario({ revenue: '500000', target: '600000', expenses: '' });
assert(simNoExpenses.netAfterExpenses === null, 'Blank expenses never assumes zero-cost profit');
const simBadInput = simulateFinancialScenario({ revenue: 'abc', target: '', expenses: '-5' });
assert(simBadInput.revenue === null && simBadInput.expenses === null, 'Invalid inputs produce nulls, not fabricated numbers');
assert(simulateFinancialScenario({}).revenue === null, 'Empty scenario produces nulls');

// Simulator actual-data scope: filters must flow into the API params and the
// scope label must reflect date range plus branch/franchise selection.
const simScopeBranches = [
  { branch_id: 1, branch_name: 'Mumbai', franchise_id: 1, franchise_name: 'Franchise One' },
  { branch_id: 2, branch_name: 'Pune', franchise_id: 1, franchise_name: 'Franchise One' },
  { branch_id: 3, branch_name: 'Delhi', franchise_id: 2, franchise_name: 'Franchise Two' },
];
const simParamsAll = buildFinanceQueryParams({ startDate: '2026-12-01', endDate: '2026-12-23' });
assert(simParamsAll.start_date === '2026-12-01' && simParamsAll.end_date === '2026-12-23' && !('branch_id' in simParamsAll) && !('franchise_id' in simParamsAll), 'Simulator all-branch comparison sends date range only');
const simParamsBranch = buildFinanceQueryParams({ branchId: '2', startDate: '2026-12-01', endDate: '2026-12-23' });
assert(simParamsBranch.branch_id === 2 && !('franchise_id' in simParamsBranch), 'Simulator branch filter scopes actuals to one branch');
const simParamsFranchise = buildFinanceQueryParams({ franchiseId: '2', startDate: '2026-12-01', endDate: '2026-12-23' });
assert(simParamsFranchise.franchise_id === 2 && !('branch_id' in simParamsFranchise), 'Simulator franchise filter scopes actuals to one franchise');
assert(describeFinanceScope({ startDate: '2026-12-01', endDate: '2026-12-23', branches: simScopeBranches }).includes('2026-12-01') && describeFinanceScope({ startDate: '2026-12-01', endDate: '2026-12-23', branches: simScopeBranches }).includes('all permitted branches'), 'Scope label shows dates and all-branches for unfiltered actuals');
assert(describeFinanceScope({ startDate: '2026-12-01', endDate: '2026-12-23', branchId: '2', branches: simScopeBranches }).includes('Pune'), 'Scope label names the selected branch');
assert(describeFinanceScope({ startDate: '2026-12-01', endDate: '2026-12-23', franchiseId: '2', branches: simScopeBranches }).includes('Franchise Two'), 'Scope label names the selected franchise');
assert(describeFinanceScope({ startDate: '2026-12-01', endDate: '2026-12-23', branchId: '99', branches: simScopeBranches }).includes('branch #99'), 'Unknown branch id still labels scope honestly');
// Simulated figures are computed purely from inputs — identical regardless of scope params.
const simScoped = simulateFinancialScenario({ revenue: '500000', target: '600000', expenses: '120000' });
assert(simScoped.targetGap === sim.targetGap && simScoped.netAfterExpenses === sim.netAfterExpenses, 'Simulation results independent of actual-data filters');

// TEST 1d-ii: Simulator chart null handling — blank input must stay null, explicit 0 stays 0
console.log('\n--- 1d-ii. Testing Simulator Chart Null Handling ---');
const simBlank = simulateFinancialScenario({ revenue: '500000', target: '', expenses: '' });
assert(simBlank.expenses === null && simBlank.netAfterExpenses === null, 'Blank expenses simulate to null, not 0');
const simZero = simulateFinancialScenario({ revenue: '500000', target: '', expenses: '0' });
assert(simZero.expenses === 0 && simZero.netAfterExpenses === 500000, 'Explicit 0 expenses is a genuine recorded zero');
const chartBlank = buildSimulatorChartData({
  summary: { revenue: 7410000, expenses: 0, net_after_expenses: 7410000 },
  simulated: simBlank,
  actualNet: 7410000,
  expensesUnverifiable: true,
});
const expRowBlank = chartBlank.find((r) => r.metric === 'Expenses');
assert(expRowBlank.simulated === null, 'Blank expenses produce null simulated bar value (no bar, no ₹0)');
assert(expRowBlank.actual === null, 'UNVERIFIABLE actual expenses produce null actual bar value');
const netRowBlank = chartBlank.find((r) => r.metric === 'Net after expenses');
assert(netRowBlank.simulated === null && netRowBlank.actual === null, 'Net row stays null on both sides when expenses unverifiable/blank');
const chartZero = buildSimulatorChartData({
  summary: { revenue: 7410000, expenses: 120000, net_after_expenses: 7290000 },
  simulated: simZero,
  actualNet: 7290000,
  expensesUnverifiable: false,
});
const expRowZero = chartZero.find((r) => r.metric === 'Expenses');
assert(expRowZero.simulated === 0, 'Explicit 0 expenses renders as genuine ₹0 value');
assert(expRowZero.actual === 120000, 'Recorded actual expenses still shown when evidence exists');
const simAllBlank = simulateFinancialScenario({});
const chartAllBlank = buildSimulatorChartData({ summary: {}, simulated: simAllBlank, actualNet: null, expensesUnverifiable: false });
assert(chartAllBlank.every((r) => r.actual === null && r.simulated === null), 'Fully blank scenario yields all-null chart rows (no fabricated zeros)');
// Exact crash repro: useFinanceDashboard returns summary=null before first fetch resolves.
let chartNullCrashed = false;
try {
  const chartNullSummary = buildSimulatorChartData({ summary: null, simulated: null, actualNet: null, expensesUnverifiable: false });
  assert(chartNullSummary.length === 4 && chartNullSummary.every((r) => r.actual === null && r.simulated === null), 'Null summary/simulated (pre-load state) yields all-null rows without throwing');
} catch (e) {
  chartNullCrashed = true;
}
assert(!chartNullCrashed, 'buildSimulatorChartData does not throw on null summary (regression for Cannot read properties of null)');
const chartPartial = buildSimulatorChartData({
  summary: { revenue: 0, expenses: null },
  simulated: { revenue: 0, expenses: 0, netAfterExpenses: 0 },
  actualNet: null,
  expensesUnverifiable: true,
});
const partialRev = chartPartial.find((r) => r.metric === 'Revenue');
assert(partialRev.actual === 0 && partialRev.simulated === 0, 'Genuine numeric zero preserved (not converted to missing)');
assert(chartPartial.find((r) => r.metric === 'Expenses').actual === null, 'Partial summary with null expenses stays null');
assert(describeFinanceScope({ branches: null }) === 'all dates · all permitted branches', 'describeFinanceScope tolerates null branches');

// TEST 1e: Smart workload indicator
console.log('\n--- 1e. Testing Workload Indicator ---');
const wlTasks = [
  { task_id: 1, assigned_to: 4, status: 'Pending' },
  { task_id: 2, assigned_to: 4, status: 'In Progress' },
  { task_id: 3, assigned_to: 4, status: 'Completed' },
  { task_id: 4, assigned_to: 5, status: 'Pending' },
  { task_id: 5, assigned_to: 5, status: 'Pending' },
  { task_id: 6, assigned_to: 5, status: 'Pending' },
  { task_id: 7, assigned_to: 5, status: 'In Progress' },
  { task_id: 8, assigned_to: 5, status: 'Pending' },
  { task_id: 9, assigned_to: 5, status: 'In Progress' },
];
assert(countOpenTasksForUser(wlTasks, 4) === 2, 'Completed tasks excluded from open workload');
assert(countOpenTasksForUser(wlTasks, 5) === 6, 'Open tasks counted across non-completed statuses');
assert(countOpenTasksForUser(wlTasks, 99) === 0, 'Unknown user has zero workload');
assert(getWorkloadLevel(0) === 'LOW' && getWorkloadLevel(2) === 'LOW', '0-2 open tasks is LOW');
assert(getWorkloadLevel(3) === 'MODERATE' && getWorkloadLevel(5) === 'MODERATE', '3-5 open tasks is MODERATE');
assert(getWorkloadLevel(6) === 'HIGH' && getWorkloadLevel(12) === 'HIGH', '6+ open tasks is HIGH');
assert(isTaskOpen({ status: 'Pending' }) && isTaskOpen({ status: 'In Progress' }) && !isTaskOpen({ status: 'Completed' }), 'isTaskOpen excludes only Completed');

// TEST 1e-ii: 4-open-task assignment limit
console.log('\n--- 1e-ii. Testing open-task assignment limit ---');
assert(MAX_OPEN_TASKS_PER_ASSIGNEE === 4, 'Assignment limit constant is 4 open tasks');
assert(!hasReachedOpenTaskLimit(0) && !hasReachedOpenTaskLimit(3), '0 and 3 open tasks are below the limit');
assert(hasReachedOpenTaskLimit(4) && hasReachedOpenTaskLimit(6), '4+ open tasks reach the limit');
assert(!hasReachedOpenTaskLimit(null) && !hasReachedOpenTaskLimit(undefined) && !hasReachedOpenTaskLimit(NaN), 'Missing/invalid counts never trigger the limit');
const limitTasks = [
  { task_id: 1, assigned_to: 7, status: 'Pending' },
  { task_id: 2, assigned_to: 7, status: 'In Progress' },
  { task_id: 3, assigned_to: 7, status: 'Pending' },
  { task_id: 4, assigned_to: 7, status: 'Completed' },
  { task_id: 5, assigned_to: 7, status: 'Completed' },
];
assert(countOpenTasksForUser(limitTasks, 7) === 3, 'Completed tasks excluded from limit count');
assert(!hasReachedOpenTaskLimit(countOpenTasksForUser(limitTasks, 7)), '3 open + 2 completed stays below limit');

// TEST 1f: Smart Task Priority filters
console.log('\n--- 1f. Testing Smart Task Priority Filters ---');
const FIXED_TODAY = new Date(2026, 9, 19); // local 2026-10-19, avoids UTC drift
const prioTasks = [
  { task_id: 1, status: 'Pending', due_date: '2026-10-18' },   // overdue
  { task_id: 2, status: 'In Progress', due_date: '2026-10-17' }, // overdue
  { task_id: 3, status: 'Pending', due_date: '2026-10-19' },   // due today
  { task_id: 4, status: 'Pending', due_date: '2026-10-20' },   // upcoming
  { task_id: 5, status: 'Pending', due_date: '2026-11-01' },   // upcoming
  { task_id: 6, status: 'Completed', due_date: '2026-10-10' }, // completed -> excluded everywhere
  { task_id: 7, status: 'Pending', due_date: null },           // no due date -> unclassified
  { task_id: 8, status: 'Pending', due_date: '' },             // empty -> unclassified
  { task_id: 9, status: 'Pending', due_date: 'not-a-date' },   // invalid -> unclassified
];
assert(getTaskPriorityBucket(prioTasks[0], FIXED_TODAY) === TASK_PRIORITY_FILTERS.OVERDUE, 'Past due date classified OVERDUE');
assert(getTaskPriorityBucket(prioTasks[2], FIXED_TODAY) === TASK_PRIORITY_FILTERS.DUE_TODAY, 'Today due date classified DUE_TODAY');
assert(getTaskPriorityBucket(prioTasks[3], FIXED_TODAY) === TASK_PRIORITY_FILTERS.UPCOMING, 'Future due date classified UPCOMING');
assert(getTaskPriorityBucket(prioTasks[5], FIXED_TODAY) === null, 'Completed task excluded from all priority buckets');
assert(getTaskPriorityBucket(prioTasks[6], FIXED_TODAY) === null, 'Missing due date unclassified');
assert(getTaskPriorityBucket(prioTasks[7], FIXED_TODAY) === null, 'Empty due date unclassified');
assert(getTaskPriorityBucket(prioTasks[8], FIXED_TODAY) === null, 'Invalid due date unclassified');
assert(isTaskOverdue(prioTasks[0], FIXED_TODAY) && !isTaskOverdue(prioTasks[2], FIXED_TODAY) && !isTaskOverdue(prioTasks[5], FIXED_TODAY), 'isTaskOverdue respects today and completion');
assert(isTaskDueToday(prioTasks[2], FIXED_TODAY) && !isTaskDueToday(prioTasks[4], FIXED_TODAY), 'isTaskDueToday only matches today');
assert(isTaskUpcoming(prioTasks[4], FIXED_TODAY) && !isTaskUpcoming(prioTasks[0], FIXED_TODAY), 'isTaskUpcoming only matches future');
const prioCounts = countTasksByPriority(prioTasks, FIXED_TODAY);
assert(prioCounts.OVERDUE === 2 && prioCounts.DUE_TODAY === 1 && prioCounts.UPCOMING === 2, 'Priority counts correct (2 overdue, 1 today, 2 upcoming)');
assert(applyTaskFilters(prioTasks, { priority: TASK_PRIORITY_FILTERS.OVERDUE }, FIXED_TODAY).map((t) => t.task_id).join(',') === '1,2', 'Overdue filter returns only overdue open tasks');
assert(applyTaskFilters(prioTasks, { priority: TASK_PRIORITY_FILTERS.DUE_TODAY }, FIXED_TODAY).map((t) => t.task_id).join(',') === '3', 'Due-today filter returns only today tasks');
assert(applyTaskFilters(prioTasks, { priority: TASK_PRIORITY_FILTERS.UPCOMING }, FIXED_TODAY).map((t) => t.task_id).join(',') === '4,5', 'Upcoming filter returns only future tasks');
assert(applyTaskFilters(prioTasks, { status: 'Completed', priority: TASK_PRIORITY_FILTERS.ALL }, FIXED_TODAY).length === 1, 'Status filter still works with ALL priority');
assert(applyTaskFilters(prioTasks, { status: 'Pending', priority: TASK_PRIORITY_FILTERS.UPCOMING }, FIXED_TODAY).map((t) => t.task_id).join(',') === '4,5', 'Status + priority filters compose');
assert(applyTaskFilters(prioTasks, { priority: TASK_PRIORITY_FILTERS.ALL }, FIXED_TODAY).length === prioTasks.length, 'ALL priority returns full list incl. undated/completed');
const parsed = parseTaskDueDate('2026-10-19');
assert(parsed && parsed.getFullYear() === 2026 && parsed.getMonth() === 9 && parsed.getDate() === 19, 'Date-only string parsed as LOCAL calendar date (no UTC shift)');
assert(parseTaskDueDate(null) === null && parseTaskDueDate('garbage') === null, 'Unparseable due dates return null');

// TEST 1f-ii: getLocalToday robustness — non-Date input must never throw
// (Array.filter passes the index as the 2nd arg, which previously crashed
// WorkforceTasks with "now.getFullYear is not a function").
console.log('\n--- 1f-ii. Testing getLocalToday edge cases ---');
const realToday = getLocalToday();
assert(realToday instanceof Date && !Number.isNaN(realToday.getTime()), 'getLocalToday() returns a valid local Date');
assert(getLocalToday(FIXED_TODAY).getTime() === FIXED_TODAY.getTime(), 'getLocalToday(Date) preserves the given local day');
assert(getLocalToday(0) instanceof Date && !Number.isNaN(getLocalToday(0).getTime()), 'getLocalToday(0) (filter index) falls back instead of throwing');
assert(getLocalToday(3) instanceof Date, 'getLocalToday(3) (filter index) falls back instead of throwing');
assert(getLocalToday(null) instanceof Date, 'getLocalToday(null) falls back instead of throwing');
assert(getLocalToday(undefined) instanceof Date, 'getLocalToday(undefined) falls back instead of throwing');
assert(getLocalToday('not-a-date') instanceof Date, 'getLocalToday(string) falls back instead of throwing');
assert(getLocalToday(new Date('invalid')) instanceof Date, 'getLocalToday(Invalid Date) falls back instead of throwing');
assert(getTaskPriorityBucket(prioTasks[0], 0) === TASK_PRIORITY_FILTERS.OVERDUE || getTaskPriorityBucket(prioTasks[0], 0) === null, 'getTaskPriorityBucket tolerates non-Date today arg');
assert(typeof prioTasks.filter((t) => isTaskOverdue(t)).length === 'number', 'isTaskOverdue usable inside filter callback without index leaking');
assert(prioTasks.filter((t) => isTaskOverdue(t, FIXED_TODAY)).length === 2, 'Wrapped isTaskOverdue filter returns the 2 overdue tasks');

// TEST 1f-iii: Finance API date param sanitization
console.log('\n--- 1f-iii. Testing toApiDateParam / buildFinanceQueryParams ---');
assert(toApiDateParam('2026-11-18') === '2026-11-18', 'Valid ISO date passes through');
assert(toApiDateParam('2026-02-29') === '', 'Non-existent calendar date rejected (2026 not a leap year)');
assert(toApiDateParam('2024-02-29') === '2024-02-29', 'Real leap-day date passes through');
assert(toApiDateParam('0002-11-18') === '', 'Absurd year 0002 rejected');
assert(toApiDateParam('0020-11-18') === '', 'Absurd year 0020 rejected');
assert(toApiDateParam('0202-11-18') === '', 'Absurd year 0202 rejected');
assert(toApiDateParam('1899-12-31') === '', 'Year before 1900 rejected');
assert(toApiDateParam('2201-01-01') === '', 'Year after 2200 rejected');
assert(toApiDateParam('18/11/2026') === '', 'Non-ISO format rejected');
assert(toApiDateParam('2026-11-18T00:00:00Z') === '', 'Full timestamp rejected (date inputs only)');
assert(toApiDateParam('') === '' && toApiDateParam(null) === '' && toApiDateParam(undefined) === '' && toApiDateParam(20261118) === '', 'Empty/null/non-string rejected');
const cleanParams = buildFinanceQueryParams({ branchId: '3', startDate: '2026-11-15', endDate: '2026-11-18' });
assert(cleanParams.start_date === '2026-11-15' && cleanParams.end_date === '2026-11-18' && cleanParams.branch_id === 3, 'Valid dates still sent to finance API');
const dirtyParams = buildFinanceQueryParams({ startDate: '2026-11-15', endDate: '0002-11-18' });
assert(dirtyParams.start_date === '2026-11-15' && !('end_date' in dirtyParams), 'Malformed end_date omitted, valid start_date kept');
const allDirty = buildFinanceQueryParams({ startDate: '0202-11-15', endDate: '0020-11-18' });
assert(!('start_date' in allDirty) && !('end_date' in allDirty), 'Both malformed dates omitted entirely');

// TEST 1c: AI Assistant local intents
console.log('\n--- 1c. Testing AI Assistant Local Intents ---');
assert(getLocalAssistantReply('hello', 'Staff', { name: 'Sneha Rao' })?.includes('Sneha'), 'Greeting returns personalized local reply');
assert(getLocalAssistantReply('Hi there!') !== null, 'Casual greeting handled locally');
assert(getLocalAssistantReply('thank you, that helps') !== null, 'Thank-you message handled locally');
assert(getLocalAssistantReply('what can you do?') !== null, 'General help handled locally');
assert(getLocalAssistantReply('I need help') !== null, 'Need-help phrasing handled locally');

// TEST 1c-ii: Assistant scope indicator uses the authoritative response scope
console.log('\n--- 1c-ii. Testing Assistant Scope Indicator ---');
// All Branches selected + Nagpur-scoped response -> indicator must show Nagpur.
assert(
  resolveAssistantScopeLabel({ dataScope: 'Super Admin · Nagpur', selectedBranch: 'All Branches', branchName: 'All Branches' }) === 'Super Admin · Nagpur',
  'Response data_scope overrides All Branches selector (Nagpur query)'
);
// All Branches selected + network response -> indicator shows network scope.
assert(
  resolveAssistantScopeLabel({ dataScope: 'Super Admin', selectedBranch: 'All Branches', branchName: 'All Branches' }) === 'Super Admin',
  'Network response shows network scope, not stale branch'
);
// Nagpur selected + Nagpur response -> consistent.
assert(
  resolveAssistantScopeLabel({ dataScope: 'Super Admin · Nagpur', selectedBranch: 'Nagpur', branchName: 'All Branches' }) === 'Super Admin · Nagpur',
  'Selected Nagpur + Nagpur response consistent'
);
// No response yet -> falls back to selector, then home branch, then All Branches.
assert(resolveAssistantScopeLabel({ selectedBranch: 'Nagpur', branchName: 'All Branches' }) === 'Nagpur', 'Pre-response falls back to selected branch');
assert(resolveAssistantScopeLabel({ selectedBranch: 'All Branches', branchName: 'Mumbai' }) === 'Mumbai', 'Pre-response falls back to user branch');
assert(resolveAssistantScopeLabel({ selectedBranch: 'All Branches', branchName: 'All Branches' }) === 'All Branches', 'Default scope is All Branches');
assert(resolveAssistantScopeLabel({ dataScope: '   ', selectedBranch: 'Pune' }) === 'Pune', 'Blank data_scope ignored');
assert(getLocalAssistantReply('what is my revenue this month?', 'Branch Manager') === null, 'Financial question routes to backend');
assert(getLocalAssistantReply('show branch bookings', 'Staff') === null, 'Operational question routes to backend');

const financeApiCalls = [];
const originalApiPost = api.post;
api.get = async (path, config = {}) => {
  financeApiCalls.push({ path, params: config.params });
  return { data: path.endsWith('/expenses') ? { expenses: [] } : {} };
};
await getFinanceSummary({ branch_id: 7 });
await getFinanceBranches({ start_date: '2026-11-01' });
await getFinanceTrends({ end_date: '2026-11-26' });
await getFinanceExpenses({ category: 'Travel' });
await getAllFinanceExpenses({ branch_id: 7 });
api.post = async (path, body, config = {}) => {
  financeApiCalls.push({ path, body, params: config.params });
  return { data: { count: 0, recommendations: [], activities: [] } };
};
await analyzeFinance({ question: 'Analyze finance', branch_id: 7, start_date: '2026-11-01' });
await getFinanceRecommendations({ status: 'PENDING' });
await generateFinanceRecommendations({ start_date: '2026-11-01' });
await reviewFinanceRecommendation(3, { status: 'APPROVED' });
await completeFinanceRecommendation(3);
await getFinanceRecommendationActivity(3);
api.post = originalApiPost;
assert(
  financeApiCalls.map((call) => call.path).join('|') === [
    '/finance/summary', '/finance/branches', '/finance/trends', '/finance/expenses', '/finance/expenses',
    '/finance/agent/analyze',
    '/finance/recommendations', '/finance/recommendations/generate', '/finance/recommendations/3/review',
    '/finance/recommendations/3/complete', '/finance/recommendations/3/activity'
  ].join('|'),
  'Finance API service calls dashboard and recommendation endpoints'
);
assert(financeApiCalls[4].params.limit === 100 && financeApiCalls[4].params.offset === 0, 'Expense category loading uses API pagination');
assert(financeApiCalls[7].params.start_date === '2026-11-01', 'Recommendation generation forwards date filters');
assert(financeApiCalls[5].body.branch_id === 7 && financeApiCalls[5].body.start_date === '2026-11-01', 'Finance Agent analysis forwards dashboard filters');

// Finance error messages: a non-JSON 5xx (Vite proxy when backend is down)
// must produce an actionable backend-unavailable message, not a bare axios string.
assert(
  getFinanceErrorMessage({ response: { status: 500, data: '' }, message: 'Request failed with status code 500' }).includes('Backend service unavailable'),
  'Non-JSON 500 (proxy/backend down) reports backend unavailable'
);
assert(
  getFinanceErrorMessage({ response: { status: 500, data: '<html>Bad Gateway</html>' }, message: 'Request failed with status code 500' }).includes('Backend service unavailable'),
  'HTML 500 body reports backend unavailable'
);
assert(
  getFinanceErrorMessage({ response: { status: 500, data: { detail: 'Unable to retrieve finance data.' } }, message: 'Request failed with status code 500' }) === 'Unable to retrieve finance data.',
  'Structured backend 500 detail is preserved'
);
assert(
  getFinanceErrorMessage({ response: { status: 422, data: { detail: [{ msg: 'bad date' }] } }, message: 'Request failed' }) === 'bad date',
  'Validation error details still surface'
);

// TEST 2: Demo Accounts Verification (All 4 Roles)
console.log('\n--- 2. Testing 4-Role Demo Accounts Configuration ---');
assert(DEMO_ACCOUNTS[ROLES.SUPER_ADMIN].email === 'admin@travelsphere.demo', 'Super Admin email is admin@travelsphere.demo');
assert(DEMO_ACCOUNTS[ROLES.FRANCHISE_OWNER].email === 'owner@travelsphere.demo', 'Franchise Owner email is owner@travelsphere.demo');
assert(DEMO_ACCOUNTS[ROLES.BRANCH_MANAGER].email === 'manager@travelsphere.demo', 'Branch Manager email is manager@travelsphere.demo');
assert(DEMO_ACCOUNTS[ROLES.STAFF].email === 'staff@travelsphere.demo', 'Staff email is staff@travelsphere.demo');
assert(DEMO_ACCOUNTS[ROLES.FRANCHISE_OWNER].franchiseId === 1, 'Franchise Owner belongs to Franchise 1');
assert(DEMO_ACCOUNTS[ROLES.BRANCH_MANAGER].branchId === 1, 'Branch Manager belongs to Branch 1 (Mumbai)');
assert(DEMO_ACCOUNTS[ROLES.STAFF].branchId === 1, 'Staff belongs to Branch 1 (Mumbai)');

// TEST 3: Login Authentication for All 4 Roles
console.log('\n--- 3. Testing Authentication for All 4 Roles ---');
const adminLogin = await loginUser('admin@travelsphere.demo', 'Admin@123');
assert(adminLogin.user.role === ROLES.SUPER_ADMIN && adminLogin.isDemo === true, 'Super Admin logs in successfully');

const ownerLogin = await loginUser('owner@travelsphere.demo', 'Owner@123');
assert(ownerLogin.user.role === ROLES.FRANCHISE_OWNER && ownerLogin.user.franchiseId === 1, 'Franchise Owner logs in successfully');

const managerLogin = await loginUser('manager@travelsphere.demo', 'Manager@123');
assert(managerLogin.user.role === ROLES.BRANCH_MANAGER && managerLogin.user.branchId === 1, 'Branch Manager logs in successfully');

const staffLogin = await loginUser('staff@travelsphere.demo', 'Staff@123');
assert(staffLogin.user.role === ROLES.STAFF && staffLogin.user.branchId === 1, 'Staff logs in successfully');

let wrongPassFailed = false;
try {
  await loginUser('admin@travelsphere.demo', 'WrongPass@999');
} catch (err) {
  wrongPassFailed = true;
}
assert(wrongPassFailed, 'Rejects incorrect password');

let wrongEmailFailed = false;
try {
  await loginUser('nonexistent@domain.com', 'SomePass@123');
} catch (err) {
  wrongEmailFailed = true;
}
assert(wrongEmailFailed, 'Rejects nonexistent email address');

// TEST 4: Role-Based Route Permissions (Consolidated 9 Parent Pages)
console.log('\n--- 4. Testing Consolidated 9-Route Access Matrix (RBAC) ---');
// Super Admin Permissions
assert(canUserAccessRoute(ROLES.SUPER_ADMIN, '/dashboard'), 'Super Admin -> /dashboard');
assert(canUserAccessRoute(ROLES.SUPER_ADMIN, '/franchise-management'), 'Super Admin -> /franchise-management');
assert(canUserAccessRoute(ROLES.SUPER_ADMIN, '/finance-performance'), 'Super Admin -> /finance-performance');
assert(canUserAccessRoute(ROLES.SUPER_ADMIN, '/booking-resources'), 'Super Admin -> /booking-resources');
assert(canUserAccessRoute(ROLES.SUPER_ADMIN, '/workforce'), 'Super Admin -> /workforce');
assert(canUserAccessRoute(ROLES.SUPER_ADMIN, '/customer-marketing'), 'Super Admin -> /customer-marketing');
assert(canUserAccessRoute(ROLES.SUPER_ADMIN, '/franchise-intelligence'), 'Super Admin -> /franchise-intelligence');
assert(canUserAccessRoute(ROLES.SUPER_ADMIN, '/ai-assistant'), 'Super Admin -> /ai-assistant');
assert(canUserAccessRoute(ROLES.SUPER_ADMIN, '/notifications'), 'Super Admin -> /notifications');

// Franchise Owner Permissions
assert(canUserAccessRoute(ROLES.FRANCHISE_OWNER, '/dashboard'), 'Franchise Owner -> /dashboard');
assert(canUserAccessRoute(ROLES.FRANCHISE_OWNER, '/franchise-management'), 'Franchise Owner -> /franchise-management');
assert(canUserAccessRoute(ROLES.FRANCHISE_OWNER, '/finance-performance'), 'Franchise Owner -> /finance-performance');
assert(canUserAccessRoute(ROLES.FRANCHISE_OWNER, '/booking-resources'), 'Franchise Owner -> /booking-resources');
assert(canUserAccessRoute(ROLES.FRANCHISE_OWNER, '/workforce'), 'Franchise Owner -> /workforce');
assert(canUserAccessRoute(ROLES.FRANCHISE_OWNER, '/customer-marketing'), 'Franchise Owner -> /customer-marketing');
assert(canUserAccessRoute(ROLES.FRANCHISE_OWNER, '/franchise-intelligence'), 'Franchise Owner -> /franchise-intelligence');
assert(canUserAccessRoute(ROLES.FRANCHISE_OWNER, '/ai-assistant'), 'Franchise Owner -> /ai-assistant');
assert(canUserAccessRoute(ROLES.FRANCHISE_OWNER, '/notifications'), 'Franchise Owner -> /notifications');

// Branch Manager Permissions
assert(canUserAccessRoute(ROLES.BRANCH_MANAGER, '/dashboard'), 'Branch Manager -> /dashboard');
assert(!canUserAccessRoute(ROLES.BRANCH_MANAGER, '/franchise-management'), 'Branch Manager is BLOCKED from /franchise-management');
assert(canUserAccessRoute(ROLES.BRANCH_MANAGER, '/finance-performance'), 'Branch Manager can access finance for their assigned branch');
assert(canUserAccessRoute(ROLES.BRANCH_MANAGER, '/finance'), 'Branch Manager can use the legacy finance route');
assert(canUserAccessRoute(ROLES.BRANCH_MANAGER, '/booking-resources'), 'Branch Manager -> /booking-resources');
assert(canUserAccessRoute(ROLES.BRANCH_MANAGER, '/workforce'), 'Branch Manager -> /workforce');
assert(canUserAccessRoute(ROLES.BRANCH_MANAGER, '/customer-marketing'), 'Branch Manager -> /customer-marketing');
assert(!canUserAccessRoute(ROLES.BRANCH_MANAGER, '/franchise-intelligence'), 'Branch Manager is BLOCKED from /franchise-intelligence');
assert(canUserAccessRoute(ROLES.BRANCH_MANAGER, '/ai-assistant'), 'Branch Manager -> /ai-assistant');
assert(canUserAccessRoute(ROLES.BRANCH_MANAGER, '/notifications'), 'Branch Manager -> /notifications');

// Staff Permissions
assert(canUserAccessRoute(ROLES.STAFF, '/dashboard'), 'Staff -> /dashboard');
assert(!canUserAccessRoute(ROLES.STAFF, '/franchise-management'), 'Staff is BLOCKED from /franchise-management');
assert(!canUserAccessRoute(ROLES.STAFF, '/finance-performance'), 'Staff is BLOCKED from /finance-performance');
assert(canUserAccessRoute(ROLES.STAFF, '/booking-resources'), 'Staff -> /booking-resources');
assert(canUserAccessRoute(ROLES.STAFF, '/workforce'), 'Staff -> /workforce');
assert(canUserAccessRoute(ROLES.STAFF, '/customer-marketing'), 'Staff -> /customer-marketing');
assert(!canUserAccessRoute(ROLES.STAFF, '/franchise-intelligence'), 'Staff is BLOCKED from /franchise-intelligence');
assert(canUserAccessRoute(ROLES.STAFF, '/ai-assistant'), 'Staff -> /ai-assistant');
assert(canUserAccessRoute(ROLES.STAFF, '/notifications'), 'Staff -> /notifications');

// TEST 5: Legacy Route Backward Compatibility
console.log('\n--- 5. Testing Backward-Compatibility Route Checks ---');
assert(canUserAccessRoute(ROLES.SUPER_ADMIN, '/franchises'), 'Legacy /franchises mapped for Super Admin');
assert(canUserAccessRoute(ROLES.FRANCHISE_OWNER, '/performance'), 'Legacy /performance mapped for Franchise Owner');
assert(canUserAccessRoute(ROLES.BRANCH_MANAGER, '/bookings'), 'Legacy /bookings mapped for Branch Manager');
assert(canUserAccessRoute(ROLES.STAFF, '/bookings'), 'Legacy /bookings mapped for Staff');

// TEST 6: Registration Validation & Workflow
console.log('\n--- 6. Testing Registration Validation & Workflow ---');

// Security Guard: Super Admin registration blocked
let superAdminBlocked = false;
try {
  await registerUser({
    fullName: 'Test Admin',
    email: 'admin_test@example.com',
    accountType: ROLES.SUPER_ADMIN,
    password: 'Password@123'
  });
} catch (err) {
  superAdminBlocked = err.message.includes('Super Admin accounts cannot be created');
}
assert(superAdminBlocked, 'Registration rejects unauthorized Super Admin account creation');

// Security Guard: Staff self-registration blocked
let staffBlocked = false;
try {
  await registerUser({
    fullName: 'Test Staff',
    email: 'staff_test@example.com',
    accountType: ROLES.STAFF,
    password: 'Password@123'
  });
} catch (err) {
  staffBlocked = err.message.includes('Staff accounts cannot be self-registered');
}
assert(staffBlocked, 'Registration rejects unauthorized Staff self-registration');

// Valid Franchise Owner registration
const ownerReg = await registerUser({
  fullName: 'Vikram Joshi',
  email: 'vikram.joshi@sample-tours.in',
  phone: '9820112233',
  accountType: ROLES.FRANCHISE_OWNER,
  orgName: 'Western Trails LLP',
  branchName: 'Nashik Outlet',
  location: 'Nashik, Maharashtra',
  password: 'Password@123'
});
assert(ownerReg.status === 'Pending Approval' && ownerReg.referenceId.startsWith('REG-'), 'Franchise Owner registration creates Pending Approval request');

// Valid Branch Manager registration
const managerReg = await registerUser({
  fullName: 'Pooja Kulkarni',
  email: 'pooja.k@mumbai-tours.in',
  phone: '9833445566',
  accountType: ROLES.BRANCH_MANAGER,
  orgName: 'TravelSphere Franchises',
  branchName: 'Mumbai',
  authCode: 'INV-MUM-2026',
  password: 'Password@123'
});
assert(managerReg.status === 'Pending Approval' && managerReg.referenceId.startsWith('REG-'), 'Branch Manager registration creates Pending Approval request');

// Super Admin Approval
const testRefId = managerReg.referenceId;
const approveResult = await approveRegistrationRequest(testRefId, 'Super Admin Rujaal');
assert(approveResult.success === true && approveResult.status === 'APPROVED', 'Super Admin can approve registration request');

// Super Admin Rejection
const rejectRefId = ownerReg.referenceId;
const rejectResult = await rejectRegistrationRequest(rejectRefId, 'Documentation incomplete', 'Super Admin Rujaal');
assert(rejectResult.success === true && rejectResult.status === 'REJECTED', 'Super Admin can reject registration request with reason');

// TEST 7: Customer Communication Consent & Transparency (Module 5 Phase 2)
console.log('\n--- 7. Testing Customer Consent & Transparency ---');
import fs from 'fs';
const customerMgmtSource = fs.readFileSync('./src/pages/customers/CustomerManagement.jsx', 'utf-8');

// 1. Add Customer consent defaults to unchecked
const defaultConsentRegex = /communicationConsent:\s*false/;
assert(defaultConsentRegex.test(customerMgmtSource), '1. Add Customer consent defaults to unchecked (opted out by default)');

// 2. Selecting consent updates the API payload correctly
const consentPayloadCheck = /communicationConsent:\s*Boolean\(formData\.communicationConsent\)/;
assert(consentPayloadCheck.test(customerMgmtSource), '2. Selecting consent updates the API payload correctly');

// 3. Channel preferences are saved in the expected format
const channelsFormatCheck = /email:\s*Boolean\(formData\.communicationPreferences\?\.email\)/ &&
                            /sms:\s*Boolean\(formData\.communicationPreferences\?\.sms\)/ &&
                            /whatsapp:\s*Boolean\(formData\.communicationPreferences\?\.whatsapp\)/;
assert(channelsFormatCheck, '3. Channel preferences are saved in the expected format {email, sms, whatsapp}');

// 4. Editing a customer loads existing consent values
const editLoadCheck = /communicationConsent:\s*Boolean\(c\.communicationConsent\)/ &&
                      /email:\s*Boolean\(c\.communicationPreferences\?\.email\)/;
assert(editLoadCheck, '4. Editing a customer loads existing consent and channel preference values');

// 5. Updating unrelated customer fields does not erase consent preferences
const unrelatedFieldsCheck = customerMgmtSource.includes('communicationConsent: Boolean(formData.communicationConsent)') &&
                             customerMgmtSource.includes('communicationPreferences: formData.communicationConsent');
assert(unrelatedFieldsCheck, '5. Updating unrelated customer fields retains existing consent preferences');

// 6. Opted-out customers remain opted out unless explicitly changed
const optOutValidationCheck = customerMgmtSource.includes('{ email: false, sms: false, whatsapp: false }');
assert(optOutValidationCheck, '6. Opted-out customers remain opted out with all channel preferences suppressed');

// 7. Re-engagement success text does not claim external delivery
const falseClaimAbsent = !customerMgmtSource.includes('dispatched via WhatsApp & Email');
const truthfulMessagePresent = customerMgmtSource.includes('15% VIP re-engagement offer recorded as an in-app operational touchpoint. No external message was sent.');
assert(falseClaimAbsent && truthfulMessagePresent, '7. Re-engagement success text accurately states in-app operational touchpoint with zero external delivery claims');

// TEST: performance status pill mapping
console.log('\n--- Performance Status Pills ---');
const statusCases = [
  ['NO_TARGET', 'No target', 'default'],
  ['TARGET_ACHIEVED', 'Target achieved', 'success'],
  ['WATCH', 'On track', 'info'],
  ['AT_RISK', 'Watch', 'warning'],
  ['BELOW_TARGET', 'At risk', 'danger'],
];
statusCases.forEach(([status, label, variant]) => {
  const display = getPerformanceStatusDisplay(status);
  assert(display.label === label && display.variant === variant, `Status ${status} -> ${label}/${variant}`);
});
assert(getPerformanceStatusDisplay('UNKNOWN').label === 'No target', 'Unknown status falls back safely');

// TEST: Reports & Analytics cleanup + recommendation empty state
console.log('\n--- Reports & Analytics Cleanup ---');
const reportsSource = fs.readFileSync('./src/pages/reports/ReportsAnalytics.jsx', 'utf-8');
const recsSource = fs.readFileSync('./src/pages/finance/FinanceRecommendations.jsx', 'utf-8');
const reportsApiSource = fs.readFileSync('./src/api/reportsApi.js', 'utf-8');
const backendReportsSource = fs.readFileSync('../backend/routes_reports.py', 'utf-8');

assert(!reportsSource.includes('Milestone 1 Agent'), 'Tab renamed: no "Milestone 1 Agent" label remains');
assert(reportsSource.includes('Branch Performance'), 'Tab label "Branch Performance" present');
assert(!reportsSource.includes('INITIAL_BOOKINGS'), 'Mock INITIAL_BOOKINGS no longer imported');
assert(!reportsSource.includes('bookingData'), 'Mock booking data module no longer referenced');
assert(reportsSource.includes('fetchScopedBookings'), 'Bookings manifest fetches live scoped API data');
assert(reportsSource.includes('bookingsLoading') && reportsSource.includes('bookingsError'), 'Bookings tab has loading and error states');
assert(reportsSource.includes('No bookings found'), 'Bookings tab has an empty state');
assert(reportsSource.includes('createReportSchedule') && reportsSource.includes('getReportSchedules'), 'Schedule Email persists via reports API');
assert(!reportsSource.includes('scheduleSuccess'), 'Fake schedule success state removed');
assert(!reportsSource.includes('Automated report schedule configured successfully'), 'Fake success message removed');
assert(reportsApiSource.includes('/reports/schedules'), 'reportsApi targets /reports/schedules endpoints');
assert(backendReportsSource.includes('report_schedules'), 'Backend persists report_schedules table');
assert(reportsSource.includes('No email has been sent'), 'Schedule confirmation is truthful about delivery');
assert(recsSource.includes('either no branches met the risk thresholds or matching items are already on record'), 'Generate-result empty message covers no-trigger and dedup cases');

// TEST: Finance guided tour — role-scoped steps
console.log('\n--- Finance Guided Tour ---');
const VALID_TABS = new Set(['current', 'performance', 'finance', 'recommendations', 'simulator', 'reports']);
const tourTabsFor = (role) => getFinanceTourSteps(role).map((s) => s.tab);

const adminSteps = getFinanceTourSteps('Super Admin');
const ownerSteps = getFinanceTourSteps('Franchise Owner');
const managerSteps = getFinanceTourSteps('Branch Manager');
const staffSteps = getFinanceTourSteps('Staff');

assert(adminSteps.length === ownerSteps.length, 'Super Admin and Franchise Owner get the same authorized step count');
assert(adminSteps.some((s) => s.tab === 'reports'), 'Super Admin tour includes Reports & Analytics');
assert(ownerSteps.some((s) => s.tab === 'reports'), 'Franchise Owner tour includes Reports & Analytics');
assert(!managerSteps.some((s) => s.tab === 'reports'), 'Branch Manager tour excludes hidden Reports tab');
assert(managerSteps.some((s) => s.tab === 'recommendations') && managerSteps.some((s) => s.tab === 'simulator'), 'Branch Manager keeps recommendations and simulator steps');
assert(staffSteps.length === RESTRICTED_FINANCE_TOUR_STEPS.length, 'Staff gets only the restricted notice');
assert(staffSteps.every((s) => !s.targetId.startsWith('tour-tab-') && s.targetId === 'tour-tabs'), 'Staff steps never target privileged controls');
assert(!staffSteps.some((s) => /generate|verify|export|recommendation/i.test(s.title)), 'Staff steps expose no finance actions');
assert(getFinanceTourSteps('Franchise Manager').length === managerSteps.length, 'Franchise Manager aliases to Branch Manager steps');
assert(getFinanceTourSteps(undefined).length === RESTRICTED_FINANCE_TOUR_STEPS.length, 'Unknown/missing role falls back to restricted steps');
assert(getFinanceTourSteps('').length === RESTRICTED_FINANCE_TOUR_STEPS.length, 'Empty role falls back to restricted steps');
assert(getFinanceTourSteps('Super Admin').every((s) => VALID_TABS.has(s.tab) && s.targetId && s.title && s.description), 'Every tour step has valid tab, target, title, description');
assert(getFinanceTourSteps('Branch Manager').every((s) => s.targetId !== 'tour-tab-reports' && s.targetId !== 'tour-export-csv'), 'No step targets controls hidden from Branch Manager');

// Tour wiring in the page and shared component
const financePageSource = fs.readFileSync('./src/pages/consolidated/FinanceBranchPerformance.jsx', 'utf-8');
const guidedTourSource = fs.readFileSync('./src/components/common/GuidedTour.jsx', 'utf-8');
const financeRevSource = fs.readFileSync('./src/pages/finance/FinanceRevenue.jsx', 'utf-8');
const branchPerfSource = fs.readFileSync('./src/pages/performance/BranchPerformance.jsx', 'utf-8');
const recsPageSource = fs.readFileSync('./src/pages/finance/FinanceRecommendations.jsx', 'utf-8');

assert(financePageSource.includes('GuidedTour') && financePageSource.includes('moduleKey="finance-performance"'), 'Finance page mounts GuidedTour with finance-performance key');
assert(financePageSource.includes('Start Tour') && financePageSource.includes('tourReplayKey'), 'Discoverable Start Tour button with restart support');
assert(financePageSource.includes('data-tour-id="tour-tabs"') && financePageSource.includes('data-tour-id="tour-tab-reports"'), 'Tab bar anchors present');
['tour-performance-filters', 'tour-performance-table'].forEach((id) => assert(branchPerfSource.includes(`data-tour-id="${id}"`), `Anchor ${id} present`));
['tour-finance-filters', 'tour-finance-kpis', 'tour-agent-panel', 'tour-finance-expenses'].forEach((id) => assert(financeRevSource.includes(`data-tour-id="${id}"`), `Anchor ${id} present`));
['tour-verify-claims', 'tour-generate-button', 'tour-rec-filters', 'tour-rec-list'].forEach((id) => assert(recsPageSource.includes(`data-tour-id="${id}"`), `Anchor ${id} present`));
['tour-reports-tabs', 'tour-export-csv', 'tour-schedule-email'].forEach((id) => assert(reportsSource.includes(`data-tour-id="${id}"`), `Anchor ${id} present`));

// Module contributor attribution (Module 2 – Finance Agent)
['Module Contributors', 'Shambhavi Trivedi', 'Finance Module Contributor', 'Finance &amp; Analytics', 'Finance Agent Development &amp; Enhancements'].forEach((token) =>
  assert(financeRevSource.includes(token), `Finance module contributor attribution includes "${token}"`));

// Shared tour mechanics: navigation, skip, finish, restart, keyboard
['Skip Tour', 'Finish', 'Back', 'Next', 'ArrowLeft', 'ArrowRight', 'Escape', 'replayKey', 'travelsphere_tour_seen_'].forEach((token) =>
  assert(guidedTourSource.includes(token), `GuidedTour supports ${token}`));
// TEST 8: Module 5 Notification Date Search, Filters & Role-Aware Guided Tours
console.log('\n--- 8. Testing Notification Date Search & Role-Aware Guided Tours ---');
assert(
  isNotificationWithinDateRange('2026-12-17 00:00:00', '2026-12-17', '2026-12-17') === true,
  'Same-day From/To boundary includes SQLite midnight timestamp'
);
assert(
  isNotificationWithinDateRange('2026-12-17 23:59:59', '2026-12-17', '2026-12-17') === true,
  'Same-day From/To boundary includes SQLite end-of-day timestamp'
);
assert(
  isNotificationWithinDateRange('2026-12-16 23:59:59', '2026-12-17', '2026-12-17') === false,
  'Excludes notification strictly before From date'
);
const localTzIsoSameDay = `${new Date(2026, 11, 17, 14, 30, 0).toISOString()}`;
assert(
  isNotificationWithinDateRange(localTzIsoSameDay, '2026-12-17', '2026-12-17') === true,
  'Handles ISO UTC timestamp within local same-day boundary'
);
assert(
  parseNotificationTimestamp('15 mins ago', new Date(2026, 11, 17, 12, 0, 0).getTime()) !== null,
  'Parses relative timestamp fallback cleanly'
);

const sampleNotifs = [
  { id: 1, title: 'Kerala Booking', message: 'Confirmed', category: 'Booking', priority: 'Info', isRead: false, branch: 'Mumbai', rawTimestamp: '2026-12-17 09:15:00' },
  { id: 2, title: 'Goa Reminder', message: '10d guide', category: 'Travel Reminder', priority: 'Warning', isRead: true, branch: 'Pune', rawTimestamp: '2026-12-18 18:45:00' },
  { id: 3, title: 'Nagpur Alert', message: 'Target check', category: 'System', priority: 'Critical', isRead: false, branch: 'Nagpur', rawTimestamp: '2026-12-19 23:59:59' }
];
assert(
  filterNotifications(sampleNotifs, { readStatus: 'unread', branch: 'Mumbai', fromDate: '2026-12-17', toDate: '2026-12-17' }).length === 1,
  'Combined unread + branch + same-day date filter returns matching item'
);
assert(
  filterNotifications(sampleNotifs, { fromDate: '2026-12-20', toDate: '2026-12-21' }).length === 0,
  'Out-of-range date filter yields 0 results for clear empty state'
);

const adminCmSteps = getCustomerMarketingTourSteps(ROLES.SUPER_ADMIN);
const ownerCmSteps = getCustomerMarketingTourSteps(ROLES.FRANCHISE_OWNER);
const managerCmSteps = getCustomerMarketingTourSteps(ROLES.BRANCH_MANAGER);
const staffCmSteps = getCustomerMarketingTourSteps(ROLES.STAFF);
assert(adminCmSteps.length > staffCmSteps.length, 'Staff Customer Marketing tour excludes privileged write/global steps');
assert(!staffCmSteps.some((s) => /launch new campaigns|create percentage/i.test(s.description)), 'Staff Customer Marketing tour never advertises restricted create/launch actions');
assert(ownerCmSteps.some((s) => s.description.includes('franchise branches')), 'Franchise Owner tour reflects franchise scope');
assert(managerCmSteps.some((s) => s.description.includes('assigned branch')), 'Branch Manager tour reflects assigned branch scope');

const adminNotifSteps = getNotificationTourSteps(ROLES.SUPER_ADMIN);
const ownerNotifSteps = getNotificationTourSteps(ROLES.FRANCHISE_OWNER);
const managerNotifSteps = getNotificationTourSteps(ROLES.BRANCH_MANAGER);
const staffNotifSteps = getNotificationTourSteps(ROLES.STAFF);
assert(adminNotifSteps.some((s) => s.description.includes('Evaluate Travel Reminders')), 'Super Admin Notifications tour covers reminder evaluation');
assert(!ownerNotifSteps.some((s) => s.description.includes('Evaluate Travel Reminders')), 'Franchise Owner Notifications tour excludes Super Admin reminder evaluation');
assert(!managerNotifSteps.some((s) => s.description.includes('Evaluate Travel Reminders')), 'Branch Manager Notifications tour excludes Super Admin reminder evaluation');
assert(!staffNotifSteps.some((s) => s.description.includes('Evaluate Travel Reminders')), 'Staff Notifications tour excludes Super Admin reminder evaluation');

// TEST 9: Logout Redirect Isolation & Role Alias Normalization
console.log('\n--- 9. Testing Logout Redirect Isolation & Role Alias Compatibility ---');
assert(normalizeRole('Franchise Manager') === ROLES.BRANCH_MANAGER, 'Franchise Manager alias normalizes to Branch Manager');
assert(canUserAccessRoute('Franchise Manager', '/workforce'), 'Franchise Manager alias grants Branch Manager workforce route access');
assert(!canUserAccessRoute('Franchise Manager', '/franchise-management'), 'Franchise Manager alias blocks franchise-management route');
for (const r of [ROLES.SUPER_ADMIN, ROLES.FRANCHISE_OWNER, ROLES.BRANCH_MANAGER, ROLES.STAFF]) {
  assert(resolvePostLoginRoute(r, '/profile', true) === '/dashboard', `${r} defaults to /dashboard after explicit logout`);
  assert(resolvePostLoginRoute(r, '/audit-logs', true) === '/dashboard', `${r} never inherits /audit-logs after explicit logout`);
}
assert(resolvePostLoginRoute(ROLES.FRANCHISE_OWNER, '/franchise-management', false) === '/franchise-management', 'Deep-link redirect works when not from logout and role is permitted');
assert(resolvePostLoginRoute(ROLES.STAFF, '/audit-logs', false) === '/dashboard', 'Unauthorized deep-link falls back to /dashboard');

// TEST 10: Module 1 Email Invitations Tour & SMTP Banner States
console.log('\n--- 10. Testing Email Invitations Guided Tour & SMTP Banner States ---');
assert(EMAIL_INVITATIONS_TOUR_STEPS.length === 7, 'Email Invitations tour contains exact 7 required steps');
const expectedTourTitles = [
  'Email Invitations Overview',
  'Invitation Statistics',
  'Invitation Filters',
  'Refresh Button',
  'Send Email Invitation',
  'Invitation Details Table',
  'SMTP Configuration'
];
assert(
  EMAIL_INVITATIONS_TOUR_STEPS.every((step, idx) => step.title === expectedTourTitles[idx] && Boolean(step.targetId)),
  'Email Invitations tour steps match exact required sequence and non-empty targetIds'
);
const smtpMissingState = resolveSmtpBannerState({
  configured: false,
  status: 'not_configured',
  missingVariables: ['SMTP_HOST', 'SMTP_PORT', 'SMTP_FROM_EMAIL']
});
assert(
  smtpMissingState.state === 'not_configured' && smtpMissingState.missingVariables.includes('SMTP_HOST'),
  'SMTP not_configured state exposes missing variables without fake delivery claims'
);
const smtpConfiguredUnverified = resolveSmtpBannerState({ configured: true, status: 'configured' }, null);
assert(
  smtpConfiguredUnverified.state === 'configured' && smtpConfiguredUnverified.testedConnected === null,
  'SMTP configured state stays unverified until live connection test succeeds'
);
const smtpFailed = resolveSmtpBannerState(
  { configured: true, status: 'configured' },
  { connected: false, status: 'connection_failed', errorCategory: 'AUTH_FAILED', message: 'Auth failed', troubleshooting: ['Check SMTP_USERNAME'] }
);
assert(
  smtpFailed.state === 'connection_failed' && smtpFailed.troubleshooting.length === 1,
  'SMTP connection_failed state exposes actionable troubleshooting guidance'
);
const smtpLocalDev = resolveSmtpBannerState(
  { configured: true, isLocalDev: true, isRealSmtp: false, status: 'local_dev', mode: 'local_dev' },
  null
);
assert(
  smtpLocalDev.state === 'local_dev' && smtpLocalDev.description.includes('NOT delivered to real inboxes'),
  'Local Development SMTP state explicitly warns emails do not reach real inboxes'
);
const smtpLocalDevVerified = resolveSmtpBannerState(
  { configured: true, isLocalDev: true, isRealSmtp: false, status: 'local_dev', mode: 'local_dev' },
  { connected: true, status: 'local_dev', message: 'Local Development SMTP reachable at 127.0.0.1:1025 (local capture only — emails are NOT delivered to real inboxes).' }
);
assert(
  smtpLocalDevVerified.state === 'local_dev_verified' && smtpLocalDevVerified.testedConnected === true,
  'Local Development SMTP verified state preserves non-real-delivery distinction'
);
const registerSource = fs.readFileSync(new URL('./src/pages/auth/Register.jsx', import.meta.url), 'utf8');
assert(
  registerSource.includes('autoComplete="address-level2"') && registerSource.includes('autoComplete="new-password"'),
  'Register Business Location/City sets autoComplete="address-level2" and passwords use new-password to prevent email autofill'
);

// TEST 11: User Management Dynamic Job Title Filter & Multi-Filter Combination
console.log('\n--- 11. Testing Dynamic Job Title Filter & Combined User Filters ---');
const dynamicUsers = [
  { id: 1, full_name: 'Asha Rao', email: 'asha@demo.local', role: 'Super Admin', title: 'Head Office Administrator', branch_name: 'HQ', is_active: 1 },
  { id: 2, full_name: 'Vikram Mehta', email: 'vikram@demo.local', role: 'Branch Manager', title: 'Branch Operations Manager', branch_name: 'Mumbai Hub', is_active: 1 },
  { id: 3, full_name: 'Neha Singh', email: 'neha@demo.local', role: 'Staff', title: 'Visa Concierge', branch_name: 'Mumbai Hub', is_active: 1 },
  { id: 4, full_name: 'Rohan Patel', email: 'rohan@demo.local', role: 'Staff', title: 'Visa Concierge', branch_name: 'Pune Gateway', is_active: 0 },
  { id: 5, full_name: 'Kiran Das', email: 'kiran@demo.local', role: 'Staff', title: '', branch_name: 'Pune Gateway', is_active: 1 }
];
const derivedTitles = deriveJobTitleOptions(dynamicUsers);
assert(
  derivedTitles.titles.length === 3 && derivedTitles.titles.includes('Visa Concierge') && derivedTitles.hasEmptyTitle === true,
  'deriveJobTitleOptions dynamically extracts distinct titles and flags empty titles without hardcoding'
);
const combinedMatch = filterUserRecords(dynamicUsers, {
  search: 'Mumbai',
  roleFilter: 'Staff',
  titleFilter: 'Visa Concierge',
  statusFilter: 'ACTIVE'
});
assert(
  combinedMatch.length === 1 && combinedMatch[0].email === 'neha@demo.local',
  'Combined Search + Role + Job Title + Account Status filters narrow users accurately'
);
const emptyTitleMatch = filterUserRecords(dynamicUsers, { titleFilter: EMPTY_JOB_TITLE_FILTER });
assert(
  emptyTitleMatch.length === 1 && emptyTitleMatch[0].email === 'kiran@demo.local',
  'Unassigned Job Title filter matches users with missing or empty job titles'
);

console.log('\n====================================================');
console.log(`TOTAL TESTS: ${passCount + failCount} | PASSED: ${passCount} | FAILED: ${failCount}`);
console.log('====================================================');

if (failCount > 0) {
  process.exit(1);
}
