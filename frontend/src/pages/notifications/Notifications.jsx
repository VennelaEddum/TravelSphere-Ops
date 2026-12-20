import React, { useState, useEffect } from 'react';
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
  Trash2,
  ArrowRight,
  Eye,
  ShieldAlert,
  Zap,
  MailCheck,
  RefreshCw,
  Loader2,
  Sparkles
} from 'lucide-react';
import { PageHeader } from '../../components/common/PageHeader';
import { MetricCard } from '../../components/common/MetricCard';
import { Badge } from '../../components/common/Badge';
import { Button } from '../../components/common/Button';
import { Drawer } from '../../components/common/Drawer';
import { EmptyState } from '../../components/common/EmptyState';
import { INITIAL_NOTIFICATIONS } from '../../mock/notificationsData';
import { notificationsApi } from '../../api/customerMarketingApi';

export const Notifications = () => {
  const { user, role, selectedBranch } = useAuth();
  const navigate = useNavigate();

  const userBranch = (role === ROLES.FRANCHISE_OWNER || role === ROLES.BRANCH_MANAGER)
    ? (user?.branchName || 'Mumbai')
    : selectedBranch;

  const [notifications, setNotifications] = useState([]);
  const [loading, setLoading] = useState(true);
  const [evaluatingReminders, setEvaluatingReminders] = useState(false);
  const [evalBanner, setEvalBanner] = useState(null);
  const [activeCategory, setActiveCategory] = useState('All');
  const [priorityFilter, setPriorityFilter] = useState('All');
  const [searchQuery, setSearchQuery] = useState('');

  // Details drawer state
  const [selectedNotification, setSelectedNotification] = useState(null);
  const [isDrawerOpen, setIsDrawerOpen] = useState(false);

  const normalizeNotification = (n) => ({
    id: n.notification_id || n.id,
    title: n.title,
    message: n.message,
    category: n.category || 'System',
    priority: n.priority || 'Info',
    isRead: Boolean(n.is_read ?? n.isRead ?? false),
    timestamp: n.created_at ? n.created_at.slice(0, 16) : (n.timestamp || 'Recently'),
    branch: n.branch_name || n.branch || 'Mumbai',
    actionRoute: n.action_route || n.actionRoute || '/dashboard',
    relatedRecordType: n.related_record_type || n.relatedRecordType,
    relatedRecordId: n.related_record_id || n.relatedRecordId,
    idempotencyKey: n.idempotency_key || n.idempotencyKey
  });

  const loadNotifications = async () => {
    setLoading(true);
    try {
      const res = await notificationsApi.getNotifications();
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

  // Backend /notifications already enforces strict 4-tier RBAC scoping.
  // Only filter by header branch selector when Super Admin chooses a specific branch.
  const branchScopedNotifications = (role !== ROLES.SUPER_ADMIN || selectedBranch === 'All Branches')
    ? notifications
    : notifications.filter((n) => !n.branch || n.branch === selectedBranch);

  const filteredNotifications = branchScopedNotifications.filter((n) => {
    const matchesSearch =
      (n.title || '').toLowerCase().includes(searchQuery.toLowerCase()) ||
      (n.message || '').toLowerCase().includes(searchQuery.toLowerCase()) ||
      (n.branch && n.branch.toLowerCase().includes(searchQuery.toLowerCase()));

    const matchesCategory = activeCategory === 'All' || n.category === activeCategory;
    const matchesPriority = priorityFilter === 'All' || n.priority === priorityFilter;

    return matchesSearch && matchesCategory && matchesPriority;
  });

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
          <div className="flex flex-wrap items-center gap-2">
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
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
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
          value={userBranch}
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
        <div className="p-4 border-b border-slate-100 flex items-center gap-2 overflow-x-auto no-scrollbar">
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

        {/* Search & Priority Controls */}
        <div className="p-4 border-b border-slate-100 flex flex-col sm:flex-row items-center justify-between gap-3 bg-slate-50/50">
          <div className="relative w-full sm:w-80">
            <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Search notifications..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full pl-9 pr-3.5 py-2 text-xs sm:text-sm bg-white border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-[#0F9D9A] text-slate-900 transition-all"
            />
          </div>

          <div className="flex items-center gap-2 w-full sm:w-auto">
            <Filter className="w-4 h-4 text-slate-400" />
            <select
              value={priorityFilter}
              onChange={(e) => setPriorityFilter(e.target.value)}
              className="text-xs sm:text-sm bg-white border border-slate-200 rounded-xl px-3 py-2 text-slate-700 focus:outline-none focus:ring-2 focus:ring-teal-500"
            >
              <option value="All">All Priorities</option>
              <option value="Critical">Critical Priority</option>
              <option value="Warning">Warning Priority</option>
              <option value="Info">Info Priority</option>
              <option value="Success">Success Priority</option>
            </select>
          </div>
        </div>

        {/* Notifications List */}
        {loading ? (
          <div className="p-12 flex flex-col items-center justify-center text-slate-400 gap-2">
            <Loader2 className="w-6 h-6 animate-spin text-teal-600" />
            <span className="text-xs">Loading operational alerts...</span>
          </div>
        ) : filteredNotifications.length === 0 ? (
          <EmptyState
            title="No notifications matching your criteria"
            description="All systems clear. Check back later for real-time updates."
            onReset={() => {
              setActiveCategory('All');
              setPriorityFilter('All');
              setSearchQuery('');
            }}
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
    </div>
  );
};
