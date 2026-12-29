import React, { useCallback, useEffect, useState } from 'react';
import {
  Mail,
  Send,
  RefreshCw,
  XCircle,
  CheckCircle2,
  Clock,
  AlertTriangle,
  ShieldCheck,
  UserCheck,
  UserX,
  Search
} from 'lucide-react';
import { Button } from '../../components/common/Button';
import { Badge } from '../../components/common/Badge';
import { Modal } from '../../components/common/Modal';
import {
  fetchRegistrationRequests,
  approveRegistrationRequest,
  rejectRegistrationRequest,
  fetchFranchisesLive,
  fetchBranchesLive,
  fetchEmailStatus,
  fetchInvitations,
  createInvitation,
  resendInvitation,
  cancelInvitation
} from '../../api/authApi';
import { ROLES } from '../../utils/rolePermissions';

const inputCls = 'w-full px-3 py-2 bg-[#F5F7FA] border border-slate-200 rounded-xl text-xs sm:text-sm text-[#142B4A] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#0F9D9A]';

export const RegistrationApprovalsPanel = ({ onMessage }) => {
  const [requests, setRequests] = useState([]);
  const [summary, setSummary] = useState({ total: 0, pending: 0, approved: 0, rejected: 0, emailVerified: 0, emailUnverified: 0 });
  const [franchises, setFranchises] = useState([]);
  const [branches, setBranches] = useState([]);
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(false);

  const [approveModal, setApproveModal] = useState(null);
  const [assignFranchiseId, setAssignFranchiseId] = useState('');
  const [assignBranchId, setAssignBranchId] = useState('');
  const [approveNotes, setApproveNotes] = useState('');

  const [rejectModal, setRejectModal] = useState(null);
  const [rejectReason, setRejectReason] = useState('Application does not meet franchise qualification criteria.');
  const [busy, setBusy] = useState(false);

  const notify = (type, text) => onMessage && onMessage({ type, text });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [regData, fList, bList] = await Promise.all([
        fetchRegistrationRequests(statusFilter),
        fetchFranchisesLive(),
        fetchBranchesLive(),
      ]);
      setRequests(regData?.requests || []);
      if (regData?.summary) setSummary(regData.summary);
      setFranchises(fList || []);
      setBranches(bList || []);
    } catch (err) {
      notify('error', err.message || 'Could not load registration requests.');
    } finally {
      setLoading(false);
    }
  }, [statusFilter]);

  useEffect(() => {
    load();
  }, [load]);

  const openApprove = (req) => {
    setApproveModal(req);
    setAssignFranchiseId('');
    setAssignBranchId('');
    setApproveNotes('');
  };

  const confirmApprove = async (e) => {
    e.preventDefault();
    if (!approveModal) return;
    setBusy(true);
    try {
      const assignment = {};
      if (assignFranchiseId) assignment.franchiseId = Number(assignFranchiseId);
      if (assignBranchId) assignment.branchId = Number(assignBranchId);
      if (approveNotes.trim()) assignment.notes = approveNotes.trim();
      const res = await approveRegistrationRequest(approveModal.reference_id, 'Super Admin', assignment);
      notify('success', res.message || `Approved ${approveModal.reference_id}.`);
      setApproveModal(null);
      await load();
    } catch (err) {
      notify('error', err.message || 'Approval failed.');
    } finally {
      setBusy(false);
    }
  };

  const confirmReject = async (e) => {
    e.preventDefault();
    if (!rejectModal) return;
    setBusy(true);
    try {
      const res = await rejectRegistrationRequest(rejectModal.reference_id, rejectReason, 'Super Admin');
      notify('success', res.message || `Rejected ${rejectModal.reference_id}.`);
      setRejectModal(null);
      await load();
    } catch (err) {
      notify('error', err.message || 'Rejection failed.');
    } finally {
      setBusy(false);
    }
  };

  const filtered = requests.filter((r) => {
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return (
      r.full_name?.toLowerCase().includes(q) ||
      r.email?.toLowerCase().includes(q) ||
      r.reference_id?.toLowerCase().includes(q) ||
      r.branch_name?.toLowerCase().includes(q)
    );
  });

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
        <div className="bg-white p-3.5 rounded-2xl border border-slate-200">
          <span className="text-[11px] text-slate-500">Total Requests</span>
          <p className="text-xl font-bold text-[#142B4A]">{summary.total}</p>
        </div>
        <div className="bg-white p-3.5 rounded-2xl border border-slate-200">
          <span className="text-[11px] text-amber-600">Pending Approval</span>
          <p className="text-xl font-bold text-amber-600">{summary.pending}</p>
        </div>
        <div className="bg-white p-3.5 rounded-2xl border border-slate-200">
          <span className="text-[11px] text-emerald-600">Approved</span>
          <p className="text-xl font-bold text-emerald-600">{summary.approved}</p>
        </div>
        <div className="bg-white p-3.5 rounded-2xl border border-slate-200">
          <span className="text-[11px] text-rose-600">Rejected</span>
          <p className="text-xl font-bold text-rose-600">{summary.rejected}</p>
        </div>
        <div className="bg-white p-3.5 rounded-2xl border border-slate-200">
          <span className="text-[11px] text-[#0F9D9A]">Email Verified</span>
          <p className="text-xl font-bold text-[#0F9D9A]">{summary.emailVerified ?? 0}</p>
        </div>
      </div>

      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-xs overflow-hidden">
        <div className="p-4 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="relative w-full max-w-sm">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search reference ID, name, email, branch..."
              className="w-full pl-9 pr-3 py-2 text-xs sm:text-sm bg-[#F5F7FA] border border-slate-200 rounded-xl"
            />
          </div>
          <div className="flex items-center gap-2">
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="px-3 py-2 text-xs bg-[#F5F7FA] border border-slate-200 rounded-xl"
            >
              <option value="ALL">All Statuses</option>
              <option value="PENDING">Pending Review</option>
              <option value="APPROVED">Approved</option>
              <option value="REJECTED">Rejected</option>
            </select>
            <Button variant="secondary" size="sm" icon={RefreshCw} onClick={load} disabled={loading}>
              Refresh
            </Button>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-500 uppercase text-[10px] border-b border-slate-200">
              <tr>
                <th className="py-3 px-4">Reference &amp; Applicant</th>
                <th className="py-3 px-4">Requested Role / Scope</th>
                <th className="py-3 px-4">Email Verification</th>
                <th className="py-3 px-4">Source</th>
                <th className="py-3 px-4">Approval Status</th>
                <th className="py-3 px-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filtered.map((req) => (
                <tr key={req.reference_id} className="hover:bg-slate-50/70">
                  <td className="py-3.5 px-4">
                    <div className="font-mono font-bold text-[#142B4A]">{req.reference_id}</div>
                    <div className="font-semibold text-slate-800">{req.full_name}</div>
                    <div className="text-[11px] text-slate-400">{req.email} &bull; {req.phone}</div>
                  </td>
                  <td className="py-3.5 px-4">
                    <Badge variant="primary" size="sm">{req.account_type}</Badge>
                    <div className="text-[11px] text-slate-600 mt-1">{req.org_name || req.branch_name}</div>
                    <div className="text-[10px] text-slate-400">{req.location}</div>
                  </td>
                  <td className="py-3.5 px-4">
                    <Badge variant={req.email_verified ? 'success' : 'warning'} size="sm">
                      {req.email_verified ? 'Verified' : 'Unverified'}
                    </Badge>
                  </td>
                  <td className="py-3.5 px-4">
                    <Badge variant="default" size="sm">
                      {req.invitation_id ? 'Invited' : 'Self-Registered'}
                    </Badge>
                  </td>
                  <td className="py-3.5 px-4">
                    <Badge
                      variant={req.status === 'APPROVED' ? 'success' : req.status === 'REJECTED' ? 'danger' : 'warning'}
                      size="sm"
                    >
                      {req.status}
                    </Badge>
                    {req.rejection_reason && (
                      <div className="text-[10px] text-rose-600 mt-1 max-w-[180px] truncate" title={req.rejection_reason}>
                        {req.rejection_reason}
                      </div>
                    )}
                  </td>
                  <td className="py-3.5 px-4 text-right whitespace-nowrap space-x-2">
                    {req.status === 'PENDING' && (
                      <>
                        <Button
                          variant="primary"
                          size="sm"
                          icon={UserCheck}
                          disabled={Boolean(req.otp_required && !req.email_verified)}
                          title={req.otp_required && !req.email_verified ? 'Waiting for applicant OTP email verification' : 'Approve registration'}
                          onClick={() => openApprove(req)}
                        >
                          Approve
                        </Button>
                        <Button
                          variant="danger"
                          size="sm"
                          icon={UserX}
                          onClick={() => {
                            setRejectModal(req);
                            setRejectReason('Application does not meet franchise qualification criteria.');
                          }}
                        >
                          Reject
                        </Button>
                      </>
                    )}
                  </td>
                </tr>
              ))}
              {!filtered.length && (
                <tr>
                  <td colSpan={6} className="py-8 text-center text-slate-400">No registration requests found.</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      <Modal
        isOpen={!!approveModal}
        onClose={() => setApproveModal(null)}
        title="Approve Partner Registration"
        subtitle={approveModal ? `${approveModal.full_name} (${approveModal.reference_id})` : ''}
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setApproveModal(null)}>Cancel</Button>
            <Button variant="primary" disabled={busy} onClick={confirmApprove}>
              {busy ? 'Approving...' : 'Confirm & Activate'}
            </Button>
          </div>
        }
      >
        {approveModal && (
          <form onSubmit={confirmApprove} className="space-y-3 text-xs">
            <div className="p-3 rounded-xl bg-[#F5F7FA] border border-slate-200 space-y-1">
              <div><strong>Email:</strong> {approveModal.email}</div>
              <div><strong>Requested Role:</strong> {approveModal.account_type}</div>
              <div><strong>Requested Branch:</strong> {approveModal.branch_name}</div>
            </div>
            <div>
              <label className="block font-semibold text-slate-700 mb-1">Assign Franchise (optional override)</label>
              <select value={assignFranchiseId} onChange={(e) => setAssignFranchiseId(e.target.value)} className={inputCls}>
                <option value="">Auto-resolve from application</option>
                {franchises.map((f) => (
                  <option key={f.franchise_id} value={f.franchise_id}>{f.franchise_name}</option>
                ))}
              </select>
            </div>
            {approveModal.account_type !== ROLES.FRANCHISE_OWNER && (
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Assign Branch (optional override)</label>
                <select value={assignBranchId} onChange={(e) => setAssignBranchId(e.target.value)} className={inputCls}>
                  <option value="">Auto-resolve from application</option>
                  {branches
                    .filter((b) => !assignFranchiseId || b.franchise_id === Number(assignFranchiseId))
                    .map((b) => (
                      <option key={b.branch_id} value={b.branch_id}>{b.branch_name} ({b.city})</option>
                    ))}
                </select>
              </div>
            )}
          </form>
        )}
      </Modal>

      <Modal
        isOpen={!!rejectModal}
        onClose={() => setRejectModal(null)}
        title="Reject Registration Request"
        subtitle={rejectModal ? `${rejectModal.full_name} (${rejectModal.reference_id})` : ''}
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setRejectModal(null)}>Cancel</Button>
            <Button variant="danger" disabled={busy} onClick={confirmReject}>
              {busy ? 'Rejecting...' : 'Confirm Rejection'}
            </Button>
          </div>
        }
      >
        <form onSubmit={confirmReject} className="space-y-3 text-xs">
          <label className="block font-semibold text-slate-700">Rejection Reason</label>
          <textarea
            rows={3}
            required
            value={rejectReason}
            onChange={(e) => setRejectReason(e.target.value)}
            className={inputCls}
          />
        </form>
      </Modal>
    </div>
  );
};

export const InvitationsPanel = ({ onMessage }) => {
  const [invitations, setInvitations] = useState([]);
  const [summary, setSummary] = useState({ total: 0, pending: 0, accepted: 0, expired: 0, cancelled: 0 });
  const [emailStatus, setEmailStatus] = useState(null);
  const [franchises, setFranchises] = useState([]);
  const [branches, setBranches] = useState([]);
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [loading, setLoading] = useState(false);

  const [isInviteModalOpen, setIsInviteModalOpen] = useState(false);
  const [inviteForm, setInviteForm] = useState({
    email: '',
    intendedRole: ROLES.BRANCH_MANAGER,
    franchiseId: '',
    branchId: '',
    notes: '',
    expiresInHours: 72,
  });
  const [sending, setSending] = useState(false);

  const notify = (type, text) => onMessage && onMessage({ type, text });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [invData, smtp, fList, bList] = await Promise.all([
        fetchInvitations(statusFilter),
        fetchEmailStatus(),
        fetchFranchisesLive(),
        fetchBranchesLive(),
      ]);
      setInvitations(invData?.invitations || []);
      if (invData?.summary) setSummary(invData.summary);
      setEmailStatus(smtp);
      setFranchises(fList || []);
      setBranches(bList || []);
    } catch (err) {
      notify('error', err.message || 'Could not load invitations.');
    } finally {
      setLoading(false);
    }
  }, [statusFilter]);

  useEffect(() => {
    load();
  }, [load]);

  const handleSendInvite = async (e) => {
    e.preventDefault();
    setSending(true);
    try {
      const payload = {
        email: inviteForm.email.trim(),
        intendedRole: inviteForm.intendedRole,
        franchiseId: inviteForm.franchiseId ? Number(inviteForm.franchiseId) : undefined,
        branchId: inviteForm.branchId ? Number(inviteForm.branchId) : undefined,
        notes: inviteForm.notes.trim() || undefined,
        expiresInHours: Number(inviteForm.expiresInHours) || 72,
      };
      const res = await createInvitation(payload);
      notify('success', res.message || `Invitation emailed to ${payload.email}.`);
      setIsInviteModalOpen(false);
      setInviteForm({ email: '', intendedRole: ROLES.BRANCH_MANAGER, franchiseId: '', branchId: '', notes: '', expiresInHours: 72 });
      await load();
    } catch (err) {
      notify('error', err.message || 'Failed to send invitation.');
    } finally {
      setSending(false);
    }
  };

  const handleResend = async (inv) => {
    try {
      const res = await resendInvitation(inv.id);
      notify('success', res.message || `Invitation resent to ${inv.email}.`);
      await load();
    } catch (err) {
      notify('error', err.message || 'Could not resend invitation.');
    }
  };

  const handleCancel = async (inv) => {
    try {
      const res = await cancelInvitation(inv.id);
      notify('success', res.message || `Cancelled invitation for ${inv.email}.`);
      await load();
    } catch (err) {
      notify('error', err.message || 'Could not cancel invitation.');
    }
  };

  return (
    <div className="space-y-5">
      {emailStatus && !emailStatus.configured && (
        <div className="p-4 rounded-2xl bg-amber-50 border border-amber-200 text-amber-800 text-xs flex items-start gap-2.5">
          <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-amber-600" />
          <div>
            <p className="font-bold">SMTP Email Delivery Not Configured</p>
            <p className="mt-0.5">
              Set <code>SMTP_HOST</code>, <code>SMTP_PORT</code>, and <code>SMTP_FROM_EMAIL</code> environment variables to send real invitation and OTP verification emails.
            </p>
          </div>
        </div>
      )}

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="bg-white p-3.5 rounded-2xl border border-slate-200">
          <span className="text-[11px] text-slate-500">Total Invitations</span>
          <p className="text-xl font-bold text-[#142B4A]">{summary.total}</p>
        </div>
        <div className="bg-white p-3.5 rounded-2xl border border-slate-200">
          <span className="text-[11px] text-amber-600">Pending / Verifying</span>
          <p className="text-xl font-bold text-amber-600">{summary.pending}</p>
        </div>
        <div className="bg-white p-3.5 rounded-2xl border border-slate-200">
          <span className="text-[11px] text-emerald-600">Accepted</span>
          <p className="text-xl font-bold text-emerald-600">{summary.accepted}</p>
        </div>
        <div className="bg-white p-3.5 rounded-2xl border border-slate-200">
          <span className="text-[11px] text-rose-600">Expired / Cancelled</span>
          <p className="text-xl font-bold text-rose-600">{(summary.expired || 0) + (summary.cancelled || 0)}</p>
        </div>
      </div>

      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-xs overflow-hidden">
        <div className="p-4 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="px-3 py-2 text-xs bg-[#F5F7FA] border border-slate-200 rounded-xl"
            >
              <option value="ALL">All Invitations</option>
              <option value="PENDING">Pending</option>
              <option value="EMAIL_VERIFIED">Email Verified</option>
              <option value="ACCEPTED">Accepted</option>
              <option value="EXPIRED">Expired</option>
              <option value="CANCELLED">Cancelled</option>
            </select>
            <Button variant="secondary" size="sm" icon={RefreshCw} onClick={load} disabled={loading}>
              Refresh
            </Button>
          </div>
          <Button variant="primary" size="md" icon={Send} onClick={() => setIsInviteModalOpen(true)}>
            Send Email Invitation
          </Button>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-500 uppercase text-[10px] border-b border-slate-200">
              <tr>
                <th className="py-3 px-4">Recipient Email</th>
                <th className="py-3 px-4">Intended Role &amp; Scope</th>
                <th className="py-3 px-4">OTP Email Verified</th>
                <th className="py-3 px-4">Status</th>
                <th className="py-3 px-4">Created / Expires (UTC)</th>
                <th className="py-3 px-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {invitations.map((inv) => (
                <tr key={inv.id} className="hover:bg-slate-50/70">
                  <td className="py-3.5 px-4">
                    <div className="font-semibold text-[#142B4A]">{inv.email}</div>
                    <div className="text-[10px] text-slate-400">Invited by {inv.invited_by_name || inv.invited_by_email}</div>
                  </td>
                  <td className="py-3.5 px-4">
                    <Badge variant="primary" size="sm">{inv.intended_role}</Badge>
                    <div className="text-[11px] text-slate-600 mt-1">
                      {inv.franchise_name || 'Global Network'}
                      {inv.branch_name ? ` • ${inv.branch_name}` : ''}
                    </div>
                  </td>
                  <td className="py-3.5 px-4">
                    <Badge variant={inv.email_verified ? 'success' : 'default'} size="sm">
                      {inv.email_verified ? 'Verified' : 'Pending'}
                    </Badge>
                  </td>
                  <td className="py-3.5 px-4">
                    <Badge
                      variant={
                        inv.status === 'ACCEPTED'
                          ? 'success'
                          : inv.status === 'CANCELLED' || inv.status === 'EXPIRED'
                          ? 'danger'
                          : 'warning'
                      }
                      size="sm"
                    >
                      {inv.status}
                    </Badge>
                  </td>
                  <td className="py-3.5 px-4 font-mono text-[11px] text-slate-500">
                    <div>{inv.created_at}</div>
                    <div>Exp: {inv.expires_at}</div>
                  </td>
                  <td className="py-3.5 px-4 text-right whitespace-nowrap space-x-2">
                    {['PENDING', 'EMAIL_VERIFIED', 'EXPIRED'].includes(inv.status) && (
                      <Button variant="secondary" size="sm" icon={RefreshCw} onClick={() => handleResend(inv)}>
                        Resend
                      </Button>
                    )}
                    {['PENDING', 'EMAIL_VERIFIED'].includes(inv.status) && (
                      <Button variant="danger" size="sm" icon={XCircle} onClick={() => handleCancel(inv)}>
                        Cancel
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
              {!invitations.length && (
                <tr>
                  <td colSpan={6} className="py-8 text-center text-slate-400">No invitations sent yet.</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      <Modal
        isOpen={isInviteModalOpen}
        onClose={() => setIsInviteModalOpen(false)}
        title="Send Platform Email Invitation"
        subtitle="The recipient will verify their email via 6-digit OTP and complete setup under your assigned role and scope."
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setIsInviteModalOpen(false)}>Cancel</Button>
            <Button variant="primary" disabled={sending} onClick={handleSendInvite}>
              {sending ? 'Sending Email...' : 'Send Invitation'}
            </Button>
          </div>
        }
      >
        <form onSubmit={handleSendInvite} className="space-y-3 text-xs">
          <div>
            <label className="block font-semibold text-slate-700 mb-1">Recipient Email *</label>
            <input
              type="email"
              required
              value={inviteForm.email}
              onChange={(e) => setInviteForm({ ...inviteForm, email: e.target.value })}
              placeholder="partner@company.com"
              className={inputCls}
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block font-semibold text-slate-700 mb-1">Assigned Role *</label>
              <select
                value={inviteForm.intendedRole}
                onChange={(e) => setInviteForm({ ...inviteForm, intendedRole: e.target.value, branchId: '' })}
                className={inputCls}
              >
                <option value={ROLES.FRANCHISE_OWNER}>Franchise Owner</option>
                <option value={ROLES.BRANCH_MANAGER}>Branch Manager</option>
                <option value={ROLES.STAFF}>Staff</option>
                <option value={ROLES.SUPER_ADMIN}>Super Admin</option>
              </select>
            </div>
            <div>
              <label className="block font-semibold text-slate-700 mb-1">Expiry (Hours)</label>
              <input
                type="number"
                min={1}
                max={720}
                value={inviteForm.expiresInHours}
                onChange={(e) => setInviteForm({ ...inviteForm, expiresInHours: e.target.value })}
                className={inputCls}
              />
            </div>
          </div>

          {inviteForm.intendedRole !== ROLES.SUPER_ADMIN && (
            <div>
              <label className="block font-semibold text-slate-700 mb-1">Franchise *</label>
              <select
                required
                value={inviteForm.franchiseId}
                onChange={(e) => setInviteForm({ ...inviteForm, franchiseId: e.target.value, branchId: '' })}
                className={inputCls}
              >
                <option value="">Select franchise</option>
                {franchises.map((f) => (
                  <option key={f.franchise_id} value={f.franchise_id}>{f.franchise_name}</option>
                ))}
              </select>
            </div>
          )}

          {(inviteForm.intendedRole === ROLES.BRANCH_MANAGER || inviteForm.intendedRole === ROLES.STAFF) && (
            <div>
              <label className="block font-semibold text-slate-700 mb-1">Assigned Branch *</label>
              <select
                required
                value={inviteForm.branchId}
                onChange={(e) => setInviteForm({ ...inviteForm, branchId: e.target.value })}
                className={inputCls}
              >
                <option value="">Select branch</option>
                {branches
                  .filter((b) => !inviteForm.franchiseId || b.franchise_id === Number(inviteForm.franchiseId))
                  .map((b) => (
                    <option key={b.branch_id} value={b.branch_id}>{b.branch_name} ({b.city})</option>
                  ))}
              </select>
            </div>
          )}

          <div>
            <label className="block font-semibold text-slate-700 mb-1">Internal Notes (Optional)</label>
            <input
              type="text"
              value={inviteForm.notes}
              onChange={(e) => setInviteForm({ ...inviteForm, notes: e.target.value })}
              placeholder="Onboarding notes"
              className={inputCls}
            />
          </div>
        </form>
      </Modal>
    </div>
  );
};
