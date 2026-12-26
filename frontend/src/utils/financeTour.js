// Role-scoped guided tour definitions for the Finance & Branch Performance
// workspace. Every step targets a control that is actually visible for that
// role: the Reports & Analytics tab is only rendered for Super Admin and
// Franchise Owner, so Branch Manager steps exclude it, and Staff/unknown
// roles only receive the access-restriction notice (the /finance-performance
// route itself already blocks Staff).

export const RESTRICTED_FINANCE_TOUR_STEPS = [
  {
    title: 'Finance access is restricted',
    description: 'Finance & Branch Performance is available to Super Admin, Franchise Owner, and Branch Manager roles only. Staff accounts cannot view financial data, run analyses, or action recommendations.',
    tab: 'current',
    targetId: 'tour-tabs',
  },
];

const financeTourSteps = (scopeDescription, includeReports) => [
  {
    title: 'Finance & Branch Performance',
    description: `This workspace combines branch performance, finance analytics, recommendations, and the what-if simulator. Your view is scoped to ${scopeDescription}.`,
    tab: 'current',
    targetId: 'tour-tabs',
  },
  {
    title: 'Branch Performance Tab',
    description: 'Open Branch Performance to review per-branch revenue, targets, bookings, cancellations, and status pills for the selected period.',
    tab: 'performance',
    targetId: 'tour-tab-performance',
  },
  {
    title: 'Performance Filters',
    description: `Narrow the report by franchise, branch, and date range. As ${scopeDescription === 'network-wide' ? 'Super Admin' : 'your role'}, you only see records inside your authorized scope.`,
    tab: 'performance',
    targetId: 'tour-performance-filters',
    fallbackTargetId: 'tour-performance-kpis',
  },
  {
    title: 'Status Pills & Risk Bands',
    description: 'Each branch shows a status pill: No target, Target achieved, On track (WATCH, 90%+), Watch/At risk (80-90%), or At risk (below 80%).',
    tab: 'performance',
    targetId: 'tour-performance-table',
    fallbackTargetId: 'tour-performance-kpis',
  },
  {
    title: 'Finance & Revenue Tab',
    description: 'Open Finance & Revenue for recorded revenue, expenses, net-after-expenses, and trend charts.',
    tab: 'finance',
    targetId: 'tour-tab-finance',
  },
  {
    title: 'Finance Filters',
    description: 'Filter by franchise, branch, expense category, and date range. Branch Managers are fixed to their assigned branch; Franchise Owners stay inside their franchise.',
    tab: 'finance',
    targetId: 'tour-finance-filters',
  },
  {
    title: 'Finance KPIs',
    description: 'Review revenue, recorded expenses, net after expenses, target achievement, bookings, and cancellation rate for the selected scope.',
    tab: 'finance',
    targetId: 'tour-finance-kpis',
  },
  {
    title: 'Analyze Finance (AI)',
    description: 'Run the finance agent on the filtered data. Answers are grounded in recorded figures and clearly mark anything UNVERIFIABLE instead of guessing.',
    tab: 'finance',
    targetId: 'tour-agent-panel',
    fallbackTargetId: 'tour-finance-kpis',
  },
  {
    title: 'Dataset Transparency',
    description: 'Branches without expense records show UNVERIFIABLE — missing data is never displayed as zero. Check the recorded-expenses table for the evidence behind each figure.',
    tab: 'finance',
    targetId: 'tour-finance-expenses',
    fallbackTargetId: 'tour-finance-kpis',
  },
  {
    title: 'Recommendations Tab',
    description: 'Open Recommendations to generate rule-based actions from revenue, cancellation, and expense thresholds in your scope.',
    tab: 'recommendations',
    targetId: 'tour-tab-recommendations',
  },
  {
    title: 'Verify a Finance Claim',
    description: 'Use Verify Claim to check a reported number against the recorded dataset; mismatches are flagged with the exact evidence.',
    tab: 'recommendations',
    targetId: 'tour-verify-claims',
    fallbackTargetId: 'tour-rec-filters',
  },
  {
    title: 'Generate Recommendations',
    description: 'Generate scans the selected period and creates recommendations only for branches crossing risk thresholds; duplicates within 30 days are suppressed.',
    tab: 'recommendations',
    targetId: 'tour-generate-button',
    fallbackTargetId: 'tour-rec-filters',
  },
  {
    title: 'Review, Outcome & Feedback',
    description: 'Pending recommendations can be approved (creating a branch task) or rejected with a reason. Approved items track outcome metrics and accept completion feedback.',
    tab: 'recommendations',
    targetId: 'tour-rec-list',
    fallbackTargetId: 'tour-rec-filters',
  },
  {
    title: 'What-If Simulator',
    description: 'Model revenue, expense, and booking scenarios before committing to a branch decision.',
    tab: 'simulator',
    targetId: 'tour-tab-simulator',
  },
  ...(includeReports ? [
    {
      title: 'Reports & Analytics',
      description: 'Open Reports & Analytics for exportable performance, finance, booking manifest, package occupancy, and satisfaction reports.',
      tab: 'reports',
      targetId: 'tour-tab-reports',
    },
    {
      title: 'CSV Export & Scheduled Reports',
      description: 'Export the active report as CSV or save a recurring report schedule. Schedules are stored durably; automated email delivery is not yet enabled.',
      tab: 'reports',
      targetId: 'tour-export-csv',
      fallbackTargetId: 'tour-reports-tabs',
    },
  ] : []),
];

const FINANCE_TOUR_STEPS_BY_ROLE = {
  'Super Admin': financeTourSteps('the full network', true),
  'Franchise Owner': financeTourSteps('your franchise', true),
  'Branch Manager': financeTourSteps('your assigned branch', false),
  Staff: RESTRICTED_FINANCE_TOUR_STEPS,
};

/**
 * Return the guided-tour steps authorized for a role.
 * 'Franchise Manager' aliases to Branch Manager (same as the workforce tour);
 * missing or unknown roles fall back to the restricted notice so no
 * unauthorized finance action is ever highlighted.
 */
export const getFinanceTourSteps = (role) => {
  const normalized = role === 'Franchise Manager' ? 'Branch Manager' : role;
  return FINANCE_TOUR_STEPS_BY_ROLE[normalized] || RESTRICTED_FINANCE_TOUR_STEPS;
};
