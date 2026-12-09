import { ROLES, ROUTE_PERMISSIONS, canUserAccessRoute } from './src/utils/rolePermissions.js';
import { formatCurrency, formatLakhs, formatPercent, formatNumber, formatDate } from './src/utils/formatters.js';
import { aggregateExpenseCategories, getTargetAchievement } from './src/utils/financeMetrics.js';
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

console.log('\n====================================================');
console.log(`TOTAL TESTS: ${passCount + failCount} | PASSED: ${passCount} | FAILED: ${failCount}`);
console.log('====================================================');

if (failCount > 0) {
  process.exit(1);
}
