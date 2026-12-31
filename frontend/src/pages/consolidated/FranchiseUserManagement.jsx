import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  Building2,
  Users,
  Search,
  Filter,
  Plus,
  CheckCircle2,
  XCircle,
  Edit,
  Eye,
  Power,
  MapPin,
  Calendar,
  Mail,
  Phone,
  ShieldCheck,
  UserCheck,
  UserX,
  RefreshCw,
  UserPlus,
  GitBranch,
  Send,
  Pencil,
  Play,
  Copy,
  Check,
  Key,
  AlertTriangle
} from 'lucide-react';
import { PageHeader } from '../../components/common/PageHeader';
import { MetricCard } from '../../components/common/MetricCard';
import { Badge } from '../../components/common/Badge';
import { Button } from '../../components/common/Button';
import { Modal } from '../../components/common/Modal';
import { Drawer } from '../../components/common/Drawer';
import { ConfirmDialog } from '../../components/common/ConfirmDialog';
import { EmptyState } from '../../components/common/EmptyState';
import { GuidedTour } from '../../components/common/GuidedTour';
import { formatCurrency, formatNumber } from '../../utils/formatters';
import {
  fetchAllUsers,
  fetchUsersDirectory,
  toggleUserActive,
  createStaffAccount,
  adminUpdateUser,
  fetchFranchisesLive,
  fetchBranchesLive
} from '../../api/authApi';
import { useAuth } from '../../context/AuthContext';
import { ROLES } from '../../utils/rolePermissions';
import {
  EMPTY_JOB_TITLE_FILTER,
  buildModule1MultiTabTourSteps,
  deriveJobTitleOptions,
  filterUserRecords
} from '../../utils/module1TourSteps';
import { NetworkSetupPanel } from './NetworkSetupPanel';
import { RegistrationApprovalsPanel, InvitationsPanel } from './InvitationsAndApprovalsPanel';

export const FranchiseUserManagement = () => {
  const { user } = useAuth();
  const isSuperAdmin = user?.role === ROLES.SUPER_ADMIN;
  const [searchParams, setSearchParams] = useSearchParams();
  const initialTab = searchParams.get('tab') || 'directory';
  const validTabs = useMemo(
    () => isSuperAdmin
      ? ['directory', 'users', 'network', 'approvals', 'invitations']
      : ['directory', 'users', 'network'],
    [isSuperAdmin]
  );
  const [activeTab, setActiveTab] = useState(validTabs.includes(initialTab) ? initialTab : 'directory');
  const [tourReplayKey, setTourReplayKey] = useState(0);
  const tourSteps = useMemo(() => buildModule1MultiTabTourSteps(isSuperAdmin), [isSuperAdmin]);

  // Sync tab with URL
  useEffect(() => {
    const requested = searchParams.get('tab');
    if (requested && validTabs.includes(requested) && requested !== activeTab) {
      setActiveTab(requested);
    }
  }, [searchParams, activeTab, validTabs]);

  // ==========================================
  // LIVE FRANCHISE DIRECTORY STATE
  // ==========================================
  const [franchises, setFranchises] = useState([]);
  const [liveFranchises, setLiveFranchises] = useState([]);
  const [liveBranches, setLiveBranches] = useState([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('All');
  const [isAddModalOpen, setIsAddModalOpen] = useState(false);
  const [isEditModalOpen, setIsEditModalOpen] = useState(false);
  const [isDrawerOpen, setIsDrawerOpen] = useState(false);
  const [isConfirmOpen, setIsConfirmOpen] = useState(false);
  const [selectedFranchise, setSelectedFranchise] = useState(null);
  const [actionTarget, setActionTarget] = useState(null);

  const [formData, setFormData] = useState({
    name: '',
    code: '',
    city: '',
    state: '',
    address: '',
    ownerName: '',
    ownerEmail: '',
    managerName: '',
    phone: '',
    target: 400000
  });

  // ==========================================
  // USER MANAGEMENT STATE
  // ==========================================
  const [usersList, setUsersList] = useState([]);
  const [availableJobTitles, setAvailableJobTitles] = useState([]);
  const [hasEmptyJobTitle, setHasEmptyJobTitle] = useState(false);
  const [usersLoading, setUsersLoading] = useState(false);
  const [userSearch, setUserSearch] = useState('');
  const [userRoleFilter, setUserRoleFilter] = useState('ALL');
  const [userJobTitleFilter, setUserJobTitleFilter] = useState('ALL');
  const [userStatusFilter, setUserStatusFilter] = useState('ALL');
  const [isAddStaffOpen, setIsAddStaffOpen] = useState(false);
  const [staffCreating, setStaffCreating] = useState(false);
  const [staffModalError, setStaffModalError] = useState('');
  const [staffCredentialsModal, setStaffCredentialsModal] = useState(null);
  const [copiedCreds, setCopiedCreds] = useState(false);
  const [editUserModal, setEditUserModal] = useState(null);
  const [staffForm, setStaffForm] = useState({
    fullName: '',
    email: '',
    phone: '',
    branchId: 1,
    title: 'Travel Consultant & Booking Specialist',
    password: ''
  });
  const [userActionMsg, setUserActionMsg] = useState(null);
  const handleTabChange = useCallback((tab) => {
    setUserActionMsg(null);
    setActiveTab(tab);
    setSearchParams({ tab });
  }, [setSearchParams, setUserActionMsg]);

  const loadDirectoryData = async () => {
    try {
      const [fRows, bRows] = await Promise.all([fetchFranchisesLive(), fetchBranchesLive()]);
      setLiveFranchises(fRows || []);
      setLiveBranches(bRows || []);
      const fMap = Object.fromEntries((fRows || []).map((f) => [f.franchise_id, f]));
      const mapped = (bRows || []).map((b) => {
        const parent = fMap[b.franchise_id] || {};
        return {
          id: b.branch_id,
          code: parent.code ? `${parent.code}-B${b.branch_id}` : `BR-${b.branch_id}`,
          name: b.branch_name,
          address: parent.franchise_name || b.franchise_name || 'Franchise Branch',
          city: b.city || 'India',
          state: parent.headquarters || '',
          ownerName: parent.owner_name || 'Assigned Principal',
          ownerEmail: parent.owner_email || '—',
          managerName: b.manager_names || 'Unassigned',
          phone: `${b.active_users || 0} active users`,
          status: b.is_active ? 'Active' : 'Inactive',
        };
      });
      setFranchises(mapped);
    } catch (err) {
      console.error('Failed to load live franchise directory:', err);
    }
  };

  const loadUsers = async () => {
    setUsersLoading(true);
    try {
      const data = await fetchUsersDirectory({ roleFilter: userRoleFilter });
      setUsersList(data?.users || []);
      setAvailableJobTitles(Array.isArray(data?.available_titles) ? data.available_titles : []);
      setHasEmptyJobTitle(Boolean(data?.has_empty_title));
    } catch (err) {
      try {
        const fallbackUsers = await fetchAllUsers(userRoleFilter);
        setUsersList(fallbackUsers || []);
      } catch (innerErr) {
        console.error('Failed to load users:', innerErr || err);
      }
    } finally {
      setUsersLoading(false);
    }
  };

  useEffect(() => {
    loadDirectoryData();
  }, []);

  useEffect(() => {
    loadUsers();
  }, [userRoleFilter]);

  const handleSaveUserEdit = async (e) => {
    e.preventDefault();
    if (!editUserModal) return;
    try {
      const payload = {
        fullName: editUserModal.full_name,
        phone: editUserModal.phone || undefined,
        title: editUserModal.title || undefined,
        city: editUserModal.city || undefined,
        role: editUserModal.role,
        franchiseId: editUserModal.franchise_id ? Number(editUserModal.franchise_id) : undefined,
        branchId: editUserModal.branch_id ? Number(editUserModal.branch_id) : undefined,
      };
      const res = await adminUpdateUser(editUserModal.id, payload);
      setUserActionMsg({ type: 'success', text: res.message || 'User updated successfully.' });
      setEditUserModal(null);
      await loadUsers();
    } catch (err) {
      setUserActionMsg({ type: 'error', text: err.message || 'Failed to update user.' });
    }
  };

  const handleToggleUserStatus = async (targetUser) => {
    try {
      const res = await toggleUserActive(targetUser.id);
      setUserActionMsg({
        type: 'success',
        text: res.message || `User status toggled successfully.`
      });
      setTimeout(() => setUserActionMsg(null), 4000);
      setUsersList(usersList.map(u => u.id === targetUser.id ? { ...u, is_active: u.is_active ? 0 : 1 } : u));
    } catch (err) {
      setUserActionMsg({ type: 'error', text: err.message || 'Failed to update user status.' });
    }
  };

  const handleCreateStaff = async (e) => {
    e.preventDefault();
    if (!staffForm.fullName || !staffForm.email) return;
    setStaffCreating(true);
    setStaffModalError('');
    try {
      const payload = {
        ...staffForm,
        fullName: staffForm.fullName.trim(),
        email: staffForm.email.trim(),
        phone: staffForm.phone.trim(),
        title: (staffForm.title || 'Travel Consultant').trim()
      };
      if (!payload.password) delete payload.password; // backend sends SMTP invite or generates one-time temp password
      const res = await createStaffAccount(payload);
      setIsAddStaffOpen(false);
      setStaffForm({
        fullName: '',
        email: '',
        phone: '',
        branchId: liveBranches[0]?.branch_id || 1,
        title: 'Travel Consultant & Booking Specialist',
        password: ''
      });
      if (res.temporaryPassword) {
        setCopiedCreds(false);
        setStaffCredentialsModal({
          fullName: res.fullName || payload.fullName,
          email: res.email || payload.email,
          branchName: res.branchName || '',
          employeeCode: res.employeeCode || '',
          temporaryPassword: res.temporaryPassword,
          inviteUrl: res.inviteUrl || '/login',
          smtpMode: res.smtpMode || 'not_configured',
          message: res.message
        });
      } else {
        setUserActionMsg({
          type: 'success',
          text: res.message || 'Staff onboarding completed successfully.'
        });
        setTimeout(() => setUserActionMsg(null), 6000);
      }
      await loadUsers();
    } catch (err) {
      setStaffModalError(err.message || 'Failed to create staff account.');
    } finally {
      setStaffCreating(false);
    }
  };

  const handleCopyStaffCredentials = async () => {
    if (!staffCredentialsModal) return;
    const text = [
      `TravelSphere Ops Staff Credentials — ${staffCredentialsModal.fullName}`,
      `Email: ${staffCredentialsModal.email}`,
      staffCredentialsModal.employeeCode ? `Employee Code: ${staffCredentialsModal.employeeCode}` : null,
      `Temporary Password: ${staffCredentialsModal.temporaryPassword}`,
      `Sign-in URL: ${window.location.origin}/login`
    ]
      .filter(Boolean)
      .join('\n');
    try {
      await navigator.clipboard.writeText(text);
      setCopiedCreds(true);
    } catch {
      setStaffModalError('Clipboard unavailable; please copy credentials manually.');
    }
  };

  // Filtered lists
  const filteredFranchises = franchises.filter((f) => {
    const matchesSearch =
      f.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
      f.city.toLowerCase().includes(searchQuery.toLowerCase()) ||
      f.code.toLowerCase().includes(searchQuery.toLowerCase()) ||
      f.ownerName.toLowerCase().includes(searchQuery.toLowerCase());
    const matchesStatus = statusFilter === 'All' || f.status === statusFilter;
    return matchesSearch && matchesStatus;
  });

  const jobTitleOptions = deriveJobTitleOptions(usersList, availableJobTitles, hasEmptyJobTitle);

  const filteredUsers = filterUserRecords(usersList, {
    search: userSearch,
    roleFilter: userRoleFilter,
    titleFilter: userJobTitleFilter,
    statusFilter: userStatusFilter
  });

  const totalBranches = franchises.length;
  const activeCount = franchises.filter((f) => f.status === 'Active').length;
  const inactiveCount = totalBranches - activeCount;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Franchise & User Management"
        subtitle="Govern territorial franchise outlets, licensing allocations, branch operations, and employee user accounts across the TravelSphere Ops ecosystem."
        breadcrumbs={[
          { label: 'Overview', href: '/dashboard' },
          { label: 'Franchise & User Management' }
        ]}
        badge={
          <Badge variant="navy" size="sm" className="bg-teal-500/20 text-teal-700 border-teal-500/30">
            Head Office & Principals
          </Badge>
        }
        actions={
          <div className="flex items-center gap-2">
            <Button variant="secondary" size="sm" onClick={() => setTourReplayKey((k) => k + 1)}>
              <Play className="h-3.5 w-3.5" />
              Start Tour
            </Button>
            {activeTab === 'users' ? (
              <Button variant="primary" size="md" icon={UserPlus} onClick={() => setIsAddStaffOpen(true)}>
                Provision Staff Account
              </Button>
            ) : activeTab === 'directory' ? (
              <Button variant="primary" size="md" icon={Plus} onClick={() => handleTabChange('network')}>
                Manage Franchises &amp; Branches
              </Button>
            ) : null}
          </div>
        }
      />

      {/* Global Toast */}
      {userActionMsg && (
        <div className={`p-4 rounded-2xl flex items-center justify-between border shadow-xs animate-fadeIn ${
          userActionMsg.type === 'success' ? 'bg-emerald-50 border-emerald-200 text-emerald-800' : 'bg-rose-50 border-rose-200 text-rose-800'
        }`}>
          <span className="text-sm font-medium">{userActionMsg.text}</span>
          <button onClick={() => setUserActionMsg(null)} className="text-slate-400 font-bold ml-3">×</button>
        </div>
      )}

      {/* Consolidated Internal Tab Navigation */}
      <div data-tour-id="module1-tabs" className="flex border-b border-slate-200 gap-2 bg-white px-2 pt-2 rounded-t-2xl">
        <button
          onClick={() => handleTabChange('directory')}
          className={`pb-3 px-4 font-bold text-sm flex items-center gap-2 border-b-2 transition-all cursor-pointer ${
            activeTab === 'directory'
              ? 'border-[#0F9D9A] text-[#0F9D9A]'
              : 'border-transparent text-slate-500 hover:text-slate-800 hover:border-slate-300'
          }`}
        >
          <Building2 className="w-4 h-4" />
          <span>Franchise Directory</span>
          <span className={`text-xs px-2 py-0.5 rounded-full font-bold ${
            activeTab === 'directory' ? 'bg-[#0F9D9A]/10 text-[#0F9D9A]' : 'bg-slate-100 text-slate-600'
          }`}>
            {totalBranches}
          </span>
        </button>

        <button
          onClick={() => handleTabChange('users')}
          className={`pb-3 px-4 font-bold text-sm flex items-center gap-2 border-b-2 transition-all cursor-pointer ${
            activeTab === 'users'
              ? 'border-[#0F9D9A] text-[#0F9D9A]'
              : 'border-transparent text-slate-500 hover:text-slate-800 hover:border-slate-300'
          }`}
        >
          <Users className="w-4 h-4" />
          <span>User Management</span>
          <span className={`text-xs px-2 py-0.5 rounded-full font-bold ${
            activeTab === 'users' ? 'bg-[#0F9D9A]/10 text-[#0F9D9A]' : 'bg-slate-100 text-slate-600'
          }`}>
            {usersList.length}
          </span>
        </button>

        <button
          onClick={() => handleTabChange('network')}
          className={`pb-3 px-4 font-semibold text-sm flex items-center gap-2 border-b-2 transition-colors ${
            activeTab === 'network'
              ? 'border-teal-600 text-teal-700'
              : 'border-transparent text-slate-500 hover:text-slate-800'
          }`}
        >
          <GitBranch className="w-4 h-4" />
          <span>Franchises &amp; Branches</span>
        </button>

        {isSuperAdmin && (
          <>
            <button
              onClick={() => handleTabChange('approvals')}
              className={`pb-3 px-4 font-semibold text-sm flex items-center gap-2 border-b-2 transition-colors ${
                activeTab === 'approvals'
                  ? 'border-teal-600 text-teal-700'
                  : 'border-transparent text-slate-500 hover:text-slate-800'
              }`}
            >
              <ShieldCheck className="w-4 h-4" />
              <span>Registration Approvals</span>
            </button>
            <button
              onClick={() => handleTabChange('invitations')}
              className={`pb-3 px-4 font-semibold text-sm flex items-center gap-2 border-b-2 transition-colors ${
                activeTab === 'invitations'
                  ? 'border-teal-600 text-teal-700'
                  : 'border-transparent text-slate-500 hover:text-slate-800'
              }`}
            >
              <Send className="w-4 h-4" />
              <span>Email Invitations</span>
            </button>
          </>
        )}
      </div>

      {/* ==================================================================== */}
      {/* SUPER ADMIN: APPROVAL QUEUE & EMAIL INVITATIONS                      */}
      {/* ==================================================================== */}
      {isSuperAdmin && activeTab === 'approvals' && (
        <div data-tour-id="module1-approvals-overview">
          <RegistrationApprovalsPanel onMessage={setUserActionMsg} />
        </div>
      )}
      {isSuperAdmin && activeTab === 'invitations' && (
        <div data-tour-id="module1-invitations-overview">
          <InvitationsPanel onMessage={setUserActionMsg} />
        </div>
      )}

      {/* ==================================================================== */}
      {/* TAB 3 (rendered first): LIVE FRANCHISES & BRANCHES                   */}
      {/* ==================================================================== */}
      {activeTab === 'network' && (
        <div data-tour-id="module1-network-overview">
          <NetworkSetupPanel onMessage={setUserActionMsg} />
        </div>
      )}

      {/* ==================================================================== */}
      {/* TAB 1: FRANCHISE DIRECTORY                                           */}
      {/* ==================================================================== */}
      {activeTab === 'directory' && (
        <div data-tour-id="module1-directory-overview" className="space-y-6">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <MetricCard
              title="Total Franchise Branches"
              value={formatNumber(totalBranches)}
              subtext="Covering Tier 1 & 2 cities"
              icon={Building2}
              variant="teal"
            />
            <MetricCard
              title="Active Operational Outlets"
              value={formatNumber(activeCount)}
              subtext="Currently processing bookings"
              icon={CheckCircle2}
              variant="emerald"
            />
            <MetricCard
              title="Suspended / Inactive Outlets"
              value={formatNumber(inactiveCount)}
              subtext="Under compliance review"
              icon={XCircle}
              variant="rose"
            />
          </div>

          <div className="bg-white rounded-2xl border border-slate-200/80 shadow-xs overflow-hidden">
            <div className="p-4 sm:p-5 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="relative w-full max-w-md">
                <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  placeholder="Search branch name, code, city, or owner..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className="w-full pl-9 pr-3.5 py-2 text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-xl focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
                />
              </div>
              <div className="flex items-center gap-2">
                <Filter className="w-4 h-4 text-slate-400" />
                <select
                  value={statusFilter}
                  onChange={(e) => setStatusFilter(e.target.value)}
                  className="text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-slate-700"
                >
                  <option value="All">All Statuses</option>
                  <option value="Active">Active Outlets</option>
                  <option value="Inactive">Inactive Outlets</option>
                </select>
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-slate-500 uppercase tracking-wider text-[10px] border-b border-slate-200">
                  <tr>
                    <th className="py-3 px-4 font-semibold">Branch Code</th>
                    <th className="py-3 px-4 font-semibold">Franchise Name</th>
                    <th className="py-3 px-4 font-semibold">City / State</th>
                    <th className="py-3 px-4 font-semibold">Franchise Owner</th>
                    <th className="py-3 px-4 font-semibold">Operations Manager</th>
                    <th className="py-3 px-4 font-semibold">Status</th>
                    <th className="py-3 px-4 font-semibold text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 font-medium text-slate-700">
                  {filteredFranchises.map((f) => (
                    <tr key={f.id} className="hover:bg-slate-50/80 transition-colors">
                      <td className="py-3.5 px-4 font-mono font-bold text-slate-900">{f.code}</td>
                      <td className="py-3.5 px-4">
                        <div className="font-semibold text-slate-900">{f.name}</div>
                        <div className="text-[11px] text-slate-400">{f.address}</div>
                      </td>
                      <td className="py-3.5 px-4">{f.city}, {f.state}</td>
                      <td className="py-3.5 px-4">
                        <div className="text-slate-900 font-medium">{f.ownerName}</div>
                        <div className="text-[11px] text-slate-400">{f.ownerEmail}</div>
                      </td>
                      <td className="py-3.5 px-4">{f.managerName}</td>
                      <td className="py-3.5 px-4">
                        <Badge variant={f.status === 'Active' ? 'success' : 'danger'} size="sm">
                          {f.status}
                        </Badge>
                      </td>
                      <td className="py-3.5 px-4 text-right">
                        <button
                          onClick={() => { setSelectedFranchise(f); setIsDrawerOpen(true); }}
                          className="p-1.5 text-slate-500 hover:text-teal-600 rounded-lg hover:bg-teal-50"
                          title="View Details"
                        >
                          <Eye className="w-4 h-4" />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* ==================================================================== */}
      {/* TAB 2: USER MANAGEMENT                                               */}
      {/* ==================================================================== */}
      {activeTab === 'users' && (
        <div data-tour-id="module1-users-overview" className="space-y-6">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <MetricCard
              title="Super Admins"
              value={formatNumber(usersList.filter(u => u.role === ROLES.SUPER_ADMIN).length)}
              subtext="Head Office executive"
              icon={ShieldCheck}
              variant="teal"
            />
            <MetricCard
              title="Franchise Owners"
              value={formatNumber(usersList.filter(u => u.role === ROLES.FRANCHISE_OWNER).length)}
              subtext="Territorial principals"
              icon={Building2}
              variant="primary"
            />
            <MetricCard
              title="Branch Managers"
              value={formatNumber(usersList.filter(u => u.role === ROLES.BRANCH_MANAGER || u.role === 'Franchise Manager').length)}
              subtext="Branch operations leads"
              icon={UserCheck}
              variant="emerald"
            />
            <MetricCard
              title="Staff Specialists"
              value={formatNumber(usersList.filter(u => u.role === ROLES.STAFF || u.role === 'Staff').length)}
              subtext="Frontline consultants"
              icon={Users}
              variant="amber"
            />
          </div>

          <div className="bg-white rounded-2xl border border-slate-200/80 shadow-xs overflow-hidden">
            <div className="p-4 sm:p-5 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="relative w-full max-w-md">
                <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  placeholder="Search user name, email, role, or branch..."
                  value={userSearch}
                  onChange={(e) => setUserSearch(e.target.value)}
                  className="w-full pl-9 pr-3.5 py-2 text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-xl focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
                />
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <Filter className="w-4 h-4 text-slate-400" />
                <select
                  aria-label="Filter by Role"
                  value={userRoleFilter}
                  onChange={(e) => setUserRoleFilter(e.target.value)}
                  className="text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-slate-700"
                >
                  <option value="ALL">All Roles</option>
                  <option value="Super Admin">Super Admin</option>
                  <option value="Franchise Owner">Franchise Owner</option>
                  <option value="Branch Manager">Branch Manager</option>
                  <option value="Staff">Staff</option>
                </select>
                <select
                  aria-label="Filter by Job Title"
                  data-tour-id="users-job-title-filter"
                  value={userJobTitleFilter}
                  onChange={(e) => setUserJobTitleFilter(e.target.value)}
                  className="text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-slate-700"
                >
                  <option value="ALL">All Job Titles</option>
                  {jobTitleOptions.titles.map((title) => (
                    <option key={title} value={title}>{title}</option>
                  ))}
                  {jobTitleOptions.hasEmptyTitle && (
                    <option value={EMPTY_JOB_TITLE_FILTER}>Unassigned Job Title</option>
                  )}
                </select>
                <select
                  aria-label="Filter by Account Status"
                  value={userStatusFilter}
                  onChange={(e) => setUserStatusFilter(e.target.value)}
                  className="text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-slate-700"
                >
                  <option value="ALL">All Status</option>
                  <option value="ACTIVE">Active</option>
                  <option value="INACTIVE">Suspended</option>
                </select>
                <Button variant="secondary" size="sm" icon={RefreshCw} onClick={loadUsers} disabled={usersLoading} />
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-slate-500 uppercase tracking-wider text-[10px] border-b border-slate-200">
                  <tr>
                    <th className="py-3 px-4 font-semibold">User Details</th>
                    <th className="py-3 px-4 font-semibold">Assigned Role</th>
                    <th className="py-3 px-4 font-semibold">Job Title</th>
                    <th className="py-3 px-4 font-semibold">Branch Assignment</th>
                    <th className="py-3 px-4 font-semibold">Email Verified</th>
                    <th className="py-3 px-4 font-semibold">Account Status</th>
                    <th className="py-3 px-4 font-semibold text-right">Access Controls</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 font-medium text-slate-700">
                  {filteredUsers.map((u) => (
                    <tr key={u.id} className="hover:bg-slate-50/80 transition-colors">
                      <td className="py-3.5 px-4">
                        <div className="font-semibold text-slate-900">{u.full_name}</div>
                        <div className="text-[11px] text-slate-400">{u.email}</div>
                      </td>
                      <td className="py-3.5 px-4">
                        <Badge
                          variant={
                            u.role === 'Super Admin'
                              ? 'teal'
                              : u.role === 'Franchise Owner'
                              ? 'primary'
                              : u.role === 'Branch Manager'
                              ? 'success'
                              : 'amber'
                          }
                          size="sm"
                        >
                          {u.role}
                        </Badge>
                      </td>
                      <td className="py-3.5 px-4 text-slate-600">{u.title || 'Franchise Team Member'}</td>
                      <td className="py-3.5 px-4">
                        <div className="font-semibold text-slate-800">{u.branch_name || 'Global Network'}</div>
                        {u.franchise_name && (
                          <div className="text-[10px] text-slate-400">{u.franchise_name}</div>
                        )}
                      </td>
                      <td className="py-3.5 px-4">
                        <Badge variant={u.email_verified !== 0 ? 'success' : 'warning'} size="sm">
                          {u.email_verified !== 0 ? 'Verified' : 'Unverified'}
                        </Badge>
                      </td>
                      <td className="py-3.5 px-4">
                        <span className={`inline-flex items-center gap-1 text-[11px] font-bold px-2 py-0.5 rounded-full ${
                          u.is_active ? 'bg-emerald-50 text-emerald-700 border border-emerald-200' : 'bg-rose-50 text-rose-700 border border-rose-200'
                        }`}>
                          {u.is_active ? 'Active' : 'Suspended'}
                        </span>
                      </td>
                      <td className="py-3.5 px-4 text-right whitespace-nowrap space-x-1">
                        {isSuperAdmin && (
                          <button
                            onClick={() => setEditUserModal({ ...u })}
                            title="Edit User Role & Scope"
                            className="p-1.5 rounded-lg text-slate-400 hover:text-teal-700 hover:bg-teal-50 transition-colors"
                          >
                            <Pencil className="w-4 h-4" />
                          </button>
                        )}
                        <button
                          onClick={() => handleToggleUserStatus(u)}
                          title={u.is_active ? 'Deactivate User' : 'Activate User'}
                          className={`p-1.5 rounded-lg transition-colors ${
                            u.is_active ? 'text-slate-400 hover:text-rose-600 hover:bg-rose-50' : 'text-slate-400 hover:text-emerald-600 hover:bg-emerald-50'
                          }`}
                        >
                          <Power className="w-4 h-4" />
                        </button>
                      </td>
                    </tr>
                  ))}
                  {filteredUsers.length === 0 && (
                    <tr>
                      <td colSpan={7} className="py-8 text-center text-slate-400">
                        No users match the selected search and filter criteria.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* Provision Staff Modal */}
      <Modal
        isOpen={isAddStaffOpen}
        onClose={() => {
          setIsAddStaffOpen(false);
          setStaffModalError('');
        }}
        title="Provision Staff Account"
        subtitle="Creates both the Staff user login and Module 4 Workforce profile under branch supervision."
        size="md"
        footer={
          <div className="flex items-center justify-end gap-2">
            <Button variant="secondary" size="md" onClick={() => { setIsAddStaffOpen(false); setStaffModalError(''); }}>
              Cancel
            </Button>
            <Button variant="primary" size="md" onClick={handleCreateStaff} disabled={staffCreating}>
              {staffCreating ? 'Provisioning...' : 'Create Staff Account'}
            </Button>
          </div>
        }
      >
        <form onSubmit={handleCreateStaff} className="space-y-3.5 text-xs sm:text-sm">
          {staffModalError && (
            <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs flex items-start gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-rose-600" />
              <span>{staffModalError}</span>
            </div>
          )}
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Full Name *</label>
            <input
              type="text"
              required
              value={staffForm.fullName}
              onChange={(e) => setStaffForm({ ...staffForm, fullName: e.target.value })}
              placeholder="e.g. Rahul Sharma"
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Email Address *</label>
            <input
              type="email"
              required
              value={staffForm.email}
              onChange={(e) => setStaffForm({ ...staffForm, email: e.target.value })}
              placeholder="rahul.sharma@travelsphere.ops"
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Phone Number *</label>
              <input
                type="text"
                required
                value={staffForm.phone}
                onChange={(e) => setStaffForm({ ...staffForm, phone: e.target.value })}
                placeholder="+91 98200 44556"
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Job Title *</label>
              <input
                type="text"
                required
                value={staffForm.title}
                onChange={(e) => setStaffForm({ ...staffForm, title: e.target.value })}
                placeholder="Travel Consultant"
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Branch *</label>
              <select
                value={staffForm.branchId}
                onChange={(e) => setStaffForm({ ...staffForm, branchId: Number(e.target.value) })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-xs"
              >
                {(liveBranches.length > 0
                  ? liveBranches.filter((b) => Boolean(b.is_active))
                  : [
                      { branch_id: 1, branch_name: 'Mumbai Hub' },
                      { branch_id: 2, branch_name: 'Pune Gateway' },
                      { branch_id: 3, branch_name: 'Hyderabad Center' },
                      { branch_id: 4, branch_name: 'Nagpur Regional' },
                      { branch_id: 5, branch_name: 'Bengaluru Tech City' },
                    ]
                ).map((b) => (
                  <option key={b.branch_id} value={b.branch_id}>
                    {b.branch_name}{b.city ? ` (${b.city})` : ''}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Initial Password (optional)</label>
              <input
                type="text"
                value={staffForm.password}
                placeholder="Leave blank to invite or auto-generate"
                onChange={(e) => setStaffForm({ ...staffForm, password: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-mono"
              />
            </div>
          </div>
          <p className="text-[11px] text-slate-500">
            If password is left blank: an OTP invitation is emailed when external SMTP is configured, or a one-time temporary password is generated for secure sharing otherwise.
          </p>
        </form>
      </Modal>

      {/* One-Time Staff Credentials Modal (temporary fallback when external SMTP is inactive) */}
      <Modal
        isOpen={!!staffCredentialsModal}
        onClose={() => setStaffCredentialsModal(null)}
        title="Staff Onboarding Credentials"
        subtitle="Displayed once only. Share these credentials securely with the new staff member."
        size="md"
        footer={
          <div className="flex items-center justify-end gap-2">
            <Button variant="secondary" size="sm" onClick={() => setStaffCredentialsModal(null)}>
              Done
            </Button>
            <Button
              type="button"
              variant="primary"
              size="sm"
              icon={copiedCreds ? Check : Copy}
              onClick={handleCopyStaffCredentials}
            >
              {copiedCreds ? 'Copied Credentials' : 'Copy Credentials'}
            </Button>
          </div>
        }
      >
        {staffCredentialsModal && (
          <div className="space-y-3 text-xs text-slate-700">
            <div className="p-3.5 rounded-xl bg-[#F5F7FA] border border-slate-200 space-y-1.5">
              <div><span className="font-semibold text-[#142B4A]">Staff Member:</span> {staffCredentialsModal.fullName}</div>
              <div><span className="font-semibold text-[#142B4A]">Email:</span> <span className="font-mono">{staffCredentialsModal.email}</span></div>
              {staffCredentialsModal.employeeCode && (
                <div><span className="font-semibold text-[#142B4A]">Workforce Employee Code:</span> <span className="font-mono">{staffCredentialsModal.employeeCode}</span></div>
              )}
              {staffCredentialsModal.branchName && (
                <div><span className="font-semibold text-[#142B4A]">Assigned Branch:</span> {staffCredentialsModal.branchName}</div>
              )}
              <div className="pt-1 border-t border-slate-200">
                <span className="font-semibold text-[#142B4A]">Temporary Password:</span>{' '}
                <code data-testid="staff-temp-password" className="px-2 py-0.5 rounded bg-white border border-teal-300 font-mono text-[#142B4A] font-bold">
                  {staffCredentialsModal.temporaryPassword}
                </code>
              </div>
              <div><span className="font-semibold text-[#142B4A]">Login Page:</span> <code>{window.location.origin}/login</code></div>
            </div>
            <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-amber-900 flex items-start gap-2">
              <Key className="w-4 h-4 shrink-0 mt-0.5 text-amber-700" />
              <span>
                {staffCredentialsModal.smtpMode === 'local_dev'
                  ? 'Local Development SMTP is capture-only (not real inbox delivery), so temporary credentials were generated securely and hashed in the database. This password will not be shown again once closed.'
                  : 'Real external SMTP is not configured, so temporary credentials were generated securely and hashed in the database. This password will not be shown again once closed.'}
              </span>
            </div>
          </div>
        )}
      </Modal>

      {/* Edit User Role & Scope Modal (Super Admin) */}
      <Modal
        isOpen={!!editUserModal}
        onClose={() => setEditUserModal(null)}
        title="Edit User Account & Scope"
        subtitle={editUserModal ? editUserModal.email : ''}
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setEditUserModal(null)}>Cancel</Button>
            <Button variant="primary" onClick={handleSaveUserEdit}>Save Changes</Button>
          </div>
        }
      >
        {editUserModal && (
          <form onSubmit={handleSaveUserEdit} className="space-y-3 text-xs sm:text-sm">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Full Name *</label>
              <input
                type="text"
                required
                value={editUserModal.full_name || ''}
                onChange={(e) => setEditUserModal({ ...editUserModal, full_name: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Phone</label>
                <input
                  type="text"
                  value={editUserModal.phone || ''}
                  onChange={(e) => setEditUserModal({ ...editUserModal, phone: e.target.value })}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Role *</label>
                <select
                  value={editUserModal.role || ROLES.STAFF}
                  onChange={(e) => setEditUserModal({ ...editUserModal, role: e.target.value })}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-xs"
                >
                  <option value={ROLES.SUPER_ADMIN}>Super Admin</option>
                  <option value={ROLES.FRANCHISE_OWNER}>Franchise Owner</option>
                  <option value={ROLES.BRANCH_MANAGER}>Branch Manager</option>
                  <option value={ROLES.STAFF}>Staff</option>
                </select>
              </div>
            </div>
            {editUserModal.role !== ROLES.SUPER_ADMIN && (
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Franchise</label>
                  <select
                    value={editUserModal.franchise_id || ''}
                    onChange={(e) => setEditUserModal({ ...editUserModal, franchise_id: e.target.value ? Number(e.target.value) : null, branch_id: null })}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-xs"
                  >
                    <option value="">Select franchise</option>
                    {liveFranchises.map((f) => (
                      <option key={f.franchise_id} value={f.franchise_id}>{f.franchise_name}</option>
                    ))}
                  </select>
                </div>
                {editUserModal.role !== ROLES.FRANCHISE_OWNER && (
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Branch</label>
                    <select
                      value={editUserModal.branch_id || ''}
                      onChange={(e) => setEditUserModal({ ...editUserModal, branch_id: e.target.value ? Number(e.target.value) : null })}
                      className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-xs"
                    >
                      <option value="">Select branch</option>
                      {liveBranches
                        .filter((b) => !editUserModal.franchise_id || b.franchise_id === editUserModal.franchise_id)
                        .map((b) => (
                          <option key={b.branch_id} value={b.branch_id}>{b.branch_name}</option>
                        ))}
                    </select>
                  </div>
                )}
              </div>
            )}
          </form>
        )}
      </Modal>

      {/* Outlet Details Drawer */}
      <Drawer
        isOpen={isDrawerOpen}
        onClose={() => setIsDrawerOpen(false)}
        title={selectedFranchise?.name}
        subtitle={`${selectedFranchise?.city}, ${selectedFranchise?.state} • ${selectedFranchise?.code}`}
      >
        {selectedFranchise && (
          <div className="space-y-5 text-xs sm:text-sm">
            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 flex items-center justify-between">
              <div>
                <span className="text-xs text-slate-500 block">Operational Status</span>
                <span className="text-sm font-bold text-slate-900">{selectedFranchise.status}</span>
              </div>
              <Badge variant={selectedFranchise.status === 'Active' ? 'success' : 'danger'} size="md">
                {selectedFranchise.status}
              </Badge>
            </div>
            <div className="space-y-2 text-xs">
              <div className="flex justify-between py-1 border-b border-slate-100">
                <span className="text-slate-500">Franchise Owner:</span>
                <span className="font-semibold text-slate-800">{selectedFranchise.ownerName}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-slate-100">
                <span className="text-slate-500">Owner Email:</span>
                <span className="text-slate-700">{selectedFranchise.ownerEmail}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-slate-100">
                <span className="text-slate-500">Operations Manager:</span>
                <span className="font-semibold text-slate-800">{selectedFranchise.managerName}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-slate-100">
                <span className="text-slate-500">Telephone:</span>
                <span className="text-slate-700">{selectedFranchise.phone}</span>
              </div>
            </div>
          </div>
        )}
      </Drawer>
      <GuidedTour
        storageKey="travelsphere_tour_seen_module1_all_tabs"
        steps={tourSteps}
        activeTab={activeTab}
        tabLabels={{ directory: 'Franchise Directory', users: 'User Management', approvals: 'Registration Approvals', invitations: 'Email Invitations', network: 'Franchises & Branches' }}
        onNavigate={handleTabChange}
        replayKey={tourReplayKey}
        autoStart={false}
      />
    </div>
  );
};
