import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { useAuth } from '../../context/AuthContext';
import { ROLES } from '../../utils/rolePermissions';
import {
  AlertCircle,
  Award,
  Building,
  CheckCircle2,
  Clock,
  Edit,
  Eye,
  Filter,
  Mail,
  Phone,
  RefreshCw,
  Search,
  UserPlus,
  Users
} from 'lucide-react';
import { PageHeader } from '../../components/common/PageHeader';
import { MetricCard } from '../../components/common/MetricCard';
import { Badge } from '../../components/common/Badge';
import { Button } from '../../components/common/Button';
import { Modal } from '../../components/common/Modal';
import { ConfirmActionModal } from '../../components/common/ConfirmActionModal';
import { Drawer } from '../../components/common/Drawer';
import { EmptyState } from '../../components/common/EmptyState';
import api from '../../api/client';
import { fetchBranchesLive } from '../../api/authApi';
import { formatNumber } from '../../utils/formatters';

const DESIGNATION_PRESETS = [
  'Travel Consultant',
  'Senior Travel Advisor',
  'Holiday Package Specialist',
  'Visa & Documentation Executive',
  'Ticketing & Reservations Officer',
  'Customer Support Executive',
  'Tour Operations Coordinator',
  'Branch Accounts Associate',
  'Sales & Leads Executive'
];
const DEPARTMENT_PRESETS = [
  'Operations',
  'Bookings & Reservations',
  'Sales & Customer Relations',
  'Visa & Documentation',
  'Tour Packages & Itineraries',
  'Customer Support',
  'Finance & Billing',
  'Marketing & Promotions'
];
const CUSTOM_DESIGNATION = '__custom_designation__';
const CUSTOM_DEPARTMENT = '__custom_department__';
const DEFAULT_WORK_CAPABILITIES = {
  claim_unassigned_pool: true,
  handle_urgent_vip_escalations: false,
  execute_branch_audit_checklists: false
};

const isRecordActive = (record) =>
  record.is_active !== 0 && record.is_active !== false
  && record.is_active !== '0' && record.is_active !== 'false';

const getSystemRoleLabel = (role) => {
  const normalized = String(role || '').trim().toLowerCase().replace(/_/g, ' ');
  if (normalized === 'franchise owner') return 'Franchise Owner';
  if (normalized === 'branch manager' || normalized === 'franchise manager') return 'Branch Manager';
  if (normalized === 'staff') return 'Staff';
  return String(role || 'Unknown Role');
};

const getApiErrorMessage = (error, fallback) => {
  const detail = error?.response?.data?.detail;
  if (Array.isArray(detail)) return detail.map((item) => item.msg).filter(Boolean).join(', ') || fallback;
  return (typeof detail === 'string' && detail) || error?.message || fallback;
};

const createEmptyForm = (branchId = '') => ({
  full_name: '',
  email: '',
  title: 'Travel Consultant',
  department: 'Operations',
  branch_id: branchId ? String(branchId) : '',
  phone: '',
  shift_timing: '09:30 AM - 06:30 PM',
  employee_code: '',
  work_capabilities: { ...DEFAULT_WORK_CAPABILITIES }
});

const normalizeStaffPhone = (value) => String(value || '').replace(/[\s-]/g, '');
const normalizeWorkCapabilities = (value) => {
  let capabilities = value;
  if (typeof capabilities === 'string') {
    try {
      capabilities = JSON.parse(capabilities);
    } catch {
      capabilities = null;
    }
  }
  return Object.fromEntries(
    Object.entries(DEFAULT_WORK_CAPABILITIES).map(([key, defaultValue]) => [
      key,
      typeof capabilities?.[key] === 'boolean' ? capabilities[key] : defaultValue
    ])
  );
};
const fullNamePattern = /^[A-Za-z][A-Za-z\s.'-]{1,79}$/;
const indianPhonePattern = /^[6-9]\d{9}$/;
const e164PhonePattern = /^\+[1-9]\d{9,14}$/;
const employeeCodePattern = /^[A-Za-z0-9][A-Za-z0-9-]*$/;

export const StaffManagement = () => {
  const { user, role, selectedBranch } = useAuth();
  const isFranchiseOwner = role === ROLES.FRANCHISE_OWNER;
  const isBranchManager = role === ROLES.BRANCH_MANAGER || role === 'Franchise Manager';
  const isSuperAdmin = role === ROLES.SUPER_ADMIN;
  const canManageStaff = isFranchiseOwner || isBranchManager || isSuperAdmin;
  const branchScope = isFranchiseOwner
    ? user?.franchiseName || 'Your franchise'
    : isBranchManager
    ? user?.branchName || 'Your branch'
    : selectedBranch || 'All Branches';

  const [staffList, setStaffList] = useState([]);
  const [branches, setBranches] = useState([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [updatingUserId, setUpdatingUserId] = useState(null);
  const [error, setError] = useState('');
  const [formError, setFormError] = useState('');
  const [notice, setNotice] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [deptFilter, setDeptFilter] = useState('All');
  const [roleFilter, setRoleFilter] = useState('All');
  const [branchFilter, setBranchFilter] = useState('All');
  const [isAddOpen, setIsAddOpen] = useState(false);
  const [isEditOpen, setIsEditOpen] = useState(false);
  const [isDrawerOpen, setIsDrawerOpen] = useState(false);
  const [selectedStaff, setSelectedStaff] = useState(null);
  const [confirmingDeactivation, setConfirmingDeactivation] = useState(null);
  const [formData, setFormData] = useState(createEmptyForm());
  const [fieldErrors, setFieldErrors] = useState({});
  const [onboardingPass, setOnboardingPass] = useState(null);
  const [copyError, setCopyError] = useState('');

  const loadStaff = useCallback(async () => {
    setLoading(true);
    setError('');
    const errors = [];
    let branchRows = [];
    let selectedBranchId = null;

    try {
      branchRows = await fetchBranchesLive();
      if (!Array.isArray(branchRows)) throw new Error('The branch service returned an unexpected response.');
    } catch (requestError) {
      errors.push(getApiErrorMessage(requestError, 'Could not load authorized branches.'));
    }

    const params = {};
    if (isSuperAdmin && selectedBranch && selectedBranch !== 'All Branches') {
      const selected = branchRows.find(
        (branch) => branch.branch_name?.trim().toLowerCase() === selectedBranch.trim().toLowerCase()
      );
      if (!selected) {
        setBranches(branchRows);
        setStaffList([]);
        setError(errors.concat(`Could not resolve the selected branch "${selectedBranch}".`).join(' '));
        setLoading(false);
        return false;
      }
      selectedBranchId = selected.branch_id;
      params.branch_id = selectedBranchId;
    } else if (isBranchManager && user?.branchId != null) {
      params.branch_id = user.branchId;
      selectedBranchId = user.branchId;
    } else if (isBranchManager && user?.branchId == null) {
      setBranches(branchRows);
      setStaffList([]);
      setError(errors.concat('Your account is missing its branch scope.').join(' '));
      setLoading(false);
      return false;
    }

    if (isFranchiseOwner && user?.franchiseId == null) {
      setBranches(branchRows);
      setStaffList([]);
      setError(errors.concat('Your account is missing its franchise scope.').join(' '));
      setLoading(false);
      return false;
    }

    try {
      const response = await api.get('/workforce/staff', {
        params: { ...params, include_leadership: true }
      });
      if (!Array.isArray(response.data?.staff)) {
        throw new Error('The staff service returned an unexpected response.');
      }

      let scopedRows = response.data.staff;
      if (isFranchiseOwner) {
        scopedRows = scopedRows.filter(
          (staff) => String(staff.franchise_id) === String(user.franchiseId)
        );
      } else if (isBranchManager) {
        scopedRows = scopedRows.filter(
          (staff) => String(staff.branch_id) === String(user.branchId)
        );
      } else if (selectedBranchId != null) {
        scopedRows = scopedRows.filter(
          (staff) => String(staff.branch_id) === String(selectedBranchId)
        );
      }
      setBranches(branchRows);
      setStaffList(scopedRows);
      setError(errors.join(' '));
      return true;
    } catch (requestError) {
      setBranches(branchRows);
      setStaffList([]);
      setError([errors.join(' '), getApiErrorMessage(requestError, 'Could not load staff members.')].filter(Boolean).join(' '));
      return false;
    } finally {
      setLoading(false);
    }
  }, [isBranchManager, isFranchiseOwner, isSuperAdmin, selectedBranch, user?.branchId, user?.franchiseId]);

  useEffect(() => {
    loadStaff();
  }, [loadStaff]);

  const scopedBranchOptions = useMemo(
    () => branches.filter((branch) => {
      if (isFranchiseOwner) return String(branch.franchise_id) === String(user?.franchiseId);
      if (isBranchManager) return String(branch.branch_id) === String(user?.branchId);
      if (isSuperAdmin && selectedBranch && selectedBranch !== 'All Branches') {
        return branch.branch_name?.trim().toLowerCase() === selectedBranch.trim().toLowerCase();
      }
      return true;
    }),
    [branches, isBranchManager, isFranchiseOwner, isSuperAdmin, selectedBranch, user?.branchId, user?.franchiseId]
  );
  const branchOptions = useMemo(
    () => scopedBranchOptions.filter(isRecordActive),
    [scopedBranchOptions]
  );

  const filteredStaff = useMemo(() => staffList.filter((staff) => {
    const query = searchQuery.trim().toLowerCase();
    const matchesSearch = !query || [
      staff.full_name,
      staff.employee_code,
      staff.title,
      staff.department,
      staff.branch_name,
      staff.email
    ].some((value) => String(value || '').toLowerCase().includes(query));
    const matchesDept = deptFilter === 'All' || staff.department === deptFilter;
    const matchesRole = roleFilter === 'All' || getSystemRoleLabel(staff.role) === roleFilter;
    const matchesBranch = branchFilter === 'All'
      || String(staff.branch_id) === branchFilter;
    return matchesSearch && matchesDept && matchesRole && matchesBranch;
  }), [branchFilter, deptFilter, roleFilter, searchQuery, staffList]);

  const departments = useMemo(() => Array.from(new Set(
    staffList.map((staff) => staff.department).filter(Boolean)
  )).sort(), [staffList]);
  const directoryRoles = useMemo(() => {
    const roleOrder = ['Franchise Owner', 'Branch Manager', 'Staff'];
    const visibleRoles = new Set(staffList.map((staff) => getSystemRoleLabel(staff.role)));
    return roleOrder.filter((directoryRole) => visibleRoles.has(directoryRole));
  }, [staffList]);
  const directoryFiltersActive = Boolean(
    searchQuery.trim()
    || deptFilter !== 'All'
    || roleFilter !== 'All'
    || branchFilter !== 'All'
  );
  const resetDirectoryFilters = () => {
    setSearchQuery('');
    setDeptFilter('All');
    setRoleFilter('All');
    setBranchFilter('All');
  };

  const totalCount = staffList.length;
  const activeCount = staffList.filter(isRecordActive).length;
  const inactiveCount = totalCount - activeCount;

  const handleOpenAdd = () => {
    const branchId = isBranchManager
      ? user?.branchId
      : branchOptions.length === 1
      ? branchOptions[0].branch_id
      : '';
    setFormData(createEmptyForm(branchId));
    setFormError('');
    setFieldErrors({});
    setNotice('');
    setIsAddOpen(true);
  };

  const validateStaffForm = () => {
    const errors = {};
    const name = String(formData.full_name || '').trim();
    const email = String(formData.email || '').trim();
    const phone = normalizeStaffPhone(formData.phone);
    const title = String(formData.title || '').trim();
    const department = String(formData.department || '').trim();
    const isCustomTitle = !DESIGNATION_PRESETS.includes(formData.title);
    const isCustomDepartment = !DEPARTMENT_PRESETS.includes(formData.department);

    if (!fullNamePattern.test(name)) {
      errors.full_name = 'Enter 2-80 letters; names may include spaces, periods, apostrophes, or hyphens.';
    }
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) {
      errors.email = 'Enter a valid email address.';
    }
    if (phone && !indianPhonePattern.test(phone) && !e164PhonePattern.test(phone)) {
      errors.phone = 'Use a 10-digit Indian mobile number or an E.164 number.';
    }
    if (formData.employee_code.trim() && !employeeCodePattern.test(formData.employee_code.trim())) {
      errors.employee_code = 'Use only letters, numbers, and hyphens.';
    }
    if (!title || (isCustomTitle && (title.length < 2 || title.length > 60))) {
      errors.title = 'Enter a designation between 2 and 60 characters.';
    }
    if (isCustomDepartment && (department.length < 2 || department.length > 50)) {
      errors.department = 'Enter a department between 2 and 50 characters.';
    }
    setFieldErrors(errors);
    return Object.keys(errors).length === 0;
  };

  const handleSaveAdd = async (event) => {
    event.preventDefault();
    setFormError('');
    setNotice('');
    if (!validateStaffForm()) return;
    setSaving(true);
    try {
      const response = await api.post('/workforce/staff', {
        full_name: formData.full_name.trim(),
        email: formData.email.trim().toLowerCase(),
        title: formData.title.trim(),
        department: formData.department.trim(),
        branch_id: Number(formData.branch_id),
        phone: normalizeStaffPhone(formData.phone) || null,
        shift_timing: formData.shift_timing.trim(),
        employee_code: formData.employee_code.trim() || null,
        work_capabilities: formData.work_capabilities
      });
      setIsAddOpen(false);
      if (response.data?.temporaryPassword && response.data?.inviteUrl) {
        setOnboardingPass({
          fullName: formData.full_name.trim(),
          email: formData.email.trim().toLowerCase(),
          temporaryPassword: response.data.temporaryPassword,
          inviteUrl: `${window.location.origin}${response.data.inviteUrl}`
        });
      } else {
        setNotice(response.data?.message || 'Staff account created.');
      }
      await loadStaff();
    } catch (requestError) {
      setFormError(getApiErrorMessage(requestError, 'Could not create the staff account.'));
    } finally {
      setSaving(false);
    }
  };

  const copyOnboardingDetails = async () => {
    if (!onboardingPass) return;
    const details = [
      `TravelSphere staff onboarding for ${onboardingPass.fullName}`,
      `Email: ${onboardingPass.email}`,
      `Setup link: ${onboardingPass.inviteUrl}`,
      `Temporary password: ${onboardingPass.temporaryPassword}`,
      'Simulated in-app — no external email sent'
    ].join('\n');
    try {
      await navigator.clipboard.writeText(details);
      setCopyError('');
    } catch {
      setCopyError('Clipboard access is unavailable. Copy the details manually.');
    }
  };

  const handleOpenEdit = (staff) => {
    if (!canManageStaff || getSystemRoleLabel(staff.role) !== 'Staff') return;
    setSelectedStaff(staff);
    setFormData({
      ...createEmptyForm(),
      full_name: String(staff.full_name || ''),
      email: String(staff.email || ''),
      title: String(staff.title || '').trim() || 'Travel Consultant',
      department: String(staff.department || '').trim() || 'Operations',
      branch_id: staff.branch_id == null ? '' : String(staff.branch_id),
      phone: normalizeStaffPhone(staff.phone),
      shift_timing: String(staff.shift_timing || '').trim(),
      employee_code: String(staff.employee_code || '').trim(),
      work_capabilities: normalizeWorkCapabilities(staff.work_capabilities)
    });
    setFormError('');
    setNotice('');
    setFieldErrors({});
    setIsEditOpen(true);
  };

  const handleSaveEdit = async (event) => {
    event.preventDefault();
    if (!selectedStaff) return;
    setFormError('');
    setNotice('');
    if (!validateStaffForm()) return;
    setSaving(true);
    try {
      await api.put(`/workforce/staff/${selectedStaff.id}`, {
        full_name: formData.full_name.trim(),
        title: formData.title.trim(),
        phone: normalizeStaffPhone(formData.phone) || null,
        department: formData.department.trim(),
        shift_timing: String(formData.shift_timing || '').trim(),
        work_capabilities: formData.work_capabilities
      });
      setIsEditOpen(false);
      setNotice('Staff profile updated.');
      await loadStaff();
    } catch (requestError) {
      setFormError(getApiErrorMessage(requestError, 'Could not update this staff profile.'));
    } finally {
      setSaving(false);
    }
  };

  const handleToggleActive = async (staff) => {
    if (!canManageStaff || getSystemRoleLabel(staff.role) !== 'Staff') return;
    if (isRecordActive(staff)) {
      setConfirmingDeactivation(staff);
      return;
    }
    return updateStaffActive(staff);
  };

  const updateStaffActive = async (staff) => {
    setError('');
    setNotice('');
    setUpdatingUserId(staff.id);
    try {
      await api.put(`/workforce/staff/${staff.id}`, { is_active: !isRecordActive(staff) });
      setNotice(`${staff.full_name} account ${isRecordActive(staff) ? 'deactivated' : 'activated'}.`);
      await loadStaff();
    } catch (requestError) {
      setError(getApiErrorMessage(requestError, 'Could not update this staff account status.'));
    } finally {
      setUpdatingUserId(null);
    }
  };

  const updateFormField = (field, value) =>
    setFormData((current) => ({ ...current, [field]: value }));

  const sharedInputClass = 'w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500';

  return (
    <div className="space-y-6">
      <PageHeader
        title="Staff Directory"
        subtitle="Manage live employee profiles, job designations and branch assignments."
        breadcrumbs={[
          { label: 'Overview', href: '/dashboard' },
          { label: 'Staff & HR Management' }
        ]}
        badge={
          <Badge variant="primary" size="sm">
            Scope: {branchScope}
          </Badge>
        }
        actions={canManageStaff && (
          <Button
            variant="primary"
            size="md"
            icon={UserPlus}
            onClick={handleOpenAdd}
            disabled={loading || branchOptions.length === 0}
          >
            Add Staff Member
          </Button>
        )}
      />

      {notice && (
        <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs text-emerald-800">
          {notice}
        </div>
      )}
      {error && (
        <div role="alert" className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <p>{error}</p>
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard title="Directory Members" value={loading ? '—' : formatNumber(totalCount)} subtext="Live scoped profiles" icon={Users} variant="teal" loading={loading} />
        <MetricCard title="Active Accounts" value={loading ? '—' : formatNumber(activeCount)} subtext="Enabled directory access" icon={CheckCircle2} variant="emerald" loading={loading} />
        <MetricCard title="Inactive Accounts" value={loading ? '—' : formatNumber(inactiveCount)} subtext="Disabled directory access" icon={Clock} variant="amber" loading={loading} />
        <MetricCard title="Departments" value={loading ? '—' : formatNumber(departments.length)} subtext="Represented in this scope" icon={Award} variant="navy" loading={loading} />
      </div>

      <div className="overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-sm">
        <div className="flex flex-col justify-between gap-3 border-b border-slate-100 p-4 sm:flex-row sm:items-center sm:p-5">
          <div className="relative w-full sm:w-80">
            <Search className="absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="search"
              placeholder="Search name, code, job designation..."
              value={searchQuery}
              onChange={(event) => setSearchQuery(event.target.value)}
              className="w-full rounded-xl border border-slate-200 bg-slate-50 py-2 pl-9 pr-3.5 text-xs focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500 sm:text-sm"
            />
          </div>
          <div className="flex items-center gap-2">
            <Filter className="h-4 w-4 text-slate-400" />
            <select
              value={deptFilter}
              onChange={(event) => setDeptFilter(event.target.value)}
              className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-700 focus:outline-none focus:ring-2 focus:ring-teal-500 sm:text-sm"
            >
              <option value="All">All Departments</option>
              {departments.map((department) => <option key={department} value={department}>{department}</option>)}
            </select>
            <select
              aria-label="Filter by system role"
              value={roleFilter}
              onChange={(event) => setRoleFilter(event.target.value)}
              className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-700 focus:outline-none focus:ring-2 focus:ring-teal-500 sm:text-sm"
            >
              <option value="All">All Roles</option>
              {directoryRoles.map((directoryRole) => (
                <option key={directoryRole} value={directoryRole}>{directoryRole}</option>
              ))}
            </select>
            {(isSuperAdmin || isFranchiseOwner) && (
              <select
                aria-label="Filter by branch"
                value={branchFilter}
                onChange={(event) => setBranchFilter(event.target.value)}
                className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-700 focus:outline-none focus:ring-2 focus:ring-teal-500 sm:text-sm"
              >
                <option value="All">All Branches</option>
                {scopedBranchOptions.map((branch) => (
                  <option key={branch.branch_id} value={branch.branch_id}>{branch.branch_name}</option>
                ))}
              </select>
            )}
            {directoryFiltersActive && (
              <Button type="button" variant="ghost" size="sm" onClick={resetDirectoryFilters}>
                Reset Filters
              </Button>
            )}
            <Button type="button" variant="secondary" size="sm" icon={RefreshCw} onClick={loadStaff} loading={loading}>
              Refresh
            </Button>
          </div>
        </div>

        {loading ? (
          <p className="px-4 py-12 text-center text-sm text-slate-500">Loading staff directory…</p>
        ) : filteredStaff.length === 0 ? (
          <EmptyState
            title={staffList.length ? 'No staff members found' : 'No staff records in this scope'}
            description={staffList.length
              ? 'Adjust your search, department, role, or branch filters.'
              : 'Staff profiles will appear here when the authorized backend scope contains records.'}
            onReset={staffList.length ? resetDirectoryFilters : undefined}
            actionLabel={!staffList.length && canManageStaff && branchOptions.length ? 'Add Staff Member' : undefined}
            onAction={!staffList.length && canManageStaff && branchOptions.length ? handleOpenAdd : undefined}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[860px] text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-[10px] uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-4 py-3 font-semibold">Staff Member</th>
                  <th className="px-4 py-3 font-semibold">System Role & Job Designation</th>
                  <th className="px-4 py-3 font-semibold">Branch</th>
                  <th className="px-4 py-3 font-semibold">Shift Timing</th>
                  <th className="px-4 py-3 font-semibold">Leave Balance</th>
                  <th className="px-4 py-3 font-semibold">Account Status</th>
                  <th className="px-4 py-3 text-right font-semibold">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredStaff.map((staff) => {
                  const active = isRecordActive(staff);
                  const systemRole = getSystemRoleLabel(staff.role);
                  const isStaffRecord = systemRole === 'Staff';
                  return (
                    <tr key={staff.id} className="transition-colors hover:bg-slate-50/80">
                      <td className="px-4 py-3.5">
                        <span className="block font-bold text-slate-900">{staff.full_name || '—'}</span>
                        <span className="text-[10px] text-slate-400">{staff.employee_code || '—'} · {staff.phone || 'No phone'}</span>
                      </td>
                      <td className="px-4 py-3.5">
                        <div className="mb-1 flex flex-wrap items-center gap-1.5">
                          <Badge variant={isStaffRecord ? 'primary' : 'warning'} size="sm">{systemRole}</Badge>
                          <span className="font-medium text-slate-800">{staff.title || '—'}</span>
                        </div>
                        <span className="text-[11px] text-slate-500">{staff.department || '—'}</span>
                      </td>
                      <td className="px-4 py-3.5 font-medium text-slate-700">{staff.branch_name || '—'}</td>
                      <td className="px-4 py-3.5 text-slate-600">{staff.shift_timing || '—'}</td>
                      <td className="px-4 py-3.5 text-slate-700">{staff.leave_balance ?? '—'} days</td>
                      <td className="px-4 py-3.5">
                        <Badge variant={active ? 'success' : 'danger'} size="sm" dot>{active ? 'Active' : 'Inactive'}</Badge>
                      </td>
                      <td className="px-4 py-3.5 text-right">
                        <div className="flex items-center justify-end gap-1">
                          <button
                            type="button"
                            onClick={() => {
                              setSelectedStaff(staff);
                              setIsDrawerOpen(true);
                            }}
                            className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-teal-600"
                            title="View Profile"
                            aria-label={`View ${staff.full_name} profile`}
                          >
                            <Eye className="h-4 w-4" />
                          </button>
                          {canManageStaff && isStaffRecord && (
                            <>
                              <button
                                type="button"
                                onClick={() => handleOpenEdit(staff)}
                                className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-blue-600"
                                title="Edit Details"
                                aria-label={`Edit ${staff.full_name}`}
                              >
                                <Edit className="h-4 w-4" />
                              </button>
                              <button
                                type="button"
                                onClick={() => handleToggleActive(staff)}
                                disabled={updatingUserId === staff.id}
                                className={`rounded-lg px-2 py-1 text-[10px] font-semibold disabled:opacity-50 ${active ? 'text-rose-600 hover:bg-rose-50' : 'text-emerald-700 hover:bg-emerald-50'}`}
                                title={active ? 'Deactivate account' : 'Activate account'}
                              >
                                {updatingUserId === staff.id ? 'Saving…' : active ? 'Deactivate' : 'Activate'}
                              </button>
                            </>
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
        isOpen={isAddOpen}
        onClose={() => setIsAddOpen(false)}
        title="Add Team Member"
        subtitle="Create a Staff account in a branch within your authorized scope."
        footer={
          <>
            <Button type="button" variant="secondary" size="sm" onClick={() => setIsAddOpen(false)}>Cancel</Button>
            <Button type="submit" form="workforce-add-staff-form" size="sm" loading={saving}>Save Team Member</Button>
          </>
        }
      >
        <form id="workforce-add-staff-form" onSubmit={handleSaveAdd} className="max-h-[75vh] overflow-y-auto space-y-4 text-xs sm:text-sm">
          {formError && <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">{formError}</p>}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <label className="space-y-1 text-xs font-semibold text-slate-700">
              Full Name *
              <input required minLength={2} maxLength={80} pattern="[A-Za-z][A-Za-z .'-]{1,79}" value={formData.full_name} onChange={(event) => updateFormField('full_name', event.target.value)} placeholder="e.g. Anand Kadam" className={sharedInputClass} aria-invalid={Boolean(fieldErrors.full_name)} />
              {fieldErrors.full_name && <span role="alert" className="block text-[10px] font-normal text-rose-700">{fieldErrors.full_name}</span>}
            </label>
            <label className="space-y-1 text-xs font-semibold text-slate-700">
              Email *
              <input required type="email" maxLength={150} value={formData.email} onChange={(event) => updateFormField('email', event.target.value)} placeholder="employee@example.com" className={sharedInputClass} aria-invalid={Boolean(fieldErrors.email)} />
              {fieldErrors.email && <span role="alert" className="block text-[10px] font-normal text-rose-700">{fieldErrors.email}</span>}
            </label>
          </div>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <label className="space-y-1 text-xs font-semibold text-slate-700">
              Job Designation
              <select
                value={DESIGNATION_PRESETS.includes(formData.title) ? formData.title : CUSTOM_DESIGNATION}
                onChange={(event) => updateFormField(
                  'title',
                  event.target.value === CUSTOM_DESIGNATION
                    ? (DESIGNATION_PRESETS.includes(formData.title) ? '' : formData.title)
                    : event.target.value
                )}
                className={sharedInputClass}
              >
                {DESIGNATION_PRESETS.map((designation) => <option key={designation} value={designation}>{designation}</option>)}
                <option value={CUSTOM_DESIGNATION}>+ Add Custom Designation...</option>
              </select>
              {!DESIGNATION_PRESETS.includes(formData.title) && (
                <input
                  required
                  minLength={2}
                  maxLength={60}
                  value={formData.title}
                  onChange={(event) => updateFormField('title', event.target.value)}
                  placeholder="Enter a custom designation"
                  className={sharedInputClass}
                  aria-invalid={Boolean(fieldErrors.title)}
                />
              )}
              {fieldErrors.title && <span role="alert" className="block text-[10px] font-normal text-rose-700">{fieldErrors.title}</span>}
              <span className="block text-[10px] font-normal text-slate-500">Designation is separate from the Staff security role.</span>
            </label>
            <label className="space-y-1 text-xs font-semibold text-slate-700">
              Department
              <select
                value={DEPARTMENT_PRESETS.includes(formData.department) ? formData.department : CUSTOM_DEPARTMENT}
                onChange={(event) => updateFormField(
                  'department',
                  event.target.value === CUSTOM_DEPARTMENT
                    ? (DEPARTMENT_PRESETS.includes(formData.department) ? '' : formData.department)
                    : event.target.value
                )}
                className={sharedInputClass}
              >
                {DEPARTMENT_PRESETS.map((department) => <option key={department} value={department}>{department}</option>)}
                <option value={CUSTOM_DEPARTMENT}>+ Add Custom Department...</option>
              </select>
              {!DEPARTMENT_PRESETS.includes(formData.department) && (
                <input
                  required
                  minLength={2}
                  maxLength={50}
                  value={formData.department}
                  onChange={(event) => updateFormField('department', event.target.value)}
                  placeholder="Enter a custom department"
                  className={sharedInputClass}
                  aria-invalid={Boolean(fieldErrors.department)}
                />
              )}
              {fieldErrors.department && <span role="alert" className="block text-[10px] font-normal text-rose-700">{fieldErrors.department}</span>}
            </label>
          </div>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <label className="space-y-1 text-xs font-semibold text-slate-700">
              Assigned Branch *
              <select required value={formData.branch_id} onChange={(event) => updateFormField('branch_id', event.target.value)} disabled={isBranchManager || (isSuperAdmin && selectedBranch && selectedBranch !== 'All Branches')} className={`${sharedInputClass} disabled:cursor-not-allowed disabled:text-slate-500`}>
                <option value="">Select an authorized branch</option>
                {branchOptions.map((branch) => <option key={branch.branch_id} value={branch.branch_id}>{branch.branch_name}</option>)}
              </select>
            </label>
            <label className="space-y-1 text-xs font-semibold text-slate-700">
              Phone Number
              <input type="tel" maxLength={30} value={formData.phone} onChange={(event) => updateFormField('phone', event.target.value)} placeholder="+91 99000 00000" className={sharedInputClass} aria-invalid={Boolean(fieldErrors.phone)} />
              {fieldErrors.phone && <span role="alert" className="block text-[10px] font-normal text-rose-700">{fieldErrors.phone}</span>}
            </label>
          </div>
          <label className="block space-y-1 text-xs font-semibold text-slate-700">
            Employee code (optional)
            <input maxLength={40} value={formData.employee_code} onChange={(event) => updateFormField('employee_code', event.target.value)} placeholder="e.g. MUM-104" className={sharedInputClass} aria-invalid={Boolean(fieldErrors.employee_code)} />
            {fieldErrors.employee_code && <span role="alert" className="block text-[10px] font-normal text-rose-700">{fieldErrors.employee_code}</span>}
          </label>
          <label className="block space-y-1 text-xs font-semibold text-slate-700">
            Shift Timing
            <input maxLength={80} value={formData.shift_timing} onChange={(event) => updateFormField('shift_timing', event.target.value)} className={sharedInputClass} />
          </label>
          <div className="space-y-2 rounded-xl border border-slate-200 bg-slate-50 p-3">
            <p className="text-xs font-bold text-slate-800">Operational capabilities</p>
            <p className="text-[10px] text-slate-500">Work tags only; these do not grant RBAC permissions.</p>
            {[
              ['claim_unassigned_pool', 'Claim Unassigned Pool'],
              ['handle_urgent_vip_escalations', 'Handle Urgent/VIP Escalations'],
              ['execute_branch_audit_checklists', 'Execute Branch Audit Checklists']
            ].map(([key, label]) => (
              <label key={key} className="flex items-center gap-2 text-[11px] font-medium text-slate-700">
                <input
                  type="checkbox"
                  checked={Boolean(formData.work_capabilities[key])}
                  onChange={(event) => setFormData((current) => ({
                    ...current,
                    work_capabilities: { ...current.work_capabilities, [key]: event.target.checked }
                  }))}
                  className="rounded border-slate-300 text-teal-600 focus:ring-teal-500"
                />
                {label}
              </label>
            ))}
          </div>
        </form>
      </Modal>

      <Modal
        isOpen={Boolean(onboardingPass)}
        onClose={() => {
          setOnboardingPass(null);
          setCopyError('');
        }}
        title="Staff Onboarding Pass"
        subtitle="Share these setup details securely with the new staff member."
        footer={
          <>
            <Button type="button" variant="secondary" size="sm" onClick={() => setOnboardingPass(null)}>Close</Button>
            <Button type="button" size="sm" onClick={copyOnboardingDetails}>Copy Onboarding Details</Button>
          </>
        }
      >
        {onboardingPass && (
          <div className="space-y-3 text-xs">
            <p className="font-semibold text-slate-900">{onboardingPass.fullName}</p>
            <div className="rounded-lg bg-slate-50 p-3">
              <p><span className="font-semibold">Email:</span> {onboardingPass.email}</p>
              <p className="mt-2 break-all"><span className="font-semibold">Setup link:</span> {onboardingPass.inviteUrl}</p>
              <p className="mt-2 font-mono"><span className="font-sans font-semibold">Temporary password:</span> {onboardingPass.temporaryPassword}</p>
            </div>
            <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-[11px] text-amber-900">
              Simulated in-app — no external email sent
            </p>
            {copyError && <p role="alert" className="text-rose-700">{copyError}</p>}
          </div>
        )}
      </Modal>

      <Modal
        isOpen={isEditOpen}
        onClose={() => setIsEditOpen(false)}
        title={`Edit ${selectedStaff?.full_name || 'Staff Member'}`}
        subtitle="Update employee profile details without changing the security role."
        footer={
          <>
            <Button type="button" variant="secondary" size="sm" onClick={() => setIsEditOpen(false)}>Cancel</Button>
            <Button type="submit" form="workforce-edit-staff-form" size="sm" loading={saving}>Update Member</Button>
          </>
        }
      >
        <form id="workforce-edit-staff-form" onSubmit={handleSaveEdit} className="max-h-[75vh] overflow-y-auto space-y-4 text-xs sm:text-sm">
          {formError && <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">{formError}</p>}
          <label className="block space-y-1 text-xs font-semibold text-slate-700">
            Full Name
            <input required value={formData.full_name} onChange={(event) => updateFormField('full_name', event.target.value)} className={sharedInputClass} />
          </label>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <label className="space-y-1 text-xs font-semibold text-slate-700">
              Job Designation
              <select
                value={DESIGNATION_PRESETS.includes(formData.title) ? formData.title : CUSTOM_DESIGNATION}
                onChange={(event) => updateFormField(
                  'title',
                  event.target.value === CUSTOM_DESIGNATION
                    ? (DESIGNATION_PRESETS.includes(formData.title) ? '' : formData.title)
                    : event.target.value
                )}
                className={sharedInputClass}
              >
                {DESIGNATION_PRESETS.map((designation) => <option key={designation} value={designation}>{designation}</option>)}
                <option value={CUSTOM_DESIGNATION}>+ Add Custom Designation...</option>
              </select>
              {!DESIGNATION_PRESETS.includes(formData.title) && (
                <input
                  required
                  minLength={2}
                  maxLength={60}
                  value={formData.title}
                  onChange={(event) => updateFormField('title', event.target.value)}
                  placeholder="Enter a custom designation"
                  className={sharedInputClass}
                  aria-invalid={Boolean(fieldErrors.title)}
                />
              )}
              {fieldErrors.title && <span role="alert" className="block text-[10px] font-normal text-rose-700">{fieldErrors.title}</span>}
              <span className="block text-[10px] font-normal text-slate-500">Application security roles are managed separately.</span>
            </label>
            <label className="space-y-1 text-xs font-semibold text-slate-700">
              Department
              <select
                value={DEPARTMENT_PRESETS.includes(formData.department) ? formData.department : CUSTOM_DEPARTMENT}
                onChange={(event) => updateFormField(
                  'department',
                  event.target.value === CUSTOM_DEPARTMENT
                    ? (DEPARTMENT_PRESETS.includes(formData.department) ? '' : formData.department)
                    : event.target.value
                )}
                className={sharedInputClass}
              >
                {DEPARTMENT_PRESETS.map((department) => <option key={department} value={department}>{department}</option>)}
                <option value={CUSTOM_DEPARTMENT}>+ Add Custom Department...</option>
              </select>
              {!DEPARTMENT_PRESETS.includes(formData.department) && (
                <input
                  required
                  minLength={2}
                  maxLength={50}
                  value={formData.department}
                  onChange={(event) => updateFormField('department', event.target.value)}
                  placeholder="Enter a custom department"
                  className={sharedInputClass}
                  aria-invalid={Boolean(fieldErrors.department)}
                />
              )}
              {fieldErrors.department && <span role="alert" className="block text-[10px] font-normal text-rose-700">{fieldErrors.department}</span>}
            </label>
          </div>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <label className="space-y-1 text-xs font-semibold text-slate-700">
              Shift Timing
              <input maxLength={80} value={formData.shift_timing} onChange={(event) => updateFormField('shift_timing', event.target.value)} className={sharedInputClass} />
            </label>
            <label className="space-y-1 text-xs font-semibold text-slate-700">
              Phone Number
              <input type="tel" maxLength={30} value={formData.phone} onChange={(event) => updateFormField('phone', event.target.value)} className={sharedInputClass} />
            </label>
          </div>
          {getSystemRoleLabel(selectedStaff?.role) === 'Staff' && (
            <div className="space-y-2 rounded-xl border border-slate-200 bg-slate-50 p-3">
              <p className="text-xs font-bold text-slate-800">Operational capabilities</p>
              <p className="text-[10px] text-slate-500">Work tags only; these do not grant RBAC permissions.</p>
              {[
                ['claim_unassigned_pool', 'Claim Unassigned Pool'],
                ['handle_urgent_vip_escalations', 'Handle Urgent/VIP Escalations'],
                ['execute_branch_audit_checklists', 'Execute Branch Audit Checklists']
              ].map(([key, label]) => (
                <label key={key} className="flex items-center gap-2 text-[11px] font-medium text-slate-700">
                  <input
                    type="checkbox"
                    checked={Boolean(formData.work_capabilities?.[key])}
                    onChange={(event) => setFormData((current) => ({
                      ...current,
                      work_capabilities: { ...current.work_capabilities, [key]: event.target.checked }
                    }))}
                    className="rounded border-slate-300 text-teal-600 focus:ring-teal-500"
                  />
                  {label}
                </label>
              ))}
            </div>
          )}
        </form>
      </Modal>

      <Drawer
        isOpen={isDrawerOpen}
        onClose={() => setIsDrawerOpen(false)}
        title={selectedStaff?.full_name}
        subtitle={`${selectedStaff?.title || 'Staff'} · ${selectedStaff?.branch_name || 'Branch'}`}
      >
        {selectedStaff && (
          <div className="space-y-6 text-xs sm:text-sm">
            <div className="flex items-center justify-between rounded-xl border border-slate-200 bg-slate-50 p-4">
              <div>
                <span className="block text-xs text-slate-500">Leave Balance</span>
                <span className="text-xl font-bold text-slate-900">{selectedStaff.leave_balance ?? '—'} days</span>
              </div>
              <Badge variant={isRecordActive(selectedStaff) ? 'success' : 'danger'} size="md">
                {isRecordActive(selectedStaff) ? 'Active' : 'Inactive'}
              </Badge>
            </div>
            <div className="space-y-2">
              <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700">Staff Profile</h4>
              <div className="space-y-2 rounded-xl border border-slate-100 bg-white p-3.5">
                <div className="flex items-center justify-between gap-3"><span className="text-slate-500">Employee ID:</span><span className="font-mono font-bold text-slate-800">{selectedStaff.employee_code || '—'}</span></div>
                <div className="flex items-center justify-between gap-3"><span className="text-slate-500">System Role:</span><Badge variant={getSystemRoleLabel(selectedStaff.role) === 'Staff' ? 'primary' : 'warning'} size="sm">{getSystemRoleLabel(selectedStaff.role)}</Badge></div>
                <div className="flex items-center justify-between gap-3"><span className="text-slate-500">Job Designation:</span><span className="font-semibold text-slate-800">{selectedStaff.title || '—'}</span></div>
                <div className="flex items-center justify-between gap-3"><span className="text-slate-500">Department:</span><span className="font-semibold text-slate-800">{selectedStaff.department || '—'}</span></div>
                <div className="flex items-center justify-between gap-3"><span className="text-slate-500"><Building className="mr-1 inline h-3.5 w-3.5" />Branch:</span><span className="text-slate-800">{selectedStaff.branch_name || '—'}</span></div>
                <div className="flex items-center justify-between gap-3"><span className="text-slate-500"><Mail className="mr-1 inline h-3.5 w-3.5" />Email:</span><span className="text-slate-700">{selectedStaff.email || '—'}</span></div>
                <div className="flex items-center justify-between gap-3"><span className="text-slate-500"><Phone className="mr-1 inline h-3.5 w-3.5" />Phone:</span><span className="text-slate-700">{selectedStaff.phone || '—'}</span></div>
                <div className="flex items-center justify-between gap-3"><span className="text-slate-500">Scheduled Shift:</span><span className="font-medium text-teal-700">{selectedStaff.shift_timing || '—'}</span></div>
              </div>
            </div>
            {getSystemRoleLabel(selectedStaff.role) === 'Staff' && (
              <div className="space-y-2">
                <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700">Operational Capabilities</h4>
                <div className="space-y-2 rounded-xl border border-slate-100 bg-white p-3.5">
                  {[
                    ['claim_unassigned_pool', 'Claim Unassigned Pool'],
                    ['handle_urgent_vip_escalations', 'Handle Urgent/VIP Escalations'],
                    ['execute_branch_audit_checklists', 'Execute Branch Audit Checklists']
                  ].map(([key, label]) => (
                    <div key={key} className="flex items-center justify-between gap-3">
                      <span className="text-slate-600">{label}</span>
                      <Badge variant={normalizeWorkCapabilities(selectedStaff.work_capabilities)[key] ? 'success' : 'danger'} size="sm">
                        {normalizeWorkCapabilities(selectedStaff.work_capabilities)[key] ? 'Enabled' : 'Disabled'}
                      </Badge>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </Drawer>
      <ConfirmActionModal
        isOpen={Boolean(confirmingDeactivation)}
        onCancel={() => setConfirmingDeactivation(null)}
        onConfirm={async () => {
          const staff = confirmingDeactivation;
          setConfirmingDeactivation(null);
          if (staff) await updateStaffActive(staff);
        }}
        title="Deactivate staff account?"
        description={`This will deactivate ${confirmingDeactivation?.full_name || 'this staff member'} and prevent sign-in.`}
        confirmLabel="Deactivate"
      />
    </div>
  );
};
