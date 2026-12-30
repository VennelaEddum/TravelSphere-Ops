import React, { useState } from 'react';
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { Clock, CheckCircle2, ArrowLeft, RefreshCw, ShieldCheck, AlertCircle } from 'lucide-react';
import { Button } from '../../components/common/Button';
import { fetchRegistrationStatus } from '../../api/authApi';

export const PendingApproval = () => {
  const location = useLocation();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const state = location.state || {};

  const [email, setEmail] = useState(state.email || searchParams.get('email') || '');
  const [referenceId, setReferenceId] = useState(state.referenceId || searchParams.get('ref') || '');
  const [statusData, setStatusData] = useState(
    state.referenceId
      ? {
          referenceId: state.referenceId,
          email: state.email,
          fullName: state.fullName,
          accountType: state.accountType,
          branchName: state.branchName,
          status: 'PENDING',
          emailVerified: state.emailVerified ?? true,
        }
      : null
  );
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const handleRefresh = async (e) => {
    if (e) e.preventDefault();
    if (!referenceId.trim() || !email.trim()) {
      setError('Enter both Application Reference ID and Email to check status.');
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const res = await fetchRegistrationStatus(referenceId.trim(), email.trim());
      setStatusData(res);
    } catch (err) {
      setError(err.message || 'Unable to look up registration status.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#F5F7FA] flex items-center justify-center p-4 sm:p-6">
      <div className="max-w-lg w-full bg-white rounded-3xl border border-slate-200 shadow-xl p-6 sm:p-8 space-y-6 text-center">
        <div className="w-16 h-16 rounded-3xl bg-[#EAF4FA] border border-[#0F9D9A]/30 text-[#0F9D9A] flex items-center justify-center mx-auto shadow-sm">
          {statusData?.status === 'APPROVED' ? (
            <CheckCircle2 className="w-8 h-8 text-emerald-600" />
          ) : (
            <Clock className="w-8 h-8 text-amber-600" />
          )}
        </div>

        <div className="space-y-2">
          <div className="flex items-center justify-center gap-2 flex-wrap">
            {statusData?.emailVerified && (
              <span className="inline-flex items-center gap-1 text-[11px] font-bold uppercase tracking-wider text-emerald-700 bg-emerald-50 border border-emerald-200 px-3 py-1 rounded-full">
                <ShieldCheck className="w-3.5 h-3.5" /> Email Verified
              </span>
            )}
            <span className="inline-flex items-center gap-1 text-[11px] font-bold uppercase tracking-wider text-amber-700 bg-amber-50 border border-amber-200 px-3 py-1 rounded-full">
              Status: {statusData?.status === 'APPROVED' ? 'Approved' : statusData?.status === 'REJECTED' ? 'Rejected' : 'Pending Super Admin Approval'}
            </span>
          </div>

          <h1 className="text-2xl font-extrabold text-[#142B4A]">
            {statusData?.status === 'APPROVED'
              ? 'Your Account Has Been Approved!'
              : statusData?.status === 'REJECTED'
              ? 'Application Not Approved'
              : 'Awaiting Administrator Approval'}
          </h1>
          <p className="text-xs sm:text-sm text-slate-600 leading-relaxed">
            {statusData?.status === 'APPROVED'
              ? 'Head Office has activated your access. You may now sign in with your registered credentials.'
              : statusData?.status === 'REJECTED'
              ? 'This application was declined by Head Office. Please contact support for details.'
              : 'Your email verification is recorded. For security and tenant isolation, a Super Admin must review and approve your franchise registration before login is permitted.'}
          </p>
        </div>

        {statusData && (
          <div className="p-4 rounded-2xl bg-[#F5F7FA] border border-slate-200 text-xs text-left space-y-2">
            <div className="flex justify-between">
              <span className="text-slate-500">Reference ID:</span>
              <span className="font-mono font-bold text-[#142B4A]">{statusData.referenceId}</span>
            </div>
            {statusData.fullName && (
              <div className="flex justify-between">
                <span className="text-slate-500">Applicant:</span>
                <span className="font-semibold text-slate-900">{statusData.fullName}</span>
              </div>
            )}
            <div className="flex justify-between">
              <span className="text-slate-500">Email:</span>
              <span className="font-semibold text-slate-800">{statusData.email}</span>
            </div>
            {statusData.accountType && (
              <div className="flex justify-between">
                <span className="text-slate-500">Requested Role:</span>
                <span className="font-semibold text-[#0F9D9A]">{statusData.accountType}</span>
              </div>
            )}
          </div>
        )}

        {error && (
          <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs flex items-center gap-2 text-left">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleRefresh} className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-left pt-2 border-t border-slate-100">
          <input
            type="text"
            placeholder="Reference ID (e.g. REG-2026-1234)"
            value={referenceId}
            onChange={(e) => setReferenceId(e.target.value)}
            className="px-3 py-2 text-xs bg-[#F5F7FA] border border-slate-200 rounded-xl"
          />
          <input
            type="email"
            placeholder="Registered Email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="px-3 py-2 text-xs bg-[#F5F7FA] border border-slate-200 rounded-xl"
          />
          <div className="sm:col-span-2 flex items-center justify-between gap-3 pt-2">
            <Button type="submit" variant="secondary" size="md" icon={RefreshCw} disabled={loading}>
              {loading ? 'Checking...' : 'Refresh Status'}
            </Button>
            <Button type="button" variant="primary" size="md" icon={ArrowLeft} onClick={() => navigate('/login')}>
              Return to Login
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
};
