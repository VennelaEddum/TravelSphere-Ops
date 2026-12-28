import React, { useState, useEffect, useMemo, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { ROLES } from '../../utils/rolePermissions';
import {
  Bell,
  CheckCircle2,
  AlertTriangle,
  AlertOctagon,
  Info,
  Building2,
  Clock,
  Filter,
  Search,
  CheckCheck,
  ArrowRight,
  RefreshCw,
  Loader2,
  Sparkles,
  Calendar,
  RotateCcw,
  Play
} from 'lucide-react';
import { PageHeader } from '../../components/common/PageHeader';
import { MetricCard } from '../../components/common/MetricCard';
import { Badge } from '../../components/common/Badge';
import { Button } from '../../components/common/Button';
import { Drawer } from '../../components/common/Drawer';
import { EmptyState } from '../../components/common/EmptyState';
import { GuidedTour } from '../../components/common/GuidedTour';
import { INITIAL_NOTIFICATIONS } from '../../mock/notificationsData';
import { notificationsApi } from '../../api/customerMarketingApi';
import {
  filterNotifications,
  formatNotificationDisplayTime
} from '../../utils/notificationFilters';
import {
  NOTIF_TAB_LABELS,
  getNotificationTourSteps
} from '../../utils/module5TourSteps';

export const Notifications = () => {
  const { user, role, selectedBranch } = useAuth();
  const navigate = useNavigate();

  const isMultiBranchRole = role === ROLES.SUPER_ADMIN || role === ROLES.FRANCHISE_OWNER;
  const userBranch = (role === ROLES.FRANCHISE_OWNER || role === ROLES.BRANCH_MANAGER || role === ROLES.STAFF)
    ? (user?.branchName || 'Mumbai')
    : selectedBranch;

  const [notifications, setNotifications] = useState([]);
  const [loading, setLoading] = useState(true);
  const [evaluatingReminders, setEvaluatingReminders] = useState(false);
  const [evalBanner, setEvalBanner] = useState(null);

  // Filters
  const [activeCategory, setActiveCategory] = useState('All');
  const [readFilter, setReadFilter] = useState('All');
  const [priorityFilter, setPriorityFilter] = useState('All');
  const [branchFilter, setBranchFilter] = useState(
    role === ROLES.SUPER_ADMIN ? (selectedBranch || 'All Branches') : 'All Branches'
  );
  const [fromDate, setFromDate] = useState('');
  const [toDate, setToDate] = useState('');
  const [searchQuery, setSearchQuery] = useState('');

  // Guided Tour state (Module 4 Workforce pattern)
  const [tourReplayKey, setTourReplayKey] = useState(0);
  const tourSteps = useMemo(() => getNotificationTourSteps(role), [role]);
  const startTour = useCallback(() => {
    setTourReplayKey((key) => key + 1);
  }, []);

  // Details drawer state
  const [selectedNotification, setSelectedNotification] = useState(null);
  const [isDrawerOpen, setIsDrawerOpen] = useState(false);

  // Keep Super Admin's branch filter aligned with global header branch switcher
  useEffect(() => {
    if (role === ROLES.SUPER_ADMIN) {
      setBranchFilter(selectedBranch || 'All Branches');
    } else if (role === ROLES.FRANCHISE_OWNER) {
      setBranchFilter('All Franchise Branches');
    } else {
      setBranchFilter(user?.branchName || 'Mumbai');
    }
  }, [role, selectedBranch, user?.branchName]);

  const normalizeNotification = (n) => {
    const rawTs = n.created_at || n.timestamp || '';
    return {
      id: n.notification_id || n.id,
      title: n.title,
      message: n.message,
      category: n.category || 'System',
      priority: n.priority || 'Info',
      isRead: Boolean(n.is_read ?? n.isRead ?? false),
      rawTimestamp: rawTs,
      timestamp: formatNotificationDisplayTime(rawTs),
      branch: n.branch_name || n.branch || null,
      actionRoute: n.action_route || n.actionRoute || '/dashboard',
      relatedRecordType: n.related_record_type || n.relatedRecordType,
      relatedRecordId: n.related_record_id || n.relatedRecordId,
      idempotencyKey: n.idempotency_key || n.idempotencyKey
    };
  };

  const loadNotifications = async () => {
    setLoading(true);
    try {
      const res = await notificationsApi.getNotifications({ limit: 200 });
      if (res && res.notifications) {
        setNotifications(res.notifications.map(normalizeNotification));
      } else {
        setNotifications(INITIAL_NOTIFICATIONS.map(normalizeNotification));
      }
    } catch (e) {
      setNotifications(INITIAL_NOTIFICATIONS.map(normalizeNotification));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadNotifications();
  }, [userBranch, role]);

  // Backend /notifications enforces strict 4-tier RBAC scoping.
  // For Super Admin & Franchise Owner, branchFilter narrows further within permitted scope.
  const branchScopedNotifications = useMemo(() => {
    if (role === ROLES.SUPER_ADMIN) {
      if (!branchFilter || branchFilter === 'All Branches') return notifications;
      return notifications.filter((n) => !n.branch || n.branch === branchFilter);
    }
    if (role === ROLES.FRANCHISE_OWNER) {
      if (!branchFilter || branchFilter === 'All Franchise Branches' || branchFilter === 'All Branches') {
        return notifications;
      }
      return notifications.filter((n) => !n.branch || n.branch === branchFilter);
    }
    // Branch Manager & Staff: backend strictly isolates their branch/user records.
    return notifications;
  }, [notifications, role, branchFilter]);

  const availableBranches = useMemo(() => {
    const unique = Array.from(
      new Set(notifications.map((n) => n.branch).filter(Boolean))
    ).sort();
    if (role === ROLES.SUPER_ADMIN) {
      return ['All Branches', ...unique];
    }
    if (role === ROLES.FRANCHISE_OWNER) {
      return ['All Franchise Branches', ...unique];
    }
    return [user?.branchName || 'Mumbai'];
  }, [notifications, role, user?.branchName]);

  const filteredNotifications = useMemo(
    () =>
      filterNotifications(branchScopedNotifications, {
        searchQuery,
        category: activeCategory,
        priority: priorityFilter,
        readStatus: readFilter,
        branch: isMultiBranchRole ? branchFilter : 'All',
        fromDate,
        toDate
      }),
    [
      branchScopedNotifications,
      searchQuery,
      activeCategory,
      priorityFilter,
      readFilter,
      isMultiBranchRole,
      branchFilter,
      fromDate,
      toDate
    ]
  );

  const defaultBranchLabel =
    role === ROLES.SUPER_ADMIN
      ? 'All Branches'
      : role === ROLES.FRANCHISE_OWNER
      ? 'All Franchise Branches'
      : user?.branchName || 'Mumbai';

  const hasActiveFilters = Boolean(
    searchQuery.trim() ||
      activeCategory !== 'All' ||
      readFilter !== 'All' ||
      priorityFilter !== 'All' ||
      fromDate ||
      toDate ||
      (isMultiBranchRole && branchFilter !== defaultBranchLabel)
  );

  const isDateRangeInvalid = Boolean(fromDate && toDate && fromDate > toDate);

  const handleResetFilters = () => {
    setActiveCategory('All');
    setReadFilter('All');
    setPriorityFilter('All');
    setBranchFilter(defaultBranchLabel);
    setFromDate('');
    setToDate('');
    setSearchQuery('');
  };

  const unreadCount = branchScopedNotifications.filter((n) => !n.isRead).length;
  const criticalCount = branchScopedNotifications.filter((n) => n.priority === 'Critical').length;

  const handleMarkAllAsRead = async () => {
    try {
      await notificationsApi.markAllAsRead();
    } catch (e) {
      console.warn('Backend mark-all failed, updating local state:', e);
    }
    setNotifications((prev) => prev.map((n) => ({ ...n, isRead: true })));
  };

  const handleToggleRead = async (id) => {
    const target = notifications.find((n) => n.id === id);
    if (!target) return;
    const nextState = !target.isRead;

    if (nextState) {
      try {
        await notificationsApi.markAsRead(id);
      } catch (e) {
        console.warn('Backend mark read error:', e);
      }
    }

    setNotifications((prev) =>
      prev.map((n) => (n.id === id ? { ...n, isRead: nextState } : n))
    );
  };

  const handleOpenDrawer = (n) => {
    setSelectedNotification(n);
    setIsDrawerOpen(true);
    if (!n.isRead) {
      handleToggleRead(n.id);
    }
  };

  const getPriorityIcon = (priority) => {
    switch (priority) {
      case 'Critical':
        return <AlertOctagon className="w-4 h-4 text-rose-600" />;
      case 'Warning':
        return <AlertTriangle className="w-4 h-4 text-amber-600" />;
      case 'Success':
        return <CheckCircle2 className="w-4 h-4 text-emerald-600" />;
      case 'Info':
      default:
        return <Info className="w-4 h-4 text-teal-600" />;
    }
  };

  const handleEvaluateReminders = async () => {
    setEvaluatingReminders(true);
    setEvalBanner(null);
    try {
      const res = await notificationsApi.evaluateReminders();
      setEvalBanner({
        type: 'success',
        text: `Evaluated ${res.evaluated_bookings} confirmed booking(s): ${res.destination_10d_reminders} 10-day destination, ${res.predeparture_3d_reminders} 3-day pre-departure, ${res.admin_upcoming_notifications} Super Admin alert(s) generated (${res.duplicates_suppressed} duplicates suppressed).`
      });
      await loadNotifications();
    } catch (e) {
      setEvalBanner({
        type: 'error',
        text: e?.response?.data?.detail || 'Failed to evaluate travel reminders.'
      });
    } finally {
      setEvaluatingReminders(false);
    }
  };

  const categories = [
    'All',
    'Booking',
    'Travel Reminder',
    'Customer Travel Reminder',
    'Customer Engagement',
    'Operations',
    'Marketing',
    'Administrative',
    'System',
    'Branch Performance',
    'Finance'
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Alerts & Workflow Notifications"
        subtitle="Real-time operational alerts, AI engagement triggers, inventory milestones, and KPI warnings across franchise branches."
        breadcrumbs={[
          { label: 'Overview', href: '/dashboard' },
          { label: 'Notifications' }
        ]}
        actions={
          <div data-tour-id="notif-header-actions" className="flex flex-wrap items-center gap-2">
            {role === ROLES.SUPER_ADMIN && (
              <Button
                variant="primary"
                size="md"
                icon={Sparkles}
                onClick={handleEvaluateReminders}
                disabled={evaluatingReminders}
              >
                {evaluatingReminders ? 'Evaluating...' : 'Evaluate Travel Reminders (10d / 3d)'}
              </Button>
            )}
            <Button variant="secondary" size="md" icon={RefreshCw} onClick={loadNotifications}>
              Refresh
            </Button>
            <Button
              variant="secondary"
              size="md"
              icon={CheckCheck}
              onClick={handleMarkAllAsRead}
              disabled={unreadCount === 0}
            >
              Mark All as Read
            </Button>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={startTour}
              data-tour-id="notif-start-tour-btn"
            >
              <Play className="mr-1.5 h-4 w-4" />
              Start Tour
            </Button>
          </div>
        }
      />

      {evalBanner && (
        <div className={`p-3.5 rounded-2xl border text-xs font-medium flex items-center justify-between gap-2 ${
          evalBanner.type === 'success'
            ? 'bg-emerald-50 border-emerald-200 text-emerald-900'
            : 'bg-rose-50 border-rose-200 text-rose-900'
        }`}>
          <span>{evalBanner.text}</span>
          <button onClick={() => setEvalBanner(null)} className="font-bold px-2">×</button>
        </div>
      )}

      {/* KPI Cards */}
      <div data-tour-id="notif-kpis" className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricCard
          title="Unread Notifications"
          value={unreadCount.toString()}
          subtext="Requires operator attention"
          icon={Bell}
          variant="teal"
        />

        <MetricCard
          title="Critical Alerts"
          value={criticalCount.toString()}
          subtext="High-priority escalations"
          icon={AlertOctagon}
          variant="rose"
        />

        <MetricCard
          title="Active Branch Filter"
          value={isMultiBranchRole ? branchFilter : userBranch}
          subtext={role === ROLES.SUPER_ADMIN ? 'Global Network' : 'Assigned Territory'}
          icon={Building2}
          variant="navy"
        />

        <MetricCard
          title="Total Notification Log"
          value={branchScopedNotifications.length.toString()}
          subtext="SQLite persistent log"
          icon={Clock}
          variant="indigo"
        />
      </div>

      {/* Filter and Content Card */}
      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
        {/* Category Pills Bar */}
        <div
          data-tour-id="notif-categories"
          className="p-4 border-b border-slate-100 flex items-center gap-2 overflow-x-auto no-scrollbar"
        >
          {categories.map((cat) => (
            <button
              key={cat}
              onClick={() => setActiveCategory(cat)}
              className={`px-3 py-1.5 rounded-xl text-xs font-bold whitespace-nowrap transition-colors cursor-pointer ${
                activeCategory === cat
                  ? 'bg-[#0F9D9A] text-white shadow-xs'
                  : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
              }`}
            >
              {cat}
            </button>
          ))}
        </div>

        {/* Search, Read/Unread, Priority, Branch & Date Range Controls */}
        <div
          data-tour-id="notif-filters"
          className="p-4 border-b border-slate-100 bg-slate-50/50 space-y-3"
        >
          <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
            <div className="relative w-full lg:w-80">
              <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                placeholder="Search notifications..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                data-tour-id="notif-search-input"
                className="w-full pl-9 pr-3.5 py-2 text-xs sm:text-sm bg-white border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-[#0F9D9A] text-slate-900 transition-all"
              />
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Filter className="w-4 h-4 text-slate-400 hidden sm:block" />

              <select
                value={readFilter}
                onChange={(e) => setReadFilter(e.target.value)}
                aria-label="Filter by read status"
                data-tour-id="notif-read-filter"
                className="text-xs sm:text-sm bg-white border border-slate-200 rounded-xl px-3 py-2 text-slate-700 focus:outline-none focus:ring-2 focus:ring-teal-500"
              >
                <option value="All">All Status (Read &amp; Unread)</option>
                <option value="unread">Unread Only</option>
                <option value="read">Read Only</option>
              </select>

              <select
                value={priorityFilter}
                onChange={(e) => setPriorityFilter(e.target.value)}
                aria-label="Filter by priority"
                data-tour-id="notif-priority-filter"
                className="text-xs sm:text-sm bg-white border border-slate-200 rounded-xl px-3 py-2 text-slate-700 focus:outline-none focus:ring-2 focus:ring-teal-500"
              >
                <option value="All">All Priorities</option>
                <option value="Critical">Critical Priority</option>
                <option value="Warning">Warning Priority</option>
                <option value="Info">Info Priority</option>
                <option value="Success">Success Priority</option>
              </select>

              {isMultiBranchRole ? (
                <select
                  value={branchFilter}
                  onChange={(e) => setBranchFilter(e.target.value)}
                  aria-label="Filter by branch"
                  data-tour-id="notif-branch-filter"
                  className="text-xs sm:text-sm bg-white border border-slate-200 rounded-xl px-3 py-2 text-slate-700 focus:outline-none focus:ring-2 focus:ring-teal-500"
                >
                  {availableBranches.map((b) => (
                    <option key={b} value={b}>
                      {b}
                    </option>
                  ))}
                </select>
              ) : (
                <span
                  data-tour-id="notif-branch-scope"
                  className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-600 bg-white border border-slate-200 rounded-xl px-3 py-2"
                >
                  <Building2 className="w-3.5 h-3.5 text-[#0F9D9A]" />
                  <span>Branch: {user?.branchName || 'Mumbai'}</span>
                </span>
              )}
            </div>
          </div>

          {/* Date Range Search (From / To) + Clear Filters */}
          <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-slate-200/70">
            <div className="flex flex-wrap items-center gap-3">
              <div className="flex items-center gap-2 text-xs text-slate-600 font-semibold">
                <Calendar className="w-3.5 h-3.5 text-[#0F9D9A]" />
                <span>Date Range:</span>
              </div>

              <label className="flex items-center gap-1.5 text-xs text-slate-600">
                <span className="font-medium">From</span>
                <input
                  type="date"
                  value={fromDate}
                  onChange={(e) => setFromDate(e.target.value)}
                  aria-label="From date"
                  data-tour-id="notif-date-from"
                  className="px-2.5 py-1.5 text-xs bg-white border border-slate-200 rounded-xl text-slate-800 focus:outline-none focus:ring-2 focus:ring-[#0F9D9A]"
                />
              </label>

              <label className="flex items-center gap-1.5 text-xs text-slate-600">
                <span className="font-medium">To</span>
                <input
                  type="date"
                  value={toDate}
                  onChange={(e) => setToDate(e.target.value)}
                  aria-label="To date"
                  data-tour-id="notif-date-to"
                  className="px-2.5 py-1.5 text-xs bg-white border border-slate-200 rounded-xl text-slate-800 focus:outline-none focus:ring-2 focus:ring-[#0F9D9A]"
                />
              </label>

              {isDateRangeInvalid && (
                <span className="text-[11px] font-medium text-amber-700 bg-amber-50 border border-amber-200 px-2.5 py-1 rounded-lg">
                  &quot;From&quot; date is after &quot;To&quot; date
                </span>
              )}
            </div>

            <div className="flex items-center gap-2">
              <span className="text-[11px] text-slate-500 font-medium">
                Showing {filteredNotifications.length} of {branchScopedNotifications.length}
              </span>
              {hasActiveFilters && (
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  icon={RotateCcw}
                  onClick={handleResetFilters}
                  data-tour-id="notif-clear-filters"
                >
                  Clear Filters
                </Button>
              )}
            </div>
          </div>
        </div>

        {/* Notifications List */}
        <div data-tour-id="notif-list">
          {loading ? (
            <div className="p-12 flex flex-col items-center justify-center text-slate-400 gap-2">
              <Loader2 className="w-6 h-6 animate-spin text-teal-600" />
              <span className="text-xs">Loading operational alerts...</span>
            </div>
          ) : filteredNotifications.length === 0 ? (
            <EmptyState
              title="No notifications matching your criteria"
              description={
                isDateRangeInvalid
                  ? 'The selected "From" date is later than the "To" date. Reset filters or adjust the date range.'
                  : hasActiveFilters
                  ? 'No alerts match the selected read status, category, branch, search query, or From/To date range.'
                  : 'All systems clear. Check back later for real-time updates.'
              }
              onReset={hasActiveFilters ? handleResetFilters : undefined}
            />
          ) : (
            <div className="divide-y divide-slate-100">
              {filteredNotifications.map((n) => (
                <div
                  key={n.id}
                  onClick={() => handleOpenDrawer(n)}
                  className={`p-4 sm:p-5 flex items-start gap-4 cursor-pointer hover:bg-slate-50/80 transition-colors ${
                    !n.isRead ? 'bg-teal-50/20' : 'bg-white'
                  }`}
                >
                  <div className="p-2.5 rounded-xl bg-slate-100 flex-shrink-0 mt-0.5">
                    {getPriorityIcon(n.priority)}
                  </div>

                  <div className="flex-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2 mb-1">
                      <span className="font-bold text-slate-900 text-xs sm:text-sm">
                        {n.title}
                      </span>
                      {!n.isRead && (
                        <span className="w-2 h-2 rounded-full bg-teal-600 ring-2 ring-teal-100" />
                      )}
                      <Badge variant={n.priority === 'Critical' ? 'rose' : n.priority === 'Warning' ? 'warning' : 'default'} size="sm">
                        {n.priority}
                      </Badge>
                      <Badge variant="primary" size="sm">
                        {n.category}
                      </Badge>
                      {n.relatedRecordType && n.relatedRecordId && (
                        <span className="text-[10px] font-semibold tracking-wider uppercase px-2 py-0.5 rounded bg-indigo-50 text-indigo-700 border border-indigo-200">
                          {n.relatedRecordType} #{n.relatedRecordId}
                        </span>
                      )}
                    </div>

                    <p className="text-xs text-slate-600 line-clamp-2 mb-2">
                      {n.message}
                    </p>

                    <div className="flex items-center gap-4 text-[11px] text-slate-400">
                      <span className="flex items-center gap-1">
                        <Clock className="w-3 h-3" />
                        {n.timestamp}
                      </span>
                      {n.branch && (
                        <span className="flex items-center gap-1 text-slate-600 font-medium">
                          <Building2 className="w-3 h-3" />
                          {n.branch}
                        </span>
                      )}
                    </div>
                  </div>

                  <div className="flex items-center gap-2 flex-shrink-0" onClick={(e) => e.stopPropagation()}>
                    <button
                      onClick={() => handleToggleRead(n.id)}
                      className="p-1.5 text-slate-400 hover:text-teal-600 hover:bg-slate-100 rounded-lg text-xs"
                      title={n.isRead ? 'Mark as Unread' : 'Mark as Read'}
                    >
                      <CheckCheck className={`w-4 h-4 ${n.isRead ? 'text-slate-300' : 'text-teal-600'}`} />
                    </button>
                    <ArrowRight className="w-4 h-4 text-slate-300" />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Details Drawer */}
      <Drawer
        isOpen={isDrawerOpen}
        onClose={() => setIsDrawerOpen(false)}
        title={selectedNotification?.title || 'Notification Details'}
        subtitle={`Logged for ${selectedNotification?.branch || 'System'}`}
      >
        {selectedNotification && (
          <div className="space-y-6 text-xs sm:text-sm">
            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-slate-500">Alert Priority</span>
                <Badge variant={selectedNotification.priority === 'Critical' ? 'rose' : 'warning'} size="md">
                  {selectedNotification.priority}
                </Badge>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-slate-500">Category</span>
                <span className="font-bold text-slate-800">{selectedNotification.category}</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-slate-500">Timestamp</span>
                <span className="text-slate-600">{selectedNotification.timestamp}</span>
              </div>
              {selectedNotification.relatedRecordType && (
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-slate-500">Associated Entity</span>
                  <span className="font-bold text-indigo-700 bg-indigo-50 border border-indigo-200 px-2 py-0.5 rounded text-xs">
                    {selectedNotification.relatedRecordType} #{selectedNotification.relatedRecordId}
                  </span>
                </div>
              )}
            </div>

            <div className="space-y-2">
              <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700">Message Content</h4>
              <div className="p-4 rounded-xl border border-slate-200 bg-white text-slate-800 leading-relaxed">
                {selectedNotification.message}
              </div>
            </div>

            {selectedNotification.actionRoute && (
              <div className="pt-2">
                <Button
                  variant="primary"
                  size="md"
                  icon={ArrowRight}
                  className="w-full justify-center"
                  onClick={() => {
                    setIsDrawerOpen(false);
                    navigate(selectedNotification.actionRoute);
                  }}
                >
                  Navigate to Module ({selectedNotification.actionRoute})
                </Button>
              </div>
            )}
          </div>
        )}
      </Drawer>

      {/* Role-Aware Guided Tour (matching Module 4 Workforce pattern) */}
      <GuidedTour
        steps={tourSteps}
        role={role}
        userId={user?.id ?? user?.userId}
        moduleKey="notifications"
        tabLabels={NOTIF_TAB_LABELS}
        replayKey={tourReplayKey}
      />
    </div>
  );
};
