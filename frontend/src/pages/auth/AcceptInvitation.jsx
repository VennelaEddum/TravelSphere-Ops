import React, { useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import {
  Mail,
  ShieldCheck,
  Lock,
  User,
  Phone,
  Building2,
  GitBranch,
  CheckCircle2,
  AlertCircle,
  RefreshCw,
  ArrowRight,
  Eye,
  EyeOff
} from 'lucide-react';
import { Button } from '../../components/common/Button';
import {
  previewInvitation,
  sendInvitationOtp,
  resendInvitationOtp,
  verifyInvitationOtp,
  acceptInvitation
} from '../../api/authApi';

export const AcceptInvitation = () => {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();

  const [token, setToken] = useState(searchParams.get('token') || '');
  const [inviteInfo, setInviteInfo] = useState(null);
  const [loadingInvite, setLoadingInvite] = useState(false);
  const [inviteError, setInviteError] = useState(null);

  const [otp, setOtp] = useState('');
  const [otpSent, setOtpSent] = useState(false);
  const [cooldown, setCooldown] = useState(0);
  const [otpBusy, setOtpBusy] = useState(false);
  const [emailVerified, setEmailVerified] = useState(false);

  const [fullName, setFullName] = useState('');
  const [phone, setPhone] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPwd, setShowPwd] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [acceptedResult, setAcceptedResult] = useState(null);
  const [formMsg, setFormMsg] = useState(null);

  const loadInvite = async (tok) => {
    if (!tok) return;
    setLoadingInvite(true);
    setInviteError(null);
    try {
      const data = await previewInvitation(tok);
      setInviteInfo(data);
      setEmailVerified(Boolean(data.emailVerified));
    } catch (err) {
      setInviteError(err.message || 'Invitation is invalid, cancelled, or expired.');
    } finally {
      setLoadingInvite(false);
    }
  };

  useEffect(() => {
    if (token) {
      loadInvite(token);
    }
  }, []);

  useEffect(() => {
    if (cooldown <= 0) return;
    const t = setInterval(() => setCooldown((c) => (c > 0 ? c - 1 : 0)), 1000);
    return () => clearInterval(t);
  }, [cooldown]);

  const handleSendOtp = async (isResend = false) => {
    setFormMsg(null);
    setOtpBusy(true);
    try {
      const res = isResend ? await resendInvitationOtp(token) : await sendInvitationOtp(token);
      if (res.alreadyVerified) {
        setEmailVerified(true);
        setFormMsg({ type: 'success', text: res.message });
      } else {
        setOtpSent(true);
        setCooldown(res.resendCooldownSeconds ?? 60);
        setFormMsg({ type: 'success', text: `Verification code sent to ${inviteInfo.email}.` });
      }
    } catch (err) {
      setFormMsg({ type: 'error', text: err.message });
    } finally {
      setOtpBusy(false);
    }
  };

  const handleVerifyOtp = async (e) => {
    e.preventDefault();
    setFormMsg(null);
    if (!/^\d{6}$/.test(otp.trim())) {
      setFormMsg({ type: 'error', text: 'Enter the 6-digit numeric OTP sent to your email.' });
      return;
    }
    setOtpBusy(true);
    try {
      const res = await verifyInvitationOtp(token, otp.trim());
      setEmailVerified(true);
      setFormMsg({ type: 'success', text: res.message || 'Email verified successfully.' });
    } catch (err) {
      setFormMsg({ type: 'error', text: err.message });
    } finally {
      setOtpBusy(false);
    }
  };

  const handleAccept = async (e) => {
    e.preventDefault();
    setFormMsg(null);
    if (fullName.trim().length < 2) {
      setFormMsg({ type: 'error', text: 'Full name is required.' });
      return;
    }
    if (!/^\+?[\d\s\-()]{7,20}$/.test(phone.trim())) {
      setFormMsg({ type: 'error', text: 'Enter a valid phone number.' });
      return;
    }
    if (password.length < 8 || !/(?=.*[a-z])(?=.*[A-Z])(?=.*\d)/.test(password)) {
      setFormMsg({ type: 'error', text: 'Password must be at least 8 characters with uppercase, lowercase, and numeric digits.' });
      return;
    }
    if (password !== confirmPassword) {
      setFormMsg({ type: 'error', text: 'Passwords do not match.' });
      return;
    }

    setSubmitting(true);
    try {
      const res = await acceptInvitation({
        token,
        fullName: fullName.trim(),
        phone: phone.trim(),
        password,
      });
      setAcceptedResult(res);
    } catch (err) {
      setFormMsg({ type: 'error', text: err.message || 'Failed to accept invitation.' });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#F5F7FA] flex items-center justify-center p-4 sm:p-6">
      <div className="max-w-xl w-full bg-white rounded-3xl border border-slate-200 shadow-xl p-6 sm:p-8 space-y-6">
        <div className="flex items-center justify-between border-b border-slate-100 pb-4">
          <img src="/assets/travelsphere-ops-logo.png" alt="TravelSphere Ops" className="h-9 w-auto object-contain" />
          <span className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-[#0F9D9A] bg-[#EAF4FA] px-3 py-1 rounded-full border border-[#0F9D9A]/30">
            <ShieldCheck className="w-3.5 h-3.5" /> Invited Onboarding
          </span>
        </div>

        {loadingInvite ? (
          <div className="py-12 text-center text-sm text-slate-500">Validating invitation token...</div>
        ) : inviteError ? (
          <div className="space-y-4 text-center py-6">
            <div className="w-12 h-12 rounded-2xl bg-rose-50 text-rose-600 flex items-center justify-center mx-auto">
              <AlertCircle className="w-6 h-6" />
            </div>
            <h2 className="text-lg font-bold text-[#142B4A]">Invitation Unavailable</h2>
            <p className="text-xs sm:text-sm text-rose-700">{inviteError}</p>
            <Button variant="primary" onClick={() => navigate('/login')}>Go to Login</Button>
          </div>
        ) : !inviteInfo ? (
          <div className="space-y-4">
            <h1 className="text-xl font-bold text-[#142B4A]">Accept Platform Invitation</h1>
            <p className="text-xs text-slate-600">Paste your invitation token from the invitation email.</p>
            <div className="flex gap-2">
              <input
                type="text"
                value={token}
                onChange={(e) => setToken(e.target.value)}
                placeholder="Invitation token"
                className="flex-1 px-3 py-2 text-sm bg-[#F5F7FA] border border-slate-200 rounded-xl"
              />
              <Button variant="primary" onClick={() => loadInvite(token)}>Load Invitation</Button>
            </div>
          </div>
        ) : acceptedResult ? (
          <div className="space-y-5 text-center py-4">
            <div className="w-14 h-14 rounded-2xl bg-emerald-50 border border-emerald-200 text-emerald-600 flex items-center justify-center mx-auto">
              <CheckCircle2 className="w-8 h-8" />
            </div>
            <h2 className="text-2xl font-extrabold text-[#142B4A]">Invitation Accepted</h2>
            <p className="text-sm text-slate-600">{acceptedResult.message}</p>
            <Button variant="primary" size="lg" onClick={() => navigate('/login')}>
              Proceed to Sign In
            </Button>
          </div>
        ) : (
          <div className="space-y-5">
            <div>
              <h1 className="text-xl font-extrabold text-[#142B4A]">Complete Invited Account Setup</h1>
              <p className="text-xs text-slate-500 mt-0.5">
                Invited by {inviteInfo.invitedByName}. Assigned permissions are locked by Head Office.
              </p>
            </div>

            {/* Immutable Admin-Assigned Scope */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 p-4 rounded-2xl bg-[#EAF4FA]/70 border border-[#0F9D9A]/30 text-xs">
              <div className="flex items-center gap-2">
                <Mail className="w-4 h-4 text-[#0F9D9A]" />
                <div>
                  <span className="text-slate-500 block text-[10px] uppercase">Email</span>
                  <span className="font-bold text-[#142B4A]">{inviteInfo.email}</span>
                </div>
              </div>
              <div className="flex items-center gap-2">
                <ShieldCheck className="w-4 h-4 text-[#0F9D9A]" />
                <div>
                  <span className="text-slate-500 block text-[10px] uppercase">Assigned Role (Locked)</span>
                  <span className="font-bold text-[#142B4A]">{inviteInfo.intendedRole}</span>
                </div>
              </div>
              <div className="flex items-center gap-2">
                <Building2 className="w-4 h-4 text-[#0F9D9A]" />
                <div>
                  <span className="text-slate-500 block text-[10px] uppercase">Franchise Scope</span>
                  <span className="font-semibold text-[#142B4A]">{inviteInfo.franchiseName || 'Global Network'}</span>
                </div>
              </div>
              <div className="flex items-center gap-2">
                <GitBranch className="w-4 h-4 text-[#0F9D9A]" />
                <div>
                  <span className="text-slate-500 block text-[10px] uppercase">Branch Scope</span>
                  <span className="font-semibold text-[#142B4A]">{inviteInfo.branchName || 'All Branches'}</span>
                </div>
              </div>
            </div>

            {formMsg && (
              <div className={`p-3 rounded-xl border text-xs flex items-start gap-2 ${
                formMsg.type === 'success' ? 'bg-emerald-50 border-emerald-200 text-emerald-700' : 'bg-rose-50 border-rose-200 text-rose-700'
              }`}>
                {formMsg.type === 'success' ? <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" /> : <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />}
                <span>{formMsg.text}</span>
              </div>
            )}

            {/* Step 1: Verify Email via OTP */}
            {!emailVerified ? (
              <div className="p-4 rounded-2xl border border-slate-200 bg-[#F5F7FA] space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-[#142B4A]">Step 1: Verify Email Address with OTP</span>
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    icon={RefreshCw}
                    disabled={otpBusy || cooldown > 0}
                    onClick={() => handleSendOtp(otpSent)}
                  >
                    {otpSent ? (cooldown > 0 ? `Resend (${cooldown}s)` : 'Resend OTP') : 'Send OTP'}
                  </Button>
                </div>

                {otpSent && (
                  <form onSubmit={handleVerifyOtp} className="flex gap-2">
                    <input
                      type="text"
                      inputMode="numeric"
                      maxLength={6}
                      value={otp}
                      onChange={(e) => setOtp(e.target.value.replace(/\D/g, '').slice(0, 6))}
                      placeholder="6-digit OTP"
                      className="flex-1 px-3 py-2 bg-white border border-slate-200 rounded-xl font-mono text-sm tracking-widest"
                    />
                    <Button type="submit" variant="primary" size="md" disabled={otpBusy}>
                      Verify OTP
                    </Button>
                  </form>
                )}
              </div>
            ) : (
              /* Step 2: Account Setup Form */
              <form onSubmit={handleAccept} className="space-y-3.5">
                <div className="flex items-center gap-2 text-xs font-semibold text-emerald-700 bg-emerald-50 border border-emerald-200 px-3 py-2 rounded-xl">
                  <CheckCircle2 className="w-4 h-4" /> Step 1 Complete: Email verified. Complete your profile and password below.
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Full Name *</label>
                    <div className="relative">
                      <User className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                      <input
                        type="text"
                        required
                        value={fullName}
                        onChange={(e) => setFullName(e.target.value)}
                        placeholder="Your full name"
                        className="w-full pl-9 pr-3 py-2 bg-[#F5F7FA] border border-slate-200 rounded-xl text-sm"
                      />
                    </div>
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Mobile Phone *</label>
                    <div className="relative">
                      <Phone className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                      <input
                        type="text"
                        required
                        value={phone}
                        onChange={(e) => setPhone(e.target.value)}
                        placeholder="+91 98200 12345"
                        className="w-full pl-9 pr-3 py-2 bg-[#F5F7FA] border border-slate-200 rounded-xl text-sm"
                      />
                    </div>
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Password *</label>
                    <div className="relative">
                      <Lock className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                      <input
                        type={showPwd ? 'text' : 'password'}
                        required
                        value={password}
                        onChange={(e) => setPassword(e.target.value)}
                        placeholder="8+ chars, upper/lower/digit"
                        className="w-full pl-9 pr-9 py-2 bg-[#F5F7FA] border border-slate-200 rounded-xl text-sm"
                      />
                      <button
                        type="button"
                        onClick={() => setShowPwd(!showPwd)}
                        className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400"
                      >
                        {showPwd ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
                      </button>
                    </div>
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Confirm Password *</label>
                    <input
                      type={showPwd ? 'text' : 'password'}
                      required
                      value={confirmPassword}
                      onChange={(e) => setConfirmPassword(e.target.value)}
                      placeholder="Re-enter password"
                      className="w-full px-3 py-2 bg-[#F5F7FA] border border-slate-200 rounded-xl text-sm"
                    />
                  </div>
                </div>

                <Button type="submit" variant="primary" size="lg" className="w-full justify-center" disabled={submitting} icon={ArrowRight}>
                  {submitting ? 'Activating Account...' : 'Accept Invitation & Activate Account'}
                </Button>
              </form>
            )}

            <div className="text-center pt-2 border-t border-slate-100 text-xs">
              <Link to="/login" className="text-[#0F9D9A] font-semibold hover:underline">
                Already activated? Sign in
              </Link>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
