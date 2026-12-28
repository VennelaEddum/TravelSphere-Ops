import React, { useMemo, useState } from 'react';
import { Award, Ban, Building2, CalendarCheck, Coins, Download } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { useAuth } from '../../context/AuthContext';
import { ROLES } from '../../utils/rolePermissions';
import { PageHeader } from '../../components/common/PageHeader';
import { MetricCard } from '../../components/common/MetricCard';
import { Badge } from '../../components/common/Badge';
import { Button } from '../../components/common/Button';
import { EmptyState } from '../../components/common/EmptyState';
import { FinanceFilters, FinanceRequestState, getCurrentMonthRange } from '../../components/finance/FinanceFilters';
import { useFinanceDashboard } from '../../hooks/useFinanceDashboard';
import { formatCurrency, formatDate, formatNumber, formatPercent, formatNetAfterExpenses, formatRecordedExpenses } from '../../utils/formatters';
import { getPerformanceStatusDisplay } from '../../utils/performanceStatus';

const tooltipStyle = { backgroundColor: '#0f172a', color: '#fff', borderRadius: '8px', fontSize: '12px' };

export const BranchPerformance = () => {
  const { user, role } = useAuth();
  const initialRange = useMemo(getCurrentMonthRange, []);
  const [startDate, setStartDate] = useState(initialRange.startDate);
  const [endDate, setEndDate] = useState(initialRange.endDate);
  const [branchId, setBranchId] = useState(
    role === ROLES.BRANCH_MANAGER && user?.branchId ? String(user.branchId) : '',
  );
  const [franchiseId, setFranchiseId] = useState('');
  const [sortBy, setSortBy] = useState('revenue');
  const { summary, branches, trends, loading, error, refresh } = useFinanceDashboard({ branchId, franchiseId, startDate, endDate });

  const scopedBranches = franchiseId
    ? branches.filter((branch) => String(branch.franchise_id) === franchiseId)
    : branches;
  const displayBranches = branchId
    ? scopedBranches.filter((branch) => String(branch.branch_id) === branchId)
    : scopedBranches;
  const sortedBranches = [...displayBranches].sort((left, right) => {
    const sortValue = (branch) => {
      if (sortBy === 'achievement') return branch.target_achievement_percent ?? -1;
      if (sortBy === 'expenses') return Number(branch.expenses || 0);
      if (sortBy === 'net') return Number(branch.net_after_expenses || 0);
      if (sortBy === 'cancellation') return branch.cancellation_rate_percent ?? -1;
      return Number(branch.revenue || 0);
    };
    return sortValue(right) - sortValue(left);
  });
  const cancellationRate = summary?.cancellation_rate_percent ?? null;
  const achievement = summary?.target_achievement_percent ?? null;
  const hasData = trends.length > 0;

  const exportCsv = () => {
    const headers = ['Branch', 'Revenue', 'Target', 'Target Gap', 'Target Achievement (%)', 'Recorded Expenses', 'Net After Recorded Expenses', 'Expense Evidence Status', 'Bookings', 'Cancellations', 'Cancellation Rate (%)', 'Status'];
    const rows = sortedBranches.map((branch) => {
      const rate = branch.cancellation_rate_percent;
      const achievement = branch.target_achievement_percent;
      const netUnverifiable = branch.net_after_expenses == null
        || ['UNVERIFIABLE', 'NO_RECORDED_EXPENSES'].includes(branch.expense_evidence_status);
      return [
        branch.branch_name,
        branch.revenue,
        branch.target,
        branch.remaining_target_gap ?? '',
        achievement ?? '',
        branch.expenses == null || ['UNVERIFIABLE', 'NO_RECORDED_EXPENSES'].includes(branch.expense_evidence_status)
          ? 'UNVERIFIABLE'
          : branch.expenses,
        netUnverifiable ? 'UNVERIFIABLE' : branch.net_after_expenses,
        branch.expense_evidence_status || 'UNVERIFIABLE',
        branch.bookings,
        branch.cancellations,
        rate ?? '',
        branch.performance_status,
      ];
    });
    const content = [headers, ...rows].map((row) => row.map((value) => `"${String(value).replace(/"/g, '""')}"`).join(',')).join('\n');
    const url = URL.createObjectURL(new Blob([content], { type: 'text/csv;charset=utf-8;' }));
    const link = document.createElement('a');
    link.href = url;
    link.download = 'branch-performance.csv';
    link.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-5 sm:space-y-6">
      <PageHeader
        title="Branch Performance"
        subtitle="Compare recorded branch revenue, targets, bookings, and cancellations."
        breadcrumbs={[{ label: 'Overview', href: '/dashboard' }, { label: 'Branch Performance' }]}
        badge={<Badge variant="primary" size="sm">{role === ROLES.SUPER_ADMIN ? 'Network view' : role === ROLES.FRANCHISE_OWNER ? 'Franchise view' : 'Assigned branch'}</Badge>}
        actions={(
          <Button variant="secondary" icon={Download} onClick={exportCsv} disabled={!displayBranches.length}>
            Export CSV
          </Button>
        )}
      />

      <div data-tour-id="tour-performance-filters">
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
          onRefresh={refresh}
          loading={loading}
        />
      </div>
      <FinanceRequestState loading={loading} error={error} onRetry={refresh} />

      {loading || error ? null : !hasData ? (
        <EmptyState
          title="No performance records for this period"
          description="Choose another date range or branch. Performance metrics are calculated from recorded database entries."
        />
      ) : (
        <>
          <div data-tour-id="tour-performance-kpis" className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
            <MetricCard title="Branches in scope" value={loading ? '' : formatNumber(displayBranches.length)} subtext="Visible to your role" icon={Building2} variant="teal" loading={loading} />
            <MetricCard title="Total bookings" value={loading ? '' : formatNumber(summary?.bookings)} subtext="Performance records" icon={CalendarCheck} variant="navy" loading={loading} />
            <MetricCard title="Revenue vs target" value={loading ? '' : `${formatCurrency(summary?.revenue)} / ${formatCurrency(summary?.target)}`} subtext="Selected reporting period" icon={Coins} variant="emerald" loading={loading} />
            <MetricCard title="Target achievement" value={loading ? '' : (achievement === null ? '—' : formatPercent(achievement))} subtext={summary?.target ? 'Revenue divided by target' : 'No target recorded'} icon={Award} variant="indigo" loading={loading} />
            <MetricCard title="Cancellation rate" value={loading ? '' : (cancellationRate === null ? '—' : formatPercent(cancellationRate))} subtext={`${formatNumber(summary?.cancellations)} cancellations`} icon={Ban} variant="amber" loading={loading} />
            <MetricCard title="Remaining target gap" value={loading ? '' : summary?.target ? formatCurrency(Math.max(summary.target - summary.revenue, 0)) : 'N/A'} subtext="Zero when target is met" icon={Award} variant="rose" loading={loading} />
          </div>

          <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
            <section className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-sm sm:p-5">
              <h2 className="text-sm font-bold text-slate-900">Revenue vs target by branch</h2>
              <p className="mb-4 mt-1 text-xs text-slate-500">Totals for the selected reporting period</p>
              {displayBranches.length ? (
                <div className="h-72 min-w-0">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={displayBranches} margin={{ top: 8, right: 8, left: 4, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="branch_name" tick={{ fontSize: 11 }} />
                      <YAxis tickFormatter={(value) => `₹${Math.round(value / 1000)}k`} tick={{ fontSize: 11 }} />
                      <Tooltip formatter={(value) => formatCurrency(value)} contentStyle={tooltipStyle} />
                      <Legend />
                      <Bar dataKey="revenue" name="Revenue" fill="#0d9488" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="target" name="Target" fill="#94a3b8" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : <p className="py-14 text-center text-sm text-slate-500">No branches in this scope.</p>}
            </section>

            <section className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-sm sm:p-5">
              <h2 className="text-sm font-bold text-slate-900">Daily revenue trend</h2>
              <p className="mb-4 mt-1 text-xs text-slate-500">Revenue and target totals by date</p>
              {trends.length ? (
                <div className="h-72 min-w-0">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={trends} margin={{ top: 8, right: 8, left: 4, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="date" tickFormatter={formatDate} tick={{ fontSize: 11 }} />
                      <YAxis tickFormatter={(value) => `₹${Math.round(value / 1000)}k`} tick={{ fontSize: 11 }} />
                      <Tooltip labelFormatter={formatDate} formatter={(value) => formatCurrency(value)} contentStyle={tooltipStyle} />
                      <Legend />
                      <Line type="monotone" dataKey="revenue" name="Revenue" stroke="#0d9488" strokeWidth={2.5} dot={false} />
                      <Line type="monotone" dataKey="target" name="Target" stroke="#64748b" strokeWidth={2} dot={false} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              ) : <p className="py-14 text-center text-sm text-slate-500">No dated records match these filters.</p>}
            </section>
          </div>

          <section className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-sm sm:p-5">
            <h2 className="text-sm font-bold text-slate-900">Bookings and cancellations</h2>
            <p className="mb-4 mt-1 text-xs text-slate-500">Daily counts from performance records</p>
            {trends.some((trend) => trend.bookings || trend.cancellations) ? (
              <div className="h-64 min-w-0">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={trends} margin={{ top: 8, right: 8, left: 4, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="date" tickFormatter={formatDate} tick={{ fontSize: 11 }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                    <Tooltip labelFormatter={formatDate} contentStyle={tooltipStyle} />
                    <Legend />
                    <Line type="monotone" dataKey="bookings" name="Bookings" stroke="#0d9488" strokeWidth={2.5} dot={false} />
                    <Line type="monotone" dataKey="cancellations" name="Cancellations" stroke="#f43f5e" strokeWidth={2} dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            ) : <p className="py-12 text-center text-sm text-slate-500">No booking or cancellation counts match these filters.</p>}
          </section>

          <section data-tour-id="tour-performance-table" className="overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-sm">
            <div className="border-b border-slate-100 p-4 sm:p-5">
              <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <h2 className="text-sm font-bold text-slate-900">Branch performance details</h2>
                  <p className="mt-1 text-xs text-slate-500">Net is revenue less recorded expenses only.</p>
                </div>
                <label className="text-xs font-medium text-slate-600">Sort by
                  <select aria-label="Sort branches by" value={sortBy} onChange={(event) => setSortBy(event.target.value)} className="ml-2 rounded-lg border border-slate-200 bg-slate-50 px-2 py-1.5 text-xs text-slate-800">
                    <option value="revenue">Revenue</option><option value="achievement">Target achievement</option>
                    <option value="expenses">Expenses</option><option value="net">Net after expenses</option>
                    <option value="cancellation">Cancellation rate</option>
                  </select>
                </label>
              </div>
            </div>
            {displayBranches.length ? (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[760px] text-left text-xs sm:text-sm">
                  <thead className="bg-slate-50 text-[10px] uppercase tracking-wide text-slate-500">
                    <tr><th className="px-4 py-3">Rank</th><th className="px-4 py-3">Branch</th><th className="px-4 py-3 text-right">Revenue</th><th className="px-4 py-3 text-right">Target</th><th className="px-4 py-3 text-right">Gap</th><th className="px-4 py-3 text-right">Achievement</th><th className="px-4 py-3 text-right">Expenses</th><th className="px-4 py-3 text-right">Net after expenses</th><th className="px-4 py-3 text-right">Bookings</th><th className="px-4 py-3 text-right">Cancellation rate</th><th className="px-4 py-3">Status</th></tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {sortedBranches.map((branch, index) => {
                      const branchAchievement = branch.target_achievement_percent;
                      const branchCancellationRate = branch.cancellation_rate_percent;
                      const branchGap = branch.remaining_target_gap;
                      const statusDisplay = getPerformanceStatusDisplay(branch.performance_status);
                      return (
                        <tr key={branch.branch_id}>
                          <td className="px-4 py-3 text-slate-500">{branch.revenue_rank ?? index + 1}</td>
                          <td className="px-4 py-3 font-semibold text-slate-800">{branch.branch_name}</td>
                          <td className="px-4 py-3 text-right">{formatCurrency(branch.revenue)}</td>
                          <td className="px-4 py-3 text-right">{formatCurrency(branch.target)}</td>
                          <td className="px-4 py-3 text-right">{branchGap === null ? 'N/A' : formatCurrency(branchGap)}</td>
                          <td className="px-4 py-3 text-right">{branchAchievement === null ? '—' : formatPercent(branchAchievement)}</td>
                          <td className="px-4 py-3 text-right">{formatRecordedExpenses(branch.expenses, branch.expense_evidence_status)}</td>
                          <td className="px-4 py-3 text-right">{formatNetAfterExpenses(branch.net_after_expenses, branch.expense_evidence_status)}</td>
                          <td className="px-4 py-3 text-right">{formatNumber(branch.bookings)}</td>
                          <td className="px-4 py-3 text-right">{branchCancellationRate === null ? '—' : formatPercent(branchCancellationRate)}</td>
                          <td className="px-4 py-3"><Badge variant={statusDisplay.variant} size="sm">{statusDisplay.label}</Badge></td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            ) : <p className="p-6 text-center text-sm text-slate-500">No branch performance records available.</p>}
          </section>
        </>
      )}
    </div>
  );
};
