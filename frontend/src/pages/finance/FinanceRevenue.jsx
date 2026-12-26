import React, { useMemo, useState } from 'react';
import { Coins, TrendingDown, TrendingUp, Building2, Receipt, UserRound } from 'lucide-react';
import {
  ResponsiveContainer,
  Area,
  AreaChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { useAuth } from '../../context/AuthContext';
import { ROLES } from '../../utils/rolePermissions';
import { PageHeader } from '../../components/common/PageHeader';
import { MetricCard } from '../../components/common/MetricCard';
import { EmptyState } from '../../components/common/EmptyState';
import { FinanceFilters, FinanceRequestState, getCurrentMonthRange } from '../../components/finance/FinanceFilters';
import { FinanceAgentPanel } from '../../components/finance/FinanceAgentPanel';
import { useFinanceDashboard } from '../../hooks/useFinanceDashboard';
import { formatCurrency, formatDate, formatNumber, formatPercent, formatNetAfterExpenses, formatRecordedExpenses } from '../../utils/formatters';

const CATEGORY_COLORS = ['#0d9488', '#3b82f6', '#8b5cf6', '#f59e0b', '#10b981', '#f43f5e', '#64748b'];

const chartTooltipStyle = {
  backgroundColor: '#0f172a',
  color: '#fff',
  borderRadius: '8px',
  fontSize: '12px',
};

export const FinanceRevenue = () => {
  const { user, role } = useAuth();
  const initialRange = useMemo(getCurrentMonthRange, []);
  const [startDate, setStartDate] = useState(initialRange.startDate);
  const [endDate, setEndDate] = useState(initialRange.endDate);
  const [branchId, setBranchId] = useState(
    role === ROLES.BRANCH_MANAGER && user?.branchId ? String(user.branchId) : '',
  );
  const [franchiseId, setFranchiseId] = useState('');
  const [category, setCategory] = useState('');
  const { summary, branches, trends, trendChangePercent, expenses, allExpenses, loading, error, refresh } = useFinanceDashboard(
    { branchId, franchiseId, startDate, endDate, category },
    { includeExpenses: true },
  );

  const availableCategories = [...new Set(allExpenses.map((expense) => expense.category).filter(Boolean))].sort();
  const expenseBreakdown = (summary?.expense_categories || []).map((entry, index) => ({
    name: entry.category,
    amount: Number(entry.amount || 0),
    fill: CATEGORY_COLORS[index % CATEGORY_COLORS.length],
  }));
  const franchiseBranches = franchiseId
    ? branches.filter((branch) => String(branch.franchise_id) === franchiseId)
    : branches;
  const branchResults = branchId
    ? franchiseBranches.filter((branch) => String(branch.branch_id) === branchId)
    : franchiseBranches;
  const targetAchievement = summary?.target_achievement_percent ?? null;
  const hasData = trends.length > 0 || allExpenses.length > 0;

  return (
    <div className="space-y-5 sm:space-y-6">
      <PageHeader
        title="Finance & Revenue"
        subtitle="Recorded branch revenue, targets, and operating expenses from the finance database."
        breadcrumbs={[{ label: 'Overview', href: '/dashboard' }, { label: 'Finance & Revenue' }]}
        badge={<span className="rounded-full border border-teal-200 bg-teal-50 px-2.5 py-1 text-[11px] font-semibold text-teal-700">{role}</span>}
      />

      <div data-tour-id="tour-finance-filters">
        <FinanceFilters
          role={role}
          branches={branches}
          branchId={branchId}
          franchiseId={franchiseId}
          onFranchiseChange={(value) => { setFranchiseId(value); setBranchId(''); }}
          onBranchChange={setBranchId}
          startDate={startDate}
          endDate={endDate}
          onStartDateChange={setStartDate}
          onEndDateChange={setEndDate}
          category={category}
          onCategoryChange={setCategory}
          categories={availableCategories}
          onRefresh={refresh}
          loading={loading}
        />
      </div>

      <FinanceRequestState loading={loading} error={error} onRetry={refresh} />

      {!error && (
        <div data-tour-id="tour-agent-panel">
          <FinanceAgentPanel startDate={startDate} endDate={endDate} branchId={branchId} />
        </div>
      )}

      {loading || error ? null : !hasData ? (
        <EmptyState
          title="No finance records for this period"
          description="Try a different date range or branch. The dashboard only displays records entered in the finance and performance database."
        />
      ) : (
        <>
          <div data-tour-id="tour-finance-kpis" className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <MetricCard
              title="Total revenue"
              value={loading ? '' : formatCurrency(summary?.revenue)}
              subtext="From recorded branch performance"
              icon={Coins}
              variant="teal"
              loading={loading}
            />
            <MetricCard
              title="Total expenses"
              value={loading ? '' : formatRecordedExpenses(summary?.expenses, summary?.expense_evidence_status)}
              subtext="Recorded finance expenses"
              icon={TrendingDown}
              variant="amber"
              loading={loading}
            />
            <MetricCard
              title="Net after recorded expenses"
              value={loading ? '' : formatNetAfterExpenses(summary?.net_after_expenses, summary?.expense_evidence_status)}
              subtext={summary?.expense_evidence_status === 'UNVERIFIABLE' || summary?.expense_evidence_status === 'NO_RECORDED_EXPENSES' ? 'No recorded expenses found; net is unverifiable' : 'Revenue less recorded expenses'}
              icon={TrendingUp}
              variant="emerald"
              loading={loading}
            />
            <MetricCard
              title="Target achievement"
              value={loading ? '' : (targetAchievement === null ? '—' : formatPercent(targetAchievement))}
              subtext={summary?.target ? `Target ${formatCurrency(summary.target)}` : 'No target recorded'}
              icon={Building2}
              variant="navy"
              loading={loading}
            />
            <MetricCard
              title="Revenue target"
              value={loading ? '' : summary?.target ? formatCurrency(summary.target) : 'N/A'}
              subtext="For the selected date range"
              icon={Building2}
              variant="navy"
              loading={loading}
            />
            <MetricCard
              title="Branches in scope"
              value={loading ? '' : formatNumber(summary?.branch_count)}
              subtext="Branches visible to your role and filters"
              icon={Building2}
              variant="indigo"
              loading={loading}
            />
            <MetricCard
              title="Average revenue per branch"
              value={loading ? '' : summary?.average_revenue_per_branch == null ? 'N/A' : formatCurrency(summary.average_revenue_per_branch)}
              subtext="Total revenue divided by branches in scope"
              icon={Coins}
              variant="emerald"
              loading={loading}
            />
            <MetricCard
              title="Remaining target gap"
              value={loading ? '' : summary?.remaining_target_gap === null ? 'N/A' : formatCurrency(summary?.remaining_target_gap)}
              subtext="Zero when target is met"
              icon={TrendingDown}
              variant="amber"
              loading={loading}
            />
            <MetricCard
              title="Bookings"
              value={loading ? '' : formatNumber(summary?.bookings)}
              subtext="From daily performance records"
              icon={Receipt}
              variant="indigo"
              loading={loading}
            />
            <MetricCard
              title="Cancellation rate"
              value={loading ? '' : summary?.cancellation_rate_percent == null ? 'N/A' : formatPercent(summary.cancellation_rate_percent)}
              subtext={`${formatNumber(summary?.cancellations)} cancellations`}
              icon={Receipt}
              variant="indigo"
              loading={loading}
            />
            <MetricCard
              title="Revenue change"
              value={loading ? '' : trendChangePercent == null ? 'N/A' : formatPercent(trendChangePercent)}
              subtext="First to last recorded day in range"
              icon={TrendingUp}
              variant="teal"
              loading={loading}
            />
          </div>

          <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
            <section className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-sm sm:p-5 xl:col-span-7">
              <div className="mb-4">
                <h2 className="text-sm font-bold text-slate-900">Revenue and recorded expense trends</h2>
                <p className="mt-1 text-xs text-slate-500">Daily totals for the selected period</p>
              </div>
              {trends.length ? (
                <div className="h-72 min-w-0">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={trends} margin={{ top: 8, right: 8, left: 4, bottom: 0 }}>
                      <defs>
                        <linearGradient id="financeRevenueFill" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#0d9488" stopOpacity={0.28} />
                          <stop offset="95%" stopColor="#0d9488" stopOpacity={0.02} />
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="date" tickFormatter={formatDate} tick={{ fontSize: 11 }} />
                      <YAxis tickFormatter={(value) => `₹${Math.round(value / 1000)}k`} tick={{ fontSize: 11 }} />
                      <Tooltip labelFormatter={formatDate} formatter={(value) => formatCurrency(value)} contentStyle={chartTooltipStyle} />
                      <Legend />
                      <Area type="monotone" dataKey="revenue" name="Revenue" stroke="#0d9488" strokeWidth={2.5} fill="url(#financeRevenueFill)" />
                      <Area type="monotone" dataKey="expenses" name="Recorded expenses" stroke="#f59e0b" strokeWidth={2} fill="#f59e0b" fillOpacity={0.12} />
                      <Area type="monotone" dataKey="net_after_expenses" name="Net after recorded expenses" stroke="#3b82f6" strokeWidth={2} fill="#3b82f6" fillOpacity={0.08} />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              ) : <p className="py-16 text-center text-sm text-slate-500">No dated revenue or expense records match these filters.</p>}
            </section>

            <section className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-sm sm:p-5 xl:col-span-5">
              <div className="mb-4">
                <h2 className="text-sm font-bold text-slate-900">Expense category breakdown</h2>
                <p className="mt-1 text-xs text-slate-500">Based on recorded expense entries and the selected category filter</p>
              </div>
              {expenseBreakdown.length ? (
                <>
                  <div className="h-56 min-w-0">
                    <ResponsiveContainer width="100%" height="100%">
                      <PieChart>
                        <Pie data={expenseBreakdown} dataKey="amount" nameKey="name" innerRadius={52} outerRadius={82} paddingAngle={2}>
                          {expenseBreakdown.map((entry) => <Cell key={entry.name} fill={entry.fill} />)}
                        </Pie>
                        <Tooltip formatter={(value) => formatCurrency(value)} contentStyle={chartTooltipStyle} />
                      </PieChart>
                    </ResponsiveContainer>
                  </div>
                  <div className="mt-2 space-y-2">
                    {expenseBreakdown.map((entry) => (
                      <div key={entry.name} className="flex items-center justify-between gap-3 text-xs">
                        <span className="flex min-w-0 items-center gap-2 text-slate-600">
                          <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ backgroundColor: entry.fill }} />
                          <span className="truncate">{entry.name}</span>
                        </span>
                        <span className="shrink-0 font-semibold text-slate-900">{formatCurrency(entry.amount)}</span>
                      </div>
                    ))}
                  </div>
                </>
              ) : <p className="py-16 text-center text-sm text-slate-500">No expense categories have entries for these filters.</p>}
            </section>
          </div>

          <section className="overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-sm">
            <div className="border-b border-slate-100 p-4 sm:p-5">
              <h2 className="text-sm font-bold text-slate-900">Branch revenue and expenses</h2>
              <p className="mt-1 text-xs text-slate-500">Net is calculated as recorded revenue minus recorded finance expenses; it is not a full audited profit figure.</p>
            </div>
            {branchResults.length ? (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[620px] text-left text-xs sm:text-sm">
                  <thead className="bg-slate-50 text-[10px] uppercase tracking-wide text-slate-500">
                    <tr>
                      <th className="px-4 py-3">Branch</th><th className="px-4 py-3 text-right">Revenue</th>
                      <th className="px-4 py-3 text-right">Target</th><th className="px-4 py-3 text-right">Expenses</th>
                      <th className="px-4 py-3 text-right">Net after expenses</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {branchResults.map((branch) => (
                      <tr key={branch.branch_id}>
                        <td className="px-4 py-3 font-semibold text-slate-800">{branch.branch_name}</td>
                        <td className="px-4 py-3 text-right">{formatCurrency(branch.revenue)}</td>
                        <td className="px-4 py-3 text-right">{formatCurrency(branch.target)}</td>
                        <td className="px-4 py-3 text-right">{formatRecordedExpenses(branch.expenses, branch.expense_evidence_status)}</td>
                        <td className="px-4 py-3 text-right font-semibold text-teal-700">{formatNetAfterExpenses(branch.net_after_expenses, branch.expense_evidence_status)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <p className="p-6 text-center text-sm text-slate-500">No branches are available in this scope.</p>}
          </section>

          <section data-tour-id="tour-finance-expenses" className="overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-sm">
            <div className="border-b border-slate-100 p-4 sm:p-5">
              <h2 className="text-sm font-bold text-slate-900">Recorded expenses</h2>
              <p className="mt-1 text-xs text-slate-500">Showing the latest {Math.min(expenses.length, 10)} of {formatNumber(expenses.length)} matching entries.</p>
            </div>
            {expenses.length ? (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[680px] text-left text-xs sm:text-sm">
                  <thead className="bg-slate-50 text-[10px] uppercase tracking-wide text-slate-500">
                    <tr><th className="px-4 py-3">Date</th><th className="px-4 py-3">Branch</th><th className="px-4 py-3">Category</th><th className="px-4 py-3">Description</th><th className="px-4 py-3 text-right">Amount</th></tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {expenses.slice(0, 10).map((expense) => (
                      <tr key={expense.expense_id}>
                        <td className="whitespace-nowrap px-4 py-3">{formatDate(expense.expense_date)}</td>
                        <td className="px-4 py-3">{expense.branch_name}</td>
                        <td className="px-4 py-3">{expense.category}</td>
                        <td className="max-w-xs truncate px-4 py-3">{expense.description}</td>
                        <td className="px-4 py-3 text-right font-semibold">{formatCurrency(expense.amount)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <p className="p-6 text-center text-sm text-slate-500">No expense entries match this category and date range.</p>}
          </section>
        </>
      )}

      <section className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-sm sm:p-5">
        <div className="flex flex-wrap items-start gap-3">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-teal-50 text-teal-600">
            <UserRound className="h-4 w-4" />
          </div>
          <div className="min-w-0">
            <h2 className="text-sm font-bold text-slate-900">Module Contributors</h2>
            <p className="mt-1 text-xs text-slate-500">
              Module 2 – Finance Agent · Finance &amp; Analytics
            </p>
            <dl className="mt-3 grid grid-cols-1 gap-x-6 gap-y-1 text-xs sm:grid-cols-2">
              <div className="flex gap-2">
                <dt className="shrink-0 font-semibold text-slate-600">Name:</dt>
                <dd className="text-slate-800">Shambhavi Trivedi</dd>
              </div>
              <div className="flex gap-2">
                <dt className="shrink-0 font-semibold text-slate-600">Designation:</dt>
                <dd className="text-slate-800">Finance Module Contributor</dd>
              </div>
              <div className="flex gap-2">
                <dt className="shrink-0 font-semibold text-slate-600">Department:</dt>
                <dd className="text-slate-800">Finance &amp; Analytics</dd>
              </div>
              <div className="flex gap-2">
                <dt className="shrink-0 font-semibold text-slate-600">Responsibility:</dt>
                <dd className="text-slate-800">Finance Agent Development &amp; Enhancements</dd>
              </div>
            </dl>
          </div>
        </div>
      </section>
    </div>
  );
};
