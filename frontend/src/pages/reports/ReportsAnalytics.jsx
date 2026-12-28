import React, { useEffect, useState } from 'react';
import { useAuth } from '../../context/AuthContext';
import { ROLES } from '../../utils/rolePermissions';
import {
  FileText,
  Download,
  Building2,
  Filter,
  Search,
  Printer,
  Mail,
  CheckCircle2,
  BarChart3,
  DollarSign,
  Package,
  Star,
  Layers,
  ArrowUpDown,
  TrendingUp,
} from 'lucide-react';
import { PageHeader } from '../../components/common/PageHeader';
import { MetricCard } from '../../components/common/MetricCard';
import { Badge } from '../../components/common/Badge';
import { Button } from '../../components/common/Button';
import { Modal } from '../../components/common/Modal';
import { EmptyState } from '../../components/common/EmptyState';
import { INITIAL_PACKAGES } from '../../mock/packageData';
import { BRANCH_SATISFACTION } from '../../mock/feedbackData';
import { formatCurrency, formatNumber, formatPercent, formatDate, formatNetAfterExpenses, formatRecordedExpenses } from '../../utils/formatters';
import { useFinanceDashboard } from '../../hooks/useFinanceDashboard';
import { FinanceFilters, FinanceRequestState, getCurrentMonthRange } from '../../components/finance/FinanceFilters';
import { getFinanceBranches } from '../../api/financeApi';
import { fetchScopedBookings } from '../../api/authApi';
import { createReportSchedule, getReportSchedules } from '../../api/reportsApi';
import { getFinanceReportCsv } from '../../utils/financeMetrics';
import { getPerformanceStatusDisplay } from '../../utils/performanceStatus';

export const ReportsAnalytics = () => {
  const { user, role, selectedBranch } = useAuth();

  const userBranch = (role === ROLES.FRANCHISE_OWNER || role === ROLES.FRANCHISE_MANAGER)
    ? (user?.branchName || 'Mumbai')
    : selectedBranch;

  // Active Report Tab: 'performance' | 'finance' | 'bookings' | 'packages' | 'satisfaction'
  const [activeReportTab, setActiveReportTab] = useState('performance');
  const [searchQuery, setSearchQuery] = useState('');

  // Finance scope & period filters (shared by performance and finance reports)
  const [initialPeriod] = useState(getCurrentMonthRange);
  const [startDate, setStartDate] = useState(initialPeriod.startDate);
  const [endDate, setEndDate] = useState(initialPeriod.endDate);
  const [branchId, setBranchId] = useState(role === ROLES.BRANCH_MANAGER && user?.branchId ? String(user.branchId) : '');
  const [franchiseId, setFranchiseId] = useState('');
  const financeDashboard = useFinanceDashboard({ startDate, endDate, branchId, franchiseId });

  // Authorized branch/franchise options for the filter dropdowns. Fetched once
  // per user without the active branch/franchise selection so the option lists
  // do not collapse after a filter is applied. The backend scopes this list to
  // the caller's role (Super Admin: network, Franchise Owner: own franchise,
  // Branch Manager: assigned branch only).
  const [scopeBranches, setScopeBranches] = useState([]);
  useEffect(() => {
    const controller = new AbortController();
    getFinanceBranches({}, { signal: controller.signal })
      .then((response) => {
        if (!controller.signal.aborted) setScopeBranches(response.branches || []);
      })
      .catch(() => {
        if (!controller.signal.aborted) setScopeBranches([]);
      });
    return () => controller.abort();
  }, [user?.id, role]);

  // Schedule report modal state — schedules are persisted server-side; no
  // email is sent because no digest delivery pipeline exists yet.
  const [isScheduleOpen, setIsScheduleOpen] = useState(false);
  const [scheduleFreq, setScheduleFreq] = useState('Weekly');
  const [scheduleFormat, setScheduleFormat] = useState('CSV');
  const [scheduleEmail, setScheduleEmail] = useState(user?.email || '');
  const [scheduleSaving, setScheduleSaving] = useState(false);
  const [scheduleError, setScheduleError] = useState('');
  const [scheduleSaved, setScheduleSaved] = useState(null);
  const [savedSchedules, setSavedSchedules] = useState([]);

  // Live bookings manifest — the backend enforces role/branch/franchise scope.
  const [liveBookings, setLiveBookings] = useState([]);
  const [bookingsLoading, setBookingsLoading] = useState(false);
  const [bookingsError, setBookingsError] = useState('');
  const [bookingsLoaded, setBookingsLoaded] = useState(false);

  // 1. Filtered Data by Branch & Search Query
  const filterByBranch = (list, branchField = 'branch') => {
    if (userBranch === 'All Branches') return list;
    return list.filter((item) => item[branchField] === userBranch);
  };

  // Finance branches are already scoped by the backend for the authenticated role.
  const financeFiltered = (financeDashboard.branches || [])
    .filter((branch) => branch.branch_name.toLowerCase().includes(searchQuery.toLowerCase()));
  const financeTotals = financeDashboard.summary || { revenue: 0, expenses: 0, target: 0, net_after_expenses: 0 };
  const financeAchievement = financeTotals.target_achievement_percent ?? null;
  const hasFinanceRecords = financeFiltered.some((branch) => [
    branch.revenue,
    branch.expenses,
    branch.target,
    branch.bookings,
    branch.cancellations,
  ].some((value) => Number(value || 0) !== 0));
  const performanceFiltered = financeFiltered.map((branch) => {
    const statusDisplay = getPerformanceStatusDisplay(branch.performance_status);
    return {
      ...branch,
      branch: branch.branch_name,
      achievement: branch.target_achievement_percent,
      cancelRate: branch.cancellation_rate_percent,
      status: statusDisplay.label,
      statusVariant: statusDisplay.variant,
    };
  });

  // Bookings Report Data — live API records scoped by the backend to the
  // caller's role (Staff: own bookings, Branch Manager: own branch,
  // Franchise Owner: own franchise, Super Admin: network or requested scope).
  useEffect(() => {
    if (activeReportTab !== 'bookings' || bookingsLoaded) return;
    const controller = new AbortController();
    setBookingsLoading(true);
    setBookingsError('');
    fetchScopedBookings()
      .then((response) => {
        if (controller.signal.aborted) return;
        const rows = (response.bookings || []).map((booking) => ({
          id: booking.booking_reference || `BK-${booking.booking_id}`,
          customerName: booking.customer_name || 'Unknown customer',
          branch: booking.branch_name || 'Unassigned',
          tourPackage: booking.package_name || '—',
          pax: booking.pax ?? 0,
          amount: booking.amount ?? 0,
          paymentStatus: booking.payment_status || 'Pending',
          travelDate: booking.travel_date ? formatDate(booking.travel_date) : '—',
        }));
        setLiveBookings(rows);
        setBookingsLoaded(true);
      })
      .catch((requestError) => {
        if (!controller.signal.aborted) setBookingsError(requestError?.message || 'Unable to load bookings.');
      })
      .finally(() => {
        if (!controller.signal.aborted) setBookingsLoading(false);
      });
    return () => controller.abort();
  }, [activeReportTab, bookingsLoaded]);

  const bookingsFiltered = liveBookings.filter((item) =>
    item.id.toLowerCase().includes(searchQuery.toLowerCase()) ||
    item.customerName.toLowerCase().includes(searchQuery.toLowerCase()) ||
    item.tourPackage.toLowerCase().includes(searchQuery.toLowerCase())
  );

  // Package Occupancy Report Data
  const packagesFiltered = INITIAL_PACKAGES.filter((item) =>
    item.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
    item.destination.toLowerCase().includes(searchQuery.toLowerCase())
  );

  // Feedback Report Data
  const feedbackFiltered = filterByBranch(BRANCH_SATISFACTION).filter((item) =>
    item.branch.toLowerCase().includes(searchQuery.toLowerCase())
  );

  // 2. Real CSV Download Generator
  const handleExportCSV = () => {
    let csvHeaders = [];
    let csvRows = [];
    let filename = `travelsphere-ops-${activeReportTab}-report.csv`;

    if (activeReportTab === 'performance') {
      csvHeaders = ['Branch', 'Target (INR)', 'Revenue (INR)', 'Bookings', 'Cancellations', 'Cancellation Rate (%)', 'Achievement (%)', 'Status'];
      csvRows = performanceFiltered.map((r) => [
        r.branch, r.target, r.revenue, r.bookings, r.cancellations,
        r.cancelRate === null ? '' : `${r.cancelRate}%`,
        r.achievement === null ? '' : `${r.achievement}%`,
        r.status,
      ]);
    } else if (activeReportTab === 'finance') {
      const financeCsv = getFinanceReportCsv(financeFiltered);
      csvHeaders = financeCsv.headers;
      csvRows = financeCsv.rows;
    } else if (activeReportTab === 'bookings') {
      csvHeaders = ['Booking ID', 'Customer Name', 'Branch', 'Tour Package', 'Passengers', 'Amount (INR)', 'Payment Status', 'Travel Date'];
      csvRows = bookingsFiltered.map((r) => [
        r.id, r.customerName, r.branch, r.tourPackage, r.pax, r.amount, r.paymentStatus, r.travelDate
      ]);
    } else if (activeReportTab === 'packages') {
      csvHeaders = ['Package Code', 'Title', 'Destination', 'Duration', 'Price (INR)', 'Total Capacity', 'Booked Slots', 'Remaining Slots', 'Occupancy (%)'];
      csvRows = packagesFiltered.map((r) => [
        r.code, r.name, r.destination, r.duration, r.price, r.totalSlots, r.bookedSlots, r.availableSlots, `${Math.round((r.bookedSlots / r.totalSlots) * 100)}%`
      ]);
    } else if (activeReportTab === 'satisfaction') {
      csvHeaders = ['Branch', 'Total Reviews', 'Average Rating (out of 5)', 'Net Promoter Score (NPS)'];
      csvRows = feedbackFiltered.map((r) => [
        r.branch, r.reviews, r.rating, r.nps
      ]);
    }

    const csvContent = [
      csvHeaders.join(','),
      ...csvRows.map((row) => row.map((cell) => `"${String(cell).replace(/"/g, '""')}"`).join(','))
    ].join('\n');

    const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.setAttribute('href', url);
    link.setAttribute('download', filename);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  const handlePrint = () => {
    window.print();
  };

  const openScheduleModal = () => {
    setScheduleError('');
    setScheduleSaved(null);
    setIsScheduleOpen(true);
    getReportSchedules()
      .then((response) => setSavedSchedules(response.schedules || []))
      .catch(() => setSavedSchedules([]));
  };

  const handleScheduleSubmit = async (e) => {
    e.preventDefault();
    setScheduleSaving(true);
    setScheduleError('');
    setScheduleSaved(null);
    try {
      const result = await createReportSchedule({
        email: scheduleEmail,
        frequency: scheduleFreq,
        format: scheduleFormat,
        reportScope: userBranch,
      });
      setScheduleSaved(result.schedule);
      setSavedSchedules((current) => [result.schedule, ...current]);
    } catch (requestError) {
      setScheduleError(requestError?.message || 'Unable to save the report schedule.');
    } finally {
      setScheduleSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Reports & Analytics Center"
        subtitle="Generate and export multi-branch performance reports, financial ledgers, booking manifests, and agent operational rollups."
        breadcrumbs={[
          { label: 'Overview', href: '/dashboard' },
          { label: 'Reports & Analytics' }
        ]}
        badge={
          userBranch !== 'All Branches' && (
            <Badge variant="primary" size="sm">
              Scope: {userBranch}
            </Badge>
          )
        }
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="outline"
              size="md"
              icon={Printer}
              onClick={handlePrint}
            >
              Print Summary
            </Button>

            <Button
              variant="outline"
              size="md"
              icon={Mail}
              onClick={openScheduleModal}
              data-tour-id="tour-schedule-email"
            >
              Schedule Email
            </Button>

            <Button
              variant="primary"
              size="md"
              icon={Download}
              onClick={handleExportCSV}
              data-tour-id="tour-export-csv"
            >
              Export CSV Report
            </Button>
          </div>
        }
      />

      {/* Report Categories Tabs */}
      <div data-tour-id="tour-reports-tabs" className="flex items-center gap-2 border-b border-slate-200 overflow-x-auto pb-1 bg-white px-2 pt-2 rounded-t-2xl">
        <button
          onClick={() => setActiveReportTab('performance')}
          className={`pb-3 px-4 text-xs sm:text-sm font-bold flex items-center gap-2 border-b-2 whitespace-nowrap transition-all cursor-pointer ${
            activeReportTab === 'performance'
              ? 'border-[#0F9D9A] text-[#0F9D9A]'
              : 'border-transparent text-slate-500 hover:text-slate-800 hover:border-slate-300'
          }`}
        >
          <BarChart3 className="w-4 h-4" />
          Branch Performance
        </button>

        <button
          onClick={() => setActiveReportTab('finance')}
          className={`pb-3 px-4 text-xs sm:text-sm font-bold flex items-center gap-2 border-b-2 whitespace-nowrap transition-all cursor-pointer ${
            activeReportTab === 'finance'
              ? 'border-[#0F9D9A] text-[#0F9D9A]'
              : 'border-transparent text-slate-500 hover:text-slate-800 hover:border-slate-300'
          }`}
        >
          <DollarSign className="w-4 h-4" />
          Finance Summary
        </button>

        <button
          onClick={() => setActiveReportTab('bookings')}
          className={`pb-3 px-4 text-xs sm:text-sm font-bold flex items-center gap-2 border-b-2 whitespace-nowrap transition-all cursor-pointer ${
            activeReportTab === 'bookings'
              ? 'border-[#0F9D9A] text-[#0F9D9A]'
              : 'border-transparent text-slate-500 hover:text-slate-800 hover:border-slate-300'
          }`}
        >
          <FileText className="w-4 h-4" />
          Booking & Passenger Manifest
        </button>

        <button
          onClick={() => setActiveReportTab('packages')}
          className={`pb-3 px-4 text-xs sm:text-sm font-bold flex items-center gap-2 border-b-2 whitespace-nowrap transition-all cursor-pointer ${
            activeReportTab === 'packages'
              ? 'border-[#0F9D9A] text-[#0F9D9A]'
              : 'border-transparent text-slate-500 hover:text-slate-800 hover:border-slate-300'
          }`}
        >
          <Package className="w-4 h-4" />
          Tour Package Occupancy
        </button>

        <button
          onClick={() => setActiveReportTab('satisfaction')}
          className={`pb-3 px-4 text-xs sm:text-sm font-bold flex items-center gap-2 border-b-2 whitespace-nowrap transition-all cursor-pointer ${
            activeReportTab === 'satisfaction'
              ? 'border-[#0F9D9A] text-[#0F9D9A]'
              : 'border-transparent text-slate-500 hover:text-slate-800 hover:border-slate-300'
          }`}
        >
          <Star className="w-4 h-4" />
          Customer NPS & Satisfaction
        </button>
      </div>

      {/* Date Filter & Search Controls */}
      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="relative w-full sm:w-80">
          <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            placeholder="Search within report records..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full pl-9 pr-3.5 py-2 text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-xl focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
          />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="default" size="sm">
            Format: CSV & Print Ready
          </Badge>
        </div>
      </div>

      {/* Finance scope & period filters apply to the performance and finance reports */}
      {(activeReportTab === 'performance' || activeReportTab === 'finance') && (
        <FinanceFilters
          role={role}
          branches={scopeBranches}
          branchId={branchId}
          franchiseId={franchiseId}
          onFranchiseChange={(value) => { setFranchiseId(value); setBranchId(''); }}
          onBranchChange={setBranchId}
          startDate={startDate}
          endDate={endDate}
          onStartDateChange={setStartDate}
          onEndDateChange={setEndDate}
          onRefresh={financeDashboard.refresh}
          loading={financeDashboard.loading}
        />
      )}

      {/* REPORT CONTENT VIEWS */}
      {activeReportTab === 'performance' && (
        <div className="space-y-4">
          <FinanceRequestState loading={financeDashboard.loading} error={financeDashboard.error} onRetry={financeDashboard.refresh} />
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <MetricCard title="Recorded revenue" value={financeDashboard.loading ? '' : financeDashboard.error ? 'Unavailable' : formatCurrency(financeTotals.revenue)} subtext="For this report period and scope" icon={DollarSign} variant="teal" loading={financeDashboard.loading} />
            <MetricCard title="Overall target" value={financeDashboard.loading ? '' : financeDashboard.error ? 'Unavailable' : formatCurrency(financeTotals.target)} subtext="Sum of branch targets" icon={BarChart3} variant="navy" loading={financeDashboard.loading} />
            <MetricCard title="Target achievement" value={financeDashboard.loading ? '' : financeDashboard.error ? 'Unavailable' : (financeAchievement === null ? 'N/A' : formatPercent(financeAchievement))} subtext="Recorded revenue divided by target" icon={CheckCircle2} variant="emerald" loading={financeDashboard.loading} />
            <MetricCard title="Cancellation rate" value={financeDashboard.loading ? '' : financeDashboard.error ? 'Unavailable' : (financeTotals.cancellation_rate_percent == null ? 'N/A' : formatPercent(financeTotals.cancellation_rate_percent))} subtext={financeDashboard.error ? 'Unable to load bookings' : `${formatNumber(financeTotals.cancellations)} cancellations / ${formatNumber(financeTotals.bookings)} bookings`} icon={Filter} variant="amber" loading={financeDashboard.loading} />
          </div>

          <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
            <div className="p-4 border-b border-slate-100 flex items-center justify-between">
              <h3 className="font-bold text-sm text-slate-900">Branch performance summary</h3>
              <span className="text-xs text-slate-400">{performanceFiltered.length} branches</span>
            </div>
            {financeDashboard.error ? null : !financeDashboard.loading && !hasFinanceRecords ? (
              <EmptyState title="No branch performance data" description="No performance records match this date range and role scope." />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[820px] text-left text-xs sm:text-sm text-slate-600">
                  <thead className="bg-slate-50/75 border-b border-slate-100 font-semibold text-slate-700">
                    <tr>
                      <th className="py-3 px-4">Branch</th><th className="py-3 px-4 text-right">Target</th>
                      <th className="py-3 px-4 text-right">Revenue</th><th className="py-3 px-4 text-center">Bookings</th>
                      <th className="py-3 px-4 text-center">Cancellations</th><th className="py-3 px-4 text-center">Cancel rate</th>
                      <th className="py-3 px-4 text-center">Achievement</th><th className="py-3 px-4 text-center">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {performanceFiltered.map((branch) => (
                      <tr key={branch.branch_id} className="hover:bg-slate-50/60 transition-colors">
                        <td className="py-3.5 px-4 font-bold text-slate-900"><span className="inline-flex items-center gap-1.5"><Building2 className="w-3.5 h-3.5 text-teal-600" />{branch.branch_name}</span></td>
                        <td className="py-3.5 px-4 text-right">{formatCurrency(branch.target)}</td>
                        <td className="py-3.5 px-4 text-right font-bold text-slate-900">{formatCurrency(branch.revenue)}</td>
                        <td className="py-3.5 px-4 text-center">{formatNumber(branch.bookings)}</td>
                        <td className="py-3.5 px-4 text-center">{formatNumber(branch.cancellations)}</td>
                        <td className="py-3.5 px-4 text-center">{branch.cancelRate === null ? 'N/A' : formatPercent(branch.cancelRate)}</td>
                        <td className="py-3.5 px-4 text-center">{branch.achievement === null ? 'N/A' : formatPercent(branch.achievement)}</td>
                        <td className="py-3.5 px-4 text-center"><Badge variant={branch.statusVariant || 'default'} size="sm">{branch.status}</Badge></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {activeReportTab === 'finance' && (
        <div className="space-y-4">
          <FinanceRequestState loading={financeDashboard.loading} error={financeDashboard.error} onRetry={financeDashboard.refresh} />
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <MetricCard title="Recorded revenue" value={financeDashboard.loading ? '' : financeDashboard.error ? 'Unavailable' : formatCurrency(financeTotals.revenue)} subtext="For this report period and scope" icon={DollarSign} variant="teal" loading={financeDashboard.loading} />
            <MetricCard title="Recorded expenses" value={financeDashboard.loading ? '' : financeDashboard.error ? 'Unavailable' : formatRecordedExpenses(financeTotals.expenses, financeTotals.expense_evidence_status)} subtext="Expenses entered in the database" icon={Layers} variant="navy" loading={financeDashboard.loading} />
            <MetricCard title="Net after recorded expenses" value={financeDashboard.loading ? '' : financeDashboard.error ? 'Unavailable' : formatNetAfterExpenses(financeTotals.net_after_expenses, financeTotals.expense_evidence_status)} subtext={financeTotals.expense_evidence_status === 'UNVERIFIABLE' || financeTotals.expense_evidence_status === 'NO_RECORDED_EXPENSES' ? 'No recorded expenses found; net is unverifiable' : 'Not a full audited profit figure'} icon={TrendingUp} variant="emerald" loading={financeDashboard.loading} />
            <MetricCard title="Target achievement" value={financeDashboard.loading ? '' : financeDashboard.error ? 'Unavailable' : (financeAchievement === null ? 'N/A' : formatPercent(financeAchievement))} subtext={financeDashboard.error ? 'Unable to load target' : financeTotals.target ? `Target ${formatCurrency(financeTotals.target)}` : 'No target recorded'} icon={BarChart3} variant="amber" loading={financeDashboard.loading} />
          </div>

          <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
            <div className="p-4 border-b border-slate-100 flex items-center justify-between gap-3">
              <div>
                <h3 className="font-bold text-sm text-slate-900">Branch financial summary</h3>
                <p className="mt-1 text-xs text-slate-500">Net subtracts recorded expenses only; no royalty or payroll estimates are included.</p>
              </div>
              <span className="shrink-0 text-xs text-slate-400">{financeFiltered.length} branches</span>
            </div>
            {financeDashboard.error ? null : !financeDashboard.loading && !hasFinanceRecords ? (
              <EmptyState title="No finance report data" description="No branch financial records match this date range and role scope." />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[760px] text-left text-xs sm:text-sm text-slate-600">
                  <thead className="bg-slate-50/75 border-b border-slate-100 font-semibold text-slate-700">
                    <tr>
                      <th className="py-3 px-4">Branch</th><th className="py-3 px-4 text-right">Revenue</th>
                      <th className="py-3 px-4 text-right">Target</th><th className="py-3 px-4 text-right">Recorded expenses</th>
                      <th className="py-3 px-4 text-right">Net after expenses</th><th className="py-3 px-4 text-center">Target achievement</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {financeFiltered.map((branch) => (
                      <tr key={branch.branch_id} className="hover:bg-slate-50/60 transition-colors">
                        <td className="py-3.5 px-4 font-bold text-slate-900"><span className="inline-flex items-center gap-1.5"><Building2 className="w-3.5 h-3.5 text-teal-600" />{branch.branch_name}</span></td>
                        <td className="py-3.5 px-4 text-right font-bold text-slate-900">{formatCurrency(branch.revenue)}</td>
                        <td className="py-3.5 px-4 text-right">{formatCurrency(branch.target)}</td>
                        <td className="py-3.5 px-4 text-right">{formatRecordedExpenses(branch.expenses, branch.expense_evidence_status)}</td>
                        <td className="py-3.5 px-4 text-right font-bold text-emerald-700">{formatNetAfterExpenses(branch.net_after_expenses, branch.expense_evidence_status)}</td>
                        <td className="py-3.5 px-4 text-center">{branch.target_achievement_percent == null ? 'N/A' : formatPercent(branch.target_achievement_percent)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {activeReportTab === 'bookings' && (
        <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
          <div className="p-4 border-b border-slate-100 flex items-center justify-between">
            <h3 className="font-bold text-sm text-slate-900">Passenger Manifest & Booking Ledger</h3>
            <span className="text-xs text-slate-400">{bookingsFiltered.length} Records</span>
          </div>
          {bookingsLoading ? (
            <div role="status" className="px-4 py-8 text-center text-sm text-slate-500">Loading bookings…</div>
          ) : bookingsError ? (
            <div role="alert" className="px-4 py-8 text-center">
              <p className="text-sm text-rose-700">{bookingsError}</p>
              <Button size="sm" variant="secondary" className="mt-3" onClick={() => { setBookingsLoaded(false); setBookingsError(''); }}>Try again</Button>
            </div>
          ) : !bookingsFiltered.length ? (
            <EmptyState title="No bookings found" description="No bookings match your role scope or the current search." />
          ) : (
          <div data-tour-id="tour-bookings-table" className="overflow-x-auto">
            <table className="w-full text-left text-xs sm:text-sm text-slate-600">
              <thead className="bg-slate-50/75 border-b border-slate-100 font-semibold text-slate-700">
                <tr>
                  <th className="py-3 px-4">Booking ID</th>
                  <th className="py-3 px-4">Customer Name</th>
                  <th className="py-3 px-4">Branch</th>
                  <th className="py-3 px-4">Tour Package</th>
                  <th className="py-3 px-4 text-center">Pax</th>
                  <th className="py-3 px-4 text-right">Amount</th>
                  <th className="py-3 px-4 text-center">Payment Status</th>
                  <th className="py-3 px-4">Travel Date</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {bookingsFiltered.map((b) => (
                  <tr key={b.id} className="hover:bg-slate-50/60 transition-colors">
                    <td className="py-3.5 px-4 font-mono font-bold text-slate-900">{b.id}</td>
                    <td className="py-3.5 px-4 font-medium text-slate-800">{b.customerName}</td>
                    <td className="py-3.5 px-4">{b.branch}</td>
                    <td className="py-3.5 px-4 font-medium text-teal-700">{b.tourPackage}</td>
                    <td className="py-3.5 px-4 text-center font-bold text-slate-700">{b.pax}</td>
                    <td className="py-3.5 px-4 text-right font-bold text-slate-900">{formatCurrency(b.amount)}</td>
                    <td className="py-3.5 px-4 text-center">
                      <Badge variant={b.paymentStatus === 'Paid' ? 'success' : 'warning'} size="sm">
                        {b.paymentStatus}
                      </Badge>
                    </td>
                    <td className="py-3.5 px-4 text-slate-500">{b.travelDate}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          )}
        </div>
      )}

      {activeReportTab === 'packages' && (
        <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
          <div className="p-4 border-b border-slate-100 flex items-center justify-between">
            <h3 className="font-bold text-sm text-slate-900">Tour Package Capacity & Occupancy Matrix</h3>
            <span className="text-xs text-slate-400">{packagesFiltered.length} Packages</span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs sm:text-sm text-slate-600">
              <thead className="bg-slate-50/75 border-b border-slate-100 font-semibold text-slate-700">
                <tr>
                  <th className="py-3 px-4">Package Code</th>
                  <th className="py-3 px-4">Package Name</th>
                  <th className="py-3 px-4">Destination</th>
                  <th className="py-3 px-4">Duration</th>
                  <th className="py-3 px-4 text-right">Price</th>
                  <th className="py-3 px-4 text-center">Capacity</th>
                  <th className="py-3 px-4 text-center">Booked</th>
                  <th className="py-3 px-4 text-center">Remaining</th>
                  <th className="py-3 px-4 text-center">Occupancy Rate</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {packagesFiltered.map((p) => {
                  const rate = Math.round((p.bookedSlots / p.totalSlots) * 100);
                  return (
                    <tr key={p.id} className="hover:bg-slate-50/60 transition-colors">
                      <td className="py-3.5 px-4 font-mono font-bold text-slate-900">{p.code}</td>
                      <td className="py-3.5 px-4 font-bold text-slate-800">{p.name}</td>
                      <td className="py-3.5 px-4 text-slate-600">{p.destination}</td>
                      <td className="py-3.5 px-4 text-slate-600">{p.duration}</td>
                      <td className="py-3.5 px-4 text-right font-bold text-slate-900">{formatCurrency(p.price)}</td>
                      <td className="py-3.5 px-4 text-center font-medium text-slate-700">{p.totalSlots}</td>
                      <td className="py-3.5 px-4 text-center font-bold text-teal-700">{p.bookedSlots}</td>
                      <td className="py-3.5 px-4 text-center font-bold text-slate-700">{p.availableSlots}</td>
                      <td className="py-3.5 px-4 text-center">
                        <span className={`inline-block font-bold text-xs px-2.5 py-1 rounded-full ${
                          rate >= 85
                            ? 'bg-rose-50 text-rose-700 border border-rose-200'
                            : 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                        }`}>
                          {rate}%
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {activeReportTab === 'satisfaction' && (
        <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
          <div className="p-4 border-b border-slate-100 flex items-center justify-between">
            <h3 className="font-bold text-sm text-slate-900">Franchise Branch Customer NPS Comparison</h3>
            <span className="text-xs text-slate-400">{feedbackFiltered.length} Branches</span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs sm:text-sm text-slate-600">
              <thead className="bg-slate-50/75 border-b border-slate-100 font-semibold text-slate-700">
                <tr>
                  <th className="py-3 px-4">Branch</th>
                  <th className="py-3 px-4 text-center">Total Customer Reviews</th>
                  <th className="py-3 px-4 text-center">Average Star Rating</th>
                  <th className="py-3 px-4 text-center">Net Promoter Score (NPS)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {feedbackFiltered.map((f) => (
                  <tr key={f.branch} className="hover:bg-slate-50/60 transition-colors">
                    <td className="py-3.5 px-4 font-bold text-slate-900 flex items-center gap-1.5">
                      <Building2 className="w-3.5 h-3.5 text-teal-600" />
                      {f.branch} Outlet
                    </td>
                    <td className="py-3.5 px-4 text-center font-medium text-slate-800">{f.reviews} Reviews</td>
                    <td className="py-3.5 px-4 text-center">
                      <span className="font-bold text-amber-600">★ {f.rating} / 5.0</span>
                    </td>
                    <td className="py-3.5 px-4 text-center">
                      <span className="inline-block font-bold text-xs px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200">
                        NPS +{f.nps}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Schedule Email Report Modal */}
      <Modal
        isOpen={isScheduleOpen}
        onClose={() => setIsScheduleOpen(false)}
        title="Schedule Report Delivery"
        subtitle="Save a recurring report preference. Schedules are stored durably; automated email delivery is not yet enabled."
        footer={
          <>
            <Button variant="secondary" size="sm" onClick={() => setIsScheduleOpen(false)}>
              Close
            </Button>
            <Button variant="primary" size="sm" loading={scheduleSaving} disabled={scheduleSaving} onClick={handleScheduleSubmit}>
              Save Schedule
            </Button>
          </>
        }
      >
        <form onSubmit={handleScheduleSubmit} className="space-y-4 text-xs sm:text-sm">
          {scheduleSaved ? (
            <div className="p-4 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-emerald-600" />
              Schedule saved (ID {scheduleSaved.schedule_id}) for {scheduleSaved.email} — {scheduleSaved.frequency} {scheduleSaved.format}. No email has been sent.
            </div>
          ) : (
            <>
              {scheduleError && (
                <div role="alert" className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-800">{scheduleError}</div>
              )}
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Recipient Email *</label>
                <input
                  type="email"
                  required
                  value={scheduleEmail}
                  onChange={(e) => setScheduleEmail(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Frequency *</label>
                  <select
                    value={scheduleFreq}
                    onChange={(e) => setScheduleFreq(e.target.value)}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
                  >
                    <option value="Daily">Daily Summary</option>
                    <option value="Weekly">Weekly Digest (Monday 08:00 AM)</option>
                    <option value="Monthly">Monthly Financial P&L</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Format *</label>
                  <select
                    value={scheduleFormat}
                    onChange={(e) => setScheduleFormat(e.target.value)}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
                  >
                    <option value="CSV">CSV Data Ledger</option>
                    <option value="PDF">Formatted PDF Executive Report</option>
                  </select>
                </div>
              </div>

              <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 text-slate-600 text-xs">
                Saved scope: {userBranch}. Saved schedules are listed below and can be reviewed by an administrator.
              </div>

              {savedSchedules.length > 0 && (
                <div className="space-y-1">
                  <p className="text-xs font-semibold text-slate-700">Saved schedules</p>
                  {savedSchedules.slice(0, 5).map((item) => (
                    <p key={item.schedule_id} className="text-[11px] text-slate-500">
                      #{item.schedule_id} · {item.email} · {item.frequency} · {item.format}{item.report_scope ? ` · ${item.report_scope}` : ''}
                    </p>
                  ))}
                </div>
              )}
            </>
          )}
        </form>
      </Modal>
    </div>
  );
};
