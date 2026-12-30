import React, { useState, useEffect, useCallback, useRef, useMemo } from 'react';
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
  ArrowUpDown,
  Play,
  FileText,
  BellRing,
  LogIn,
  LogOut,
  Send,
  Sparkles,
  ClipboardCheck,
  Download
} from 'lucide-react';
import {
  Bar,
  BarChart,
  Area,
  AreaChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Legend,
  Label,
  LabelList,
  Line,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis
} from 'recharts';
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
import { GuidedTour } from '../../components/common/GuidedTour';
import { ConfirmActionModal } from '../../components/common/ConfirmActionModal';
import { printPdfReport } from '../../utils/pdfReport';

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
const LEAVE_TYPES = ['Casual Leave', 'Sick Leave', 'Earned Leave'];
const ANALYTICS_RANGES = [
  { value: 'all', label: 'All' },
  { value: '7d', label: '7D' },
  { value: '30d', label: '30D' },
  { value: '90d', label: '90D' }
];
const ATTENDANCE_RANGES = [
  { value: 'today', label: 'Today' },
  { value: 'weekly', label: 'Weekly', title: 'Weekly (7D)' },
  { value: 'monthly', label: 'Monthly', title: 'Monthly (30D)' }
];
const TASK_CHART_COLORS = ['#d97706', '#0d9488', '#f97316', '#059669'];
const PRIORITY_CHART_COLORS = {
  Urgent: '#dc2626',
  Critical: '#be123c',
  High: '#ea580c',
  Medium: '#d97706',
  Low: '#0d9488'
};
const normalizeLeaveStatus = (status) => String(status || 'Pending').trim().toLowerCase();

const normalizeRole = (role) => String(role || '').trim().toLowerCase().replace(/[_-]+/g, ' ');

const displayRole = (role) => {
  const normalized = normalizeRole(role);
  if (normalized === 'super admin') return 'Super Admin';
  if (normalized === 'franchise owner') return 'Franchise Owner';
  if (normalized === 'branch manager' || normalized === 'franchise manager') return 'Branch Manager';
  if (normalized === 'staff') return 'Staff';
  return String(role || 'Unknown Role');
};

const getRoleFilterOptions = (records) => {
  const roles = new Map();
  records.forEach((record) => {
    const rawRole = record.role || record.user_role || record.staff_role;
    const key = normalizeRole(rawRole);
    if (key && !roles.has(key)) roles.set(key, displayRole(rawRole));
  });
  return Array.from(roles, ([value, label]) => ({ value, label }))
    .sort((first, second) => first.label.localeCompare(second.label));
};

const compareText = (first, second) =>
  String(first || '').localeCompare(String(second || ''), undefined, { sensitivity: 'base' });

const getAttendanceFilterStatus = (record) => {
  const normalized = normalizeLeaveStatus(record.status);
  if (['checked in', 'checked out', 'recorded', 'present'].includes(normalized)) return 'present';
  return normalized;
};

const leaveStatusVariant = (status) => {
  const normalized = normalizeLeaveStatus(status);
  if (normalized === 'approved') return 'success';
  if (normalized === 'rejected') return 'danger';
  return 'warning';
};

const formatDate = (value) => {
  if (!value) return '—';
  const date = new Date(`${String(value).slice(0, 10)}T00:00:00`);
  return Number.isNaN(date.getTime())
    ? String(value)
    : date.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' });
};

const toLocalDateKey = (date) => [
  date.getFullYear(),
  String(date.getMonth() + 1).padStart(2, '0'),
  String(date.getDate()).padStart(2, '0')
].join('-');

const getLeaveDayCount = (leave) => {
  const storedCount = Number(leave.days_count);
  if (Number.isFinite(storedCount) && storedCount > 0) return storedCount;
  if (!leave.start_date || !leave.end_date) return 0;
  const start = new Date(`${String(leave.start_date).slice(0, 10)}T00:00:00`);
  const end = new Date(`${String(leave.end_date).slice(0, 10)}T00:00:00`);
  if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime()) || end < start) return 0;
  return Math.floor((end - start) / 86400000) + 1;
};

const exportCsv = (filename, headers, rows, metadata) => {
  const escapeCell = (value) => {
    let text = String(value ?? '').trim() ? String(value) : '—';
    if (/^\s*[=+\-@]/.test(text)) text = `'${text}`;
    return `"${text.replace(/"/g, '""')}"`;
  };
  const metadataRows = [
    [metadata.title],
    ['Generated At', metadata.generatedAt],
    ['Exported By', metadata.exportedBy],
    ['Authorized Scope', metadata.scope],
    ['Applied Filters', metadata.filters],
    ['Summary', metadata.summary],
    []
  ];
  const csv = [
    ...metadataRows.map((row) => row.map(escapeCell).join(',')),
    headers.map(escapeCell).join(','),
    ...rows.map((row) => row.map(escapeCell).join(','))
  ].join('\r\n');
  const url = URL.createObjectURL(new Blob([`\uFEFF${csv}`], { type: 'text/csv;charset=utf-8' }));
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  URL.revokeObjectURL(url);
};

const getLocalTimestamp = () => {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')} ${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`;
};

const getLocalDateKey = () => getLocalTimestamp().slice(0, 10);

const getCsvScopeSlug = (scope) => String(scope || 'authorized-scope')
  .toLowerCase()
  .replace(/[^a-z0-9]+/g, '-')
  .replace(/^-|-$/g, '') || 'authorized-scope';

const MANAGER_TOUR_STEPS = (directoryDescription) => [
  { title: 'Workforce Navigation', description: 'Use these role-scoped tabs to switch between Staff Directory, Task Board, Checklists, Attendance & Shifts, and Employee Productivity.', tab: 'current', targetId: 'tour-tabs' },
  { title: 'Staff Directory Tab', description: 'Open the Staff Directory tab to view and manage workforce profiles.', tab: 'directory', targetId: 'tour-tab-directory' },
  { title: 'Directory & Role/Branch Filters', description: directoryDescription, tab: 'directory', targetId: 'tour-staff-section' },
  { title: 'Task Board Tab', description: 'Open the Task Board & Assignments tab to manage work in your authorized scope.', tab: 'tasks', targetId: 'tour-tab-tasks' },
  { title: 'Create Tasks & Deadline Reminders', description: 'Use + Add Task and Send Deadline Reminders; flagged reassignment and blocked-task alerts appear below when review is needed.', tab: 'tasks', targetId: 'tour-task-header' },
  { title: 'Search & Filter Tasks', description: 'Search and filter the task board by branch, assignment, status, priority, employee, or due date.', tab: 'tasks', targetId: 'tour-task-filters' },
  { title: 'Reassignment Requests', description: "Review the staff member's reason and open Reassign Now to assign the task to another employee.", tab: 'tasks', targetId: 'tour-reassignment-section', fallbackTargetId: 'tour-task-table' },
  { title: 'Blocked / Waiting Tasks', description: 'Review the blocker, then reassign the task or view it and unblock it.', tab: 'tasks', targetId: 'tour-blocked-section', fallbackTargetId: 'tour-task-table' },
  { title: 'Task Table', description: 'Review task owners, branches, priorities, due dates, statuses, and available task actions.', tab: 'tasks', targetId: 'tour-task-table' },
  { title: 'Attendance & Shifts Tab', description: 'Open Attendance & Shifts to record punches, review history, and manage leave.', tab: 'attendance', targetId: 'tour-tab-attendance' },
  { title: 'Daily Attendance Punch', description: 'Record your own daily check-in and check-out.', tab: 'attendance', targetId: 'tour-attendance-punch' },
  { title: 'Attendance History (Today/Weekly/Monthly)', description: 'Review attendance records and switch between Today, Weekly, and Monthly history.', tab: 'attendance', targetId: 'tour-attendance-records' },
  { title: 'Leave Management Reviews', description: 'Review scoped leave requests and approve or reject them with reviewer notes.', tab: 'attendance', targetId: 'tour-leave-section' },
  { title: 'Checklist Runs', description: 'Open Checklists to launch a branch preset and expand each run to review tracked evidence.', tab: 'checklists', targetId: 'tour-tab-checklists' },
  { title: 'Employee Productivity Tab', description: 'Open Employee Productivity to compare workload, risk, and branch performance.', tab: 'productivity', targetId: 'tour-tab-productivity' },
  { title: 'Role-Scoped Analytics Filters & KPIs', description: 'Choose a date range and scope-specific filters to update the productivity metrics.', tab: 'productivity', targetId: 'tour-analytics-filters' },
  { title: 'Interactive Recharts Analytics', description: 'Explore task status, workload, priority, leave, and branch or trend charts.', tab: 'productivity', targetId: 'tour-analytics-charts' },
  { title: 'AI Workforce & Understaffing Analyst', description: 'Ask the AI Workforce Analyst about workload and understaffing risks in your authorized scope.', tab: 'productivity', targetId: 'tour-ai-analyst' }
];

const WORKFORCE_TOUR_STEPS = {
  'Super Admin': MANAGER_TOUR_STEPS('View workforce profiles and task performance across global branches.'),
  'Franchise Owner': MANAGER_TOUR_STEPS('View and manage staff profiles, designations, and active status across your franchise branches.'),
  'Branch Manager': MANAGER_TOUR_STEPS('View your branch staff, manage their designations, and review active status.'),
  Staff: [
    { title: 'Workforce Navigation', description: 'Use these tabs to switch between Branch Task Board, Attendance & Shifts, My Personal Tasks, and My Productivity.', tab: 'current', targetId: 'tour-tabs' },
    { title: 'Task Board Tab', description: 'Open the branch-wide Task Board & Assignments tab.', tab: 'tasks', targetId: 'tour-tab-tasks' },
    { title: 'Branch Task Board & Claiming', description: 'See who owns each branch task and click Claim Task on open unassigned tasks.', tab: 'tasks', targetId: 'tour-task-table' },
    { title: 'Attendance & Shifts Tab', description: 'Open Attendance & Shifts to record your punches and review history and leave.', tab: 'attendance', targetId: 'tour-tab-attendance' },
    { title: 'Daily Attendance Punch', description: 'Record your shift Punch In/Out for today.', tab: 'attendance', targetId: 'tour-attendance-punch' },
    { title: 'Attendance History (Today/Weekly/Monthly)', description: 'Review your attendance records and toggle between Today, Weekly, and Monthly history.', tab: 'attendance', targetId: 'tour-attendance-records' },
    { title: 'Apply & Track Leave Requests', description: 'Submit a leave request and track dates, day count, approval status, and reviewer notes.', tab: 'attendance', targetId: 'tour-leave-section' },
    { title: 'My Personal Tasks Tab', description: 'Open My Personal Tasks to focus on work assigned specifically to you.', tab: 'personal', targetId: 'tour-tab-personal' },
    { title: 'My Personal Tasks', description: 'Start, pause or block with a reason, complete, or request reassignment from your manager.', tab: 'personal', targetId: 'tour-task-table' },
    { title: 'My Productivity Tab', description: 'Open your personal productivity view.', tab: 'staff_productivity', targetId: 'tour-tab-staff_productivity' },
    { title: 'My Productivity KPIs', description: 'Track your personal task completion and attendance metrics for the selected filters.', tab: 'staff_productivity', targetId: 'tour-staff-kpis' },
    { title: 'My Personal Charts', description: 'Explore your task status, priority, and daily task and attendance activity charts.', tab: 'staff_productivity', targetId: 'tour-staff-analytics' }
  ]
};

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
  const [staffTaskViewFilter, setStaffTaskViewFilter] = useState('ALL');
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
  const [claimingTaskIds, setClaimingTaskIds] = useState(new Set());
  const [blockingTask, setBlockingTask] = useState(null);
  const [blockReason, setBlockReason] = useState('');
  const [blockTaskError, setBlockTaskError] = useState('');
  const [requestingReassignmentTask, setRequestingReassignmentTask] = useState(null);
  const [reassignmentReason, setReassignmentReason] = useState('');
  const [reassignmentError, setReassignmentError] = useState('');
  const [isRequestingReassignment, setIsRequestingReassignment] = useState(false);
  const [taskFormError, setTaskFormError] = useState('');
  const [taskForm, setTaskForm] = useState({
    title: '',
    description: '',
    branchId: '',
    assignedTo: '',
    priority: 'Medium',
    dueDate: ''
  });
  const [leaves, setLeaves] = useState([]);
  const [loadingLeaves, setLoadingLeaves] = useState(false);
  const [leaveError, setLeaveError] = useState('');
  const [leaveNotice, setLeaveNotice] = useState('');
  const [leaveStatusFilter, setLeaveStatusFilter] = useState('All');
  const [leaveBranchFilter, setLeaveBranchFilter] = useState('ALL');
  const [leaveRoleFilter, setLeaveRoleFilter] = useState('ALL');
  const [leaveSearch, setLeaveSearch] = useState('');
  const [leaveFromDate, setLeaveFromDate] = useState('');
  const [leaveToDate, setLeaveToDate] = useState('');
  const [leaveSort, setLeaveSort] = useState('newest');
  const [isLeaveModalOpen, setIsLeaveModalOpen] = useState(false);
  const [isSavingLeave, setIsSavingLeave] = useState(false);
  const [leaveFormError, setLeaveFormError] = useState('');
  const [leaveForm, setLeaveForm] = useState({
    leaveType: LEAVE_TYPES[0],
    startDate: '',
    endDate: '',
    reason: ''
  });
  const [reviewNotes, setReviewNotes] = useState({});
  const [reviewingLeaveId, setReviewingLeaveId] = useState(null);
  const [pendingConfirmation, setPendingConfirmation] = useState(null);
  const [completionOutcomeNotes, setCompletionOutcomeNotes] = useState('');
  const [taskTimeline, setTaskTimeline] = useState(null);
  const [taskTimelineError, setTaskTimelineError] = useState('');
  const [checklistTemplates, setChecklistTemplates] = useState([]);
  const [checklistRuns, setChecklistRuns] = useState([]);
  const [checklistTemplateKey, setChecklistTemplateKey] = useState('new_staff_onboarding');
  const [checklistTaskTitles, setChecklistTaskTitles] = useState([]);
  const [checklistBranchId, setChecklistBranchId] = useState(
    isBranchManager && user?.branchId != null ? String(user.branchId) : ''
  );
  const [checklistLoading, setChecklistLoading] = useState(false);
  const [checklistError, setChecklistError] = useState('');
  const [checklistNotice, setChecklistNotice] = useState('');
  const [evidenceDrafts, setEvidenceDrafts] = useState({});
  const [savingEvidenceTaskId, setSavingEvidenceTaskId] = useState(null);
  const [attendanceRecords, setAttendanceRecords] = useState([]);
  const [attendanceDate, setAttendanceDate] = useState('');
  const [attendanceRangeMode, setAttendanceRangeMode] = useState('today');
  const [attendanceBranchFilter, setAttendanceBranchFilter] = useState('ALL');
  const [attendanceRoleFilter, setAttendanceRoleFilter] = useState('ALL');
  const [attendanceStatusFilter, setAttendanceStatusFilter] = useState('ALL');
  const [attendanceSearch, setAttendanceSearch] = useState('');
  const [attendanceSort, setAttendanceSort] = useState('date_desc');
  const [loadingAttendance, setLoadingAttendance] = useState(false);
  const [attendanceError, setAttendanceError] = useState('');
  const [attendanceNotice, setAttendanceNotice] = useState('');
  const [attendanceStatusDrafts, setAttendanceStatusDrafts] = useState({});
  const [updatingAttendanceIds, setUpdatingAttendanceIds] = useState(new Set());
  const [punchLoading, setPunchLoading] = useState(false);
  const [punchError, setPunchError] = useState('');
  const [punchNotice, setPunchNotice] = useState('');
  const [remindersLoading, setRemindersLoading] = useState(false);
  const [analysisQuestion, setAnalysisQuestion] = useState('');
  const [analysisLoading, setAnalysisLoading] = useState(false);
  const [analysisError, setAnalysisError] = useState('');
  const [analysisResult, setAnalysisResult] = useState(null);
  const [analysisBranchId, setAnalysisBranchId] = useState(
    isBranchManager && user?.branchId != null ? String(user.branchId) : 'ALL'
  );
  const [analysisSnapshotExpanded, setAnalysisSnapshotExpanded] = useState(false);
  const [analyticsRange, setAnalyticsRange] = useState('all');
  const [analyticsPriorityFilter, setAnalyticsPriorityFilter] = useState('ALL');
  const [analyticsFranchiseFilter, setAnalyticsFranchiseFilter] = useState('ALL');
  const [analyticsBranchFilter, setAnalyticsBranchFilter] = useState('ALL');
  const [analyticsEmployeeFilter, setAnalyticsEmployeeFilter] = useState('ALL');
  const [tourReplayKey, setTourReplayKey] = useState(0);
  const lookupSequence = useRef(0);
  const taskLoadSequence = useRef(0);
  const leaveLoadSequence = useRef(0);
  const attendanceLoadSequence = useRef(0);
  const tourRole = role === 'Franchise Manager' ? 'Branch Manager' : role;
  const tourSteps = WORKFORCE_TOUR_STEPS[tourRole] || [];
  const requestLeaveReview = (leave, decision) => {
    setPendingConfirmation({ type: 'leave', leave, decision });
  };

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
      const analyticsView = activeTab === 'productivity';
      if (isStaff) params.scope = activeTab === 'tasks' ? 'branch' : 'personal';
      if (isSuperAdmin) {
        if (analyticsView) {
          if (selectedBranch && selectedBranch !== 'All Branches') {
            const selected = branches.find(
              (branch) => branch.branch_name?.trim().toLowerCase() === selectedBranch.trim().toLowerCase()
            );
            if (!selected) throw new Error(`Could not resolve the selected branch "${selectedBranch}".`);
            params.requested_branch_id = Number(selected.branch_id);
          }
        } else {
          if (branchFilter !== 'ALL') params.requested_branch_id = Number(branchFilter);
          if (franchiseFilter !== 'ALL') params.requested_franchise_id = Number(franchiseFilter);
          if (selectedBranch && selectedBranch !== 'All Branches' && branchFilter === 'ALL') {
            throw new Error(`Could not resolve the selected branch "${selectedBranch}".`);
          }
        }
      } else if (isFranchiseOwner) {
        if (!user?.franchiseId) throw new Error('Your account is missing its franchise scope.');
        params.requested_franchise_id = user.franchiseId;
        if (!analyticsView && branchFilter !== 'ALL') params.requested_branch_id = Number(branchFilter);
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
        if (activeTab === 'tasks') {
          scopedTasks = scopedTasks.filter((task) => String(task.branch_id) === String(user.branchId));
        } else {
          scopedTasks = scopedTasks.filter((task) => String(task.assigned_to) === String(currentUserId));
        }
      } else if (isFranchiseOwner) {
        scopedTasks = scopedTasks.filter((task) =>
          String(task.franchise_id) === String(user.franchiseId)
          && (analyticsView || branchFilter === 'ALL' || String(task.branch_id) === branchFilter)
        );
      } else if (isBranchManager) {
        scopedTasks = scopedTasks.filter((task) => String(task.branch_id) === String(user.branchId));
      } else {
        if (analyticsView) {
          if (selectedBranch && selectedBranch !== 'All Branches') {
            const selected = branches.find(
              (branch) => branch.branch_name?.trim().toLowerCase() === selectedBranch.trim().toLowerCase()
            );
            if (!selected) throw new Error(`Could not resolve the selected branch "${selectedBranch}".`);
            scopedTasks = scopedTasks.filter((task) => String(task.branch_id) === String(selected.branch_id));
          }
        } else {
          scopedTasks = scopedTasks.filter((task) =>
            (branchFilter === 'ALL' || String(task.branch_id) === branchFilter)
            && (franchiseFilter === 'ALL' || String(task.franchise_id) === franchiseFilter)
          );
        }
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
    branches,
    activeTab,
    lookupsLoading,
    selectedBranch,
    user?.branchId,
    user?.franchiseId,
    user?.id,
    user?.userId
  ]);

  const loadLeaves = useCallback(async () => {
    const requestSequence = ++leaveLoadSequence.current;
    setLoadingLeaves(true);
    setLeaveError('');
    try {
      const response = await api.get('/workforce/leaves');
      if (!Array.isArray(response.data?.leaves)) {
        throw new Error('The leave service returned an unexpected response.');
      }

      const currentUserId = user?.id ?? user?.userId;
      let scopedLeaves = response.data.leaves;
      if (isStaff) {
        scopedLeaves = scopedLeaves.filter((leave) => String(leave.user_id) === String(currentUserId));
      } else if (isFranchiseOwner) {
        scopedLeaves = scopedLeaves.filter((leave) => String(leave.franchise_id) === String(user?.franchiseId));
      } else if (isBranchManager) {
        scopedLeaves = scopedLeaves.filter((leave) => String(leave.branch_id) === String(user?.branchId));
      } else if (isSuperAdmin && selectedBranch && selectedBranch !== 'All Branches') {
        const selected = branches.find(
          (branch) => branch.branch_name?.trim().toLowerCase() === selectedBranch.trim().toLowerCase()
        );
        if (!selected) throw new Error(`Could not resolve the selected branch "${selectedBranch}".`);
        scopedLeaves = scopedLeaves.filter((leave) => String(leave.branch_id) === String(selected.branch_id));
      }

      if (requestSequence === leaveLoadSequence.current) setLeaves(scopedLeaves);
      return true;
    } catch (error) {
      if (requestSequence === leaveLoadSequence.current) {
        setLeaves([]);
        setLeaveError(getApiErrorMessage(error, 'Could not load leave requests.'));
      }
      return false;
    } finally {
      if (requestSequence === leaveLoadSequence.current) setLoadingLeaves(false);
    }
  }, [
    branches,
    isBranchManager,
    isFranchiseOwner,
    isStaff,
    isSuperAdmin,
    selectedBranch,
    user?.branchId,
    user?.franchiseId,
    user?.id,
    user?.userId
  ]);

  const loadAttendance = useCallback(async (requestedRange = attendanceRangeMode) => {
    const requestSequence = ++attendanceLoadSequence.current;
    setLoadingAttendance(true);
    setAttendanceError('');
    try {
      const response = await api.get('/workforce/attendance', {
        params: { range_mode: requestedRange }
      });
      if (!Array.isArray(response.data?.attendance)) {
        throw new Error('The attendance service returned an unexpected response.');
      }

      const currentUserId = user?.id ?? user?.userId;
      let scopedAttendance = response.data.attendance;
      if (isStaff) {
        scopedAttendance = scopedAttendance.filter((record) => String(record.user_id) === String(currentUserId));
      } else if (isFranchiseOwner) {
        scopedAttendance = scopedAttendance.filter((record) => String(record.franchise_id) === String(user?.franchiseId));
      } else if (isBranchManager) {
        scopedAttendance = scopedAttendance.filter((record) => String(record.branch_id) === String(user?.branchId));
      } else if (isSuperAdmin && selectedBranch && selectedBranch !== 'All Branches') {
        const selected = branches.find(
          (branch) => branch.branch_name?.trim().toLowerCase() === selectedBranch.trim().toLowerCase()
        );
        if (!selected) throw new Error(`Could not resolve the selected branch "${selectedBranch}".`);
        scopedAttendance = scopedAttendance.filter(
          (record) => String(record.branch_id) === String(selected.branch_id)
        );
      }

      if (requestSequence === attendanceLoadSequence.current) {
        setAttendanceRecords(scopedAttendance);
        setAttendanceDate(response.data.date || '');
      }
      return true;
    } catch (error) {
      if (requestSequence === attendanceLoadSequence.current) {
        setAttendanceRecords([]);
        setAttendanceError(getApiErrorMessage(error, 'Could not load attendance records.'));
      }
      return false;
    } finally {
      if (requestSequence === attendanceLoadSequence.current) setLoadingAttendance(false);
    }
  }, [
    branches,
    isBranchManager,
    isFranchiseOwner,
    isStaff,
    isSuperAdmin,
    attendanceRangeMode,
    selectedBranch,
    user?.branchId,
    user?.franchiseId,
    user?.id,
    user?.userId
  ]);

  const loadChecklistData = useCallback(async () => {
    if (isStaff) return false;
    setChecklistLoading(true);
    setChecklistError('');
    try {
      const branchId = isBranchManager
        ? user?.branchId
        : branchFilter !== 'ALL'
        ? branchFilter
        : null;
      const [templateResponse, runResponse] = await Promise.all([
        api.get('/workforce/checklists/templates'),
        api.get('/workforce/checklists/runs', { params: branchId ? { branch_id: branchId } : {} })
      ]);
      if (!Array.isArray(templateResponse.data?.templates) || !Array.isArray(runResponse.data?.runs)) {
        throw new Error('The checklist service returned an unexpected response.');
      }
      setChecklistTemplates(templateResponse.data.templates);
      setChecklistRuns(runResponse.data.runs);
      if (!checklistBranchId && branchId) setChecklistBranchId(String(branchId));
      return true;
    } catch (error) {
      setChecklistTemplates([]);
      setChecklistRuns([]);
      setChecklistError(getApiErrorMessage(error, 'Could not load checklists.'));
      return false;
    } finally {
      setChecklistLoading(false);
    }
  }, [branchFilter, checklistBranchId, isBranchManager, isStaff, user?.branchId]);

  useEffect(() => {
    if (activeTab === 'checklists' && !isStaff) loadChecklistData();
  }, [activeTab, isStaff, loadChecklistData]);

  useEffect(() => {
    const selectedTemplate = checklistTemplates.find(
      (template) => template.template_key === checklistTemplateKey
    );
    setChecklistTaskTitles(selectedTemplate ? [...selectedTemplate.tasks] : []);
  }, [checklistTemplateKey, checklistTemplates]);

  useEffect(() => {
    if (activeTab === 'attendance') {
      loadLeaves();
      loadAttendance(attendanceRangeMode);
    } else if (activeTab === 'productivity') {
      loadLeaves();
      loadAttendance('monthly');
    } else if (activeTab === 'staff_productivity') {
      loadAttendance('monthly');
    }
  }, [activeTab, attendanceRangeMode, loadAttendance, loadLeaves]);

  useEffect(() => {
    if (!lookupsLoading) loadTasks();
  }, [loadTasks, lookupsLoading]);

  useEffect(() => {
    if (
      isStaff
      && (
        activeTab === 'directory'
        || activeTab === 'productivity'
        || activeTab === 'checklists'
        || currentTab === 'directory'
        || currentTab === 'productivity'
        || currentTab === 'checklists'
      )
    ) {
      if (activeTab !== 'personal') setActiveTab('personal');
      if (currentTab !== 'personal') setSearchParams({ tab: 'personal' });
    } else if (!isStaff && (activeTab === 'personal' || activeTab === 'staff_productivity')) {
      setActiveTab('directory');
      setSearchParams({ tab: 'directory' });
    }
  }, [activeTab, currentTab, isStaff, setSearchParams]);

  const handleTabChange = useCallback((tab) => {
    const activeTabValue = tab === 'staff' ? 'directory' : tab;
    setActiveTab(activeTabValue);
    setSearchParams({ tab: activeTabValue });
  }, [setSearchParams]);

  const handleLeaveSubmit = async (event) => {
    event.preventDefault();
    setLeaveFormError('');
    setLeaveNotice('');
    if (!leaveForm.startDate || !leaveForm.endDate) {
      setLeaveFormError('Choose both a start date and an end date.');
      return;
    }
    if (leaveForm.endDate < leaveForm.startDate) {
      setLeaveFormError('The end date cannot be earlier than the start date.');
      return;
    }
    if (leaveForm.reason.trim().length < 3) {
      setLeaveFormError('Please enter a reason with at least 3 characters.');
      return;
    }

    setIsSavingLeave(true);
    try {
      await api.post('/workforce/leaves', {
        leave_type: leaveForm.leaveType,
        start_date: leaveForm.startDate,
        end_date: leaveForm.endDate,
        reason: leaveForm.reason.trim()
      });
      setIsLeaveModalOpen(false);
      setLeaveForm({ leaveType: LEAVE_TYPES[0], startDate: '', endDate: '', reason: '' });
      const refreshed = await loadLeaves();
      setLeaveNotice(refreshed
        ? 'Your leave request was submitted.'
        : 'Your leave request was submitted, but the history could not be refreshed.');
    } catch (error) {
      setLeaveFormError(getApiErrorMessage(error, 'Could not submit your leave request.'));
    } finally {
      setIsSavingLeave(false);
    }
  };

  const handleLeaveReview = async (leave, decision) => {
    setReviewingLeaveId(leave.leave_id);
    setLeaveError('');
    setLeaveNotice('');
    try {
      await api.put(`/workforce/leaves/${leave.leave_id}/review`, {
        decision,
        review_note: reviewNotes[leave.leave_id] || ''
      });
      const refreshed = await loadLeaves();
      setLeaveNotice(refreshed
        ? `Leave request ${decision.toLowerCase()}.`
        : `Leave request ${decision.toLowerCase()}, but the list could not be refreshed.`);
    } catch (error) {
      setLeaveError(getApiErrorMessage(error, `Could not ${decision.toLowerCase()} this leave request.`));
    } finally {
      setReviewingLeaveId(null);
    }
  };

  const startTour = () => {
    setTourReplayKey((key) => key + 1);
  };

  const currentUserId = user?.id ?? user?.userId;
  const todayKey = toLocalDateKey(new Date());
  const todayAttendanceRecord = currentUserId == null
    ? null
    : attendanceRecords.find((record) =>
      String(record.user_id) === String(currentUserId)
      && String(record.work_date || '').slice(0, 10) === todayKey
    ) || (isStaff
      ? attendanceRecords.find((record) => String(record.work_date || '').slice(0, 10) === todayKey)
      : null);
  const ownPunchInRecorded = Boolean(todayAttendanceRecord?.punch_in);
  const ownPunchOutRecorded = Boolean(todayAttendanceRecord?.punch_out);
  const personalTasks = currentUserId == null
    ? []
    : tasks.filter((task) => String(task.assigned_to) === String(currentUserId));
  const tasksForRole = isStaff
    ? activeTab === 'tasks'
      ? tasks
      : personalTasks
    : tasks;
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
  const attendanceBranchOptions = branches.filter((branch) => {
    if (isFranchiseOwner) return String(branch.franchise_id) === String(user?.franchiseId);
    if (isBranchManager) return String(branch.branch_id) === String(user?.branchId);
    if (isSuperAdmin && selectedBranch && selectedBranch !== 'All Branches') {
      return branch.branch_name?.trim().toLowerCase() === selectedBranch.trim().toLowerCase();
    }
    return true;
  });
  const employeeFilterOptions = employees.filter((employee) =>
    (branchFilter === 'ALL' || String(employee.branch_id) === branchFilter)
    && (franchiseFilter === 'ALL' || String(employee.franchise_id) === franchiseFilter)
  );
  const analyticsBranchOptions = branches.filter((branch) =>
    isRecordActive(branch)
    && (
      (isSuperAdmin && (
        analyticsFranchiseFilter === 'ALL'
        || String(branch.franchise_id) === analyticsFranchiseFilter
      ))
      || (isFranchiseOwner && String(branch.franchise_id) === String(user?.franchiseId))
    )
  );
  const analyticsEmployeeOptions = employees.filter((employee) =>
    isRecordActive(employee)
    && (
      !isBranchManager
      || String(employee.branch_id) === String(user?.branchId)
    )
    && (
      !isSuperAdmin
      || analyticsFranchiseFilter === 'ALL'
      || String(employee.franchise_id) === analyticsFranchiseFilter
    )
    && (
      analyticsBranchFilter === 'ALL'
      || String(employee.branch_id) === analyticsBranchFilter
    )
    && (
      !isBranchManager
      || analyticsEmployeeFilter === 'ALL'
      || String(employee.id) === analyticsEmployeeFilter
    )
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
      || (assignmentFilter === 'UNASSIGNED' && !isTaskAssigned(task))
      || (assignmentFilter === 'REASSIGNMENT_REQUESTED' && Boolean(task.reassignment_requested));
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
      task.branch_name,
      task.reassignment_reason
    ].join(' ').toLowerCase();
    const searchMatches = !taskSearch || searchText.includes(taskSearch.trim().toLowerCase());
    const staffViewMatches = !isStaff
      || staffTaskViewFilter === 'ALL'
      || (staffTaskViewFilter === 'MY_TASKS' && String(task.assigned_to) === String(currentUserId))
      || (staffTaskViewFilter === 'UNASSIGNED' && !isTaskAssigned(task))
      || (staffTaskViewFilter === 'BLOCKED' && status === 'blocked')
      || (staffTaskViewFilter === 'COMPLETED' && status === 'completed');
    return assignmentMatches && statusMatches && priorityMatches && assigneeMatches
      && dueFromMatches && dueToMatches && searchMatches && staffViewMatches;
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
  const pendingReassignmentTasks = canManageTasks
    ? tasksForRole.filter((task) => Boolean(task.reassignment_requested))
    : [];
  const blockedTasks = canManageTasks
    ? tasksForRole.filter((task) => normalizeTaskStatus(task.status) === 'blocked')
    : [];
  const analyticsFiltersActive = analyticsRange !== 'all'
    || analyticsPriorityFilter !== 'ALL'
    || (isSuperAdmin && analyticsFranchiseFilter !== 'ALL')
    || ((isSuperAdmin || isFranchiseOwner) && analyticsBranchFilter !== 'ALL')
    || (isBranchManager && analyticsEmployeeFilter !== 'ALL');

  const completedTasks = tasksForRole.filter((task) => normalizeTaskStatus(task.status) === 'completed');
  const inProgressTasks = tasksForRole.filter((task) => normalizeTaskStatus(task.status) === 'in progress');
  const dueSoonTasks = tasksForRole.filter(
    (task) => normalizeTaskStatus(task.status) !== 'completed' && isDueWithinNextWeek(task.due_date)
  );

  const analyticsTasks = useMemo(() => {
    let cutoffKey = null;
    if (analyticsRange !== 'all') {
      const cutoff = new Date();
      cutoff.setHours(0, 0, 0, 0);
      cutoff.setDate(cutoff.getDate() - Number.parseInt(analyticsRange, 10) + 1);
      cutoffKey = toLocalDateKey(cutoff);
    }
    const todayDateKey = toLocalDateKey(new Date());
    return tasksForRole.filter((task) => {
      const recordDate = String(task.created_at || task.due_date || '').slice(0, 10);
      const dateMatches = !cutoffKey || (recordDate && recordDate >= cutoffKey && recordDate <= todayDateKey);
      const franchiseMatches = !isSuperAdmin
        || analyticsFranchiseFilter === 'ALL'
        || String(task.franchise_id) === analyticsFranchiseFilter;
      const branchMatches = !(isSuperAdmin || isFranchiseOwner)
        || analyticsBranchFilter === 'ALL'
        || String(task.branch_id) === analyticsBranchFilter;
      const employeeMatches = !isBranchManager
        || analyticsEmployeeFilter === 'ALL'
        || String(task.assigned_to) === analyticsEmployeeFilter;
      const priorityMatches = analyticsPriorityFilter === 'ALL'
        || String(task.priority || '').toLowerCase() === analyticsPriorityFilter.toLowerCase();
      return dateMatches && franchiseMatches && branchMatches && employeeMatches && priorityMatches;
    });
  }, [
    analyticsBranchFilter,
    analyticsEmployeeFilter,
    analyticsFranchiseFilter,
    analyticsPriorityFilter,
    analyticsRange,
    isBranchManager,
    isFranchiseOwner,
    isSuperAdmin,
    tasksForRole
  ]);

  const analyticsLeaves = useMemo(() => {
    let cutoffKey = null;
    if (analyticsRange !== 'all') {
      const cutoff = new Date();
      cutoff.setHours(0, 0, 0, 0);
      cutoff.setDate(cutoff.getDate() - Number.parseInt(analyticsRange, 10) + 1);
      cutoffKey = toLocalDateKey(cutoff);
    }
    const todayDateKey = toLocalDateKey(new Date());
    return leaves.filter((leave) => {
      const recordDate = String(leave.created_at || leave.start_date || '').slice(0, 10);
      const dateMatches = !cutoffKey || (recordDate && recordDate >= cutoffKey && recordDate <= todayDateKey);
      const franchiseMatches = !isSuperAdmin
        || analyticsFranchiseFilter === 'ALL'
        || String(leave.franchise_id) === analyticsFranchiseFilter;
      const branchMatches = !(isSuperAdmin || isFranchiseOwner)
        || analyticsBranchFilter === 'ALL'
        || String(leave.branch_id) === analyticsBranchFilter;
      const employeeMatches = !isBranchManager
        || analyticsEmployeeFilter === 'ALL'
        || String(leave.user_id) === analyticsEmployeeFilter;
      return dateMatches && franchiseMatches && branchMatches && employeeMatches;
    });
  }, [
    analyticsBranchFilter,
    analyticsEmployeeFilter,
    analyticsFranchiseFilter,
    analyticsRange,
    isBranchManager,
    isFranchiseOwner,
    isSuperAdmin,
    leaves
  ]);

  const taskStatusChartData = [
    {
      name: 'Pending',
      status: 'Pending',
      value: analyticsTasks.filter((task) => normalizeTaskStatus(task.status) === 'pending').length
    },
    {
      name: 'In Progress',
      status: 'In Progress',
      value: analyticsTasks.filter((task) => normalizeTaskStatus(task.status) === 'in progress').length
    },
    {
      name: 'Blocked',
      status: 'Blocked',
      value: analyticsTasks.filter((task) => normalizeTaskStatus(task.status) === 'blocked').length
    },
    {
      name: 'Completed',
      status: 'Completed',
      value: analyticsTasks.filter((task) => normalizeTaskStatus(task.status) === 'completed').length
    }
  ];
  const analyticsCompletedCount = analyticsTasks.filter(
    (task) => normalizeTaskStatus(task.status) === 'completed'
  ).length;
  const analyticsOverdueCount = analyticsTasks.filter(isTaskOverdue).length;
  const analyticsCompletionRate = analyticsTasks.length
    ? Math.round((analyticsCompletedCount / analyticsTasks.length) * 100)
    : 0;
  const pendingLeaveCount = analyticsLeaves.filter(
    (leave) => normalizeLeaveStatus(leave.status) === 'pending'
  ).length;
  const employeeWorkloadData = analyticsEmployeeOptions.map((employee) => {
    const employeeTasks = analyticsTasks.filter(
      (task) => String(task.assigned_to) === String(employee.id)
    );
    return {
      name: employee.full_name,
      Completed: employeeTasks.filter((task) =>
        normalizeTaskStatus(task.status) === 'completed'
      ).length,
      'In Progress': employeeTasks.filter((task) =>
        normalizeTaskStatus(task.status) === 'in progress'
      ).length,
      Blocked: employeeTasks.filter((task) =>
        normalizeTaskStatus(task.status) === 'blocked'
      ).length,
      Pending: employeeTasks.filter((task) =>
        normalizeTaskStatus(task.status) === 'pending'
      ).length
    };
  });
  const priorityBreakdownData = ['Urgent', 'Critical', 'High', 'Medium', 'Low'].map((priority) => ({
    name: priority,
    count: analyticsTasks.filter(
      (task) => String(task.priority || '').toLowerCase() === priority.toLowerCase()
    ).length,
    overdueRisk: analyticsTasks.filter(
      (task) => String(task.priority || '').toLowerCase() === priority.toLowerCase()
        && isTaskOverdue(task)
    ).length
  }));
  const leaveBreakdownData = ['Pending', 'Approved', 'Rejected'].map((status) => ({
    name: status,
    count: analyticsLeaves.filter(
      (leave) => normalizeLeaveStatus(leave.status) === status.toLowerCase()
    ).length
  }));
  const attendanceRoleOptions = getRoleFilterOptions(attendanceRecords);
  const leaveRoleOptions = getRoleFilterOptions(leaves);
  const attendanceFiltersActive = attendanceBranchFilter !== 'ALL'
    || attendanceRoleFilter !== 'ALL'
    || attendanceStatusFilter !== 'ALL'
    || Boolean(attendanceSearch.trim())
    || attendanceSort !== 'date_desc';
  const clearAttendanceFilters = () => {
    setAttendanceBranchFilter('ALL');
    setAttendanceRoleFilter('ALL');
    setAttendanceStatusFilter('ALL');
    setAttendanceSearch('');
    setAttendanceSort('date_desc');
  };
  const visibleAttendanceRecords = attendanceRecords.filter((record) => {
    const roleKey = normalizeRole(record.role || record.user_role || record.staff_role);
    const query = attendanceSearch.trim().toLowerCase();
    const matchesBranch = attendanceBranchFilter === 'ALL'
      || String(record.branch_id) === attendanceBranchFilter;
    const matchesRole = attendanceRoleFilter === 'ALL' || roleKey === attendanceRoleFilter;
    const matchesStatus = attendanceStatusFilter === 'ALL'
      || getAttendanceFilterStatus(record) === attendanceStatusFilter.toLowerCase();
    const matchesSearch = !query
      || [record.staff_name, record.branch_name]
        .some((value) => String(value || '').toLowerCase().includes(query));
    return matchesBranch && matchesRole && matchesStatus && matchesSearch;
  }).sort((first, second) => {
    const firstDate = String(first.work_date || '').slice(0, 10);
    const secondDate = String(second.work_date || '').slice(0, 10);
    if (attendanceSort === 'date_asc') {
      return firstDate.localeCompare(secondDate)
        || Number(first.attendance_id || 0) - Number(second.attendance_id || 0);
    }
    if (attendanceSort === 'employee') return compareText(first.staff_name, second.staff_name);
    if (attendanceSort === 'branch') return compareText(first.branch_name, second.branch_name);
    if (attendanceSort === 'role') {
      return compareText(
        displayRole(first.role || first.user_role || first.staff_role),
        displayRole(second.role || second.user_role || second.staff_role)
      );
    }
    return secondDate.localeCompare(firstDate)
      || Number(second.attendance_id || 0) - Number(first.attendance_id || 0);
  });
  const leaveFiltersActive = leaveBranchFilter !== 'ALL'
    || leaveRoleFilter !== 'ALL'
    || leaveStatusFilter !== 'All'
    || Boolean(leaveSearch.trim())
    || Boolean(leaveFromDate)
    || Boolean(leaveToDate)
    || leaveSort !== 'newest';
  const clearLeaveFilters = () => {
    setLeaveBranchFilter('ALL');
    setLeaveRoleFilter('ALL');
    setLeaveStatusFilter('All');
    setLeaveSearch('');
    setLeaveFromDate('');
    setLeaveToDate('');
    setLeaveSort('newest');
  };
  const visibleLeaves = leaves.filter((leave) => {
    const roleKey = normalizeRole(leave.role || leave.user_role || leave.staff_role);
    const query = leaveSearch.trim().toLowerCase();
    const matchesBranch = leaveBranchFilter === 'ALL'
      || String(leave.branch_id) === leaveBranchFilter;
    const matchesRole = leaveRoleFilter === 'ALL' || roleKey === leaveRoleFilter;
    const matchesStatus = leaveStatusFilter === 'All'
      || normalizeLeaveStatus(leave.status) === leaveStatusFilter.toLowerCase();
    const startDate = String(leave.start_date || '').slice(0, 10);
    const endDate = String(leave.end_date || '').slice(0, 10);
    const matchesDateRange = (!leaveFromDate || endDate >= leaveFromDate)
      && (!leaveToDate || startDate <= leaveToDate);
    const matchesSearch = !query
      || [leave.staff_name, leave.reason, leave.branch_name]
        .some((value) => String(value || '').toLowerCase().includes(query));
    return matchesBranch && matchesRole && matchesStatus && matchesDateRange && matchesSearch;
  }).sort((first, second) => {
    if (leaveSort === 'start_date') {
      return String(first.start_date || '').localeCompare(String(second.start_date || ''))
        || Number(first.leave_id || 0) - Number(second.leave_id || 0);
    }
    if (leaveSort === 'employee') return compareText(first.staff_name, second.staff_name);
    if (leaveSort === 'branch') return compareText(first.branch_name, second.branch_name);
    if (leaveSort === 'status') return compareText(first.status, second.status);
    return String(second.created_at || second.start_date || '')
      .localeCompare(String(first.created_at || first.start_date || ''))
      || Number(second.leave_id || 0) - Number(first.leave_id || 0);
  });
  const todayAttendanceRecords = attendanceRecords.filter(
    (record) => String(record.work_date || '').slice(0, 10) === todayKey
  );
  const attendanceCheckedInCount = todayAttendanceRecords.filter((record) =>
    !record.punch_out
    && (Boolean(record.punch_in) || String(record.status || '').toLowerCase() === 'checked in')
  ).length;
  const analyticsLoading = loadingTasks || loadingLeaves || loadingAttendance || lookupsLoading;
  const analyticsError = [taskError, leaveError, attendanceError, lookupError].filter(Boolean).join(' ');
  const analyticsWindowDays = analyticsRange === 'all' ? 30 : Number.parseInt(analyticsRange, 10);
  const analyticsWindowStart = new Date();
  analyticsWindowStart.setHours(0, 0, 0, 0);
  analyticsWindowStart.setDate(analyticsWindowStart.getDate() - analyticsWindowDays + 1);
  const analyticsWindowStartKey = toLocalDateKey(analyticsWindowStart);
  const analyticsAttendanceRecords = attendanceRecords.filter((record) => {
    const workDate = String(record.work_date || '').slice(0, 10);
    return workDate >= analyticsWindowStartKey
      && workDate <= todayKey
      && (!isSuperAdmin
        || analyticsFranchiseFilter === 'ALL'
        || String(record.franchise_id) === analyticsFranchiseFilter)
      && (!(isSuperAdmin || isFranchiseOwner)
        || analyticsBranchFilter === 'ALL'
        || String(record.branch_id) === analyticsBranchFilter)
      && (!isBranchManager
        || analyticsEmployeeFilter === 'ALL'
        || String(record.user_id) === analyticsEmployeeFilter)
      && (!isStaff || currentUserId == null || String(record.user_id) === String(currentUserId));
  });
  const personalTaskStatusData = [
    { name: 'Pending', status: 'Pending', value: analyticsTasks.filter((task) => normalizeTaskStatus(task.status) === 'pending').length },
    { name: 'In Progress', status: 'In Progress', value: analyticsTasks.filter((task) => normalizeTaskStatus(task.status) === 'in progress').length },
    { name: 'Blocked', status: 'Blocked', value: analyticsTasks.filter((task) => normalizeTaskStatus(task.status) === 'blocked').length },
    { name: 'Completed', status: 'Completed', value: analyticsTasks.filter((task) => normalizeTaskStatus(task.status) === 'completed').length }
  ];
  const personalPriorityData = ['Urgent', 'Critical', 'High', 'Medium', 'Low'].map((priority) => ({
    name: priority,
    count: analyticsTasks.filter(
      (task) => String(task.priority || '').toLowerCase() === priority.toLowerCase()
    ).length
  }));
  const personalCompletedCount = analyticsTasks.filter(
    (task) => normalizeTaskStatus(task.status) === 'completed'
  ).length;
  const personalCompletionRate = analyticsTasks.length
    ? Math.round((personalCompletedCount / analyticsTasks.length) * 100)
    : 0;
  const personalInProgressCount = analyticsTasks.filter(
    (task) => normalizeTaskStatus(task.status) === 'in progress'
  ).length;
  const personalBlockedCount = analyticsTasks.filter(
    (task) => normalizeTaskStatus(task.status) === 'blocked'
  ).length;
  const personalAttendanceDays = new Set(
    analyticsAttendanceRecords
      .map((record) => String(record.work_date).slice(0, 10))
  ).size;
  const personalActivityData = useMemo(() => {
    const now = new Date();
    return Array.from({ length: analyticsWindowDays }, (_, index) => {
      const day = new Date(now);
      day.setHours(0, 0, 0, 0);
      day.setDate(day.getDate() - analyticsWindowDays + 1 + index);
      const dayKey = toLocalDateKey(day);
      return {
        day: dayKey.slice(5),
        tasksCreated: analyticsTasks.filter(
          (task) => String(task.created_at || '').slice(0, 10) === dayKey
        ).length,
        tasksCompleted: analyticsTasks.filter(
          (task) => normalizeTaskStatus(task.status) === 'completed'
            && String(task.completed_at || '').slice(0, 10) === dayKey
        ).length,
        attendance: analyticsAttendanceRecords.filter(
          (record) => String(record.work_date || '').slice(0, 10) === dayKey
        ).length
      };
    });
  }, [analyticsAttendanceRecords, analyticsTasks, analyticsWindowDays]);
  const branchPerformanceData = analyticsBranchOptions
    .filter((branch) =>
      analyticsBranchFilter === 'ALL'
      || String(branch.branch_id) === analyticsBranchFilter
    )
    .map((branch) => {
      const branchTasks = analyticsTasks.filter(
        (task) => String(task.branch_id) === String(branch.branch_id)
      );
      const completed = branchTasks.filter(
        (task) => normalizeTaskStatus(task.status) === 'completed'
      ).length;
      return {
        name: branch.branch_name || `Branch ${branch.branch_id}`,
        completed,
        open: branchTasks.length - completed,
        completionRate: branchTasks.length
          ? Math.round((completed / branchTasks.length) * 100)
          : 0
      };
    });
  const branchTaskAttendanceTrendData = useMemo(() => {
    const now = new Date();
    return Array.from({ length: analyticsWindowDays }, (_, index) => {
      const day = new Date(now);
      day.setHours(0, 0, 0, 0);
      day.setDate(day.getDate() - analyticsWindowDays + 1 + index);
      const dayKey = toLocalDateKey(day);
      return {
        day: dayKey.slice(5),
        tasksCreated: analyticsTasks.filter(
          (task) => String(task.created_at || '').slice(0, 10) === dayKey
        ).length,
        tasksCompleted: analyticsTasks.filter(
          (task) => normalizeTaskStatus(task.status) === 'completed'
            && String(task.completed_at || '').slice(0, 10) === dayKey
        ).length,
        attendance: analyticsAttendanceRecords.filter(
          (record) => String(record.work_date || '').slice(0, 10) === dayKey
        ).length
      };
    });
  }, [analyticsAttendanceRecords, analyticsTasks, analyticsWindowDays]);

  const clearTaskFilters = () => {
    setAssignmentFilter('ALL');
    setStatusFilter('ALL');
    setStaffTaskViewFilter('ALL');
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

  const handleTaskStatusUpdate = async (task, requestedStatus) => {
    const nextStatus = requestedStatus || (
      normalizeTaskStatus(task.status) === 'completed' ? 'In Progress' : 'Completed'
    );
    if (nextStatus === 'Completed') {
      setCompletionOutcomeNotes('');
      setPendingConfirmation({ type: 'complete', task });
      return { ok: false };
    }
    if (normalizeTaskStatus(task.status) === 'completed' && nextStatus !== 'Completed') {
      setCompletionOutcomeNotes('');
      setPendingConfirmation({ type: 'reopen', task });
      return { ok: false };
    }
    return persistTaskUpdate(task.task_id, { status: nextStatus }, `Task marked ${nextStatus.toLowerCase()}.`);
  };

  const resetAnalyticsFilters = () => {
    setAnalyticsRange('all');
    setAnalyticsPriorityFilter('ALL');
    setAnalyticsFranchiseFilter('ALL');
    setAnalyticsBranchFilter('ALL');
    setAnalyticsEmployeeFilter('ALL');
  };

  const handleViewBlockedTask = (task) => {
    setAssignmentFilter('ALL');
    setStatusFilter('Blocked');
    setPriorityFilter('ALL');
    setAssigneeFilter('ALL');
    setDueFromFilter('');
    setDueToFilter('');
    setTaskSearch(task.title);
    handleTabChange('tasks');
  };

  const openBlockTaskModal = (task) => {
    setBlockingTask(task);
    setBlockReason('');
    setBlockTaskError('');
  };

  const handleBlockTask = async (event) => {
    event.preventDefault();
    const reason = blockReason.trim();
    if (reason.length < 5) {
      setBlockTaskError('Enter a blocker reason with at least 5 characters.');
      return;
    }

    const result = await persistTaskUpdate(
      blockingTask.task_id,
      { status: 'Blocked', blocked_reason: reason },
      'Task blocked and reason recorded.'
    );
    if (result.ok) {
      setBlockingTask(null);
      setBlockReason('');
    } else {
      setBlockTaskError(result.error);
    }
  };

  const openRequestReassignmentModal = (task) => {
    setRequestingReassignmentTask(task);
    setReassignmentReason('');
    setReassignmentError('');
    setTaskError('');
  };

  const handleRequestReassignment = async (event) => {
    event.preventDefault();
    const reason = reassignmentReason.trim();
    if (reason.length < 3) {
      setReassignmentError('Enter a reason with at least 3 characters.');
      return;
    }

    setReassignmentError('');
    setIsRequestingReassignment(true);
    try {
      const response = await api.post(
        `/workforce/tasks/${requestingReassignmentTask.task_id}/request-reassignment`,
        { reason }
      );
      setRequestingReassignmentTask(null);
      setReassignmentReason('');
      setTaskNotice(response.data?.message || 'Reassignment request sent to your manager.');
    } catch (error) {
      setReassignmentError(getApiErrorMessage(error, 'Could not send the reassignment request.'));
    } finally {
      setIsRequestingReassignment(false);
    }
  };

  const handleClaimTask = async (task) => {
    setTaskError('');
    setTaskNotice('');
    setClaimingTaskIds((current) => new Set(current).add(task.task_id));
    try {
      await api.post(`/workforce/tasks/${task.task_id}/claim`);
      const refreshed = await loadTasks();
      setTaskNotice(refreshed
        ? 'Task claimed and added to your personal tasks.'
        : 'Task claimed, but the task list could not be refreshed.');
    } catch (error) {
      setTaskError(getApiErrorMessage(error, 'Could not claim this task.'));
    } finally {
      setClaimingTaskIds((current) => {
        const next = new Set(current);
        next.delete(task.task_id);
        return next;
      });
    }
  };

  const persistTaskUpdate = async (taskId, payload, successMessage) => {
    setTaskError('');
    setTaskNotice('');
    setUpdatingTaskIds((current) => new Set(current).add(taskId));
    try {
      await api.put(`/workforce/tasks/${taskId}`, payload);
      const refreshed = await loadTasks();
      setTaskNotice(refreshed ? successMessage : `${successMessage} The list could not be refreshed.`);
      return { ok: true };
    } catch (error) {
      const message = getApiErrorMessage(error, 'Could not update this task.');
      setTaskError(message);
      return { ok: false, error: message };
    } finally {
      setUpdatingTaskIds((current) => {
        const next = new Set(current);
        next.delete(taskId);
        return next;
      });
    }
  };

  const handleSendDeadlineReminders = async () => {
    setTaskError('');
    setTaskNotice('');
    setRemindersLoading(true);
    try {
      const response = await api.post('/workforce/tasks/send-reminders');
      const sentCount = Number(response.data?.reminders_sent);
      if (!Number.isFinite(sentCount)) {
        throw new Error('The reminder service returned an unexpected response.');
      }
      const duplicateCount = Number(response.data?.already_notified) || 0;
      setTaskNotice(
        `${sentCount} deadline reminder${sentCount === 1 ? '' : 's'} sent.`
        + (duplicateCount ? ` ${duplicateCount} duplicate reminder${duplicateCount === 1 ? '' : 's'} skipped.` : '')
      );
    } catch (error) {
      setTaskError(getApiErrorMessage(error, 'Could not send deadline reminders.'));
    } finally {
      setRemindersLoading(false);
    }
  };

  const handleWorkforceAnalysis = async (question = analysisQuestion) => {
    const trimmedQuestion = question.trim();
    if (!trimmedQuestion) {
      setAnalysisError('Enter a question or choose a quick prompt.');
      return;
    }

    setAnalysisQuestion(trimmedQuestion);
    setAnalysisError('');
    setAnalysisLoading(true);
    setAnalysisSnapshotExpanded(false);
     try {
      const requestPayload = { question: trimmedQuestion };
      if (analysisBranchId !== 'ALL') requestPayload.branch_id = Number(analysisBranchId);
      const response = await api.post('/workforce/agent/analyze', requestPayload);
      const data = response?.data;
      const isNoticeResponse = Boolean(
        data?.hide_metrics ||
        ['NOT_FOUND', 'INVALID_QUERY', 'RESTRICTED'].includes(data?.status)
      );
      if (
        !data ||
        (!isNoticeResponse &&
          (!data.metrics || typeof data.metrics.active_staff !== 'number'))
      ) {
        throw new Error('The workforce analyst returned an unexpected response.');
      }
      setAnalysisResult(data);
    } catch (error) {
      setAnalysisResult(null);
      setAnalysisError(getApiErrorMessage(error, 'Could not analyze workforce workload.'));
    } finally {
      setAnalysisLoading(false);
    }
  };

  const handleAttendancePunch = async (action) => {
    setPunchError('');
    setPunchNotice('');
    setPunchLoading(true);
    try {
      await api.post('/workforce/attendance/punch', { action });
      const refreshed = await loadAttendance();
      const successMessage = action === 'punch_in'
        ? 'Punch-in recorded and attendance refreshed.'
        : 'Punch-out recorded and attendance refreshed.';
      setPunchNotice(refreshed
        ? successMessage
        : 'Attendance was recorded, but the attendance list could not be refreshed.');
    } catch (error) {
      setPunchError(getApiErrorMessage(error, 'Could not record attendance.'));
    } finally {
      setPunchLoading(false);
    }
  };

  const handleAttendanceStatusUpdate = async (record, status) => {
    setAttendanceError('');
    setAttendanceNotice('');
    setUpdatingAttendanceIds((current) => new Set(current).add(record.attendance_id));
    try {
      await api.patch(`/workforce/attendance/${record.attendance_id}`, { status });
      setAttendanceStatusDrafts((drafts) => {
        const next = { ...drafts };
        delete next[record.attendance_id];
        return next;
      });
      await loadAttendance(attendanceRangeMode);
      setAttendanceNotice(`Attendance marked ${status}.`);
    } catch (error) {
      setAttendanceError(getApiErrorMessage(error, 'Could not update attendance status.'));
    } finally {
      setUpdatingAttendanceIds((current) => {
        const next = new Set(current);
        next.delete(record.attendance_id);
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
    const employee = taskForm.assignedTo
      ? formEmployees.find((item) => String(item.id) === String(taskForm.assignedTo))
      : null;

    if (!branch) {
      setTaskFormError('Choose a valid branch within your authorized scope.');
      return;
    }
    if (branch.franchise_id == null) {
      setTaskFormError('The selected branch has no franchise scope and cannot be used to create a task.');
      return;
    }
    if (taskForm.assignedTo && !employee) {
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
        assignedTo: employee ? Number(employee.id) : null,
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
    setIsReassignModalOpen(false);
    setPendingConfirmation({ type: 'reassign', task: selectedTask });
  };

  const handleLaunchChecklist = async (event) => {
    event.preventDefault();
    setChecklistError('');
    setChecklistNotice('');
    const branchId = isBranchManager ? user?.branchId : checklistBranchId;
    if (!branchId) {
      setChecklistError('Choose an authorized branch for this checklist.');
      return;
    }
    const customTasks = checklistTaskTitles.map((title) => title.trim()).filter(Boolean);
    if (!customTasks.length) {
      setChecklistError('Add at least one checklist task before launching.');
      return;
    }
    setChecklistLoading(true);
    try {
      await api.post('/workforce/checklists/launch', {
        template_key: checklistTemplateKey,
        branch_id: Number(branchId),
        custom_tasks: customTasks
      });
      setChecklistNotice('Checklist launched as tracked tasks on the Task Board.');
      await Promise.all([loadChecklistData(), loadTasks()]);
    } catch (error) {
      setChecklistError(getApiErrorMessage(error, 'Could not launch this checklist.'));
    } finally {
      setChecklistLoading(false);
    }
  };

  const saveChecklistEvidence = async (task) => {
    setSavingEvidenceTaskId(task.task_id);
    setChecklistError('');
    try {
      await api.put(`/workforce/tasks/${task.task_id}`, {
        evidence_note: (evidenceDrafts[task.task_id] ?? task.evidence_note ?? '').trim()
      });
      await loadChecklistData();
    } catch (error) {
      setChecklistError(getApiErrorMessage(error, 'Could not save checklist evidence.'));
    } finally {
      setSavingEvidenceTaskId(null);
    }
  };

  const loadTaskTimeline = async (task) => {
    setTaskTimelineError('');
    setTaskTimeline({ task, entries: [], loading: true });
    try {
      const response = await api.get(`/workforce/tasks/${task.task_id}/timeline`);
      setTaskTimeline({ task, entries: response.data?.timeline || [], loading: false });
    } catch (error) {
      setTaskTimeline({ task, entries: [], loading: false });
      setTaskTimelineError(getApiErrorMessage(error, 'Could not load task activity.'));
    }
  };

  const confirmPendingAction = async () => {
    if (!pendingConfirmation) return;
    const action = pendingConfirmation;
    if (action.type === 'leave') {
      setPendingConfirmation(null);
      await handleLeaveReview(action.leave, action.decision);
      return;
    }
    if (action.type === 'complete') {
      const result = await persistTaskUpdate(
        action.task.task_id,
        { status: 'Completed', outcome_notes: completionOutcomeNotes.trim() || undefined },
        'Task marked completed.'
      );
      if (result.ok) setPendingConfirmation(null);
      return;
    }
    if (action.type === 'reopen') {
      const reason = completionOutcomeNotes.trim();
      if (reason.length < 5) return;
      const result = await persistTaskUpdate(
        action.task.task_id,
        { status: 'Pending', status_note: reason },
        'Task reopened with a manager reason.'
      );
      if (result.ok) setPendingConfirmation(null);
      return;
    }
    if (action.type === 'reassign') {
      if (!selectedTask || !reassignEmployeeId) return;
      setIsSavingReassignment(true);
      setReassignError('');
      try {
        await api.put(`/workforce/tasks/${selectedTask.task_id}`, {
          assignedTo: Number(reassignEmployeeId)
        });
        setPendingConfirmation(null);
        const refreshed = await loadTasks();
        setTaskNotice(refreshed
          ? 'Task reassigned and saved.'
          : 'Reassignment succeeded, but the task list could not be refreshed.');
      } catch (error) {
        setReassignError(getApiErrorMessage(error, 'Could not reassign this task.'));
        setPendingConfirmation(null);
        setIsReassignModalOpen(true);
      } finally {
        setIsSavingReassignment(false);
      }
    }
  };

  const openTimeline = (task) => {
    loadTaskTimeline(task);
  };

  const scopeLabel = isSuperAdmin
    ? selectedBranch || 'All Branches'
    : isFranchiseOwner
    ? user?.franchiseName || 'Your franchise'
    : user?.branchName || 'Your branch';
  const workforceAnalysisBranches = branches.filter((branch) => (
    isRecordActive(branch)
    && (!isFranchiseOwner || String(branch.franchise_id) === String(user?.franchiseId))
  ));
  const analysisShowsRadar = ['understaffing', 'overload', 'tasks', 'urgent_assignee']
    .includes(analysisResult?.focus_section);
  const analysisNoticeStatuses = {
    NOT_FOUND: 'Not Found',
    INVALID_QUERY: 'Invalid Query',
    RESTRICTED: 'Access Restricted'
  };
  const analysisIsNotice = Boolean(
    analysisResult?.hide_metrics || analysisNoticeStatuses[analysisResult?.status]
  );
  const showAnalysisSnapshot = !analysisIsNotice
    && (analysisShowsRadar || analysisSnapshotExpanded);
  const roleLabel = role === 'Franchise Manager' ? 'Branch Manager' : role || 'Workforce access';
  const pageSubtitle = isSuperAdmin
    ? `Review workforce activity across ${scopeLabel}.`
    : isFranchiseOwner
    ? `Review staff and task activity within ${scopeLabel}.`
    : isBranchManager
    ? `Manage your branch workforce and monitor team tasks for ${scopeLabel}.`
    : `Review your own assigned tasks and shift information for ${scopeLabel}.`;

  const handlePrintReport = () => {
    if (activeTab === 'directory' && !isStaff) {
      const directoryEmployees = employees.filter((employee) => (
        (!isSuperAdmin || !selectedBranch || selectedBranch === 'All Branches' || employee.branch_name === selectedBranch)
        && (!isFranchiseOwner || String(employee.franchise_id) === String(user?.franchiseId))
        && (!isBranchManager || String(employee.branch_id) === String(user?.branchId))
      ));
      const activeEmployeeCount = directoryEmployees.filter(isRecordActive).length;
      printPdfReport({
        title: 'Staff Directory',
        subtitle: `Staff in ${scopeLabel}`,
        kpis: [
          { label: 'Staff Shown', value: directoryEmployees.length },
          { label: 'Active Staff', value: activeEmployeeCount },
          { label: 'Inactive Staff', value: directoryEmployees.length - activeEmployeeCount },
          { label: 'Branches', value: new Set(directoryEmployees.map((employee) => employee.branch_name).filter(Boolean)).size }
        ],
        columns: [
          { label: 'Employee', key: 'full_name', width: '22%', bold: true },
          {
            label: 'Role',
            width: '16%',
            render: (row) => displayRole(row.role || row.user_role || row.staff_role)
          },
          { label: 'Branch', key: 'branch_name', width: '16%' },
          { label: 'Email', key: 'email', width: '22%' },
          { label: 'Status', width: '12%', render: (row) => isRecordActive(row) ? 'Active' : 'Inactive' },
          { label: 'Employee ID', key: 'id', width: '12%' }
        ],
        rows: directoryEmployees,
        landscape: true,
        emptyMessage: 'No staff records are available in this scope.'
      });
      return;
    }

    if (activeTab === 'checklists' && canManageTasks) {
      const checklistItems = checklistRuns.flatMap((run) => (run.tasks || []).map((item) => ({
        ...item,
        run_id: run.id,
        template_name: run.template_name,
        branch_name: run.branch_name,
        run_status: run.status,
        evidence_note: evidenceDrafts[item.task_id] ?? item.evidence_note
      })));
      const averageCompletion = checklistRuns.length
        ? Math.round(checklistRuns.reduce((total, run) => total + Number(run.completion_percent || 0), 0) / checklistRuns.length)
        : 0;
      printPdfReport({
        title: 'Workforce Checklists',
        subtitle: `Checklist runs in ${scopeLabel}`,
        kpis: [
          { label: 'Checklist Runs', value: checklistRuns.length },
          { label: 'Checklist Items', value: checklistItems.length },
          { label: 'Average Completion', value: `${averageCompletion}%` },
          { label: 'Overdue Items', value: checklistRuns.reduce((total, run) => total + Number(run.overdue_items || 0), 0) }
        ],
        columns: [
          { label: 'Run', width: '10%', render: (row) => `${row.run_id} · ${row.template_name}` },
          {
            label: 'Checklist Item / Notes',
            width: '36%',
            render: (row) => [row.title, row.description, row.evidence_note].filter(Boolean).join('\n') || '—'
          },
          { label: 'Branch', key: 'branch_name', width: '12%' },
          { label: 'Due Date', key: 'due_date', width: '10%' },
          { label: 'Item Status', key: 'status', width: '12%' },
          { label: 'Run Status', key: 'run_status', width: '10%' },
          { label: 'Task ID', key: 'task_id', width: '10%' }
        ],
        rows: checklistItems,
        landscape: true,
        emptyMessage: 'No checklist items are available in this scope.'
      });
      return;
    }

    if (activeTab === 'attendance') {
      const attendanceSummary = `Period: ${ATTENDANCE_RANGES.find((range) => range.value === attendanceRangeMode)?.title || 'Today'} · Status: ${attendanceStatusFilter} · Role: ${attendanceRoleFilter} · Search: ${attendanceSearch.trim() || 'None'}`;
      printPdfReport({
        title: 'Attendance & Shifts',
        subtitle: `${scopeLabel} · ${attendanceSummary}`,
        kpis: [
          { label: 'Records Shown', value: visibleAttendanceRecords.length },
          { label: 'Present', value: visibleAttendanceRecords.filter((record) => getAttendanceFilterStatus(record) === 'present').length },
          { label: 'Late', value: visibleAttendanceRecords.filter((record) => getAttendanceFilterStatus(record) === 'late').length },
          { label: 'Absent', value: visibleAttendanceRecords.filter((record) => getAttendanceFilterStatus(record) === 'absent').length }
        ],
        columns: [
          { label: 'Date', key: 'work_date', width: '10%' },
          { label: 'Employee', key: 'staff_name', width: '17%' },
          {
            label: 'Role',
            width: '13%',
            render: (row) => displayRole(row.role || row.user_role || row.staff_role)
          },
          { label: 'Branch', key: 'branch_name', width: '13%' },
          { label: 'Shift', key: 'shift_timing', width: '14%' },
          { label: 'Punch In', key: 'punch_in', width: '10%' },
          { label: 'Punch Out', key: 'punch_out', width: '10%' },
          { label: 'Status', key: 'status', width: '13%' }
        ],
        rows: visibleAttendanceRecords,
        landscape: true,
        emptyMessage: 'No attendance records match the selected filters.'
      });
      return;
    }

    const isProductivity = activeTab === 'productivity' || activeTab === 'staff_productivity';
    const reportTasks = isProductivity ? analyticsTasks : displayedTasks;
    const completedCount = reportTasks.filter((task) => normalizeTaskStatus(task.status) === 'completed').length;
    const taskColumns = [
      { label: 'Task ID', key: 'task_id', width: '8%' },
      {
        label: 'Task / Description / Blocker',
        width: '36%',
        render: (row) => [
          row.title,
          row.description,
          row.blocked_reason && `Blocker: ${row.blocked_reason}`
        ].filter(Boolean).join('\n') || '—'
      },
      { label: 'Assignee', width: '14%', render: (row) => row.assignee_name || 'Unassigned' },
      { label: 'Branch', key: 'branch_name', width: '12%' },
      { label: 'Priority', key: 'priority', width: '9%' },
      { label: 'Due Date', key: 'due_date', width: '10%' },
      { label: 'Status', width: '11%', render: (row) => displayTaskStatus(row.status) }
    ];

    printPdfReport({
      title: isProductivity
        ? (isStaff ? 'My Employee Productivity' : 'Employee Productivity')
        : (isStaff ? 'My Personal Tasks' : 'Task Board & Assignments'),
      subtitle: isProductivity
        ? `${scopeLabel} · Range: ${analyticsRange} · Priority: ${analyticsPriorityFilter}`
        : `${scopeLabel} · Status: ${statusFilter} · Priority: ${priorityFilter} · Search: ${taskSearch.trim() || 'None'}`,
      kpis: isProductivity
        ? [
            { label: 'Tasks Shown', value: reportTasks.length },
            { label: 'Completion Rate', value: `${reportTasks.length ? Math.round((completedCount / reportTasks.length) * 100) : 0}%` },
            { label: 'Overdue Tasks', value: reportTasks.filter(isTaskOverdue).length },
            {
              label: isStaff ? 'Attendance Days' : 'Pending Leave Requests',
              value: isStaff
                ? personalAttendanceDays
                : analyticsLeaves.filter((leave) => normalizeLeaveStatus(leave.status) === 'pending').length
            }
          ]
        : [
            { label: 'Tasks Shown', value: reportTasks.length },
            { label: 'Pending', value: reportTasks.filter((task) => normalizeTaskStatus(task.status) === 'pending').length },
            { label: 'In Progress', value: reportTasks.filter((task) => normalizeTaskStatus(task.status) === 'in progress').length },
            { label: 'Completed', value: completedCount },
            { label: 'Blocked', value: reportTasks.filter((task) => normalizeTaskStatus(task.status) === 'blocked').length },
            { label: 'Overdue', value: reportTasks.filter(isTaskOverdue).length }
          ],
      columns: taskColumns,
      rows: reportTasks,
      landscape: true,
      emptyMessage: 'No tasks match the selected filters.'
    });
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Workforce overview"
        subtitle={pageSubtitle}
        actions={
          <div className="flex items-center gap-2">
            <Button type="button" variant="secondary" size="sm" icon={FileText} onClick={handlePrintReport}>
              Print / Save PDF
            </Button>
            <Button type="button" variant="secondary" size="sm" onClick={startTour}>
              <Play className="mr-1.5 h-4 w-4" />
              Start Tour
            </Button>
          </div>
        }
        badge={
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="primary" size="sm">{roleLabel}</Badge>
            <Badge variant="default" size="sm">Scope: {scopeLabel}</Badge>
          </div>
        }
      />

      {/* Role Navigation Bar */}
      <div data-tour-id="tour-tabs" className="flex border-b border-slate-200 gap-2 overflow-x-auto">
        {!isStaff && (
          <button
            data-tour-id="tour-tab-directory"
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
          data-tour-id="tour-tab-tasks"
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

        {canManageTasks && (
          <button
            data-tour-id="tour-tab-checklists"
            onClick={() => handleTabChange('checklists')}
            className={`pb-3 px-4 font-semibold text-sm flex items-center gap-2 border-b-2 whitespace-nowrap transition-colors ${
              activeTab === 'checklists'
                ? 'border-teal-600 text-teal-700'
                : 'border-transparent text-slate-500 hover:text-slate-800'
            }`}
          >
            <ClipboardCheck className="w-4 h-4" />
            <span>Checklists</span>
          </button>
        )}

        <button
          data-tour-id="tour-tab-attendance"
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
            data-tour-id="tour-tab-personal"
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

        {isStaff && (
          <button
            data-tour-id="tour-tab-staff_productivity"
            onClick={() => handleTabChange('staff_productivity')}
            className={`pb-3 px-4 font-semibold text-sm flex items-center gap-2 border-b-2 whitespace-nowrap transition-colors ${
              activeTab === 'staff_productivity'
                ? 'border-teal-600 text-teal-700'
                : 'border-transparent text-slate-500 hover:text-slate-800'
            }`}
          >
            <TrendingUp className="w-4 h-4" />
            <span>My Productivity</span>
          </button>
        )}

        {!isStaff && (
          <button
            data-tour-id="tour-tab-productivity"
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
      {activeTab === 'directory' && !isStaff && (
        <div data-tour-id="tour-staff-section">
          <StaffManagement />
        </div>
      )}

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

          <div data-tour-id="tour-task-header" className="flex flex-col gap-4 rounded-xl border border-slate-200 bg-white p-4 sm:flex-row sm:items-center sm:justify-between sm:p-5">
            <div>
              <h2 className="text-base font-bold text-slate-900 sm:text-lg">
                {isStaff && activeTab === 'tasks' ? 'Branch Task Board' : isStaff ? 'My Personal Tasks' : 'Task Board & Assignments'}
              </h2>
              <p className="mt-1 text-xs text-slate-500">
                {isStaff
                  ? activeTab === 'tasks'
                    ? `All tasks in your branch, including available tasks to claim.`
                    : `Tasks assigned only to you for ${scopeLabel}.`
                  : `All tasks in your authorized scope: ${scopeLabel}.`}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {canManageTasks && (
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  icon={BellRing}
                  onClick={handleSendDeadlineReminders}
                  loading={remindersLoading}
                >
                  Send Deadline Reminders
                </Button>
              )}
              {canManageTasks && (
                <Button
                  type="button"
                  size="sm"
                  icon={Plus}
                  onClick={openTaskModal}
                  disabled={taskDataSource !== 'live' || lookupsLoading || activeBranchOptions.length === 0}
                >
                  Add Task
                </Button>
              )}
              <Button
                type="button"
                variant="secondary"
                size="sm"
                icon={Download}
                disabled={!displayedTasks.length}
                onClick={() => exportCsv(
                  `travelsphere-tasks-${getCsvScopeSlug(scopeLabel)}-${getLocalDateKey()}.csv`,
                  ['Task ID', 'Title', 'Description', 'Assignee', 'Branch', 'Priority', 'Due Date', 'Overdue', 'Status', 'Blocker Reason', 'Source'],
                  displayedTasks.map((task) => [
                    task.task_id,
                    task.title,
                    task.description,
                    task.assignee_name || 'Unassigned',
                    task.branch_name || scopeLabel,
                    task.priority,
                    task.due_date,
                    isTaskOverdue(task) ? 'Yes' : 'No',
                    displayTaskStatus(task.status),
                    task.blocked_reason,
                    task.source || task.source_type || (task.source_recommendation_id ? `Recommendation ${task.source_recommendation_id}` : '')
                  ]),
                  {
                    title: 'TravelSphere Ops — Workforce Task Board Report',
                    generatedAt: getLocalTimestamp(),
                    exportedBy: `${user?.fullName || user?.full_name || user?.name || 'Authorized User'} (${roleLabel})`,
                    scope: scopeLabel,
                    filters: [
                      `Search: ${taskSearch.trim() || 'None'}`,
                      `Status: ${statusFilter === 'ALL' ? 'All' : statusFilter}`,
                      `Priority: ${priorityFilter === 'ALL' ? 'All' : priorityFilter}`,
                      `Branch: ${branchFilter === 'ALL' ? 'All authorized branches' : activeBranchOptions.find((branch) => String(branch.branch_id) === branchFilter)?.branch_name || branchFilter}`,
                      `Assignment: ${assignmentFilter === 'ALL' ? 'All' : assignmentFilter}`,
                      `Employee: ${assigneeFilter === 'ALL' ? 'All' : employees.find((employee) => String(employee.id) === assigneeFilter)?.full_name || assigneeFilter}`,
                      `Due: ${dueFromFilter || 'Any'} to ${dueToFilter || 'Any'}`
                    ].join(' | '),
                    summary: [
                      `Total: ${displayedTasks.length}`,
                      `Pending: ${displayedTasks.filter((task) => normalizeTaskStatus(task.status) === 'pending').length}`,
                      `In Progress: ${displayedTasks.filter((task) => normalizeTaskStatus(task.status) === 'in progress').length}`,
                      `Blocked: ${displayedTasks.filter((task) => normalizeTaskStatus(task.status) === 'blocked').length}`,
                      `Completed: ${displayedTasks.filter((task) => normalizeTaskStatus(task.status) === 'completed').length}`,
                      `Overdue: ${displayedTasks.filter(isTaskOverdue).length}`
                    ].join(', ')
                  }
                )}
              >
                Export CSV
              </Button>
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

          <div data-tour-id="tour-task-filters" className="grid grid-cols-1 gap-3 rounded-xl border border-slate-200 bg-white p-4 sm:grid-cols-2 xl:grid-cols-4">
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

            {isStaff && activeTab === 'tasks' && (
              <label className="space-y-1 text-[11px] font-semibold text-slate-600">
                Task view
                <select
                  value={staffTaskViewFilter}
                  onChange={(event) => setStaffTaskViewFilter(event.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-normal text-slate-700"
                >
                  <option value="ALL">All</option>
                  <option value="MY_TASKS">My Tasks</option>
                  <option value="UNASSIGNED">Unassigned</option>
                  <option value="BLOCKED">Blocked</option>
                  <option value="COMPLETED">Completed</option>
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
                  <option value="REASSIGNMENT_REQUESTED">Reassignment Requested</option>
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

          <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-[11px] text-slate-600">
            <span className="font-semibold text-slate-700">Status guide:</span>
            {' '}Pending (Not started) • In Progress (Active) • Blocked (Waiting on dependency) • Completed
          </div>

          {pendingReassignmentTasks.length > 0 && (
            <section data-tour-id="tour-reassignment-section" className="space-y-3 rounded-xl border border-amber-300 border-l-4 border-l-amber-500 bg-amber-50/70 p-4 shadow-sm">
              <div className="flex items-start gap-2">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
                <div>
                  <h3 className="text-sm font-bold text-amber-950">Reassignment Requests Pending Review</h3>
                  <p className="mt-0.5 text-xs text-amber-800">
                    {pendingReassignmentTasks.length} task{pendingReassignmentTasks.length === 1 ? '' : 's'} need review in your authorized scope.
                  </p>
                </div>
              </div>
              <div className="grid gap-2">
                {pendingReassignmentTasks.map((task) => (
                  <div
                    key={`reassignment-${task.task_id}`}
                    className="flex flex-col justify-between gap-3 rounded-lg border border-amber-200 bg-white/80 p-3 sm:flex-row sm:items-center"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-xs font-bold text-slate-900">{task.title}</p>
                      <p className="mt-1 text-[11px] text-slate-600">
                        Branch: {task.branch_name || scopeLabel}
                        {' · '}Current assignee: {task.assignee_name || 'Unassigned'}
                      </p>
                      <p className="mt-1 text-xs text-amber-900">
                        Reason: {task.reassignment_reason || 'No reason provided.'}
                      </p>
                    </div>
                    <Button
                      type="button"
                      variant="primary"
                      size="sm"
                      onClick={() => openReassignModal(task)}
                      disabled={employees.length === 0 || taskDataSource !== 'live'}
                    >
                      Reassign Now
                    </Button>
                  </div>
                ))}
              </div>
            </section>
          )}

          {blockedTasks.length > 0 && (
            <section data-tour-id="tour-blocked-section" className="space-y-3 rounded-xl border border-rose-300 border-l-4 border-l-rose-500 bg-rose-50/70 p-4 shadow-sm">
              <div className="flex items-start gap-2">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-700" />
                <div>
                  <h3 className="text-sm font-bold text-rose-950">Blocked / Waiting Tasks</h3>
                  <p className="mt-0.5 text-xs text-rose-800">
                    {blockedTasks.length} task{blockedTasks.length === 1 ? '' : 's'} are waiting on a dependency.
                  </p>
                </div>
              </div>
              <div className="grid gap-2">
                {blockedTasks.map((task) => (
                  <div
                    key={`blocked-${task.task_id}`}
                    className="flex flex-col justify-between gap-3 rounded-lg border border-rose-200 bg-white/90 p-3 sm:flex-row sm:items-center"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-xs font-bold text-slate-900">{task.title}</p>
                      <p className="mt-1 text-[11px] text-slate-600">
                        Branch: {task.branch_name || scopeLabel}
                        {' · '}Assignee: {task.assignee_name || 'Unassigned'}
                      </p>
                      <p className="mt-1 text-xs text-rose-800">
                        Blocker: {task.blocked_reason || 'No blocker reason recorded.'}
                      </p>
                    </div>
                    <div className="flex shrink-0 flex-wrap gap-2">
                      <Button
                        type="button"
                        variant="secondary"
                        size="sm"
                        onClick={() => openReassignModal(task)}
                        disabled={employees.length === 0 || taskDataSource !== 'live'}
                      >
                        Reassign
                      </Button>
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={() => handleViewBlockedTask(task)}
                      >
                        View / Unblock
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}

          <div data-tour-id="tour-task-table">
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
                    ? 'There are no unassigned tasks available in this scope.'
                    : 'Adjust or clear the filters to see other tasks within your authorized scope.'}
                </p>
              </div>
            ) : (
              <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
              <table className="w-full min-w-[880px] text-left text-xs">
                <thead className="border-b border-slate-200 bg-slate-50 text-[10px] uppercase tracking-wider text-slate-500">
                  <tr>
                    <th className="px-4 py-3 font-semibold">Task</th>
                    {(!isStaff || activeTab === 'tasks') && <th className="px-4 py-3 font-semibold">Assignment</th>}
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
                    const isOwnTask = currentUserId != null && String(task.assigned_to) === String(currentUserId);
                    const hasReassignmentRequest = Boolean(task.reassignment_requested);
                    const isBlockedTask = statusKey === 'blocked';
                    const assigneeName = isStaff && activeTab === 'personal'
                      ? 'You'
                      : task.assignee_name
                      ? `${task.assignee_name}${isStaff && isOwnTask ? ' (You)' : ''}`
                      : 'Unassigned';
                    const statusVariant = statusKey === 'completed'
                      ? 'success'
                      : statusKey === 'in progress'
                      ? 'info'
                      : isBlockedTask
                      ? 'danger'
                      : 'warning';
                    const isUpdating = updatingTaskIds.has(task.task_id);
                    return (
                      <tr
                        key={task.task_id}
                        className={`align-top transition-colors hover:bg-slate-50/70 ${
                          isBlockedTask
                            ? 'border-l-4 border-l-rose-500 bg-rose-50/70'
                            : hasReassignmentRequest
                            ? 'border-l-4 border-l-amber-500 bg-amber-50/70'
                            : ''
                        }`}
                      >
                        <td className="max-w-sm px-4 py-3">
                          <p className="font-semibold text-slate-900">{task.title}</p>
                          <p className="mt-1 line-clamp-2 text-[11px] leading-relaxed text-slate-500">{task.description || 'No description'}</p>
                          {hasReassignmentRequest && (
                            <div className="mt-2 space-y-1">
                              <Badge variant="warning" size="sm">Reassignment Requested</Badge>
                              <p className="text-[11px] text-amber-900">
                                {task.reassignment_reason || 'No reason provided.'}
                              </p>
                            </div>
                          )}
                          <span className="mt-1 block text-[10px] text-slate-400">Task #{task.task_id}</span>
                        </td>
                        {(!isStaff || activeTab === 'tasks') && (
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
                        <td className="px-4 py-3">
                          <Badge variant={statusVariant} size="sm">{status}</Badge>
                          {isBlockedTask && task.blocked_reason && (
                            <p className="mt-1 max-w-xs text-[11px] leading-relaxed text-rose-700">
                              Blocker: {task.blocked_reason}
                            </p>
                          )}
                        </td>
                        <td className="px-4 py-3">
                          <div className="flex flex-wrap justify-end gap-2">
                            <Button
                              type="button"
                              variant="ghost"
                              size="sm"
                              onClick={() => openTimeline(task)}
                              disabled={taskDataSource !== 'live'}
                            >
                              Timeline
                            </Button>
                            {canManageTasks && isBlockedTask && (
                              <Button
                                type="button"
                                variant="outline"
                                size="sm"
                                onClick={() => handleTaskStatusUpdate(task, 'In Progress')}
                                loading={isUpdating}
                                disabled={taskDataSource !== 'live'}
                              >
                                Unblock
                              </Button>
                            )}
                            {isStaff && activeTab === 'tasks' && !isTaskAssigned(task) && (
                              <Button
                                type="button"
                                variant="primary"
                                size="sm"
                                onClick={() => handleClaimTask(task)}
                                loading={claimingTaskIds.has(task.task_id)}
                                disabled={taskDataSource !== 'live' || claimingTaskIds.has(task.task_id)}
                              >
                                Claim Task
                              </Button>
                            )}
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
                            {isStaff ? (
                              isOwnTask && (
                                <>
                                  {statusKey === 'pending' && (
                                    <Button
                                      type="button"
                                      variant="primary"
                                      size="sm"
                                      icon={Play}
                                      onClick={() => handleTaskStatusUpdate(task, 'In Progress')}
                                      loading={isUpdating}
                                      disabled={taskDataSource !== 'live'}
                                    >
                                      Start Task
                                    </Button>
                                  )}
                                  {statusKey === 'in progress' && (
                                    <Button
                                      type="button"
                                      variant="secondary"
                                      size="sm"
                                      onClick={() => openBlockTaskModal(task)}
                                      disabled={isUpdating || taskDataSource !== 'live'}
                                    >
                                      Pause / Block
                                    </Button>
                                  )}
                                  {statusKey === 'blocked' && (
                                    <Button
                                      type="button"
                                      variant="primary"
                                      size="sm"
                                      icon={Play}
                                      onClick={() => handleTaskStatusUpdate(task, 'In Progress')}
                                      loading={isUpdating}
                                      disabled={taskDataSource !== 'live'}
                                    >
                                      Resume
                                    </Button>
                                  )}
                                  {statusKey === 'completed' ? (
                                    <Badge variant="success" size="sm">Completed · locked</Badge>
                                  ) : (
                                    <Button
                                      type="button"
                                      variant="outline"
                                      size="sm"
                                      icon={CheckCircle2}
                                      onClick={() => handleTaskStatusUpdate(task, 'Completed')}
                                      loading={isUpdating}
                                      disabled={taskDataSource !== 'live'}
                                    >
                                      Complete
                                    </Button>
                                  )}
                                  {statusKey !== 'completed' && (
                                    <Button
                                      type="button"
                                      variant="outline"
                                      size="sm"
                                      onClick={() => openRequestReassignmentModal(task)}
                                      disabled={isUpdating || taskDataSource !== 'live'}
                                    >
                                      Request Reassignment
                                    </Button>
                                  )}
                                </>
                              )
                            ) : (
                              statusKey === 'completed' ? (
                                <Button
                                  type="button"
                                  variant="secondary"
                                  size="sm"
                                  onClick={() => handleTaskStatusUpdate(task, 'Pending')}
                                  loading={isUpdating}
                                  disabled={taskDataSource !== 'live'}
                                >
                                  Reopen
                                </Button>
                              ) : (
                                <Button
                                  type="button"
                                  variant={statusKey === 'in progress' ? 'primary' : 'secondary'}
                                  size="sm"
                                  icon={statusKey === 'in progress' ? CheckCircle2 : Play}
                                  onClick={() => handleTaskStatusUpdate(
                                    task,
                                    statusKey === 'in progress' ? 'Completed' : 'In Progress'
                                  )}
                                  loading={isUpdating}
                                  disabled={taskDataSource !== 'live'}
                                >
                                  {statusKey === 'in progress' ? 'Complete' : 'Start Task'}
                                </Button>
                              )
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            )}
          </div>

          <Modal
            isOpen={isTaskModalOpen}
            onClose={() => setIsTaskModalOpen(false)}
            title="Add Task"
            subtitle="Create a task for an authorized branch and optionally assign it to a Staff member."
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
                  disabled={taskDataSource !== 'live'}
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
                  <label htmlFor="workforce-task-assignee" className="mb-1 block text-xs font-semibold text-slate-700">Assigned employee (optional)</label>
                  <select
                    id="workforce-task-assignee"
                    value={taskForm.assignedTo}
                    onChange={(event) => setTaskForm((form) => ({ ...form, assignedTo: event.target.value }))}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700"
                  >
                    <option value="">Unassigned (Available in Branch Pool)</option>
                    {formEmployees.map((employee) => (
                      <option key={employee.id} value={employee.id}>{employee.full_name}{employee.title ? ` — ${employee.title}` : ''}</option>
                    ))}
                  </select>
                </div>
              </div>
              {!formEmployees.length && <p className="text-xs text-slate-500">No active Staff accounts are available in this branch. The task will be created unassigned.</p>}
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
            </form>
          </Modal>

          <Modal
            isOpen={Boolean(blockingTask)}
            onClose={() => setBlockingTask(null)}
            title="Pause / Block Task"
            subtitle={blockingTask?.title}
            maxWidth="max-w-lg"
            footer={
              <>
                <Button type="button" variant="secondary" size="sm" onClick={() => setBlockingTask(null)}>
                  Cancel
                </Button>
                <Button
                  type="submit"
                  form="workforce-block-task-form"
                  size="sm"
                  loading={Boolean(blockingTask && updatingTaskIds.has(blockingTask.task_id))}
                  disabled={blockReason.trim().length < 5}
                >
                  Set as Blocked
                </Button>
              </>
            }
          >
            <form id="workforce-block-task-form" onSubmit={handleBlockTask} className="space-y-3">
              {blockTaskError && (
                <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
                  {blockTaskError}
                </p>
              )}
              <label htmlFor="workforce-block-reason" className="block text-xs font-semibold text-slate-700">
                What is blocking this task?
              </label>
              <textarea
                id="workforce-block-reason"
                required
                minLength={5}
                maxLength={300}
                rows={3}
                value={blockReason}
                onChange={(event) => setBlockReason(event.target.value)}
                placeholder="For example: Waiting on client passport"
                className="w-full resize-y rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-teal-500"
              />
            </form>
          </Modal>

          <Modal
            isOpen={Boolean(requestingReassignmentTask)}
            onClose={() => setRequestingReassignmentTask(null)}
            title="Request Reassignment"
            subtitle={requestingReassignmentTask?.title}
            maxWidth="max-w-lg"
            footer={
              <>
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  onClick={() => setRequestingReassignmentTask(null)}
                >
                  Cancel
                </Button>
                <Button
                  type="submit"
                  form="workforce-request-reassignment-form"
                  size="sm"
                  loading={isRequestingReassignment}
                  disabled={reassignmentReason.trim().length < 3}
                >
                  Send Request
                </Button>
              </>
            }
          >
            <form
              id="workforce-request-reassignment-form"
              onSubmit={handleRequestReassignment}
              className="space-y-3"
            >
              {reassignmentError && (
                <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
                  {reassignmentError}
                </p>
              )}
              <label htmlFor="workforce-reassignment-reason" className="block text-xs font-semibold text-slate-700">
                Why do you need this task reassigned?
              </label>
              <textarea
                id="workforce-reassignment-reason"
                required
                minLength={3}
                maxLength={500}
                rows={3}
                value={reassignmentReason}
                onChange={(event) => setReassignmentReason(event.target.value)}
                placeholder="Describe the reason for your manager"
                className="w-full resize-y rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-teal-500"
              />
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

      {activeTab === 'checklists' && canManageTasks && (
        <section data-tour-id="tour-checklists-panel" className="space-y-5 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-lg font-bold text-slate-900">Checklists</h2>
              <p className="mt-1 text-xs text-slate-500">
                Customize operational workforce tasks before launching a tracked branch checklist.
              </p>
            </div>
            <Badge variant="primary" size="sm">Live checklist runs</Badge>
          </div>
          {checklistError && <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">{checklistError}</p>}
          {checklistNotice && <p role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800">{checklistNotice}</p>}
          <form onSubmit={handleLaunchChecklist} className="grid gap-3 sm:grid-cols-[1fr_1fr_auto]">
            <label className="space-y-1 text-[11px] font-semibold text-slate-600">
              Preset template
              <select
                value={checklistTemplateKey}
                onChange={(event) => setChecklistTemplateKey(event.target.value)}
                className="block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-normal text-slate-700"
              >
                {checklistTemplates.map((template) => (
                  <option key={template.template_key} value={template.template_key}>
                    {template.template_name} ({template.task_count})
                  </option>
                ))}
              </select>
            </label>
            {isBranchManager ? (
              <label className="space-y-1 text-[11px] font-semibold text-slate-600">
                Branch
                <input
                  value={branches.find((branch) => String(branch.branch_id) === String(user?.branchId))?.branch_name || user?.branchName || ''}
                  disabled
                  className="block w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-600"
                />
              </label>
            ) : (
              <label className="space-y-1 text-[11px] font-semibold text-slate-600">
                Branch
                <select
                  required
                  value={checklistBranchId}
                  onChange={(event) => setChecklistBranchId(event.target.value)}
                  className="block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-normal text-slate-700"
                >
                  <option value="">Select an authorized branch</option>
                  {activeBranchOptions.map((branch) => (
                    <option key={branch.branch_id} value={branch.branch_id}>{branch.branch_name}</option>
                  ))}
                </select>
              </label>
            )}
            <fieldset className="space-y-2 sm:col-span-3">
              <legend className="text-[11px] font-semibold text-slate-600">Checklist tasks</legend>
              {checklistTaskTitles.map((title, index) => (
                <div key={index} className="flex gap-2">
                  <input
                    aria-label={`Checklist task ${index + 1}`}
                    value={title}
                    onChange={(event) => setChecklistTaskTitles((tasks) => tasks.map(
                      (task, taskIndex) => taskIndex === index ? event.target.value : task
                    ))}
                    className="min-w-0 flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs text-slate-700"
                  />
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    onClick={() => setChecklistTaskTitles((tasks) => tasks.filter((_, taskIndex) => taskIndex !== index))}
                  >
                    Remove
                  </Button>
                </div>
              ))}
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setChecklistTaskTitles((tasks) => [...tasks, ''])}
              >
                Add Task
              </Button>
            </fieldset>
            <div className="flex items-end">
              <Button type="submit" size="sm" loading={checklistLoading} disabled={!checklistTemplates.length || !checklistTaskTitles.some((title) => title.trim())}>
                Launch Checklist
              </Button>
            </div>
          </form>
          {checklistLoading ? (
            <p className="py-4 text-center text-xs text-slate-500">Loading checklist runs…</p>
          ) : checklistRuns.length === 0 ? (
            <p className="rounded-lg bg-slate-50 px-4 py-5 text-center text-xs text-slate-500">No checklist runs in this scope yet.</p>
          ) : (
            <div className="space-y-2">
              {checklistRuns.map((run) => (
                <details key={run.id} className="rounded-lg border border-slate-200 bg-white">
                  <summary className="flex cursor-pointer list-none flex-wrap items-center justify-between gap-2 p-3">
                    <span className="text-xs font-semibold text-slate-900">
                      {run.template_name} · Run #{run.id} · {run.completion_percent}% complete
                    </span>
                    <span className="flex items-center gap-2 text-[10px] text-slate-500">
                      {run.branch_name} · {run.status}
                      {run.overdue_items > 0 && <Badge variant="warning" size="sm">{run.overdue_items} overdue</Badge>}
                      <span className="text-teal-700">Expand / Collapse</span>
                    </span>
                  </summary>
                  <div className="space-y-3 border-t border-slate-100 p-3">
                    <div className="h-2 overflow-hidden rounded-full bg-slate-100">
                      <div className="h-full rounded-full bg-teal-600" style={{ width: `${run.completion_percent}%` }} />
                    </div>
                    {run.tasks.map((item) => (
                      <div key={item.task_id} className="grid gap-2 rounded-md bg-slate-50 p-2 sm:grid-cols-[1fr_1fr_auto] sm:items-center">
                        <div>
                          <p className="text-[11px] font-semibold text-slate-800">{item.title}</p>
                          <p className="text-[10px] text-slate-500">{item.status} · Due {formatDate(item.due_date)}</p>
                        </div>
                        <input
                          aria-label={`Evidence note for ${item.title}`}
                          maxLength={1000}
                          value={evidenceDrafts[item.task_id] ?? item.evidence_note ?? ''}
                          onChange={(event) => setEvidenceDrafts((drafts) => ({
                            ...drafts,
                            [item.task_id]: event.target.value
                          }))}
                          placeholder="Evidence / review note"
                          className="rounded-md border border-slate-300 bg-white px-2 py-1.5 text-[11px]"
                        />
                        <Button
                          type="button"
                          variant="secondary"
                          size="sm"
                          loading={savingEvidenceTaskId === item.task_id}
                          onClick={() => saveChecklistEvidence(item)}
                        >
                          Save Evidence
                        </Button>
                      </div>
                    ))}
                  </div>
                </details>
              ))}
            </div>
          )}
        </section>
      )}

      {/* Tab: Attendance & Shifts */}
      {activeTab === 'attendance' && (
        <div className="space-y-6">
          <section data-tour-id="tour-attendance-punch" className="rounded-xl border border-teal-200 bg-gradient-to-br from-white to-teal-50/70 p-5 shadow-sm sm:p-6">
            <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h3 className="flex items-center gap-2 text-base font-bold text-slate-900">
                  <Clock className="h-5 w-5 text-teal-600" />
                  Daily Attendance Punch
                </h3>
                <p className="mt-1 text-xs text-slate-600">Record your own check-in and check-out for today.</p>
                <div className="mt-2">
                  {!todayAttendanceRecord || !todayAttendanceRecord.punch_in ? (
                    <Badge variant="default" size="sm">Not Punched In</Badge>
                  ) : todayAttendanceRecord.punch_out ? (
                    <Badge variant="success" size="sm">
                      Shift Completed Today (In: {todayAttendanceRecord.punch_in} • Out: {todayAttendanceRecord.punch_out})
                    </Badge>
                  ) : (
                    <Badge variant="primary" size="sm">
                      Punched In (since {todayAttendanceRecord.punch_in})
                    </Badge>
                  )}
                </div>
                {ownPunchInRecorded && ownPunchOutRecorded && (
                  <p className="mt-2 text-xs font-medium text-emerald-700">
                    Today&apos;s shift punch is already recorded.
                  </p>
                )}
              </div>
              <div className="flex flex-wrap gap-2">
                <Button
                  type="button"
                  size="sm"
                  icon={LogIn}
                  loading={punchLoading}
                  disabled={punchLoading || loadingAttendance || Boolean(todayAttendanceRecord?.punch_in)}
                  onClick={() => handleAttendancePunch('punch_in')}
                >
                  Punch In
                </Button>
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  icon={LogOut}
                  loading={punchLoading}
                  disabled={
                    punchLoading
                    || loadingAttendance
                    || !(Boolean(todayAttendanceRecord?.punch_in) && !todayAttendanceRecord?.punch_out)
                  }
                  onClick={() => handleAttendancePunch('punch_out')}
                >
                  Punch Out
                </Button>
              </div>
            </div>
            {punchNotice && (
              <p role="status" className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800">
                {punchNotice}
              </p>
            )}
            {punchError && (
              <p role="alert" className="mt-4 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
                {punchError}
              </p>
            )}
          </section>

          <section data-tour-id="tour-attendance-section" className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
            <div data-tour-id="tour-attendance-records">
            <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
              <div>
                <h3 className="flex items-center gap-2 text-base font-bold text-slate-900">
                  <Clock className="h-5 w-5 text-teal-600" />
                  Attendance records
                </h3>
                <p className="mt-1 text-xs text-slate-500">
                  Live {ATTENDANCE_RANGES.find((range) => range.value === attendanceRangeMode)?.title || 'Today'} records
                  {attendanceDate ? ` through ${formatDate(attendanceDate)}` : ''} within {scopeLabel}.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-1" aria-label="Attendance history range">
                  {ATTENDANCE_RANGES.map((range) => (
                    <button
                      key={range.value}
                      type="button"
                      title={range.title || range.label}
                      aria-label={range.title || range.label}
                      aria-pressed={attendanceRangeMode === range.value}
                      onClick={() => setAttendanceRangeMode(range.value)}
                      className={`rounded-md px-3 py-1.5 text-xs font-semibold transition-colors ${
                        attendanceRangeMode === range.value
                          ? 'bg-teal-600 text-white shadow-sm'
                          : 'text-slate-600 hover:bg-white'
                      }`}
                    >
                      {range.label}
                    </button>
                  ))}
                </div>
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  icon={Download}
                  disabled={!visibleAttendanceRecords.length}
                  onClick={() => exportCsv(
                    `travelsphere-attendance-${getCsvScopeSlug(scopeLabel)}-${getLocalDateKey()}.csv`,
                    ['Date', 'Employee', 'Role', 'Branch', 'Shift', 'Punch In', 'Punch Out', 'Status'],
                    visibleAttendanceRecords.map((record) => [
                      record.work_date,
                      record.staff_name,
                      displayRole(record.role || record.user_role || record.staff_role),
                      record.branch_name,
                      record.shift_timing,
                      record.punch_in,
                      record.punch_out,
                      record.status
                    ]),
                    {
                      title: 'TravelSphere Ops — Workforce Attendance Report',
                      generatedAt: getLocalTimestamp(),
                      exportedBy: `${user?.fullName || user?.full_name || user?.name || 'Authorized User'} (${roleLabel})`,
                      scope: scopeLabel,
                      filters: [
                        `Period: ${ATTENDANCE_RANGES.find((range) => range.value === attendanceRangeMode)?.title || 'Today'}`,
                        `Status: ${attendanceStatusFilter === 'ALL' ? 'All' : attendanceStatusFilter}`,
                        `Branch: ${attendanceBranchFilter === 'ALL' ? 'All authorized branches' : attendanceBranchOptions.find((branch) => String(branch.branch_id) === attendanceBranchFilter)?.branch_name || attendanceBranchFilter}`,
                        `Role: ${attendanceRoleFilter === 'ALL' ? 'All' : displayRole(attendanceRoleFilter)}`,
                        `Search: ${attendanceSearch.trim() || 'None'}`
                      ].join(' | '),
                      summary: ['Present', 'Late', 'Half Day', 'Absent', 'On Leave'].map((status) => {
                        const count = visibleAttendanceRecords.filter(
                          (record) => getAttendanceFilterStatus(record) === status.toLowerCase()
                        ).length;
                        return `${status}: ${count}`;
                      }).reduce(
                        (summary, statusCount) => `${summary}, ${statusCount}`,
                        `Total: ${visibleAttendanceRecords.length}`
                      )
                    }
                  )}
                >
                  Export CSV
                </Button>
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  onClick={() => loadAttendance(attendanceRangeMode)}
                  loading={loadingAttendance}
                >
                  <RefreshCw className="mr-1.5 h-4 w-4" />
                  Refresh
                </Button>
              </div>
            </div>
            {attendanceNotice && (
              <p role="status" className="mb-3 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800">
                {attendanceNotice}
              </p>
            )}
            {!isStaff && (
              <div className="mb-4 grid grid-cols-1 gap-3 rounded-xl border border-slate-200 bg-slate-50/70 p-3 sm:grid-cols-2 xl:grid-cols-6" aria-label="Attendance record filters">
                {(isSuperAdmin || isFranchiseOwner) && (
                  <label className="space-y-1 text-[11px] font-semibold text-slate-600">
                    Branch
                    <select
                      value={attendanceBranchFilter}
                      onChange={(event) => setAttendanceBranchFilter(event.target.value)}
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-normal text-slate-700"
                    >
                      <option value="ALL">All Branches</option>
                      {attendanceBranchOptions.map((branch) => (
                        <option key={branch.branch_id} value={branch.branch_id}>{branch.branch_name}</option>
                      ))}
                    </select>
                  </label>
                )}
                <label className="space-y-1 text-[11px] font-semibold text-slate-600">
                  Role
                  <select
                    value={attendanceRoleFilter}
                    onChange={(event) => setAttendanceRoleFilter(event.target.value)}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-normal text-slate-700"
                  >
                    <option value="ALL">All Roles</option>
                    {attendanceRoleOptions.map((option) => (
                      <option key={option.value} value={option.value}>{option.label}</option>
                    ))}
                  </select>
                </label>
                <label className="space-y-1 text-[11px] font-semibold text-slate-600">
                  Status
                  <select
                    value={attendanceStatusFilter}
                    onChange={(event) => setAttendanceStatusFilter(event.target.value)}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-normal text-slate-700"
                  >
                    <option value="ALL">All Statuses</option>
                    {['Present', 'Late', 'Half Day', 'Absent', 'On Leave'].map((status) => (
                      <option key={status} value={status}>{status}</option>
                    ))}
                  </select>
                </label>
                <label className="space-y-1 text-[11px] font-semibold text-slate-600">
                  Search
                  <input
                    type="search"
                    value={attendanceSearch}
                    onChange={(event) => setAttendanceSearch(event.target.value)}
                    placeholder="Employee or branch"
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-normal text-slate-700"
                  />
                </label>
                <label className="space-y-1 text-[11px] font-semibold text-slate-600">
                  Sort by
                  <select
                    value={attendanceSort}
                    onChange={(event) => setAttendanceSort(event.target.value)}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-normal text-slate-700"
                  >
                    <option value="date_desc">Date: Newest</option>
                    <option value="date_asc">Date: Oldest</option>
                    <option value="employee">Employee (A–Z)</option>
                    <option value="branch">Branch (A–Z)</option>
                    <option value="role">Role</option>
                  </select>
                </label>
                {attendanceFiltersActive && (
                  <div className="flex items-end">
                    <Button type="button" variant="ghost" size="sm" onClick={clearAttendanceFilters}>
                      Clear filters
                    </Button>
                  </div>
                )}
              </div>
            )}
            {attendanceError && (
              <p role="alert" className="mb-4 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
                {attendanceError}
              </p>
            )}
            {loadingAttendance ? (
              <p className="rounded-lg bg-slate-50 px-4 py-8 text-center text-sm text-slate-500">Loading attendance records…</p>
            ) : attendanceError ? (
              <p className="rounded-lg border border-dashed border-rose-200 bg-rose-50 px-4 py-8 text-center text-sm text-rose-700">Attendance records are unavailable.</p>
            ) : visibleAttendanceRecords.length === 0 ? (
              <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 px-4 py-8 text-center">
                <Calendar className="mx-auto mb-2 h-6 w-6 text-slate-400" />
                <p className="text-sm font-medium text-slate-700">
                  {attendanceFiltersActive ? 'No attendance records match these filters' : 'No attendance records for this period'}
                </p>
                <p className="mt-1 text-xs text-slate-500">Records will appear here when the backend has attendance data for this scope.</p>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[640px] text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 bg-slate-50 text-slate-600">
                      <th className="px-3 py-2.5 font-semibold">Employee</th>
                      {!isStaff && <th className="px-3 py-2.5 font-semibold">Branch</th>}
                      <th className="px-3 py-2.5 font-semibold">Work date</th>
                      <th className="px-3 py-2.5 font-semibold">Punch in</th>
                      <th className="px-3 py-2.5 font-semibold">Punch out</th>
                      <th className="px-3 py-2.5 font-semibold">Status</th>
                      {!isStaff && <th className="px-3 py-2.5 font-semibold">Manager adjustment</th>}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 text-slate-700">
                    {visibleAttendanceRecords.map((record) => {
                      const statusValue = getAttendanceFilterStatus(record) === 'checked out'
                        ? 'present'
                        : getAttendanceFilterStatus(record);
                      const displayedStatus = statusValue.replace(/\b\w/g, (letter) => letter.toUpperCase());
                      const recordRole = record.role || record.user_role || record.staff_role;
                      const isStaffRecord = normalizeRole(recordRole) === 'staff';
                      const selectedAttendanceStatus = attendanceStatusDrafts[record.attendance_id] || displayedStatus;
                      return (
                        <tr key={record.attendance_id}>
                          <td className="px-3 py-3 font-medium text-slate-900">
                            <span className="block">{record.staff_name || '—'}</span>
                            {!isStaff && recordRole && (
                              <span className="mt-1 inline-block">
                                <Badge variant="default" size="sm">{displayRole(recordRole)}</Badge>
                              </span>
                            )}
                          </td>
                          {!isStaff && <td className="px-3 py-3">{record.branch_name || '—'}</td>}
                          <td className="px-3 py-3">{formatDate(record.work_date)}</td>
                          <td className="px-3 py-3">{record.punch_in || '—'}</td>
                          <td className="px-3 py-3">{record.punch_out || '—'}</td>
                          <td className="px-3 py-3">
                            <Badge variant={['present', 'late'].includes(statusValue) ? 'success' : statusValue === 'on leave' || statusValue === 'absent' ? 'warning' : 'primary'} size="sm">{displayedStatus}</Badge>
                          </td>
                          {!isStaff && (
                            <td className="px-3 py-3">
                              {canManageTasks && isStaffRecord ? (
                                <div className="flex min-w-44 items-center gap-2">
                                  <select
                                    aria-label={`Adjust attendance for ${record.staff_name} on ${record.work_date}`}
                                    value={selectedAttendanceStatus}
                                    onChange={(event) => setAttendanceStatusDrafts((drafts) => ({
                                      ...drafts,
                                      [record.attendance_id]: event.target.value
                                    }))}
                                    className="rounded-md border border-slate-300 bg-white px-2 py-1.5 text-[10px]"
                                  >
                                    {['Present', 'Late', 'Half Day', 'Absent', 'On Leave'].map((status) => (
                                      <option key={status} value={status}>{status}</option>
                                    ))}
                                  </select>
                                  {selectedAttendanceStatus !== displayedStatus && (
                                    <Button
                                      type="button"
                                      size="sm"
                                      loading={updatingAttendanceIds.has(record.attendance_id)}
                                      onClick={() => handleAttendanceStatusUpdate(record, selectedAttendanceStatus)}
                                    >
                                      Save
                                    </Button>
                                  )}
                                </div>
                              ) : <span className="text-[10px] text-slate-400">—</span>}
                            </td>
                          )}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
            </div>
            <p className="mt-3 text-[11px] text-slate-500">
              Shift schedules are not returned by the current attendance API, so no sample roster is shown.
            </p>
          </section>

          <section data-tour-id="tour-leave-section" className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h3 className="flex items-center gap-2 text-base font-bold text-slate-900">
                  <FileText className="h-5 w-5 text-teal-600" />
                  Leave management
                </h3>
                <p className="mt-1 text-xs text-slate-500">
                  {isStaff ? 'Submit a request and track its review status.' : `Review leave requests within ${scopeLabel}.`}
                </p>
              </div>
              <Button
                type="button"
                variant="secondary"
                size="sm"
                icon={Download}
                disabled={!visibleLeaves.length}
                onClick={() => exportCsv(
                  `travelsphere-leaves-${getCsvScopeSlug(scopeLabel)}-${getLocalDateKey()}.csv`,
                  ['Leave ID', 'Employee', 'Role', 'Branch', 'Leave Type', 'Start Date', 'End Date', 'Days', 'Status', 'Coverage Risk', 'Reason', 'Review Note'],
                  visibleLeaves.map((leave) => [
                    leave.leave_id,
                    leave.staff_name,
                    displayRole(leave.role || leave.user_role || leave.staff_role),
                    leave.branch_name,
                    leave.leave_type,
                    leave.start_date,
                    leave.end_date,
                    getLeaveDayCount(leave),
                    leave.status,
                    leave.coverage_warning ? leave.coverage_warning_message || 'Warning' : 'None',
                    leave.reason,
                    leave.review_note
                  ]),
                  {
                    title: 'TravelSphere Ops — Workforce Leave Management Report',
                    generatedAt: getLocalTimestamp(),
                    exportedBy: `${user?.fullName || user?.full_name || user?.name || 'Authorized User'} (${roleLabel})`,
                    scope: scopeLabel,
                    filters: [
                      `From: ${leaveFromDate || 'Any'}`,
                      `To: ${leaveToDate || 'Any'}`,
                      `Status: ${leaveStatusFilter}`,
                      `Branch: ${leaveBranchFilter === 'ALL' ? 'All authorized branches' : attendanceBranchOptions.find((branch) => String(branch.branch_id) === leaveBranchFilter)?.branch_name || leaveBranchFilter}`,
                      `Role: ${leaveRoleFilter === 'ALL' ? 'All' : displayRole(leaveRoleFilter)}`,
                      `Search: ${leaveSearch.trim() || 'None'}`
                    ].join(' | '),
                    summary: [
                      `Total: ${visibleLeaves.length}`,
                      `Pending: ${visibleLeaves.filter((leave) => normalizeLeaveStatus(leave.status) === 'pending').length}`,
                      `Approved: ${visibleLeaves.filter((leave) => normalizeLeaveStatus(leave.status) === 'approved').length}`,
                      `Rejected: ${visibleLeaves.filter((leave) => normalizeLeaveStatus(leave.status) === 'rejected').length}`,
                      `Total Days: ${visibleLeaves.reduce((total, leave) => total + getLeaveDayCount(leave), 0)}`
                    ].join(', ')
                  }
                )}
              >
                Export CSV
              </Button>
              {isStaff && (
                <Button type="button" size="sm" onClick={() => {
                  setLeaveFormError('');
                  setIsLeaveModalOpen(true);
                }}>
                  <Plus className="mr-1.5 h-4 w-4" />
                  Apply for Leave
                </Button>
              )}
            </div>

            {leaveNotice && (
              <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800">
                {leaveNotice}
              </div>
            )}
            {leaveError && (
              <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
                {leaveError}
              </div>
            )}
            <div className="grid grid-cols-1 gap-3 rounded-xl border border-slate-200 bg-slate-50/70 p-3 sm:grid-cols-2 xl:grid-cols-8" aria-label="Leave request filters">
              {!isStaff && (isSuperAdmin || isFranchiseOwner) && (
                <label className="space-y-1 text-[11px] font-semibold text-slate-600">
                  Branch
                  <select
                    value={leaveBranchFilter}
                    onChange={(event) => setLeaveBranchFilter(event.target.value)}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-normal text-slate-700"
                  >
                    <option value="ALL">All Branches</option>
                    {attendanceBranchOptions.map((branch) => (
                      <option key={branch.branch_id} value={branch.branch_id}>{branch.branch_name}</option>
                    ))}
                  </select>
                </label>
              )}
              {!isStaff && (
                <label className="space-y-1 text-[11px] font-semibold text-slate-600">
                  Role
                  <select
                    value={leaveRoleFilter}
                    onChange={(event) => setLeaveRoleFilter(event.target.value)}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-normal text-slate-700"
                  >
                    <option value="ALL">All Roles</option>
                    {leaveRoleOptions.map((option) => (
                      <option key={option.value} value={option.value}>{option.label}</option>
                    ))}
                  </select>
                </label>
              )}
              <label className="space-y-1 text-[11px] font-semibold text-slate-600">
                From Date
                <input
                  type="date"
                  value={leaveFromDate}
                  onChange={(event) => setLeaveFromDate(event.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-normal text-slate-700"
                />
              </label>
              <label className="space-y-1 text-[11px] font-semibold text-slate-600">
                To Date
                <input
                  type="date"
                  value={leaveToDate}
                  min={leaveFromDate || undefined}
                  onChange={(event) => setLeaveToDate(event.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-normal text-slate-700"
                />
              </label>
              <label className="space-y-1 text-[11px] font-semibold text-slate-600">
                Status
                <select
                  value={leaveStatusFilter}
                  onChange={(event) => setLeaveStatusFilter(event.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-normal text-slate-700"
                >
                  <option value="All">{isStaff ? 'All' : 'All Statuses'}</option>
                  {['Pending', 'Approved', 'Rejected'].map((status) => (
                    <option key={status} value={status}>{status}</option>
                  ))}
                </select>
              </label>
              {!isStaff && (
                <label className="space-y-1 text-[11px] font-semibold text-slate-600">
                  Search
                  <input
                    type="search"
                    value={leaveSearch}
                    onChange={(event) => setLeaveSearch(event.target.value)}
                    placeholder="Employee, reason, or branch"
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-normal text-slate-700"
                  />
                </label>
              )}
              <label className="space-y-1 text-[11px] font-semibold text-slate-600">
                Sort by
                <select
                  value={leaveSort}
                  onChange={(event) => setLeaveSort(event.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-normal text-slate-700"
                >
                  <option value="newest">Newest First</option>
                  <option value="start_date">Start Date</option>
                  {!isStaff && (
                    <>
                      <option value="employee">Employee (A–Z)</option>
                      <option value="branch">Branch (A–Z)</option>
                      <option value="status">Status</option>
                    </>
                  )}
                </select>
              </label>
              {leaveFiltersActive && (
                <div className="flex items-end">
                  <Button type="button" variant="ghost" size="sm" onClick={clearLeaveFilters}>
                    Clear filters
                  </Button>
                </div>
              )}
            </div>
            {loadingLeaves ? (
              <p className="rounded-lg bg-slate-50 px-4 py-8 text-center text-sm text-slate-500">Loading leave requests…</p>
            ) : visibleLeaves.length === 0 ? (
              <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 px-4 py-8 text-center">
                <Calendar className="mx-auto mb-2 h-6 w-6 text-slate-400" />
                <p className="text-sm font-medium text-slate-700">
                  {leaveError
                    ? 'Leave requests are unavailable'
                    : leaveFiltersActive
                    ? 'No leave requests match these filters'
                    : 'No leave requests in this scope'}
                </p>
                {!leaveError && <p className="mt-1 text-xs text-slate-500">Requests will appear here when they are submitted.</p>}
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[760px] text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 bg-slate-50 text-slate-600">
                      {!isStaff && <th className="px-3 py-2.5 font-semibold">Employee</th>}
                      <th className="px-3 py-2.5 font-semibold">Leave type</th>
                      <th className="px-3 py-2.5 font-semibold">Dates</th>
                      <th className="px-3 py-2.5 font-semibold">Days</th>
                      <th className="px-3 py-2.5 font-semibold">Status / reviewer note</th>
                      {!isStaff && <th className="px-3 py-2.5 font-semibold">Review</th>}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 text-slate-700">
                    {visibleLeaves.map((leave) => {
                      const pending = normalizeLeaveStatus(leave.status) === 'pending';
                      return (
                        <tr key={leave.leave_id} className="align-top">
                          {!isStaff && (
                            <td className="px-3 py-3">
                              <p className="font-semibold text-slate-900">{leave.staff_name || '—'}</p>
                              <div className="mt-1 flex flex-wrap items-center gap-1.5">
                                <Badge variant="default" size="sm">
                                  {displayRole(leave.role || leave.user_role || leave.staff_role)}
                                </Badge>
                                <span className="text-[11px] text-slate-500">
                                  Branch: {leave.branch_name || '—'}
                                </span>
                              </div>
                            </td>
                          )}
                          <td className="px-3 py-3 font-medium">{leave.leave_type || '—'}</td>
                          <td className="whitespace-nowrap px-3 py-3">
                            {formatDate(leave.start_date)} – {formatDate(leave.end_date)}
                          </td>
                          <td className="px-3 py-3">{getLeaveDayCount(leave)}</td>
                          <td className="px-3 py-3">
                            <Badge variant={leaveStatusVariant(leave.status)} size="sm">{leave.status || 'Pending'}</Badge>
                            <p className="mt-1.5 max-w-xs whitespace-normal text-[11px] text-slate-500">
                              {leave.review_note || (pending ? 'Awaiting review' : 'No reviewer note provided')}
                            </p>
                          </td>
                          {!isStaff && (
                            <td className="min-w-[220px] px-3 py-3">
                              {pending ? (
                                <div className="space-y-2">
                                  <input
                                    type="text"
                                    maxLength={400}
                                    aria-label={`Review note for leave request ${leave.leave_id}`}
                                    placeholder="Optional review note"
                                    value={reviewNotes[leave.leave_id] || ''}
                                    onChange={(event) => setReviewNotes((current) => ({
                                      ...current,
                                      [leave.leave_id]: event.target.value
                                    }))}
                                    className="w-full rounded-lg border border-slate-300 px-2.5 py-2 text-xs text-slate-700"
                                  />
                                  <div className="flex gap-2">
                                    <Button
                                      type="button"
                                      size="sm"
                                      loading={reviewingLeaveId === leave.leave_id}
                                      disabled={reviewingLeaveId !== null}
                                      onClick={() => requestLeaveReview(leave, 'Approved')}
                                    >
                                      Approve
                                    </Button>
                                    <Button
                                      type="button"
                                      variant="secondary"
                                      size="sm"
                                      loading={reviewingLeaveId === leave.leave_id}
                                      disabled={reviewingLeaveId !== null}
                                      onClick={() => requestLeaveReview(leave, 'Rejected')}
                                    >
                                      Reject
                                    </Button>
                                  </div>
                                </div>
                              ) : (
                                <span className="text-[11px] text-slate-400">Reviewed</span>
                              )}
                            </td>
                          )}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <Modal
            isOpen={isLeaveModalOpen}
            onClose={() => setIsLeaveModalOpen(false)}
            title="Apply for leave"
            subtitle="Your request will be sent to your authorized manager for review."
            footer={
              <>
                <Button type="button" variant="secondary" size="sm" onClick={() => setIsLeaveModalOpen(false)}>
                  Cancel
                </Button>
                <Button type="submit" form="workforce-leave-form" size="sm" loading={isSavingLeave}>
                  Submit Request
                </Button>
              </>
            }
          >
            <form id="workforce-leave-form" onSubmit={handleLeaveSubmit} className="space-y-4">
              {leaveFormError && (
                <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
                  {leaveFormError}
                </p>
              )}
              <div>
                <label htmlFor="workforce-leave-type" className="mb-1 block text-xs font-semibold text-slate-700">Leave type *</label>
                <select
                  id="workforce-leave-type"
                  required
                  value={leaveForm.leaveType}
                  onChange={(event) => setLeaveForm((form) => ({ ...form, leaveType: event.target.value }))}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700"
                >
                  {LEAVE_TYPES.map((type) => <option key={type} value={type}>{type}</option>)}
                </select>
              </div>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div>
                  <label htmlFor="workforce-leave-start" className="mb-1 block text-xs font-semibold text-slate-700">Start date *</label>
                  <input
                    id="workforce-leave-start"
                    type="date"
                    required
                    value={leaveForm.startDate}
                    onChange={(event) => setLeaveForm((form) => ({ ...form, startDate: event.target.value }))}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-700"
                  />
                </div>
                <div>
                  <label htmlFor="workforce-leave-end" className="mb-1 block text-xs font-semibold text-slate-700">End date *</label>
                  <input
                    id="workforce-leave-end"
                    type="date"
                    required
                    min={leaveForm.startDate || undefined}
                    value={leaveForm.endDate}
                    onChange={(event) => setLeaveForm((form) => ({ ...form, endDate: event.target.value }))}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-700"
                  />
                </div>
              </div>
              <div>
                <label htmlFor="workforce-leave-reason" className="mb-1 block text-xs font-semibold text-slate-700">Reason *</label>
                <textarea
                  id="workforce-leave-reason"
                  required
                  minLength={3}
                  maxLength={500}
                  rows={4}
                  value={leaveForm.reason}
                  onChange={(event) => setLeaveForm((form) => ({ ...form, reason: event.target.value }))}
                  className="w-full resize-y rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-700"
                  placeholder="Share a brief reason for your request"
                />
              </div>
            </form>
          </Modal>
        </div>
      )}

      {/* Tab: Employee Productivity (Managers, Owners, Admins) */}
      {activeTab === 'productivity' && !isStaff && (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-lg font-bold text-slate-900">Employee productivity</h2>
              <p className="mt-1 text-xs text-slate-500">Live workforce metrics for {scopeLabel}.</p>
            </div>
            <div data-tour-id="tour-analytics-filters" className="flex flex-wrap items-end justify-end gap-2" aria-label="Role-scoped analytics filters">
              <div className="inline-flex rounded-lg border border-slate-200 bg-white p-1 shadow-sm" aria-label="Analytics date range">
                {ANALYTICS_RANGES.map((range) => (
                  <button
                    key={range.value}
                    type="button"
                    aria-pressed={analyticsRange === range.value}
                    onClick={() => setAnalyticsRange(range.value)}
                    className={`rounded-md px-3 py-1.5 text-xs font-semibold transition-colors ${
                      analyticsRange === range.value
                        ? 'bg-teal-600 text-white'
                        : 'text-slate-600 hover:bg-slate-100'
                    }`}
                  >
                    {range.label}
                  </button>
                ))}
              </div>

              {isSuperAdmin && (
                <label className="space-y-1 text-[10px] font-semibold text-slate-600">
                  Franchise
                  <select
                    value={analyticsFranchiseFilter}
                    onChange={(event) => {
                      setAnalyticsFranchiseFilter(event.target.value);
                      setAnalyticsBranchFilter('ALL');
                    }}
                    className="block min-w-36 rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs font-normal text-slate-700"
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
                <label className="space-y-1 text-[10px] font-semibold text-slate-600">
                  Branch
                  <select
                    value={analyticsBranchFilter}
                    onChange={(event) => setAnalyticsBranchFilter(event.target.value)}
                    className="block min-w-36 rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs font-normal text-slate-700"
                  >
                    <option value="ALL">All branches</option>
                    {analyticsBranchOptions.map((branch) => (
                      <option key={branch.branch_id} value={branch.branch_id}>{branch.branch_name}</option>
                    ))}
                  </select>
                </label>
              )}

              {isBranchManager && (
                <label className="space-y-1 text-[10px] font-semibold text-slate-600">
                  Employee
                  <select
                    value={analyticsEmployeeFilter}
                    onChange={(event) => setAnalyticsEmployeeFilter(event.target.value)}
                    className="block min-w-36 rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs font-normal text-slate-700"
                  >
                    <option value="ALL">All employees</option>
                    {analyticsEmployeeOptions.map((employee) => (
                      <option key={employee.id} value={employee.id}>{employee.full_name}</option>
                    ))}
                  </select>
                </label>
              )}

              <label className="space-y-1 text-[10px] font-semibold text-slate-600">
                Priority
                <select
                  value={analyticsPriorityFilter}
                  onChange={(event) => setAnalyticsPriorityFilter(event.target.value)}
                  className="block min-w-28 rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs font-normal text-slate-700"
                >
                  <option value="ALL">All priorities</option>
                  {['Urgent', 'High', 'Medium', 'Low'].map((priority) => (
                    <option key={priority} value={priority}>{priority}</option>
                  ))}
                </select>
              </label>

              {analyticsFiltersActive && (
                <Button type="button" variant="ghost" size="sm" onClick={resetAnalyticsFilters}>
                  Reset Filters
                </Button>
              )}
            </div>
          </div>

          {analyticsError && (
            <div role="alert" className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
              <p>{analyticsError} Metrics that depend on unavailable data are not presented as live results.</p>
            </div>
          )}

          <div data-tour-id="tour-analytics-kpis" className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <MetricCard
              title="Total Tasks"
              value={taskMetricsUnavailable ? '—' : analyticsTasks.length}
              subtext="In selected date range"
              icon={CheckSquare}
              variant="navy"
              loading={analyticsLoading}
            />
            <MetricCard
              title="Completion Rate"
              value={taskMetricsUnavailable ? '—' : `${analyticsCompletionRate}%`}
              subtext="Completed tasks in range"
              icon={TrendingUp}
              variant="emerald"
              loading={analyticsLoading}
            />
            <MetricCard
              title="Overdue Tasks"
              value={taskMetricsUnavailable ? '—' : analyticsOverdueCount}
              subtext="Open tasks past due"
              icon={AlertCircle}
              variant="rose"
              loading={analyticsLoading}
            />
            <MetricCard
              title="Pending Leave Requests"
              value={leaveError ? '—' : pendingLeaveCount}
              subtext="In selected date range"
              icon={Calendar}
              variant="amber"
              loading={analyticsLoading}
            />
          </div>

          <div data-tour-id="tour-analytics-charts" className="grid grid-cols-1 gap-5 xl:grid-cols-2">
            <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="mb-3">
                <h3 className="text-sm font-bold text-slate-900">Task Status Distribution</h3>
                <p className="mt-1 text-xs text-slate-500">Select a slice to open matching tasks in the task board.</p>
              </div>
              {analyticsLoading ? (
                <p className="flex h-[280px] items-center justify-center text-sm text-slate-500">Loading task analytics…</p>
              ) : taskMetricsUnavailable ? (
                <p className="flex h-[280px] items-center justify-center text-sm text-slate-500">Task analytics are unavailable.</p>
              ) : analyticsTasks.length === 0 ? (
                <p className="flex h-[280px] items-center justify-center rounded-lg bg-slate-50 text-sm text-slate-500">No task records in this date range.</p>
              ) : (
                <div>
                  <ResponsiveContainer width="100%" height={240}>
                    <PieChart>
                      <Pie
                        data={taskStatusChartData}
                        dataKey="value"
                        nameKey="name"
                        innerRadius={62}
                        outerRadius={92}
                        paddingAngle={3}
                        label={false}
                        labelLine={false}
                        isAnimationActive={false}
                        onClick={(entry) => {
                          const chartStatus = entry?.payload?.status || entry?.status;
                          if (!chartStatus) return;
                          setStatusFilter(chartStatus);
                          handleTabChange('tasks');
                        }}
                        style={{ cursor: 'pointer' }}
                      >
                        <Label value={analyticsTasks.length} position="center" className="fill-slate-900 text-2xl font-bold" />
                        {taskStatusChartData.map((entry, index) => (
                          <Cell key={entry.status} fill={TASK_CHART_COLORS[index]} />
                        ))}
                      </Pie>
                      <Tooltip
                        formatter={(value, name) => [
                          `${value} tasks (${Math.round((Number(value) / Math.max(analyticsTasks.length, 1)) * 100)}%)`,
                          name
                        ]}
                      />
                    </PieChart>
                  </ResponsiveContainer>
                  <div className="flex flex-wrap justify-center gap-x-4 gap-y-1 px-2 text-[10px] text-slate-600">
                    {taskStatusChartData.map((entry, index) => (
                      <span key={entry.status} className="inline-flex items-center gap-1">
                        <span className="h-2 w-2 rounded-full" style={{ backgroundColor: TASK_CHART_COLORS[index] }} />
                        {entry.name}: {entry.value} ({Math.round((entry.value / Math.max(analyticsTasks.length, 1)) * 100)}%)
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </section>

            <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="mb-3">
                <h3 className="flex items-center gap-2 text-sm font-bold text-slate-900">
                  <Users className="h-4 w-4 text-teal-600" />
                  Employee Workload Comparison
                </h3>
                <p className="mt-1 text-xs text-slate-500">Completed, in progress, blocked, and pending tasks per active staff member.</p>
              </div>
              {analyticsLoading ? (
                <p className="flex h-[280px] items-center justify-center text-sm text-slate-500">Loading staff workload…</p>
              ) : lookupError || taskMetricsUnavailable ? (
                <p className="flex h-[280px] items-center justify-center text-sm text-slate-500">Staff workload is unavailable.</p>
              ) : employeeWorkloadData.length === 0 ? (
                <p className="flex h-[280px] items-center justify-center rounded-lg bg-slate-50 text-sm text-slate-500">No staff records in this scope.</p>
              ) : (
                <div className="max-h-[320px] overflow-y-auto">
                  <ResponsiveContainer width="100%" height={Math.max(240, employeeWorkloadData.length * 44)}>
                    <BarChart data={employeeWorkloadData} layout="vertical" margin={{ top: 4, right: 16, bottom: 4, left: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                      <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11 }} />
                      <YAxis dataKey="name" type="category" width={120} tick={{ fontSize: 10 }} />
                      <Tooltip />
                      <Legend />
                      <Bar dataKey="Completed" stackId="workload" fill="#059669" isAnimationActive={false} />
                      <Bar dataKey="In Progress" stackId="workload" fill="#0d9488" isAnimationActive={false} />
                      <Bar dataKey="Blocked" stackId="workload" fill="#f97316" isAnimationActive={false} />
                      <Bar dataKey="Pending" stackId="workload" fill="#d97706" isAnimationActive={false} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </section>

            <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="mb-3">
                <h3 className="text-sm font-bold text-slate-900">Task Priority &amp; Risk Breakdown</h3>
                <p className="mt-1 text-xs text-slate-500">Task counts with overdue open-risk counts by priority.</p>
              </div>
              {analyticsLoading ? (
                <p className="flex h-[280px] items-center justify-center text-sm text-slate-500">Loading priority and risk data…</p>
              ) : taskMetricsUnavailable ? (
                <p className="flex h-[280px] items-center justify-center text-sm text-slate-500">Task priority data is unavailable.</p>
              ) : analyticsTasks.length === 0 ? (
                <p className="flex h-[280px] items-center justify-center rounded-lg bg-slate-50 text-sm text-slate-500">No task priority records in this date range.</p>
              ) : (
                <ResponsiveContainer width="100%" height={280}>
                  <ComposedChart data={priorityBreakdownData} margin={{ top: 14, right: 16, bottom: 8, left: 8 }}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="name" tick={{ fontSize: 10 }} />
                    <YAxis yAxisId="count" allowDecimals={false} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend />
                    <Bar yAxisId="count" dataKey="count" name="Tasks" radius={[5, 5, 0, 0]}>
                      {priorityBreakdownData.map((entry) => (
                        <Cell key={entry.name} fill={PRIORITY_CHART_COLORS[entry.name]} />
                      ))}
                      <LabelList dataKey="count" position="top" fill="#475569" fontSize={10} />
                    </Bar>
                    <Line
                      yAxisId="count"
                      type="monotone"
                      dataKey="overdueRisk"
                      name="Overdue / Open Risk"
                      stroke="#e11d48"
                      strokeWidth={2}
                      activeDot={{ r: 5 }}
                    />
                  </ComposedChart>
                </ResponsiveContainer>
              )}
            </section>

            <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="mb-3">
                <h3 className="text-sm font-bold text-slate-900">Leave Requests by Status</h3>
                <p className="mt-1 text-xs text-slate-500">Leave requests in the selected date range and authorized scope.</p>
              </div>
              {analyticsLoading ? (
                <p className="flex h-[280px] items-center justify-center text-sm text-slate-500">Loading leave status data…</p>
              ) : leaveError ? (
                <p className="flex h-[280px] items-center justify-center text-sm text-slate-500">Leave status data is unavailable.</p>
              ) : analyticsLeaves.length === 0 ? (
                <p className="flex h-[280px] items-center justify-center rounded-lg bg-slate-50 text-sm text-slate-500">No leave requests in this date range.</p>
              ) : (
                <ResponsiveContainer width="100%" height={280}>
                  <BarChart data={leaveBreakdownData} margin={{ top: 16, right: 16, bottom: 8, left: 8 }}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend />
                    <Bar dataKey="count" name="Leave requests" radius={[6, 6, 0, 0]}>
                      {leaveBreakdownData.map((entry, index) => (
                        <Cell key={entry.name} fill={['#d97706', '#059669', '#e11d48'][index]} />
                      ))}
                      <LabelList dataKey="count" position="top" fill="#475569" fontSize={11} />
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              )}
            </section>

            {(isSuperAdmin || isFranchiseOwner) && (
              <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm xl:col-span-2">
                <div className="mb-3">
                  <h3 className="text-sm font-bold text-slate-900">Branch Performance Comparison</h3>
                  <p className="mt-1 text-xs text-slate-500">Compare completed and open task volume with completion rate across authorized branches.</p>
                </div>
                {analyticsLoading ? (
                  <p className="flex h-[300px] items-center justify-center text-sm text-slate-500">Loading branch performance…</p>
                ) : taskMetricsUnavailable ? (
                  <p className="flex h-[300px] items-center justify-center text-sm text-slate-500">Branch task performance is unavailable.</p>
                ) : branchPerformanceData.length === 0 ? (
                  <p className="flex h-[300px] items-center justify-center rounded-lg bg-slate-50 text-sm text-slate-500">No branches are available in this scope.</p>
                ) : (
                  <ResponsiveContainer width="100%" height={300}>
                    <ComposedChart data={branchPerformanceData} margin={{ top: 16, right: 20, bottom: 8, left: 8 }}>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} />
                      <XAxis dataKey="name" tick={{ fontSize: 10 }} />
                      <YAxis yAxisId="tasks" allowDecimals={false} tick={{ fontSize: 11 }} />
                      <YAxis
                        yAxisId="rate"
                        orientation="right"
                        domain={[0, 100]}
                        tickFormatter={(value) => `${value}%`}
                        tick={{ fontSize: 11 }}
                      />
                      <Tooltip formatter={(value, name) => (name === 'Completion Rate' ? `${value}%` : value)} />
                      <Legend />
                      <Bar yAxisId="tasks" dataKey="completed" name="Completed" stackId="branch-tasks" fill="#059669" />
                      <Bar yAxisId="tasks" dataKey="open" name="Open" stackId="branch-tasks" fill="#0d9488" />
                      <Line
                        yAxisId="rate"
                        type="monotone"
                        dataKey="completionRate"
                        name="Completion Rate"
                        stroke="#7c3aed"
                        strokeWidth={2}
                        activeDot={{ r: 5 }}
                      />
                    </ComposedChart>
                  </ResponsiveContainer>
                )}
              </section>
            )}

            {isBranchManager && (
              <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm xl:col-span-2">
                <div className="mb-3">
                  <h3 className="text-sm font-bold text-slate-900">{analyticsWindowDays}-Day Branch Task &amp; Attendance Trend</h3>
                  <p className="mt-1 text-xs text-slate-500">Daily tasks created, completed, and attendance records in the selected range.</p>
                </div>
                {analyticsLoading ? (
                  <p className="flex h-[300px] items-center justify-center text-sm text-slate-500">Loading branch activity…</p>
                ) : taskMetricsUnavailable || attendanceError ? (
                  <p className="flex h-[300px] items-center justify-center text-sm text-slate-500">Branch activity data is unavailable.</p>
                ) : (
                  <ResponsiveContainer width="100%" height={300}>
                    <AreaChart data={branchTaskAttendanceTrendData} margin={{ top: 12, right: 16, left: 0, bottom: 8 }}>
                      <defs>
                        <linearGradient id="branchTaskActivityGradient" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#0d9488" stopOpacity={0.32} />
                          <stop offset="95%" stopColor="#0d9488" stopOpacity={0.02} />
                        </linearGradient>
                        <linearGradient id="branchAttendanceGradient" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#0284c7" stopOpacity={0.25} />
                          <stop offset="95%" stopColor="#0284c7" stopOpacity={0.02} />
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} />
                      <XAxis dataKey="day" tick={{ fontSize: 10 }} minTickGap={18} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Legend />
                      <Area type="monotone" dataKey="tasksCreated" name="Tasks Created" stroke="#0d9488" fill="url(#branchTaskActivityGradient)" strokeWidth={2} />
                      <Area type="monotone" dataKey="tasksCompleted" name="Tasks Completed" stroke="#059669" fill="#059669" fillOpacity={0.12} strokeWidth={2} />
                      <Area type="monotone" dataKey="attendance" name="Attendance" stroke="#0284c7" fill="url(#branchAttendanceGradient)" strokeWidth={2} />
                    </AreaChart>
                  </ResponsiveContainer>
                )}
              </section>
            )}
          </div>

          {canManageTasks && (
            <section data-tour-id="tour-ai-analyst" className="space-y-5 rounded-2xl border border-teal-200 bg-gradient-to-br from-white via-white to-emerald-50/70 p-5 shadow-sm sm:p-6">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex items-start gap-3">
                <div className="rounded-xl bg-teal-100 p-2.5 text-teal-700">
                  <Sparkles className="h-5 w-5" />
                </div>
                <div>
                  <h3 className="text-base font-bold text-slate-900">AI Workforce &amp; Understaffing Analyst</h3>
                  <p className="mt-1 text-xs text-slate-600">
                    Ask for an operational summary using live booking, task, staffing and leave metrics in your authorized scope.
                  </p>
                </div>
              </div>
              {isBranchManager ? (
                <Badge variant="default" size="sm">
                  Branch: {branches.find((branch) => String(branch.branch_id) === String(user?.branchId))?.branch_name || user?.branchName || 'Your branch'}
                </Badge>
              ) : (isFranchiseOwner || isSuperAdmin) && (
                <label className="flex items-center gap-2 text-xs font-semibold text-slate-600">
                  <span>Branch</span>
                  <select
                    aria-label="Analyst branch scope"
                    value={analysisBranchId}
                    onChange={(event) => setAnalysisBranchId(event.target.value)}
                    className="min-w-48 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-700"
                  >
                    <option value="ALL">All Authorized Branches</option>
                    {workforceAnalysisBranches.map((branch) => (
                      <option key={branch.branch_id} value={branch.branch_id}>{branch.branch_name}</option>
                    ))}
                  </select>
                </label>
              )}
            </div>

            <div className="flex flex-wrap gap-2">
              {[
                'Check branch understaffing risk',
                'Who is overloaded and underutilized?',
                'Show overdue, blocked, unassigned tasks and reassignment requests',
                'Summarize late, half-day, and absent attendance',
                'What pending leaves create branch coverage risk?',
                'Who should take the next urgent task?',
                'Check audit & onboarding checklist progress',
                ...((isFranchiseOwner || isSuperAdmin) ? ['Compare branch workload & risk'] : [])
              ].map((question) => (
                <Button
                  key={question}
                  type="button"
                  variant="secondary"
                  size="sm"
                  disabled={analysisLoading}
                  onClick={() => handleWorkforceAnalysis(question)}
                >
                  {question}
                </Button>
              ))}
            </div>

            <form
              onSubmit={(event) => {
                event.preventDefault();
                handleWorkforceAnalysis();
              }}
              className="flex flex-col gap-2 sm:flex-row"
            >
              <input
                type="text"
                maxLength={300}
                value={analysisQuestion}
                onChange={(event) => setAnalysisQuestion(event.target.value)}
                placeholder="Ask a custom workforce question"
                aria-label="Custom workforce analysis question"
                className="min-w-0 flex-1 rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700 focus:outline-none focus:ring-2 focus:ring-teal-500"
              />
              <Button type="submit" icon={Send} loading={analysisLoading} disabled={!analysisQuestion.trim()}>
                Analyze
              </Button>
            </form>

            {analysisError && (
              <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
                {analysisError}
              </p>
            )}

            {analysisResult ? (
              <div className="space-y-4">
                <section className={`rounded-xl border p-4 ${
                  analysisIsNotice
                    ? 'border-amber-200 bg-slate-50'
                    : 'border-teal-200 bg-white'
                }`}>
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <h4 className="text-sm font-bold text-slate-900">
                      {analysisResult.answer_title || 'Workforce Answer'}
                    </h4>
                  <div className="flex flex-wrap gap-2">
                    {analysisIsNotice ? (
                      <Badge variant="warning" size="sm">
                        {analysisNoticeStatuses[analysisResult.status] || 'Access Restricted'}
                      </Badge>
                    ) : (
                      <>
                        <Badge
                          variant={analysisResult.ai_mode === 'gemini_live' ? 'success' : 'default'}
                          size="sm"
                        >
                          AI Mode: {analysisResult.ai_mode === 'gemini_live' ? 'Gemini Live' : 'Rule-Based Fallback'}
                        </Badge>
                        <Badge variant="primary" size="sm">Scope: {analysisResult.scope || scopeLabel}</Badge>
                        <Badge
                          variant={analysisResult.status === 'BALANCED' ? 'success' : analysisResult.status === 'CRITICAL_UNDERSTAFFED' ? 'danger' : 'warning'}
                          size="sm"
                        >
                          {String(analysisResult.status || 'Analysis').replace(/_/g, ' ')}
                        </Badge>
                      </>
                    )}
                  </div>
                  </div>
                  <p className="mt-1 text-xs leading-relaxed text-slate-700">{analysisResult.summary}</p>
                  {analysisResult.answer && (
                    <p className="mt-2 text-xs leading-relaxed text-slate-700">{analysisResult.answer}</p>
                  )}
                  {analysisResult.key_findings?.length > 0 && (
                    <ul className="mt-3 list-disc space-y-1 pl-5 text-xs leading-relaxed text-slate-700">
                      {analysisResult.key_findings
                        .filter((finding) => (
                          finding.trim() !== analysisResult.summary?.trim()
                          && finding.trim() !== analysisResult.answer?.trim()
                        ))
                        .map((finding, index) => (
                        <li key={`${index}-${finding}`}>{finding}</li>
                      ))}
                    </ul>
                  )}
                  {analysisResult.recommended_actions?.length > 0 && (
                    <ol className={`mt-3 list-decimal space-y-1 pl-5 text-xs leading-relaxed ${
                      analysisIsNotice ? 'text-amber-950' : 'text-teal-950'
                    }`}>
                      {analysisResult.recommended_actions.map((action, index) => (
                        <li key={`${index}-${action}`}>{action}</li>
                      ))}
                    </ol>
                  )}
                  {analysisResult.ai_narrative && analysisResult.ai_mode === 'gemini_live' && (
                    <p className="mt-3 rounded-lg border border-teal-100 bg-teal-50/70 p-3 text-xs leading-relaxed text-slate-600">
                      {analysisResult.ai_narrative}
                    </p>
                  )}
                </section>
                {!analysisIsNotice && !analysisShowsRadar && (
                  <button
                    type="button"
                    aria-expanded={analysisSnapshotExpanded}
                    onClick={() => setAnalysisSnapshotExpanded((expanded) => !expanded)}
                    className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                  >
                    {analysisSnapshotExpanded ? 'Hide Full Snapshot' : 'Show Full Scope Metrics & Risk Radar'}
                  </button>
                )}
                {showAnalysisSnapshot && (
                  <>
                    <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                      {[
                        ['Active staff', analysisResult.metrics.active_staff],
                        ['Available staff', analysisResult.metrics.available_staff],
                        ['On leave today', analysisResult.metrics.on_leave_today],
                        ['Active bookings', analysisResult.metrics.active_bookings],
                        ['Open tasks', analysisResult.metrics.open_tasks],
                        ['Workload / available staff', analysisResult.metrics.workload_per_available_staff]
                      ].map(([label, value]) => (
                        <div key={label} className="rounded-lg bg-white px-3 py-2">
                          <p className="text-[10px] font-medium text-slate-500">{label}</p>
                          <p className="mt-0.5 text-sm font-bold text-slate-900">{value ?? '—'}</p>
                        </div>
                      ))}
                    </div>
                    <div className="rounded-lg border border-amber-200 bg-amber-50/60 p-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <p className="text-[10px] font-bold uppercase tracking-wide text-amber-900">Overload &amp; SLA Risk Radar</p>
                        <div className="flex gap-1">
                          <Badge variant="danger" size="sm">
                            {analysisResult.metrics.overloaded_staff_count || 0} overloaded
                          </Badge>
                          <Badge variant="default" size="sm">
                            {analysisResult.metrics.underutilized_staff_count || 0} underutilized
                          </Badge>
                          <Badge variant="warning" size="sm">
                            {analysisResult.metrics.sla_at_risk_task_count || 0} SLA at risk
                          </Badge>
                        </div>
                      </div>
                      {analysisResult.workload_radar?.length > 0 && (
                        <div className="mt-2 grid gap-1 sm:grid-cols-2">
                          {analysisResult.workload_radar.map((staff) => (
                            <div key={staff.staff_id} className="flex items-center justify-between gap-2 rounded bg-white/80 px-2 py-1.5 text-[10px]">
                              <span className="font-medium text-slate-700">
                                {staff.staff_name}{staff.designation ? ` (${staff.designation})` : ''}
                                {!String(analysisResult.scope || '').startsWith('Branch:') && staff.branch_name && (
                                  <span className="ml-1 inline-flex rounded-full bg-teal-50 px-1.5 py-0.5 text-[9px] text-teal-800">
                                    {staff.branch_name}
                                  </span>
                                )}
                              </span>
                              <span className="shrink-0 text-slate-500">
                                Index {staff.workload_index} · {staff.open_tasks} open · {staff.overdue_tasks} overdue · {staff.blocked_tasks} blocked
                              </span>
                            </div>
                          ))}
                        </div>
                      )}
                      {analysisResult.sla_at_risk_tasks?.length > 0 && (
                        <div className="mt-3 space-y-1">
                          {analysisResult.sla_at_risk_tasks.slice(0, 5).map((task) => (
                            <p key={task.task_id} className="text-[10px] text-rose-800">
                              {task.overdue ? 'Overdue' : 'Due soon'} · {task.title} · due {formatDate(task.due_date)}
                            </p>
                          ))}
                        </div>
                      )}
                    </div>
                  </>
                )}
              </div>
            ) : !analysisError && (
              <p className="rounded-lg border border-dashed border-slate-300 bg-white/70 px-4 py-5 text-center text-xs text-slate-500">
                Run an analysis to view live scoped workload metrics and recommendations.
              </p>
            )}
            </section>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-5 py-4 shadow-sm">
            <div className="flex items-center gap-3">
              <div className="rounded-lg bg-teal-50 p-2 text-teal-700"><Clock className="h-5 w-5" /></div>
              <div>
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Attendance records today</p>
                <p className="text-sm font-bold text-slate-900">
                  {attendanceError ? '—' : attendanceCheckedInCount}
                  <span className="ml-1 font-normal text-slate-500">checked in</span>
                </p>
              </div>
            </div>
            <p className="text-xs text-slate-500">
              {attendanceError
                ? 'Attendance count unavailable'
                : `${attendanceDate ? formatDate(attendanceDate) : 'Current date'} · ${todayAttendanceRecords.length} real attendance record${todayAttendanceRecords.length === 1 ? '' : 's'} in scope`}
            </p>
          </div>
        </div>
      )}

      {activeTab === 'staff_productivity' && isStaff && (
        <section className="space-y-6">
          <div className="flex flex-col gap-3 xl:flex-row xl:items-end xl:justify-between">
            <div>
            <h2 className="text-lg font-bold text-slate-900">My Productivity</h2>
            <p className="mt-1 text-xs text-slate-500">A personal view of your tasks and attendance activity from live records.</p>
            </div>
            <div className="flex flex-wrap items-end gap-2" aria-label="Personal analytics filters">
              <div className="inline-flex rounded-lg border border-slate-200 bg-white p-1 shadow-sm" aria-label="Personal analytics date range">
                {ANALYTICS_RANGES.map((range) => (
                  <button
                    key={range.value}
                    type="button"
                    aria-pressed={analyticsRange === range.value}
                    onClick={() => setAnalyticsRange(range.value)}
                    className={`rounded-md px-3 py-1.5 text-xs font-semibold transition-colors ${
                      analyticsRange === range.value
                        ? 'bg-teal-600 text-white'
                        : 'text-slate-600 hover:bg-slate-100'
                    }`}
                  >
                    {range.label}
                  </button>
                ))}
              </div>
              <label className="space-y-1 text-[10px] font-semibold text-slate-600">
                Priority
                <select
                  value={analyticsPriorityFilter}
                  onChange={(event) => setAnalyticsPriorityFilter(event.target.value)}
                  className="block min-w-28 rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs font-normal text-slate-700"
                >
                  <option value="ALL">All priorities</option>
                  {['Urgent', 'High', 'Medium', 'Low'].map((priority) => (
                    <option key={priority} value={priority}>{priority}</option>
                  ))}
                </select>
              </label>
              {analyticsFiltersActive && (
                <Button type="button" variant="ghost" size="sm" onClick={resetAnalyticsFilters}>
                  Reset Filters
                </Button>
              )}
            </div>
          </div>

          {taskDataSource === 'unavailable' && (
            <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-700">
              {taskError || 'Your task analytics are unavailable.'}
            </p>
          )}
          {attendanceError && (
            <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-700">
              {attendanceError}
            </p>
          )}

          <div data-tour-id="tour-staff-kpis" className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <MetricCard
              title="My Total Tasks"
              value={taskMetricsUnavailable ? '—' : analyticsTasks.length}
              subtext="Matching selected filters"
              icon={CheckSquare}
              variant="navy"
              loading={loadingTasks}
            />
            <MetricCard
              title="Completion Rate"
              value={taskMetricsUnavailable ? '—' : `${personalCompletionRate}%`}
              subtext="Completed personal tasks"
              icon={TrendingUp}
              variant="emerald"
              loading={loadingTasks}
            />
            <MetricCard
              title="In Progress / Blocked"
              value={taskMetricsUnavailable ? '—' : `${personalInProgressCount} / ${personalBlockedCount}`}
              subtext="Active / waiting on dependency"
              icon={Clock}
              variant="amber"
              loading={loadingTasks}
            />
            <MetricCard
              title={analyticsRange === 'all' ? 'My Attendance Days (available)' : `My Attendance Days (${analyticsRange}D)`}
              value={attendanceError ? '—' : personalAttendanceDays}
              subtext="Recorded attendance in selected range"
              icon={Calendar}
              variant="teal"
              loading={loadingAttendance}
            />
          </div>

          <div data-tour-id="tour-staff-analytics" className="grid grid-cols-1 gap-5 xl:grid-cols-2">
            <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="mb-3">
                <h3 className="text-sm font-bold text-slate-900">My Task Status Distribution</h3>
                <p className="mt-1 text-xs text-slate-500">Click a slice to open that status in My Personal Tasks.</p>
              </div>
              {loadingTasks ? (
                <p className="flex h-[280px] items-center justify-center text-sm text-slate-500">Loading your tasks…</p>
              ) : taskMetricsUnavailable ? (
                <p className="flex h-[280px] items-center justify-center text-sm text-slate-500">Your task data is unavailable.</p>
              ) : analyticsTasks.length === 0 ? (
                <p className="flex h-[280px] items-center justify-center rounded-lg bg-slate-50 text-sm text-slate-500">No personal task records yet.</p>
              ) : (
                <ResponsiveContainer width="100%" height={280}>
                  <PieChart>
                    <Pie
                      data={personalTaskStatusData}
                      dataKey="value"
                      nameKey="name"
                      innerRadius={62}
                      outerRadius={92}
                      paddingAngle={3}
                      label={({ name, percent }) => `${name} ${Math.round((percent || 0) * 100)}%`}
                      labelLine={false}
                      onClick={(entry) => {
                        const chartStatus = entry?.payload?.status || entry?.status;
                        if (!chartStatus) return;
                        setStatusFilter(chartStatus);
                        handleTabChange('personal');
                      }}
                      style={{ cursor: 'pointer' }}
                    >
                      {personalTaskStatusData.map((entry, index) => (
                        <Cell key={entry.status} fill={TASK_CHART_COLORS[index]} />
                      ))}
                    </Pie>
                    <Tooltip />
                    <Legend />
                  </PieChart>
                </ResponsiveContainer>
              )}
            </section>

            <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="mb-3">
                <h3 className="text-sm font-bold text-slate-900">My Tasks by Priority</h3>
                <p className="mt-1 text-xs text-slate-500">Priority mix for tasks assigned to your account.</p>
              </div>
              {loadingTasks ? (
                <p className="flex h-[280px] items-center justify-center text-sm text-slate-500">Loading your priorities…</p>
              ) : taskMetricsUnavailable ? (
                <p className="flex h-[280px] items-center justify-center text-sm text-slate-500">Your task data is unavailable.</p>
              ) : analyticsTasks.length === 0 ? (
                <p className="flex h-[280px] items-center justify-center rounded-lg bg-slate-50 text-sm text-slate-500">No personal task records yet.</p>
              ) : (
                <ResponsiveContainer width="100%" height={280}>
                  <BarChart data={personalPriorityData} margin={{ top: 16, right: 12, bottom: 8, left: 8 }}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="name" tick={{ fontSize: 10 }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend />
                    <Bar dataKey="count" name="Tasks" radius={[5, 5, 0, 0]}>
                      {personalPriorityData.map((entry) => (
                        <Cell key={entry.name} fill={PRIORITY_CHART_COLORS[entry.name]} />
                      ))}
                      <LabelList dataKey="count" position="top" fill="#475569" fontSize={10} />
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              )}
            </section>

            <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm xl:col-span-2">
              <div className="mb-3">
                <h3 className="text-sm font-bold text-slate-900">My Task &amp; Attendance Activity</h3>
                <p className="mt-1 text-xs text-slate-500">
                  Daily tasks created, tasks completed, and attendance over the selected {analyticsWindowDays}-day window.
                </p>
              </div>
              {loadingTasks || loadingAttendance ? (
                <p className="flex h-[300px] items-center justify-center text-sm text-slate-500">Loading your recent activity…</p>
              ) : taskMetricsUnavailable || attendanceError ? (
                <p className="flex h-[300px] items-center justify-center text-sm text-slate-500">Recent activity is unavailable.</p>
              ) : (
                <ResponsiveContainer width="100%" height={300}>
                  <AreaChart data={personalActivityData} margin={{ top: 12, right: 16, bottom: 4, left: 0 }}>
                    <defs>
                      <linearGradient id="myTaskActivityGradient" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#0d9488" stopOpacity={0.35} />
                        <stop offset="95%" stopColor="#0d9488" stopOpacity={0.02} />
                      </linearGradient>
                      <linearGradient id="myAttendanceActivityGradient" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#38bdf8" stopOpacity={0.25} />
                        <stop offset="95%" stopColor="#38bdf8" stopOpacity={0.02} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="day" tick={{ fontSize: 10 }} minTickGap={18} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend />
                    <Area
                      type="monotone"
                      dataKey="tasksCreated"
                      name="Tasks Created"
                      stroke="#0d9488"
                      fill="url(#myTaskActivityGradient)"
                      strokeWidth={2}
                    />
                    <Area
                      type="monotone"
                      dataKey="tasksCompleted"
                      name="Tasks Completed"
                      stroke="#059669"
                      fill="#059669"
                      fillOpacity={0.12}
                      strokeWidth={2}
                    />
                    <Area
                      type="monotone"
                      dataKey="attendance"
                      name="Attendance"
                      stroke="#0284c7"
                      fill="url(#myAttendanceActivityGradient)"
                      strokeWidth={2}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              )}
            </section>
          </div>
        </section>
      )}

      <ConfirmActionModal
        isOpen={Boolean(pendingConfirmation)}
        onCancel={() => {
          if (pendingConfirmation?.type === 'reassign') setIsReassignModalOpen(true);
          setPendingConfirmation(null);
        }}
        onConfirm={confirmPendingAction}
        title={
          pendingConfirmation?.type === 'leave'
            ? `${pendingConfirmation.decision} leave request?`
            : pendingConfirmation?.type === 'complete'
            ? 'Complete this task?'
            : pendingConfirmation?.type === 'reopen'
            ? 'Reopen completed task?'
            : 'Approve task reassignment?'
        }
        description={
          pendingConfirmation?.type === 'leave'
            ? `${pendingConfirmation.leave.leave_type} · ${formatDate(pendingConfirmation.leave.start_date)} – ${formatDate(pendingConfirmation.leave.end_date)}`
            : pendingConfirmation?.type === 'complete'
            ? pendingConfirmation.task.title
            : pendingConfirmation?.type === 'reopen'
            ? 'A manager reason of at least five characters is required.'
            : pendingConfirmation?.task?.title
        }
        confirmLabel={
          pendingConfirmation?.type === 'leave'
            ? pendingConfirmation.decision
            : pendingConfirmation?.type === 'complete'
            ? 'Complete Task'
            : pendingConfirmation?.type === 'reopen'
            ? 'Reopen Task'
            : 'Confirm Reassignment'
        }
        variant={pendingConfirmation?.type === 'leave' && pendingConfirmation.decision === 'Approved' ? 'primary' : 'danger'}
        loading={
          Boolean(pendingConfirmation?.leave && reviewingLeaveId === pendingConfirmation.leave.leave_id)
          || Boolean(pendingConfirmation?.task && updatingTaskIds.has(pendingConfirmation.task.task_id))
          || isSavingReassignment
        }
        disabled={
          pendingConfirmation?.type === 'reopen' && completionOutcomeNotes.trim().length < 5
          || pendingConfirmation?.type === 'reassign' && !reassignEmployeeId
        }
      >
        {pendingConfirmation?.type === 'leave' && pendingConfirmation.leave.coverage_warning && (
          <div className="mb-3 rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900">
            <p className="font-bold">Branch coverage warning</p>
            <p className="mt-1">{pendingConfirmation.leave.coverage_warning_message}</p>
          </div>
        )}
        {pendingConfirmation?.type === 'complete' && (
          <label className="block space-y-1 text-xs font-semibold text-slate-700">
            Outcome notes (optional)
            <textarea
              maxLength={1000}
              rows={3}
              value={completionOutcomeNotes}
              onChange={(event) => setCompletionOutcomeNotes(event.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs font-normal"
              placeholder="Record the task outcome or follow-up result"
            />
          </label>
        )}
        {pendingConfirmation?.type === 'reopen' && (
          <label className="block space-y-1 text-xs font-semibold text-slate-700">
            Manager reason *
            <textarea
              required
              minLength={5}
              maxLength={300}
              rows={3}
              value={completionOutcomeNotes}
              onChange={(event) => setCompletionOutcomeNotes(event.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs font-normal"
              placeholder="Why does this completed task need reopening?"
            />
          </label>
        )}
        {pendingConfirmation?.type === 'reassign' && (
          <p className="text-xs text-slate-600">
            Assign to {reassignEmployees.find((employee) => String(employee.id) === String(reassignEmployeeId))?.full_name || 'the selected staff member'}?
            The reassignment request will be cleared after this approval.
          </p>
        )}
      </ConfirmActionModal>

      <Modal
        isOpen={Boolean(taskTimeline)}
        onClose={() => setTaskTimeline(null)}
        title={`Task activity · ${taskTimeline?.task?.title || ''}`}
        subtitle="Chronological, role-scoped activity trail."
        maxWidth="max-w-2xl"
      >
        {taskTimeline?.loading ? (
          <p className="py-8 text-center text-xs text-slate-500">Loading task activity…</p>
        ) : taskTimelineError ? (
          <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">{taskTimelineError}</p>
        ) : taskTimeline?.entries?.length ? (
          <ol className="space-y-3">
            {taskTimeline.entries.map((entry, index) => (
              <li key={`${entry.created_at}-${index}`} className="border-l-2 border-teal-200 pl-3">
                <p className="text-xs font-semibold text-slate-800">{entry.action.replace(/_/g, ' ')}</p>
                <p className="mt-0.5 text-[10px] text-slate-500">
                  {entry.role || 'System'} · {entry.created_at}
                </p>
                {entry.details && <p className="mt-1 text-xs text-slate-600">{entry.details}</p>}
              </li>
            ))}
          </ol>
        ) : (
          <p className="py-8 text-center text-xs text-slate-500">No activity has been recorded for this task yet.</p>
        )}
      </Modal>

      <GuidedTour
        steps={tourSteps}
        role={roleLabel}
        userId={user?.id ?? user?.userId}
        moduleKey="workforce"
        onNavigate={handleTabChange}
        replayKey={tourReplayKey}
      />
    </div>
  );
};
