import React, { useEffect, useState } from 'react';
import { useAuth } from '../../context/AuthContext';
import {
  User,
  Mail,
  Shield,
  Building2,
  MapPin,
  Phone,
  Briefcase,
  CheckCircle2,
  Lock,
  Save,
  AlertCircle
} from 'lucide-react';
import { Badge } from '../../components/common/Badge';
import { Button } from '../../components/common/Button';
import { fetchMyProfile, updateMyProfile } from '../../api/authApi';

export const UserProfile = () => {
  const { user, updateUserSession } = useAuth();
  const [profile, setProfile] = useState(user);
  const [form, setForm] = useState({
    fullName: user?.name || '',
    phone: user?.phone || '',
    title: user?.title || '',
    city: user?.city || '',
  });
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState(null);

  useEffect(() => {
    let active = true;
    const loadProfile = async () => {
      setLoading(true);
      try {
        const fresh = await fetchMyProfile();
        if (active && fresh) {
          setProfile(fresh);
          setForm({
            fullName: fresh.name || '',
            phone: fresh.phone || '',
            title: fresh.title || '',
            city: fresh.city || '',
          });
        }
      } catch {
        // Use current session state if endpoint briefly unavailable
      } finally {
        if (active) setLoading(false);
      }
    };
    loadProfile();
    return () => { active = false; };
  }, []);

  const handleSave = async (e) => {
    e.preventDefault();
    setFeedback(null);
    if (!form.fullName.trim() || form.fullName.trim().length < 2) {
      setFeedback({ type: 'error', text: 'Full name must be at least 2 characters.' });
      return;
    }
    setSaving(true);
    try {
      const res = await updateMyProfile({
        fullName: form.fullName.trim(),
        phone: form.phone.trim() || undefined,
        title: form.title.trim() || undefined,
        city: form.city.trim() || undefined,
      });
      if (res.user) {
        setProfile(res.user);
        updateUserSession({
          name: res.user.name,
          phone: res.user.phone,
          title: res.user.title,
          city: res.user.city,
        });
      }
      setFeedback({ type: 'success', text: res.message || 'Profile updated successfully.' });
    } catch (err) {
      setFeedback({ type: 'error', text: err.message || 'Could not update profile.' });
    } finally {
      setSaving(false);
    }
  };

  const display = profile || user;

  return (
    <div className="max-w-4xl mx-auto space-y-6">
      <div className="bg-white rounded-3xl p-6 sm:p-8 border border-slate-200/80 shadow-sm">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-6 border-b border-slate-100">
          <div className="flex items-center gap-4">
            <div className="w-16 h-16 rounded-2xl bg-[#142B4A] text-white flex items-center justify-center text-2xl font-bold shadow-md">
              {display?.name?.charAt(0) || 'U'}
            </div>
            <div>
              <h2 className="text-xl font-bold text-[#142B4A]">{display?.name}</h2>
              <p className="text-sm text-[#0F9D9A] font-medium">{display?.title}</p>
              <div className="flex items-center gap-2 mt-1.5 flex-wrap">
                <Badge variant="primary" size="sm">{display?.role}</Badge>
                {display?.branchName && (
                  <Badge variant="teal" size="sm">Scope: {display?.branchName}</Badge>
                )}
                <Badge variant={display?.emailVerified !== false ? 'success' : 'warning'} size="sm">
                  {display?.emailVerified !== false ? 'Email Verified' : 'Email Unverified'}
                </Badge>
              </div>
            </div>
          </div>
          {loading && <span className="text-xs text-slate-400">Syncing live profile...</span>}
        </div>

        {feedback && (
          <div className={`mt-5 p-3.5 rounded-xl border text-xs flex items-center gap-2 ${
            feedback.type === 'success' ? 'bg-emerald-50 border-emerald-200 text-emerald-700' : 'bg-rose-50 border-rose-200 text-rose-700'
          }`}>
            {feedback.type === 'success' ? <CheckCircle2 className="w-4 h-4 shrink-0" /> : <AlertCircle className="w-4 h-4 shrink-0" />}
            <span>{feedback.text}</span>
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 mt-6">
          {/* Editable Personal Information */}
          <form onSubmit={handleSave} className="lg:col-span-7 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-[#142B4A]">Personal Details</h3>
              <span className="text-[11px] text-slate-400">Changes saved to database</span>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Full Name *</label>
              <div className="relative">
                <User className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  required
                  value={form.fullName}
                  onChange={(e) => setForm({ ...form, fullName: e.target.value })}
                  className="w-full pl-9 pr-3 py-2 bg-[#F5F7FA] border border-slate-200 rounded-xl text-sm text-[#142B4A] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#0F9D9A]"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Phone Number</label>
                <div className="relative">
                  <Phone className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    value={form.phone}
                    onChange={(e) => setForm({ ...form, phone: e.target.value })}
                    placeholder="+91 98200 12345"
                    className="w-full pl-9 pr-3 py-2 bg-[#F5F7FA] border border-slate-200 rounded-xl text-sm text-[#142B4A] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#0F9D9A]"
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">City</label>
                <div className="relative">
                  <MapPin className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    value={form.city}
                    onChange={(e) => setForm({ ...form, city: e.target.value })}
                    className="w-full pl-9 pr-3 py-2 bg-[#F5F7FA] border border-slate-200 rounded-xl text-sm text-[#142B4A] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#0F9D9A]"
                  />
                </div>
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Job Title</label>
              <div className="relative">
                <Briefcase className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  value={form.title}
                  onChange={(e) => setForm({ ...form, title: e.target.value })}
                  className="w-full pl-9 pr-3 py-2 bg-[#F5F7FA] border border-slate-200 rounded-xl text-sm text-[#142B4A] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#0F9D9A]"
                />
              </div>
            </div>

            <Button type="submit" variant="primary" size="md" icon={Save} disabled={saving}>
              {saving ? 'Saving Changes...' : 'Save Personal Profile'}
            </Button>
          </form>

          {/* Locked Administrative Scope Fields */}
          <div className="lg:col-span-5 space-y-3 p-4 rounded-2xl bg-[#F5F7FA] border border-slate-200">
            <div className="flex items-center gap-2 text-xs font-bold text-[#142B4A]">
              <Lock className="w-4 h-4 text-[#0F9D9A]" />
              <span>Authorized Role &amp; Scope (Admin Managed)</span>
            </div>
            <p className="text-[11px] text-slate-500">
              For security compliance, role, franchise, branch, and approval status cannot be self-modified.
            </p>

            <div className="space-y-2.5 text-xs pt-2">
              <div className="p-2.5 rounded-xl bg-white border border-slate-200 flex items-center gap-2.5">
                <Mail className="w-4 h-4 text-[#0F9D9A]" />
                <div>
                  <span className="text-slate-400 block text-[10px]">Email Address</span>
                  <span className="font-semibold text-[#142B4A]">{display?.email}</span>
                </div>
              </div>
              <div className="p-2.5 rounded-xl bg-white border border-slate-200 flex items-center gap-2.5">
                <Shield className="w-4 h-4 text-[#0F9D9A]" />
                <div>
                  <span className="text-slate-400 block text-[10px]">Assigned Role</span>
                  <span className="font-semibold text-[#142B4A]">{display?.role}</span>
                </div>
              </div>
              <div className="p-2.5 rounded-xl bg-white border border-slate-200 flex items-center gap-2.5">
                <Building2 className="w-4 h-4 text-[#0F9D9A]" />
                <div>
                  <span className="text-slate-400 block text-[10px]">Franchise &amp; Branch</span>
                  <span className="font-semibold text-[#142B4A]">
                    {display?.franchiseName || 'Global Network'} &bull; {display?.branchName || 'All Branches'}
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
