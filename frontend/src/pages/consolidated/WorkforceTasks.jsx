import React, { useState, useEffect, useCallback } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  Users,
  CheckSquare,
  TrendingUp,
  UserCheck,
  Clock,
  AlertCircle,
  CheckCircle2,
  Calendar,
  RefreshCw
} from 'lucide-react';
import { StaffManagement } from '../staff/StaffManagement';
import { useAuth } from '../../context/AuthContext';
import { ROLES } from '../../utils/rolePermissions';
import { fetchBranchesLive, fetchWorkforceTasks } from '../../api/authApi';
import { Badge } from '../../components/common/Badge';
import { Button } from '../../components/common/Button';
import { MetricCard } from '../../components/common/MetricCard';
import { PageHeader } from '../../components/common/PageHeader';

const normalizeTaskStatus = (status) =>
  String(status || 'Pending').trim().toLowerCase().replace(/[_\s-]+/g, ' ');

const displayTaskStatus = (status) => {
  const normalized = normalizeTaskStatus(status);
  const knownStatuses = {
    pending: 'Pending',
    'in progress': 'In Progress',
    completed: 'Completed',
    blocked: 'Blocked'
  };
  return knownStatuses[normalized] || String(status || 'Pending');
};

const isDueWithinNextWeek = (dueDate) => {
  if (!dueDate) return false;
  const due = new Date(`${dueDate}T00:00:00`);
  if (Number.isNaN(due.getTime())) return false;
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const daysUntilDue = Math.ceil((due - today) / 86400000);
  return daysUntilDue >= 0 && daysUntilDue <= 7;
};

export const WorkforceTasks = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const { user, role, selectedBranch, isDemo } = useAuth();
  const isStaff = role === ROLES.STAFF;
  const isFranchiseOwner = role === ROLES.FRANCHISE_OWNER;
  const isBranchManager = role === ROLES.BRANCH_MANAGER || role === 'Franchise Manager';
  const isSuperAdmin = role === ROLES.SUPER_ADMIN;

  const currentTab = searchParams.get('tab') || (isStaff ? 'personal' : 'directory');
  const [activeTab, setActiveTab] = useState(
    isStaff && (currentTab === 'directory' || currentTab === 'productivity')
      ? 'personal'
      : currentTab
  );

  const [tasks, setTasks] = useState([]);
  const [loadingTasks, setLoadingTasks] = useState(true);
  const [taskDataSource, setTaskDataSource] = useState('loading');
  const [taskError, setTaskError] = useState('');
  const [taskNotice, setTaskNotice] = useState('');
  const [taskFilter, setTaskFilter] = useState('ALL');
  const [attendanceStatus, setAttendanceStatus] = useState('CHECKED_IN');
  const [checkInTime, setCheckInTime] = useState('09:15 AM');

  const loadTasks = useCallback(async () => {
    setLoadingTasks(true);
    setTaskError('');
    setTaskNotice('');
    setTaskDataSource('loading');

    try {
      let branchId = user?.branchId || null;
      let franchiseId = user?.franchiseId || null;
      let selectedBranchName = null;
      let selectedBranchId = null;

      if (isSuperAdmin) {
        franchiseId = null;
        if (selectedBranch && selectedBranch !== 'All Branches') {
          selectedBranchName = selectedBranch;
          try {
            const branches = await fetchBranchesLive();
            const selected = branches.find(
              (branch) => branch.branch_name?.trim().toLowerCase() === selectedBranch.trim().toLowerCase()
            );
            if (selected) {
              branchId = selected.branch_id;
              selectedBranchId = selected.branch_id;
            } else if (isDemo) {
              branchId = null;
            } else {
              throw new Error(`Could not resolve the selected branch "${selectedBranch}".`);
            }
          } catch (error) {
            if (!isDemo) throw error;
            branchId = null;
          }
        } else {
          branchId = null;
        }
      } else if (isFranchiseOwner) {
        branchId = null;
        if (!user?.franchiseId) {
          throw new Error('Your account is missing its franchise scope.');
        }
      } else if (isBranchManager && !user?.branchId) {
        throw new Error('Your account is missing its branch scope.');
      }

      const res = await fetchWorkforceTasks(branchId, franchiseId);
      if (!Array.isArray(res?.tasks)) {
        throw new Error('The task service returned an unexpected response.');
      }

      const isFallbackData = res.data_scope === 'Local Data' || res.authorized_role === 'Demo';
      if (isFallbackData) {
        if (!isDemo) {
          setTasks([]);
          setTaskDataSource('unavailable');
          setTaskError('Live task data is unavailable. Sample records are hidden for this account.');
          return;
        }

        const currentUserId = user?.id ?? user?.userId;
        let demoTasks = res.tasks;
        if (isSuperAdmin && selectedBranchName) {
          const branchName = selectedBranchName.trim().toLowerCase();
          demoTasks = demoTasks.filter(
            (task) => String(task.branch_name || '').trim().toLowerCase() === branchName
          );
        } else if (isFranchiseOwner) {
          demoTasks = demoTasks.filter(
            (task) => String(task.franchise_id) === String(user.franchiseId)
          );
          if (demoTasks.length === 0) {
            setTaskError('The sample tasks have no franchise IDs, so they are hidden to preserve your franchise scope.');
          }
        } else if (isBranchManager) {
          demoTasks = demoTasks.filter(
            (task) => String(task.branch_name || '').trim().toLowerCase() === String(user?.branchName || '').trim().toLowerCase()
          );
        } else if (isStaff) {
          if (currentUserId == null) {
            setTasks([]);
            setTaskDataSource('demo');
            setTaskError('Your account is missing a user ID, so personal sample tasks are hidden.');
            return;
          }
          demoTasks = demoTasks.filter(
            (task) => String(task.assigned_to) === String(currentUserId)
          );
        }

        setTasks(demoTasks);
        setTaskDataSource('demo');
        return;
      }

      let liveTasks = res.tasks;
      if (isSuperAdmin && selectedBranchName) {
        const branchName = selectedBranchName.trim().toLowerCase();
        liveTasks = liveTasks.filter(
          (task) => task.branch_id != null
            ? String(task.branch_id) === String(selectedBranchId)
            : String(task.branch_name || '').trim().toLowerCase() === branchName
        );
      }
      setTasks(liveTasks);
      setTaskDataSource('live');
    } catch (err) {
      setTasks([]);
      setTaskDataSource('unavailable');
      setTaskError(err.message || 'Could not load workforce tasks.');
    } finally {
      setLoadingTasks(false);
    }
  }, [
    isBranchManager,
    isDemo,
    isFranchiseOwner,
    isStaff,
    isSuperAdmin,
    selectedBranch,
    user?.branchId,
    user?.branchName,
    user?.franchiseId,
    user?.id,
    user?.userId
  ]);

  useEffect(() => {
    loadTasks();
  }, [loadTasks]);

  useEffect(() => {
    if (
      isStaff
      && (
        activeTab === 'directory'
        || activeTab === 'productivity'
        || currentTab === 'directory'
        || currentTab === 'productivity'
      )
    ) {
      if (activeTab !== 'personal') setActiveTab('personal');
      if (currentTab !== 'personal') setSearchParams({ tab: 'personal' });
    } else if (!isStaff && activeTab === 'personal') {
      setActiveTab('directory');
      setSearchParams({ tab: 'directory' });
    }
  }, [activeTab, currentTab, isStaff, setSearchParams]);

  const handleTabChange = (tab) => {
    setActiveTab(tab);
    setSearchParams({ tab });
  };

  const handleToggleTaskStatus = (taskId) => {
    setTasks((prev) =>
      prev.map((t) => {
        if (t.task_id === taskId) {
          const nextStatus = normalizeTaskStatus(t.status) === 'completed' ? 'In Progress' : 'Completed';
          return { ...t, status: nextStatus };
        }
        return t;
      })
    );
    setTaskNotice('This status change is a page preview only; it has not been saved.');
  };

  const currentUserId = user?.id ?? user?.userId;
  const personalTasks = tasks.filter((task) => {
    const hasUserId = currentUserId !== null && currentUserId !== undefined;
    const isAssignedById = hasUserId && (
      String(task.assigned_to) === String(currentUserId)
      || String(task.assigned_staff_id) === String(currentUserId)
    );
    const isAssignedByEmail = Boolean(user?.email) && task.assigned_to === user.email;
    return isAssignedById || isAssignedByEmail;
  });
  const tasksForRole = isStaff ? personalTasks : tasks;
  const taskMetricsUnavailable = taskDataSource === 'unavailable' || Boolean(taskError);

  const displayedTasks = (activeTab === 'personal' || isStaff ? personalTasks : tasks)
    .filter((task) => taskFilter === 'ALL' || normalizeTaskStatus(task.status) === normalizeTaskStatus(taskFilter));
  const completedTasks = tasksForRole.filter((task) => normalizeTaskStatus(task.status) === 'completed');
  const inProgressTasks = tasksForRole.filter((task) => normalizeTaskStatus(task.status) === 'in progress');
  const dueSoonTasks = tasksForRole.filter(
    (task) => normalizeTaskStatus(task.status) !== 'completed' && isDueWithinNextWeek(task.due_date)
  );
  const scopeLabel = isSuperAdmin
    ? selectedBranch || 'All Branches'
    : isFranchiseOwner
    ? user?.franchiseName || 'Your franchise'
    : user?.branchName || 'Your branch';
  const roleLabel = role === 'Franchise Manager' ? 'Branch Manager' : role || 'Workforce access';
  const pageSubtitle = isSuperAdmin
    ? `Review workforce activity across ${scopeLabel}.`
    : isFranchiseOwner
    ? `Review staff and task activity within ${scopeLabel}.`
    : isBranchManager
    ? `Manage your branch workforce and monitor team tasks for ${scopeLabel}.`
    : `Review your own assigned tasks and shift information for ${scopeLabel}.`;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Workforce overview"
        subtitle={pageSubtitle}
        badge={
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="primary" size="sm">{roleLabel}</Badge>
            <Badge variant="default" size="sm">Scope: {scopeLabel}</Badge>
          </div>
        }
      />

      {/* Role Navigation Bar */}
      <div className="flex border-b border-slate-200 gap-2 overflow-x-auto">
        {!isStaff && (
          <button
            onClick={() => handleTabChange('directory')}
            className={`pb-3 px-4 font-semibold text-sm flex items-center gap-2 border-b-2 whitespace-nowrap transition-colors ${
              activeTab === 'directory'
                ? 'border-teal-600 text-teal-700'
                : 'border-transparent text-slate-500 hover:text-slate-800'
            }`}
          >
            <Users className="w-4 h-4" />
            <span>Staff Directory</span>
          </button>
        )}

        <button
          onClick={() => handleTabChange('tasks')}
          className={`pb-3 px-4 font-semibold text-sm flex items-center gap-2 border-b-2 whitespace-nowrap transition-colors ${
            activeTab === 'tasks'
              ? 'border-teal-600 text-teal-700'
              : 'border-transparent text-slate-500 hover:text-slate-800'
          }`}
        >
          <CheckSquare className="w-4 h-4" />
          <span>Task Board & Assignments</span>
        </button>

        <button
          onClick={() => handleTabChange('attendance')}
          className={`pb-3 px-4 font-semibold text-sm flex items-center gap-2 border-b-2 whitespace-nowrap transition-colors ${
            activeTab === 'attendance'
              ? 'border-teal-600 text-teal-700'
              : 'border-transparent text-slate-500 hover:text-slate-800'
          }`}
        >
          <Clock className="w-4 h-4" />
          <span>Attendance & Shifts</span>
        </button>

        {isStaff && (
          <button
            onClick={() => handleTabChange('personal')}
            className={`pb-3 px-4 font-semibold text-sm flex items-center gap-2 border-b-2 whitespace-nowrap transition-colors ${
              activeTab === 'personal'
                ? 'border-teal-600 text-teal-700'
                : 'border-transparent text-slate-500 hover:text-slate-800'
            }`}
          >
            <UserCheck className="w-4 h-4" />
            <span>My Personal Tasks</span>
          </button>
        )}

        {!isStaff && (
          <button
            onClick={() => handleTabChange('productivity')}
            className={`pb-3 px-4 font-semibold text-sm flex items-center gap-2 border-b-2 whitespace-nowrap transition-colors ${
              activeTab === 'productivity'
                ? 'border-teal-600 text-teal-700'
                : 'border-transparent text-slate-500 hover:text-slate-800'
            }`}
          >
            <TrendingUp className="w-4 h-4" />
            <span>Employee Productivity</span>
          </button>
        )}
      </div>

      {/* Tab: Staff Directory (Admin/Owner/Manager) */}
      {activeTab === 'directory' && !isStaff && <StaffManagement />}

      {/* Tab: Tasks Board or Personal Tasks */}
      {(activeTab === 'tasks' || activeTab === 'personal') && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <MetricCard
              title={isStaff ? 'My Open Tasks' : 'Open Team Tasks'}
              value={taskMetricsUnavailable ? '—' : tasksForRole.filter((task) => normalizeTaskStatus(task.status) !== 'completed').length}
              subtext="Not yet completed"
              icon={CheckSquare}
              variant="amber"
              loading={loadingTasks}
            />
            <MetricCard
              title="In Progress"
              value={taskMetricsUnavailable ? '—' : inProgressTasks.length}
              subtext="Currently being worked on"
              icon={Clock}
              variant="teal"
              loading={loadingTasks}
            />
            <MetricCard
              title="Completed"
              value={taskMetricsUnavailable ? '—' : completedTasks.length}
              subtext="In the current data scope"
              icon={CheckCircle2}
              variant="emerald"
              loading={loadingTasks}
            />
            <MetricCard
              title="Due Within 7 Days"
              value={taskMetricsUnavailable ? '—' : dueSoonTasks.length}
              subtext="Upcoming task deadlines"
              icon={Calendar}
              variant="navy"
              loading={loadingTasks}
            />
          </div>

          {taskDataSource === 'demo' && (
            <div className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
              <p>
                Demonstration sample tasks only. They are not backend records, and task status changes in this view are not saved.
              </p>
            </div>
          )}

          {taskDataSource === 'live' && taskNotice && (
            <div role="status" className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-700">
              {taskNotice}
            </div>
          )}

          {taskError && (
            <div role="alert" className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
              <p>{taskError}</p>
            </div>
          )}

          <div className="flex flex-col gap-4 rounded-xl border border-slate-200 bg-white p-4 sm:flex-row sm:items-center sm:justify-between sm:p-5">
            <div>
              <h2 className="text-base font-bold text-slate-900 sm:text-lg">
                {activeTab === 'personal' || isStaff ? 'My Assigned Operational Tasks' : 'Branch Task Assignments Board'}
              </h2>
              <p className="mt-1 text-xs text-slate-500">
                {activeTab === 'personal' || isStaff
                  ? `Tasks assigned to you for ${scopeLabel}.`
                  : `Tasks available to your ${isSuperAdmin ? 'selected' : 'authorized'} workforce scope: ${scopeLabel}.`}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <select
                value={taskFilter}
                onChange={(e) => setTaskFilter(e.target.value)}
                aria-label="Filter tasks by status"
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs text-slate-700 focus:outline-none focus:ring-2 focus:ring-teal-500"
              >
                <option value="ALL">All Statuses</option>
                <option value="Pending">Pending</option>
                <option value="In Progress">In Progress</option>
                <option value="Completed">Completed</option>
                <option value="Blocked">Blocked</option>
              </select>

              <Button
                type="button"
                variant="secondary"
                size="sm"
                icon={RefreshCw}
                onClick={loadTasks}
                loading={loadingTasks}
              >
                Refresh
              </Button>
            </div>
          </div>

          {/* Task Cards Grid */}
          {loadingTasks ? (
            <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
              Loading operational tasks...
            </div>
          ) : taskDataSource === 'unavailable' ? (
            <div className="rounded-xl border border-slate-200 bg-white p-10 text-center">
              <AlertCircle className="mx-auto mb-3 h-9 w-9 text-amber-500" />
              <h3 className="text-sm font-semibold text-slate-800">Task data is unavailable</h3>
              <p className="mt-1 text-xs text-slate-500">No sample data is being shown as a substitute for live records.</p>
            </div>
          ) : displayedTasks.length === 0 ? (
            <div className="rounded-xl border border-slate-200 bg-white p-12 text-center">
              <CheckCircle2 className="mx-auto mb-3 h-10 w-10 text-emerald-500" />
              <h3 className="text-base font-semibold text-slate-800">No tasks in this view</h3>
              <p className="mt-1 text-xs text-slate-500">There are no tasks available for this role and scope.</p>
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
              {displayedTasks.map((t) => {
                const status = displayTaskStatus(t.status);
                const statusKey = normalizeTaskStatus(t.status);
                const priorityLabel = String(t.priority || 'Medium');
                const priorityKey = priorityLabel.trim().toLowerCase();
                const assigneeName = t.assignee_name
                  || (currentUserId != null && String(t.assigned_to) === String(currentUserId) ? 'You' : t.assigned_to);
                const statusBadgeVariant = statusKey === 'completed'
                  ? 'success'
                  : statusKey === 'in progress'
                  ? 'info'
                  : statusKey === 'blocked'
                  ? 'danger'
                  : 'warning';
                const priorityClass = ['critical', 'urgent'].includes(priorityKey)
                  ? 'bg-rose-100 text-rose-700'
                  : priorityKey === 'high'
                  ? 'bg-amber-100 text-amber-700'
                  : 'bg-blue-100 text-blue-700';

                return (
                <div
                  key={t.task_id}
                  className={`flex flex-col justify-between rounded-xl border bg-white p-5 shadow-sm transition-shadow hover:shadow-md ${
                    statusKey === 'completed' ? 'border-emerald-200 bg-emerald-50/20' : 'border-slate-200'
                  }`}
                >
                  <div className="space-y-3">
                    <div className="flex items-center justify-between gap-2">
                      <span
                        className={`rounded px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider ${priorityClass}`}
                      >
                        {priorityLabel} Priority
                      </span>
                      <Badge variant={statusBadgeVariant} size="sm">{status}</Badge>
                    </div>

                    <h4 className={`text-sm font-semibold text-slate-900 ${statusKey === 'completed' ? 'text-slate-500 line-through' : ''}`}>
                      {t.title}
                    </h4>
                    <p className="line-clamp-2 text-xs leading-relaxed text-slate-600">{t.description}</p>
                  </div>

                  <div className="mt-4 flex items-center justify-between gap-3 border-t border-slate-100 pt-4">
                    <div className="space-y-0.5 text-[11px] text-slate-500">
                      <div>Assigned: <span className="font-medium text-slate-700">{assigneeName || 'Unassigned'}</span></div>
                      <div>Due: <span className="font-medium text-slate-700">{t.due_date || 'Not set'}</span></div>
                    </div>

                    <button
                      onClick={() => handleToggleTaskStatus(t.task_id)}
                      className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${
                        statusKey === 'completed'
                          ? 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                          : 'bg-teal-600 text-white hover:bg-teal-700 shadow-sm'
                      }`}
                    >
                      <CheckCircle2 className="w-3.5 h-3.5" />
                      <span>{statusKey === 'completed' ? 'Reopen' : 'Done'}</span>
                    </button>
                  </div>
                </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* Tab: Attendance & Shifts */}
      {activeTab === 'attendance' && (
        <div className="space-y-4">
          <div className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
            <p>Attendance punches and shift roster below are a local preview only; these changes are not saved as attendance records.</p>
          </div>
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-sm space-y-5">
            <h3 className="text-base font-bold text-slate-900 flex items-center gap-2">
              <Clock className="w-5 h-5 text-teal-600" />
              <span>Shift Attendance Punch</span>
            </h3>
            <p className="text-xs text-slate-500">
              Preview your personal shift punch controls. They do not create an attendance audit record.
            </p>

            <div className="bg-slate-50 p-4 rounded-lg border border-slate-200 space-y-2">
              <div className="flex justify-between text-xs">
                <span className="text-slate-500">Employee:</span>
                <span className="font-semibold text-slate-800">{user?.name || 'Staff User'}</span>
              </div>
              <div className="flex justify-between text-xs">
                <span className="text-slate-500">Branch:</span>
                <span className="font-semibold text-slate-800">{scopeLabel}</span>
              </div>
              <div className="flex justify-between text-xs">
                <span className="text-slate-500">Shift Schedule:</span>
                <span className="font-semibold text-teal-700">09:00 AM - 06:00 PM</span>
              </div>
              <div className="flex justify-between text-xs">
                <span className="text-slate-500">Current Status:</span>
                <span className="font-semibold text-emerald-600 flex items-center gap-1">
                  <span className="w-2 h-2 rounded-full bg-emerald-500"></span>
                  Preview: {attendanceStatus} ({checkInTime})
                </span>
              </div>
            </div>

            <div className="flex gap-3">
              <button
                onClick={() => setAttendanceStatus('CHECKED_IN')}
                className={`flex-1 py-2.5 rounded-lg text-xs font-semibold transition-all ${
                  attendanceStatus === 'CHECKED_IN'
                    ? 'bg-emerald-600 text-white shadow'
                    : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                }`}
              >
                Punch In
              </button>
              <button
                onClick={() => setAttendanceStatus('CHECKED_OUT')}
                className={`flex-1 py-2.5 rounded-lg text-xs font-semibold transition-all ${
                  attendanceStatus === 'CHECKED_OUT'
                    ? 'bg-rose-600 text-white shadow'
                    : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                }`}
              >
                Punch Out
              </button>
            </div>
          </div>

          {/* Shift Schedule Card */}
          <div className="lg:col-span-2 bg-white p-6 rounded-xl border border-slate-200 shadow-sm space-y-4">
            <h3 className="text-base font-bold text-slate-900 flex items-center gap-2">
              <Calendar className="w-5 h-5 text-teal-600" />
              <span>Weekly Operational Shift Roster</span>
            </h3>
            <p className="text-xs text-slate-500">
              Assigned duties and front-desk coverage for current week.
            </p>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs border-collapse">
                <thead>
                  <tr className="bg-slate-50 text-slate-600 font-semibold border-b border-slate-200">
                    <th className="py-2.5 px-3">Day</th>
                    <th className="py-2.5 px-3">Duty Slot</th>
                    <th className="py-2.5 px-3">Branch / Location</th>
                    <th className="py-2.5 px-3">Role Responsibility</th>
                    <th className="py-2.5 px-3 text-right">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-slate-700">
                  <tr>
                    <td className="py-2.5 px-3 font-semibold text-slate-900">Monday</td>
                    <td className="py-2.5 px-3">09:00 AM - 06:00 PM</td>
                    <td className="py-2.5 px-3">{scopeLabel}</td>
                    <td className="py-2.5 px-3">Customer Desk & Itinerary Support</td>
                    <td className="py-2.5 px-3 text-right"><span className="text-emerald-700 font-semibold bg-emerald-50 px-2 py-0.5 rounded">Completed</span></td>
                  </tr>
                  <tr>
                    <td className="py-2.5 px-3 font-semibold text-slate-900">Tuesday</td>
                    <td className="py-2.5 px-3">09:00 AM - 06:00 PM</td>
                    <td className="py-2.5 px-3">{scopeLabel}</td>
                    <td className="py-2.5 px-3">Visa Documentation & VFS Submissions</td>
                    <td className="py-2.5 px-3 text-right"><span className="text-emerald-700 font-semibold bg-emerald-50 px-2 py-0.5 rounded">Completed</span></td>
                  </tr>
                  <tr className="bg-teal-50/40">
                    <td className="py-2.5 px-3 font-semibold text-teal-900">Today (Wednesday)</td>
                    <td className="py-2.5 px-3 font-medium text-teal-800">09:00 AM - 06:00 PM</td>
                    <td className="py-2.5 px-3">{scopeLabel}</td>
                    <td className="py-2.5 px-3 font-medium text-teal-800">Travel Partner Coordination & Booking Verification</td>
                    <td className="py-2.5 px-3 text-right"><span className="text-teal-700 font-semibold bg-teal-100 px-2 py-0.5 rounded">Active Shift</span></td>
                  </tr>
                  <tr>
                    <td className="py-2.5 px-3 font-semibold text-slate-900">Thursday</td>
                    <td className="py-2.5 px-3">09:00 AM - 06:00 PM</td>
                    <td className="py-2.5 px-3">{scopeLabel}</td>
                    <td className="py-2.5 px-3">Customer Support & Payment Vouchers</td>
                    <td className="py-2.5 px-3 text-right"><span className="text-slate-500 font-semibold bg-slate-100 px-2 py-0.5 rounded">Scheduled</span></td>
                  </tr>
                  <tr>
                    <td className="py-2.5 px-3 font-semibold text-slate-900">Friday</td>
                    <td className="py-2.5 px-3">09:00 AM - 06:00 PM</td>
                    <td className="py-2.5 px-3">{scopeLabel}</td>
                    <td className="py-2.5 px-3">Weekly Booking Reconciliation</td>
                    <td className="py-2.5 px-3 text-right"><span className="text-slate-500 font-semibold bg-slate-100 px-2 py-0.5 rounded">Scheduled</span></td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
          </div>
        </div>
      )}

      {/* Tab: Employee Productivity (Managers, Owners, Admins) */}
      {activeTab === 'productivity' && !isStaff && (
        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8">
          <div className="mx-auto max-w-xl text-center">
            <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-xl bg-teal-50 text-teal-700">
              <TrendingUp className="h-6 w-6" />
            </div>
            <h3 className="text-base font-semibold text-slate-900">Scoped productivity analytics are not connected yet</h3>
            <p className="mt-2 text-sm leading-relaxed text-slate-600">
              No database-backed productivity metrics are available for {scopeLabel}. Existing sample figures were withheld rather than presented as live workforce performance.
            </p>
          </div>
        </div>
      )}
    </div>
  );
};
