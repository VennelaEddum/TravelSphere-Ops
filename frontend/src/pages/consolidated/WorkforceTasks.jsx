import React, { useState, useEffect, useCallback, useRef } from 'react';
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
  RefreshCw,
  Search,
  Plus,
  ArrowUpDown
} from 'lucide-react';
import { StaffManagement } from '../staff/StaffManagement';
import { useAuth } from '../../context/AuthContext';
import { ROLES } from '../../utils/rolePermissions';
import api from '../../api/client';
import { fetchBranchesLive } from '../../api/authApi';
import { Badge } from '../../components/common/Badge';
import { Button } from '../../components/common/Button';
import { MetricCard } from '../../components/common/MetricCard';
import { Modal } from '../../components/common/Modal';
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
  const due = new Date(`${String(dueDate).slice(0, 10)}T00:00:00`);
  if (Number.isNaN(due.getTime())) return false;
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const daysUntilDue = Math.ceil((due - today) / 86400000);
  return daysUntilDue >= 0 && daysUntilDue <= 7;
};

const isTaskOverdue = (task) => {
  if (!task.due_date || normalizeTaskStatus(task.status) === 'completed') return false;
  const dueDate = String(task.due_date).slice(0, 10);
  const today = new Date();
  const todayDate = [
    today.getFullYear(),
    String(today.getMonth() + 1).padStart(2, '0'),
    String(today.getDate()).padStart(2, '0')
  ].join('-');
  return dueDate < todayDate;
};

const isTaskAssigned = (task) => task.assigned_to !== null && task.assigned_to !== undefined;
const isRecordActive = (record) =>
  record.is_active !== 0 && record.is_active !== false
  && record.is_active !== '0' && record.is_active !== 'false';

const getApiErrorMessage = (error, fallback) => {
  const detail = error?.response?.data?.detail;
  if (Array.isArray(detail)) return detail.map((item) => item.msg).filter(Boolean).join(', ') || fallback;
  return (typeof detail === 'string' && detail) || error?.message || fallback;
};

const TASK_PRIORITIES = ['Low', 'Medium', 'High', 'Critical'];
const TASK_FILTER_PRIORITIES = [...TASK_PRIORITIES, 'Urgent'];

export const WorkforceTasks = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const { user, role, selectedBranch } = useAuth();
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
  const [branches, setBranches] = useState([]);
  const [employees, setEmployees] = useState([]);
  const [lookupsLoading, setLookupsLoading] = useState(!isStaff);
  const [lookupError, setLookupError] = useState('');
  const [franchiseFilter, setFranchiseFilter] = useState('ALL');
  const [branchFilter, setBranchFilter] = useState('ALL');
  const [assignmentFilter, setAssignmentFilter] = useState('ALL');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [priorityFilter, setPriorityFilter] = useState('ALL');
  const [assigneeFilter, setAssigneeFilter] = useState('ALL');
  const [dueFromFilter, setDueFromFilter] = useState('');
  const [dueToFilter, setDueToFilter] = useState('');
  const [taskSearch, setTaskSearch] = useState('');
  const [taskSort, setTaskSort] = useState(isStaff ? 'due' : 'branch');
  const [isTaskModalOpen, setIsTaskModalOpen] = useState(false);
  const [isReassignModalOpen, setIsReassignModalOpen] = useState(false);
  const [selectedTask, setSelectedTask] = useState(null);
  const [reassignEmployeeId, setReassignEmployeeId] = useState('');
  const [isSavingTask, setIsSavingTask] = useState(false);
  const [isSavingReassignment, setIsSavingReassignment] = useState(false);
  const [reassignError, setReassignError] = useState('');
  const [updatingTaskIds, setUpdatingTaskIds] = useState(new Set());
  const [taskFormError, setTaskFormError] = useState('');
  const [taskForm, setTaskForm] = useState({
    title: '',
    description: '',
    branchId: '',
    assignedTo: '',
    priority: 'Medium',
    dueDate: ''
  });
  const [attendanceStatus, setAttendanceStatus] = useState('CHECKED_IN');
  const [checkInTime, setCheckInTime] = useState('09:15 AM');
  const lookupSequence = useRef(0);
  const taskLoadSequence = useRef(0);

  const loadWorkforceLookups = useCallback(async () => {
    const requestSequence = ++lookupSequence.current;
    if (isStaff) {
      setBranches([]);
      setEmployees([]);
      setLookupError('');
      setLookupsLoading(false);
      return;
    }

    setLookupsLoading(true);
    setLookupError('');
    const errors = [];
    let branchRows = [];
    let staffRows = [];

    try {
      branchRows = await fetchBranchesLive();
    } catch (error) {
      errors.push(getApiErrorMessage(error, 'Could not load branches.'));
    }

    try {
      const response = await api.get('/workforce/staff');
      staffRows = Array.isArray(response.data?.staff) ? response.data.staff : [];
      if (!Array.isArray(response.data?.staff)) {
        errors.push('The staff service returned an unexpected response.');
      }
    } catch (error) {
      errors.push(getApiErrorMessage(error, 'Could not load staff members.'));
    }

    if (requestSequence !== lookupSequence.current) return;
    setBranches(Array.isArray(branchRows) ? branchRows : []);
    setEmployees(staffRows.filter((employee) =>
      String(employee.role || '').trim().toLowerCase() === ROLES.STAFF.toLowerCase()
      && isRecordActive(employee)
    ));
    setLookupError(errors.join(' '));
    setLookupsLoading(false);
  }, [isStaff, role, user?.branchId, user?.franchiseId]);

  useEffect(() => {
    taskLoadSequence.current += 1;
    loadWorkforceLookups();
  }, [loadWorkforceLookups]);

  useEffect(() => {
    if (!isSuperAdmin) return;
    if (!selectedBranch || selectedBranch === 'All Branches') {
      setBranchFilter('ALL');
      setAssigneeFilter('ALL');
      return;
    }
    const selected = branches.find(
      (branch) => branch.branch_name?.trim().toLowerCase() === selectedBranch.trim().toLowerCase()
    );
    setBranchFilter(selected ? String(selected.branch_id) : 'ALL');
    setAssigneeFilter('ALL');
  }, [branches, isSuperAdmin, selectedBranch]);

  useEffect(() => {
    if (isStaff) {
      setAssignmentFilter('ALL');
      setAssigneeFilter('ALL');
      setTaskSort('due');
    }
  }, [isStaff]);

  const loadTasks = useCallback(async () => {
    if (lookupsLoading) return false;
    const requestSequence = ++taskLoadSequence.current;
    setLoadingTasks(true);
    setTaskError('');
    setTaskNotice('');
    setTaskDataSource('loading');

    try {
      const params = {};
      if (isSuperAdmin) {
        if (branchFilter !== 'ALL') params.requested_branch_id = Number(branchFilter);
        if (franchiseFilter !== 'ALL') params.requested_franchise_id = Number(franchiseFilter);
        if (selectedBranch && selectedBranch !== 'All Branches' && branchFilter === 'ALL') {
          throw new Error(`Could not resolve the selected branch "${selectedBranch}".`);
        }
      } else if (isFranchiseOwner) {
        if (!user?.franchiseId) throw new Error('Your account is missing its franchise scope.');
        params.requested_franchise_id = user.franchiseId;
        if (branchFilter !== 'ALL') params.requested_branch_id = Number(branchFilter);
      } else if (isBranchManager) {
        if (!user?.branchId) throw new Error('Your account is missing its branch scope.');
        params.requested_branch_id = user.branchId;
      } else if (!isStaff) {
        throw new Error('Your account does not have a supported workforce role.');
      }

      const response = await api.get('/workforce/tasks', { params });
      if (requestSequence !== taskLoadSequence.current) return false;
      if (!Array.isArray(response.data?.tasks)) {
        throw new Error('The task service returned an unexpected response.');
      }

      let scopedTasks = response.data.tasks;
      const currentUserId = user?.id ?? user?.userId;
      if (isStaff) {
        if (currentUserId == null) throw new Error('Your account is missing a user ID.');
        scopedTasks = scopedTasks.filter((task) => String(task.assigned_to) === String(currentUserId));
      } else if (isFranchiseOwner) {
        scopedTasks = scopedTasks.filter((task) =>
          String(task.franchise_id) === String(user.franchiseId)
          && (branchFilter === 'ALL' || String(task.branch_id) === branchFilter)
        );
      } else if (isBranchManager) {
        scopedTasks = scopedTasks.filter((task) => String(task.branch_id) === String(user.branchId));
      } else {
        scopedTasks = scopedTasks.filter((task) =>
          (branchFilter === 'ALL' || String(task.branch_id) === branchFilter)
          && (franchiseFilter === 'ALL' || String(task.franchise_id) === franchiseFilter)
        );
      }

      setTasks(scopedTasks);
      setTaskDataSource('live');
      return true;
    } catch (error) {
      if (requestSequence !== taskLoadSequence.current) return false;
      setTasks([]);
      setTaskDataSource('unavailable');
      setTaskError(getApiErrorMessage(error, 'Could not load workforce tasks.'));
      return false;
    } finally {
      if (requestSequence === taskLoadSequence.current) setLoadingTasks(false);
    }
  }, [
    branchFilter,
    franchiseFilter,
    isBranchManager,
    isFranchiseOwner,
    isStaff,
    isSuperAdmin,
    lookupsLoading,
    selectedBranch,
    user?.branchId,
    user?.franchiseId,
    user?.id,
    user?.userId
  ]);

  useEffect(() => {
    if (!lookupsLoading) loadTasks();
  }, [loadTasks, lookupsLoading]);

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

  const currentUserId = user?.id ?? user?.userId;
  const personalTasks = currentUserId == null
    ? []
    : tasks.filter((task) => String(task.assigned_to) === String(currentUserId));
  const tasksForRole = isStaff ? personalTasks : tasks;
  const canManageTasks = isSuperAdmin || isFranchiseOwner || isBranchManager;
  const taskMetricsUnavailable = taskDataSource === 'unavailable';
  const franchiseOptions = Array.from(
    new Map(
      branches
        .filter((branch) => branch.franchise_id != null)
        .map((branch) => [String(branch.franchise_id), branch])
    ).values()
  );
  const branchOptions = branches.filter(
    (branch) => franchiseFilter === 'ALL' || String(branch.franchise_id) === franchiseFilter
  );
  const activeBranchOptions = branchOptions.filter(isRecordActive);
  const employeeFilterOptions = employees.filter((employee) =>
    (branchFilter === 'ALL' || String(employee.branch_id) === branchFilter)
    && (franchiseFilter === 'ALL' || String(employee.franchise_id) === franchiseFilter)
  );
  const formEmployees = taskForm.branchId
    ? employees.filter((employee) => String(employee.branch_id) === String(taskForm.branchId))
    : [];
  const reassignEmployees = selectedTask
    ? employees.filter((employee) => String(employee.branch_id) === String(selectedTask.branch_id))
    : [];

  const filteredTasks = tasksForRole.filter((task) => {
    const dueDate = task.due_date ? String(task.due_date).slice(0, 10) : '';
    const status = normalizeTaskStatus(task.status);
    const assignmentMatches = assignmentFilter === 'ALL'
      || (assignmentFilter === 'ASSIGNED' && isTaskAssigned(task))
      || (assignmentFilter === 'UNASSIGNED' && !isTaskAssigned(task));
    const statusMatches = statusFilter === 'ALL'
      || (statusFilter === 'OVERDUE' && isTaskOverdue(task))
      || (statusFilter !== 'OVERDUE' && status === normalizeTaskStatus(statusFilter));
    const priorityMatches = priorityFilter === 'ALL'
      || String(task.priority || '').toLowerCase() === priorityFilter.toLowerCase();
    const assigneeMatches = assigneeFilter === 'ALL'
      || String(task.assigned_to) === assigneeFilter;
    const dueFromMatches = !dueFromFilter || (dueDate && dueDate >= dueFromFilter);
    const dueToMatches = !dueToFilter || (dueDate && dueDate <= dueToFilter);
    const searchText = [
      task.title,
      task.description,
      task.assignee_name,
      task.branch_name
    ].join(' ').toLowerCase();
    const searchMatches = !taskSearch || searchText.includes(taskSearch.trim().toLowerCase());
    return assignmentMatches && statusMatches && priorityMatches && assigneeMatches
      && dueFromMatches && dueToMatches && searchMatches;
  });

  const priorityOrder = { Critical: 0, Urgent: 1, High: 2, Medium: 3, Low: 4 };
  const displayedTasks = [...filteredTasks].sort((first, second) => {
    if (taskSort === 'branch') {
      const branchOrder = String(first.branch_name || '').localeCompare(String(second.branch_name || ''));
      if (branchOrder !== 0) return branchOrder;
    }
    if (taskSort === 'priority') {
      const priorityDifference = (priorityOrder[first.priority] ?? 4) - (priorityOrder[second.priority] ?? 4);
      if (priorityDifference !== 0) return priorityDifference;
    }
    if (taskSort === 'due') {
      const dueOrder = String(first.due_date || '9999-12-31').localeCompare(String(second.due_date || '9999-12-31'));
      if (dueOrder !== 0) return dueOrder;
    }
    return String(first.title || '').localeCompare(String(second.title || ''));
  });

  const completedTasks = tasksForRole.filter((task) => normalizeTaskStatus(task.status) === 'completed');
  const inProgressTasks = tasksForRole.filter((task) => normalizeTaskStatus(task.status) === 'in progress');
  const dueSoonTasks = tasksForRole.filter(
    (task) => normalizeTaskStatus(task.status) !== 'completed' && isDueWithinNextWeek(task.due_date)
  );

  const clearTaskFilters = () => {
    setAssignmentFilter('ALL');
    setStatusFilter('ALL');
    setPriorityFilter('ALL');
    setAssigneeFilter('ALL');
    setDueFromFilter('');
    setDueToFilter('');
    setTaskSearch('');
    setTaskSort(isStaff ? 'due' : 'branch');
    setFranchiseFilter('ALL');
    if (isSuperAdmin && selectedBranch !== 'All Branches') {
      const globalBranch = branches.find(
        (branch) => branch.branch_name?.trim().toLowerCase() === selectedBranch.trim().toLowerCase()
      );
      setBranchFilter(globalBranch ? String(globalBranch.branch_id) : 'ALL');
    } else {
      setBranchFilter('ALL');
    }
  };

  const handleTaskStatusUpdate = async (task) => {
    const nextStatus = normalizeTaskStatus(task.status) === 'completed' ? 'In Progress' : 'Completed';
    await persistTaskUpdate(task.task_id, { status: nextStatus }, `Task marked ${nextStatus.toLowerCase()}.`);
  };

  const persistTaskUpdate = async (taskId, payload, successMessage) => {
    setTaskError('');
    setTaskNotice('');
    setUpdatingTaskIds((current) => new Set(current).add(taskId));
    try {
      await api.put(`/workforce/tasks/${taskId}`, payload);
      const refreshed = await loadTasks();
      setTaskNotice(refreshed ? successMessage : `${successMessage} The list could not be refreshed.`);
    } catch (error) {
      setTaskError(getApiErrorMessage(error, 'Could not update this task.'));
    } finally {
      setUpdatingTaskIds((current) => {
        const next = new Set(current);
        next.delete(taskId);
        return next;
      });
    }
  };

  const openTaskModal = () => {
    const defaultBranchId = isBranchManager
      ? user?.branchId
      : branchFilter !== 'ALL'
      ? branchFilter
      : '';
    setTaskForm({
      title: '',
      description: '',
      branchId: defaultBranchId ? String(defaultBranchId) : '',
      assignedTo: '',
      priority: 'Medium',
      dueDate: ''
    });
    setTaskFormError('');
    setIsTaskModalOpen(true);
  };

  const handleCreateTask = async (event) => {
    event.preventDefault();
    setTaskFormError('');
    const branch = activeBranchOptions.find((item) => String(item.branch_id) === String(taskForm.branchId));
    const employee = formEmployees.find((item) => String(item.id) === String(taskForm.assignedTo));

    if (!branch) {
      setTaskFormError('Choose a valid branch within your authorized scope.');
      return;
    }
    if (branch.franchise_id == null) {
      setTaskFormError('The selected branch has no franchise scope and cannot be used to create a task.');
      return;
    }
    if (!employee) {
      setTaskFormError('Choose an active Staff account from the selected branch.');
      return;
    }
    if (taskForm.title.trim().length < 3) {
      setTaskFormError('Enter a task title with at least 3 characters.');
      return;
    }
    if (!taskForm.dueDate) {
      setTaskFormError('Choose a due date.');
      return;
    }

    setIsSavingTask(true);
    try {
      await api.post('/workforce/tasks', {
        title: taskForm.title.trim(),
        description: taskForm.description.trim(),
        assignedTo: Number(employee.id),
        branchId: Number(branch.branch_id),
        franchiseId: Number(branch.franchise_id),
        dueDate: taskForm.dueDate,
        priority: taskForm.priority,
        status: 'Pending'
      });
      setIsTaskModalOpen(false);
      const refreshed = await loadTasks();
      setTaskNotice(refreshed
        ? 'Task created and saved.'
        : 'Task creation succeeded, but the task list could not be refreshed.');
    } catch (error) {
      setTaskFormError(getApiErrorMessage(error, 'Could not create this task.'));
    } finally {
      setIsSavingTask(false);
    }
  };

  const openReassignModal = (task) => {
    setSelectedTask(task);
    setReassignEmployeeId('');
    setReassignError('');
    setIsReassignModalOpen(true);
  };

  const handleReassignTask = async (event) => {
    event.preventDefault();
    if (!selectedTask || !reassignEmployeeId) return;
    setIsSavingReassignment(true);
    setReassignError('');
    setTaskError('');
    setTaskNotice('');
    try {
      await api.put(`/workforce/tasks/${selectedTask.task_id}`, {
        assignedTo: Number(reassignEmployeeId)
      });
      setIsReassignModalOpen(false);
      const refreshed = await loadTasks();
      setTaskNotice(refreshed
        ? 'Task reassigned and saved.'
        : 'Reassignment succeeded, but the task list could not be refreshed.');
    } catch (error) {
      setReassignError(getApiErrorMessage(error, 'Could not reassign this task.'));
    } finally {
      setIsSavingReassignment(false);
    }
  };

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

          {taskNotice && (
            <div role="status" className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-700">
              {taskNotice}
            </div>
          )}

          {lookupError && (
            <div role="alert" className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
              <p>{lookupError} Task records remain scoped by the backend, but branch or employee filtering may be unavailable.</p>
            </div>
          )}

          {taskError && (
            <div role="alert" className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
              <p>{taskError}</p>
            </div>
          )}

          {canManageTasks && (
            <div className="flex items-start gap-2 rounded-xl border border-sky-200 bg-sky-50 px-4 py-3 text-xs text-sky-900">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-sky-600" />
              <p>
                Unassigned task creation is not supported by the current database/API. New tasks must have an active Staff assignee and due date.
              </p>
            </div>
          )}

          <div className="flex flex-col gap-4 rounded-xl border border-slate-200 bg-white p-4 sm:flex-row sm:items-center sm:justify-between sm:p-5">
            <div>
              <h2 className="text-base font-bold text-slate-900 sm:text-lg">
                {isStaff ? 'My Personal Tasks' : 'Task Board & Assignments'}
              </h2>
              <p className="mt-1 text-xs text-slate-500">
                {isStaff
                  ? `Tasks assigned to you for ${scopeLabel}.`
                  : `All tasks in your authorized scope: ${scopeLabel}.`}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {canManageTasks && (
                <Button
                  type="button"
                  size="sm"
                  icon={Plus}
                  onClick={openTaskModal}
                  disabled={taskDataSource !== 'live' || lookupsLoading || employees.length === 0 || activeBranchOptions.length === 0}
                >
                  Add Task
                </Button>
              )}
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

          <div className="grid grid-cols-1 gap-3 rounded-xl border border-slate-200 bg-white p-4 sm:grid-cols-2 xl:grid-cols-4">
            {isSuperAdmin && (
              <label className="space-y-1 text-[11px] font-semibold text-slate-600">
                Franchise
                <select
                  value={franchiseFilter}
                  onChange={(event) => {
                    setFranchiseFilter(event.target.value);
                    setBranchFilter('ALL');
                    setAssigneeFilter('ALL');
                  }}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-normal text-slate-700"
                >
                  <option value="ALL">All franchises</option>
                  {franchiseOptions.map((franchise) => (
                    <option key={franchise.franchise_id} value={franchise.franchise_id}>
                      {franchise.franchise_name || `Franchise ${franchise.franchise_id}`}
                    </option>
                  ))}
                </select>
              </label>
            )}

            {(isSuperAdmin || isFranchiseOwner) && (
              <label className="space-y-1 text-[11px] font-semibold text-slate-600">
                Branch
                <select
                  value={branchFilter}
                  onChange={(event) => {
                    setBranchFilter(event.target.value);
                    setAssigneeFilter('ALL');
                  }}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-normal text-slate-700"
                >
                  <option value="ALL">All authorized branches</option>
                  {activeBranchOptions.map((branch) => (
                    <option key={branch.branch_id} value={branch.branch_id}>{branch.branch_name}</option>
                  ))}
                </select>
              </label>
            )}

            {!isStaff && (
              <label className="space-y-1 text-[11px] font-semibold text-slate-600">
                Assignment
                <select
                  value={assignmentFilter}
                  onChange={(event) => setAssignmentFilter(event.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-normal text-slate-700"
                >
                  <option value="ALL">All tasks</option>
                  <option value="ASSIGNED">Assigned</option>
                  <option value="UNASSIGNED">Unassigned</option>
                </select>
              </label>
            )}

            <label className="space-y-1 text-[11px] font-semibold text-slate-600">
              Task status
              <select
                value={statusFilter}
                onChange={(event) => setStatusFilter(event.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-normal text-slate-700"
              >
                <option value="ALL">All statuses</option>
                <option value="Pending">Pending</option>
                <option value="In Progress">In Progress</option>
                <option value="Completed">Completed</option>
                <option value="Blocked">Blocked</option>
                <option value="OVERDUE">Overdue</option>
              </select>
            </label>

            <label className="space-y-1 text-[11px] font-semibold text-slate-600">
              Priority
              <select
                value={priorityFilter}
                onChange={(event) => setPriorityFilter(event.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-normal text-slate-700"
              >
                <option value="ALL">All priorities</option>
                {TASK_FILTER_PRIORITIES.map((priority) => <option key={priority} value={priority}>{priority}</option>)}
              </select>
            </label>

            {canManageTasks && (
              <label className="space-y-1 text-[11px] font-semibold text-slate-600">
                Employee
                <select
                  value={assigneeFilter}
                  onChange={(event) => setAssigneeFilter(event.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-normal text-slate-700"
                >
                  <option value="ALL">All employees</option>
                  {employeeFilterOptions.map((employee) => (
                    <option key={employee.id} value={employee.id}>{employee.full_name}</option>
                  ))}
                </select>
              </label>
            )}

            <label className="space-y-1 text-[11px] font-semibold text-slate-600">
              Due from
              <input
                type="date"
                value={dueFromFilter}
                onChange={(event) => setDueFromFilter(event.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-normal text-slate-700"
              />
            </label>
            <label className="space-y-1 text-[11px] font-semibold text-slate-600">
              Due through
              <input
                type="date"
                value={dueToFilter}
                onChange={(event) => setDueToFilter(event.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-normal text-slate-700"
              />
            </label>

            <label className="space-y-1 text-[11px] font-semibold text-slate-600">
              Search
              <span className="relative block">
                <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                <input
                  type="search"
                  value={taskSearch}
                  onChange={(event) => setTaskSearch(event.target.value)}
                  placeholder="Task, employee or branch"
                  className="w-full rounded-lg border border-slate-300 bg-white py-2 pl-9 pr-3 text-xs font-normal text-slate-700"
                />
              </span>
            </label>

            <label className="space-y-1 text-[11px] font-semibold text-slate-600">
              Sort by
              <span className="relative block">
                <ArrowUpDown className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                <select
                  value={taskSort}
                  onChange={(event) => setTaskSort(event.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white py-2 pl-9 pr-3 text-xs font-normal text-slate-700"
                >
                  {!isStaff && <option value="branch">Branch</option>}
                  <option value="due">Due date</option>
                  <option value="priority">Priority</option>
                </select>
              </span>
            </label>

            <div className="flex items-end">
              <Button type="button" variant="ghost" size="sm" onClick={clearTaskFilters}>
                Clear filters
              </Button>
            </div>
          </div>

          {loadingTasks || lookupsLoading ? (
            <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
              Loading authorized tasks...
            </div>
          ) : taskDataSource === 'unavailable' ? (
            <div className="rounded-xl border border-slate-200 bg-white p-10 text-center">
              <AlertCircle className="mx-auto mb-3 h-9 w-9 text-amber-500" />
              <h3 className="text-sm font-semibold text-slate-800">Task data is unavailable</h3>
              <p className="mt-1 text-xs text-slate-500">The API error is shown above. No sample tasks have been substituted.</p>
            </div>
          ) : displayedTasks.length === 0 ? (
            <div className="rounded-xl border border-slate-200 bg-white p-10 text-center">
              <CheckCircle2 className="mx-auto mb-3 h-9 w-9 text-slate-400" />
              <h3 className="text-base font-semibold text-slate-800">No tasks match these filters</h3>
              <p className="mx-auto mt-1 max-w-2xl text-xs text-slate-500">
                {assignmentFilter === 'UNASSIGNED'
                  ? 'The current database requires an assignee, so unassigned task records cannot currently be created.'
                  : 'Adjust or clear the filters to see other tasks within your authorized scope.'}
              </p>
            </div>
          ) : (
            <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
              <table className="w-full min-w-[880px] text-left text-xs">
                <thead className="border-b border-slate-200 bg-slate-50 text-[10px] uppercase tracking-wider text-slate-500">
                  <tr>
                    <th className="px-4 py-3 font-semibold">Task</th>
                    {!isStaff && <th className="px-4 py-3 font-semibold">Assignment</th>}
                    <th className="px-4 py-3 font-semibold">Branch</th>
                    <th className="px-4 py-3 font-semibold">Priority</th>
                    <th className="px-4 py-3 font-semibold">Due date</th>
                    <th className="px-4 py-3 font-semibold">Status</th>
                    <th className="px-4 py-3 text-right font-semibold">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {displayedTasks.map((task) => {
                    const status = displayTaskStatus(task.status);
                    const statusKey = normalizeTaskStatus(task.status);
                    const assigneeName = isStaff ? 'You' : task.assignee_name || 'Unassigned';
                    const statusVariant = statusKey === 'completed'
                      ? 'success'
                      : statusKey === 'in progress'
                      ? 'info'
                      : statusKey === 'blocked'
                      ? 'danger'
                      : 'warning';
                    const isUpdating = updatingTaskIds.has(task.task_id);
                    return (
                      <tr key={task.task_id} className="align-top transition-colors hover:bg-slate-50/70">
                        <td className="max-w-sm px-4 py-3">
                          <p className="font-semibold text-slate-900">{task.title}</p>
                          <p className="mt-1 line-clamp-2 text-[11px] leading-relaxed text-slate-500">{task.description || 'No description'}</p>
                          <span className="mt-1 block text-[10px] text-slate-400">Task #{task.task_id}</span>
                        </td>
                        {!isStaff && (
                          <td className="px-4 py-3">
                            <div className="flex flex-col items-start gap-1">
                              <Badge variant={isTaskAssigned(task) ? 'primary' : 'default'} size="sm">
                                {isTaskAssigned(task) ? 'Assigned' : 'Unassigned'}
                              </Badge>
                              <span className="text-slate-600">{assigneeName}</span>
                            </div>
                          </td>
                        )}
                        <td className="px-4 py-3 text-slate-600">{task.branch_name || scopeLabel}</td>
                        <td className="px-4 py-3">
                          <Badge
                            variant={String(task.priority).toLowerCase() === 'critical' ? 'danger' : String(task.priority).toLowerCase() === 'high' ? 'warning' : 'default'}
                            size="sm"
                          >
                            {task.priority || 'Medium'}
                          </Badge>
                        </td>
                        <td className="px-4 py-3 whitespace-nowrap">
                          <span className={isTaskOverdue(task) ? 'font-semibold text-rose-700' : 'text-slate-600'}>
                            {task.due_date || 'Not set'}
                          </span>
                          {isTaskOverdue(task) && <span className="mt-1 block"><Badge variant="danger" size="sm">Overdue</Badge></span>}
                        </td>
                        <td className="px-4 py-3"><Badge variant={statusVariant} size="sm">{status}</Badge></td>
                        <td className="px-4 py-3">
                          <div className="flex justify-end gap-2">
                            {canManageTasks && (
                              <Button
                                type="button"
                                variant="secondary"
                                size="sm"
                                onClick={() => openReassignModal(task)}
                                disabled={isUpdating || employees.length === 0 || taskDataSource !== 'live'}
                              >
                                {isTaskAssigned(task) ? 'Reassign' : 'Assign'}
                              </Button>
                            )}
                            <Button
                              type="button"
                              variant={statusKey === 'completed' ? 'secondary' : 'primary'}
                              size="sm"
                              icon={CheckCircle2}
                              onClick={() => handleTaskStatusUpdate(task)}
                              loading={isUpdating}
                              disabled={taskDataSource !== 'live'}
                            >
                              {statusKey === 'completed' ? 'Reopen' : 'Complete'}
                            </Button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}

          <Modal
            isOpen={isTaskModalOpen}
            onClose={() => setIsTaskModalOpen(false)}
            title="Add Task"
            subtitle="Create a task that will be saved to the authorized branch and assigned employee."
            maxWidth="max-w-2xl"
            footer={
              <>
                <Button type="button" variant="secondary" size="sm" onClick={() => setIsTaskModalOpen(false)}>
                  Cancel
                </Button>
                <Button
                  type="submit"
                  form="workforce-create-task-form"
                  size="sm"
                  loading={isSavingTask}
                  disabled={!formEmployees.length || taskDataSource !== 'live'}
                >
                  Save Task
                </Button>
              </>
            }
          >
            <form id="workforce-create-task-form" onSubmit={handleCreateTask} className="space-y-4">
              {taskFormError && <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">{taskFormError}</p>}
              <div>
                <label htmlFor="workforce-task-title" className="mb-1 block text-xs font-semibold text-slate-700">Task title *</label>
                <input
                  id="workforce-task-title"
                  required
                  minLength={3}
                  maxLength={150}
                  value={taskForm.title}
                  onChange={(event) => setTaskForm((form) => ({ ...form, title: event.target.value }))}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-teal-500"
                />
              </div>
              <div>
                <label htmlFor="workforce-task-description" className="mb-1 block text-xs font-semibold text-slate-700">Description</label>
                <textarea
                  id="workforce-task-description"
                  rows={3}
                  maxLength={1000}
                  value={taskForm.description}
                  onChange={(event) => setTaskForm((form) => ({ ...form, description: event.target.value }))}
                  className="w-full resize-y rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-teal-500"
                />
              </div>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div>
                  <label htmlFor="workforce-task-category" className="mb-1 block text-xs font-semibold text-slate-700">Category</label>
                  <select id="workforce-task-category" disabled className="w-full rounded-lg border border-slate-300 bg-slate-100 px-3 py-2 text-sm text-slate-500">
                    <option>Not supported by current task API</option>
                  </select>
                </div>
                <div>
                  <label htmlFor="workforce-task-priority" className="mb-1 block text-xs font-semibold text-slate-700">Priority *</label>
                  <select
                    id="workforce-task-priority"
                    value={taskForm.priority}
                    onChange={(event) => setTaskForm((form) => ({ ...form, priority: event.target.value }))}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700"
                  >
                    {TASK_PRIORITIES.map((priority) => <option key={priority} value={priority}>{priority}</option>)}
                  </select>
                </div>
              </div>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div>
                  <label htmlFor="workforce-task-branch" className="mb-1 block text-xs font-semibold text-slate-700">Branch *</label>
                  {isBranchManager ? (
                    <input
                      id="workforce-task-branch"
                      value={branches.find((branch) => String(branch.branch_id) === String(user?.branchId))?.branch_name || user?.branchName || ''}
                      disabled
                      className="w-full rounded-lg border border-slate-300 bg-slate-100 px-3 py-2 text-sm text-slate-600"
                    />
                  ) : (
                    <select
                      id="workforce-task-branch"
                      required
                      value={taskForm.branchId}
                      onChange={(event) => setTaskForm((form) => ({ ...form, branchId: event.target.value, assignedTo: '' }))}
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700"
                    >
                      <option value="">Select an authorized branch</option>
                      {branchOptions.map((branch) => (
                        <option key={branch.branch_id} value={branch.branch_id}>{branch.branch_name}</option>
                      ))}
                    </select>
                  )}
                </div>
                <div>
                  <label htmlFor="workforce-task-assignee" className="mb-1 block text-xs font-semibold text-slate-700">Assigned employee *</label>
                  <select
                    id="workforce-task-assignee"
                    required
                    value={taskForm.assignedTo}
                    onChange={(event) => setTaskForm((form) => ({ ...form, assignedTo: event.target.value }))}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700"
                  >
                    <option value="">Select a staff member</option>
                    {formEmployees.map((employee) => (
                      <option key={employee.id} value={employee.id}>{employee.full_name}{employee.title ? ` — ${employee.title}` : ''}</option>
                    ))}
                  </select>
                </div>
              </div>
              {!formEmployees.length && <p className="text-xs text-amber-700">No active Staff accounts are available in this branch.</p>}
              <div>
                <label htmlFor="workforce-task-due-date" className="mb-1 block text-xs font-semibold text-slate-700">Due date *</label>
                <input
                  id="workforce-task-due-date"
                  type="date"
                  required
                  value={taskForm.dueDate}
                  onChange={(event) => setTaskForm((form) => ({ ...form, dueDate: event.target.value }))}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-700"
                />
              </div>
              <p className="rounded-lg border border-sky-200 bg-sky-50 px-3 py-2 text-xs text-sky-800">
                Current database/API requires an assignee and due date. Unassigned tasks and claiming are not available.
              </p>
            </form>
          </Modal>

          <Modal
            isOpen={isReassignModalOpen}
            onClose={() => setIsReassignModalOpen(false)}
            title={selectedTask && isTaskAssigned(selectedTask) ? 'Reassign Task' : 'Assign Task'}
            subtitle={selectedTask?.title}
            footer={
              <>
                <Button type="button" variant="secondary" size="sm" onClick={() => setIsReassignModalOpen(false)}>
                  Cancel
                </Button>
                <Button
                  type="submit"
                  form="workforce-reassign-task-form"
                  size="sm"
                  loading={isSavingReassignment}
                  disabled={!reassignEmployees.length}
                >
                  Save Assignment
                </Button>
              </>
            }
          >
            <form id="workforce-reassign-task-form" onSubmit={handleReassignTask} className="space-y-4">
              {reassignError && <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">{reassignError}</p>}
              <label htmlFor="workforce-reassign-employee" className="block text-xs font-semibold text-slate-700">Employee in this branch *</label>
              <select
                id="workforce-reassign-employee"
                required
                value={reassignEmployeeId}
                onChange={(event) => setReassignEmployeeId(event.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700"
              >
                <option value="">Select an active staff member</option>
                {reassignEmployees.map((employee) => (
                  <option key={employee.id} value={employee.id}>{employee.full_name}</option>
                ))}
              </select>
              {!reassignEmployees.length && <p role="alert" className="text-xs text-amber-700">No active Staff accounts are available in this branch.</p>}
            </form>
          </Modal>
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
