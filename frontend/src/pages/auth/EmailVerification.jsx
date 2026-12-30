import React, { useEffect, useMemo, useState } from 'react';
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import {
  Mail,
  ShieldCheck,
  RefreshCw,
  ArrowLeft,
  CheckCircle2,
  AlertCircle,
  Clock,
  ArrowRight
} from 'lucide-react';
import { Button } from '../../components/common/Button';
import { verifyRegistrationOtp, resendRegistrationOtp } from '../../api/authApi';

export const EmailVerification = () => {
  const location = useLocation();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();

  const initialState = location.state || {};
  const [email, setEmail] = useState(
    initialState.email || searchParams.get('email') || ''
  );
  const [referenceId, setReferenceId] = useState(
    initialState.referenceId || searchParams.get('ref') || ''
  );
  const [otp, setOtp] = useState('');
  const [expiresAt, setExpiresAt] = useState(initialState.otpExpiresAt || null);
  const [cooldown, setCooldown] = useState(initialState.resendCooldownSeconds ?? 60);
  const [expirySeconds, setExpirySeconds] = useState(300);

  const [verifying, setVerifying] = useState(false);
  const [resending, setResending] = useState(false);
  const [error, setError] = useState(null);
  const [successMsg, setSuccessMsg] = useState(null);

  useEffect(() => {
    if (!expiresAt) return;
    const calcRemaining = () => {
      const target = new Date(expiresAt.replace(' ', 'T') + (expiresAt.endsWith('Z') ? '' : 'Z')).getTime();
      const diff = Math.max(0, Math.floor((target - Date.now()) / 1000));
      setExpirySeconds(diff);
    };
    calcRemaining();
    const timer = setInterval(calcRemaining, 1000);
    return () => clearInterval(timer);
  }, [expiresAt]);

  useEffect(() => {
    if (cooldown <= 0) return;
    const timer = setInterval(() => {
      setCooldown((prev) => (prev > 0 ? prev - 1 : 0));
    }, 1000);
    return () => clearInterval(timer);
  }, [cooldown]);

  const formattedExpiry = useMemo(() => {
    const mins = Math.floor(expirySeconds / 60);
    const secs = expirySeconds % 60;
    return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
  }, [expirySeconds]);

  const handleVerify = async (e) => {
    e.preventDefault();
    setError(null);
    setSuccessMsg(null);
    if (!email.trim()) {
      setError('Email address is required.');
      return;
    }
    if (!/^\d{6}$/.test(otp.trim())) {
      setError('Please enter a valid 6-digit numeric verification code.');
      return;
    }

    setVerifying(true);
    try {
      const res = await verifyRegistrationOtp({
        email: email.trim().toLowerCase(),
        otp: otp.trim(),
        referenceId: referenceId.trim() || undefined,
      });
      setSuccessMsg(res.message || 'Email verified successfully.');
      setTimeout(() => {
        navigate('/pending-approval', {
          replace: true,
          state: {
            email: res.email || email.trim().toLowerCase(),
            referenceId: res.referenceId || referenceId,
            fullName: initialState.fullName,
            accountType: initialState.accountType,
            branchName: initialState.branchName,
            emailVerified: true,
          },
        });
      }, 900);
    } catch (err) {
      setError(err.message || 'Verification failed. Please check the code and try again.');
    } finally {
      setVerifying(false);
    }
  };

  const handleResend = async () => {
    setError(null);
    setSuccessMsg(null);
    if (!email.trim()) {
      setError('Enter the registered email address to resend the OTP.');
      return;
    }

    setResending(true);
    try {
      const res = await resendRegistrationOtp({
        email: email.trim().toLowerCase(),
        referenceId: referenceId.trim() || undefined,
      });
      setExpiresAt(res.expiresAt || null);
      setCooldown(res.resendCooldownSeconds ?? 60);
      setOtp('');
      setSuccessMsg(res.message || `A fresh 6-digit verification code was sent to ${email}.`);
    } catch (err) {
      setError(err.message || 'Unable to resend verification code.');
    } finally {
      setResending(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#F5F7FA] flex items-center justify-center p-4 sm:p-6">
      <div className="max-w-lg w-full bg-white rounded-3xl border border-slate-200 shadow-xl p-6 sm:p-8 space-y-6">
        <div className="flex items-center justify-between border-b border-slate-100 pb-4">
          <img src="/assets/travelsphere-ops-logo.png" alt="TravelSphere Ops" className="h-9 w-auto object-contain" />
          <span className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-[#0F9D9A] bg-[#EAF4FA] px-3 py-1 rounded-full border border-[#0F9D9A]/30">
            <ShieldCheck className="w-3.5 h-3.5" /> Email OTP Verification
          </span>
        </div>

        <div className="space-y-1">
          <h1 className="text-2xl font-extrabold text-[#142B4A]">Verify Your Email Address</h1>
          <p className="text-xs sm:text-sm text-slate-600">
            Enter the 6-digit single-use verification code sent to your email address.
          </p>
        </div>

        {error && (
          <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs flex items-start gap-2">
            <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        )}

        {successMsg && (
          <div className="p-3.5 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-700 text-xs flex items-start gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{successMsg}</span>
          </div>
        )}

        <form onSubmit={handleVerify} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Registered Email *</label>
            <div className="relative">
              <Mail className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="name@company.com"
                className="w-full pl-9 pr-3 py-2.5 bg-[#F5F7FA] border border-slate-200 rounded-xl text-sm text-[#142B4A] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#0F9D9A]"
              />
            </div>
          </div>

          {referenceId && (
            <div className="flex items-center justify-between px-3.5 py-2.5 rounded-xl bg-slate-50 border border-slate-200 text-xs">
              <span className="text-slate-500">Application Reference:</span>
              <span className="font-mono font-bold text-[#142B4A]">{referenceId}</span>
            </div>
          )}

          <div>
            <div className="flex items-center justify-between mb-1">
              <label className="block text-xs font-semibold text-slate-700">6-Digit OTP Code *</label>
              <span className={`inline-flex items-center gap-1 text-[11px] font-semibold ${expirySeconds === 0 ? 'text-rose-600' : 'text-slate-500'}`}>
                <Clock className="w-3 h-3" />
                {expirySeconds > 0 ? `Expires in ${formattedExpiry}` : 'Code expired'}
              </span>
            </div>
            <input
              type="text"
              inputMode="numeric"
              maxLength={6}
              required
              value={otp}
              onChange={(e) => setOtp(e.target.value.replace(/\D/g, '').slice(0, 6))}
              placeholder="000000"
              className="w-full px-4 py-3 text-center font-mono text-2xl tracking-[0.5em] font-bold bg-[#F5F7FA] border border-slate-200 rounded-xl text-[#142B4A] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#0F9D9A]"
            />
          </div>

          <Button
            type="submit"
            variant="primary"
            size="lg"
            disabled={verifying}
            className="w-full justify-center"
            icon={ArrowRight}
          >
            {verifying ? 'Verifying OTP...' : 'Verify Email & Continue'}
          </Button>
        </form>

        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-4 border-t border-slate-100 text-xs">
          <button
            type="button"
            onClick={handleResend}
            disabled={resending || cooldown > 0}
            className="inline-flex items-center gap-1.5 font-semibold text-[#0F9D9A] hover:text-[#142B4A] disabled:text-slate-400 cursor-pointer disabled:cursor-not-allowed"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${resending ? 'animate-spin' : ''}`} />
            {cooldown > 0 ? `Resend OTP in ${cooldown}s` : 'Resend OTP'}
          </button>

          <div className="flex items-center gap-4">
            <Link to="/register" className="text-slate-500 hover:text-[#142B4A] font-medium">
              Back to Registration
            </Link>
            <Link to="/login" className="inline-flex items-center gap-1 font-bold text-[#142B4A] hover:text-[#0F9D9A]">
              <ArrowLeft className="w-3.5 h-3.5" /> Sign In
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
};
