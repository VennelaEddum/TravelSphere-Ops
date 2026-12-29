import React, { useState, useRef, useEffect } from 'react';
import { useLocation, useNavigate, Link } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { ROLES } from '../../utils/rolePermissions';
import { notificationsApi } from '../../api/customerMarketingApi';
import {
  Menu,
  Bell,
  MapPin,
  ChevronDown,
  User,
  Settings,
  LogOut,
  Building,
  Check,
  Shield,
  Sparkles,
  Search
} from 'lucide-react';

const BRANCH_OPTIONS = [
  'All Branches',
  'Mumbai',
  'Pune',
  'Hyderabad',
  'Nagpur',
  'Bengaluru'
];

// Title helper mapping routes to titles
const PAGE_TITLES = {
  '/dashboard': 'Executive Dashboard',
  '/franchise-management': 'Franchise & User Management',
  '/finance-performance': 'Finance & Branch Performance',
  '/booking-resources': 'Booking & Travel Resources',
  '/workforce': 'Workforce & Tasks',
  '/customer-marketing': 'Customer & Marketing',
  '/franchise-intelligence': 'Franchise Intelligence',
  '/ai-assistant': 'TravelSphere AI Assistant',
  '/notifications': 'Alerts & Notifications',
  '/audit-logs': 'Security & Platform Audit Logs',
  '/profile': 'User Profile',
  '/settings': 'System Settings',

  // Legacy mappings for backward compatibility
  '/franchises': 'Franchise Directory',
  '/performance': 'Branch Performance Analytics',
  '/packages': 'Tour Packages & Inventory',
  '/bookings': 'Bookings Management',
  '/customers': 'Customer Management & CRM',
  '/staff': 'Staff & HR Operations',
  '/marketing': 'Marketing & Lead Campaigns',
  '/finance': 'Finance & Franchise Revenue',
  '/partners': 'Travel Partners & Vendors',
  '/feedback': 'Customer Feedback & Reviews',
  '/audit': 'Audit & SOP Compliance',
  '/insights': 'AI Intelligence & Agent Insights',
  '/reports': 'Reports & Analytics Center'
};

export const Header = ({ onOpenMobileMenu, isCollapsed }) => {
  const { user, role, selectedBranch, setSelectedBranch, logout, isDemo } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();

  const [isUserMenuOpen, setIsUserMenuOpen] = useState(false);
  const [isBranchMenuOpen, setIsBranchMenuOpen] = useState(false);
  const [unreadCount, setUnreadCount] = useState(0);

  const userMenuRef = useRef(null);
  const branchMenuRef = useRef(null);

  // Helper to extract initials
  const initials = user?.name
    ? user.name
        .split(' ')
        .map((n) => n[0])
        .slice(0, 2)
        .join('')
        .toUpperCase()
    : 'TS';

  // Fetch unread notifications count
  useEffect(() => {
    let isMounted = true;
    const fetchUnread = async () => {
      try {
        const res = await notificationsApi.getNotifications();
        if (isMounted && res) {
          setUnreadCount(
            res.unread_count ??
              (res.notifications
                ? res.notifications.filter((n) => !n.isRead && !n.is_read).length
                : 0)
          );
        }
      } catch (e) {
        // Silent fallback
      }
    };
    fetchUnread();
    return () => {
      isMounted = false;
    };
  }, [location.pathname, selectedBranch]);

  // Close dropdowns when clicking outside
  useEffect(() => {
    const handleClickOutside = (event) => {
      if (userMenuRef.current && !userMenuRef.current.contains(event.target)) {
        setIsUserMenuOpen(false);
      }
      if (branchMenuRef.current && !branchMenuRef.current.contains(event.target)) {
        setIsBranchMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const handleLogout = () => {
    logout();
    navigate('/login', { replace: true, state: null });
  };

  const currentTitle = PAGE_TITLES[location.pathname] || 'TravelSphere Ops';

  return (
    <header className="sticky top-0 z-30 flex items-center justify-between h-16 px-4 sm:px-6 lg:px-8 bg-white/95 backdrop-blur-md border-b border-[#E2E8F0] shadow-xs transition-all">
      {/* Left section: Hamburger & Breadcrumbs */}
      <div className="flex items-center gap-3.5">
        <button
          onClick={onOpenMobileMenu}
          className="lg:hidden p-2 -ml-2 text-slate-600 hover:text-[#142B4A] rounded-xl hover:bg-slate-100 transition-colors"
          title="Open menu"
        >
          <Menu className="w-5 h-5" />
        </button>

        {/* Mobile brand emblem */}
        <div className="lg:hidden flex items-center">
          <img
            src="/assets/travelsphere-ops-emblem.png"
            alt="TRAVELSPHERE OPS"
            className="w-8 h-8 object-contain"
          />
        </div>

        <div className="flex flex-col">
          <div className="flex items-center gap-2.5">
            <h1 className="text-base sm:text-lg font-extrabold text-[#142B4A] tracking-tight">
              {currentTitle}
            </h1>
            {location.pathname === '/dashboard' && isDemo && (
              <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-amber-50 text-amber-700 border border-amber-200 hidden sm:inline-flex items-center gap-1 shadow-2xs">
                <Sparkles className="w-3 h-3 text-amber-500" /> Demo Mode
              </span>
            )}
          </div>
          <span className="text-[11px] text-[#64748B] hidden sm:block font-medium">
            Manage Every Journey. Empower Every Franchise.
          </span>
        </div>
      </div>

      {/* Right section: Branch Filter & User Actions */}
      <div className="flex items-center gap-2.5 sm:gap-3.5">
        {/* Branch Context Selector for Super Admin */}
        {role === ROLES.SUPER_ADMIN ? (
          <div className="relative" ref={branchMenuRef}>
            <button
              onClick={() => setIsBranchMenuOpen(!isBranchMenuOpen)}
              className="flex items-center gap-2 px-3 py-1.5 text-xs sm:text-sm font-semibold text-[#142B4A] bg-[#F5F7FA] hover:bg-[#EAF4FA] rounded-xl border border-[#E2E8F0] transition-colors shadow-2xs"
            >
              <Building className="w-4 h-4 text-[#0F9D9A]" />
              <span>{selectedBranch}</span>
              <ChevronDown className="w-3.5 h-3.5 text-slate-400" />
            </button>

            {isBranchMenuOpen && (
              <div className="absolute right-0 mt-2 w-56 bg-white rounded-2xl shadow-xl border border-[#E2E8F0] py-1.5 z-50 animate-in fade-in slide-in-from-top-2 duration-150">
                <div className="px-3.5 py-2 border-b border-slate-100">
                  <p className="text-[10px] font-bold uppercase tracking-wider text-[#64748B]">
                    Scope View
                  </p>
                  <p className="text-xs text-[#142B4A] font-semibold">Super Admin Perspective</p>
                </div>
                {BRANCH_OPTIONS.map((branch) => (
                  <button
                    key={branch}
                    onClick={() => {
                      setSelectedBranch(branch);
                      setIsBranchMenuOpen(false);
                    }}
                    className={`w-full flex items-center justify-between px-3.5 py-2 text-xs sm:text-sm text-left hover:bg-slate-50 transition-colors ${
                      selectedBranch === branch
                        ? 'text-[#0F9D9A] font-bold bg-[#EAF4FA]/50'
                        : 'text-[#142B4A]'
                    }`}
                  >
                    <span>{branch}</span>
                    {selectedBranch === branch && (
                      <Check className="w-4 h-4 text-[#0F9D9A]" />
                    )}
                  </button>
                ))}
              </div>
            )}
          </div>
        ) : (
          <div className="hidden sm:flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-[#142B4A] bg-[#F5F7FA] rounded-xl border border-[#E2E8F0] shadow-2xs">
            <MapPin className="w-3.5 h-3.5 text-[#0F9D9A]" />
            <span className="text-[#64748B]">Branch:</span>
            <span className="font-bold">{user?.branchName || 'Mumbai'}</span>
          </div>
        )}

        {/* Notifications Bell Icon Button */}
        <Link
          to="/notifications"
          className="relative p-2 text-slate-600 hover:text-[#142B4A] hover:bg-slate-100 rounded-xl transition-colors border border-transparent hover:border-[#E2E8F0]"
          title="Notifications Center"
        >
          <Bell className="w-5 h-5" />
          {unreadCount > 0 ? (
            <span className="absolute -top-1 -right-1 min-w-[18px] h-[18px] px-1 bg-[#DC2626] text-white text-[10px] font-bold rounded-full flex items-center justify-center ring-2 ring-white animate-pulse">
              {unreadCount > 9 ? '9+' : unreadCount}
            </span>
          ) : (
            <span className="absolute top-2 right-2 w-1.5 h-1.5 bg-slate-300 rounded-full" />
          )}
        </Link>

        {/* User Profile Dropdown Menu */}
        <div className="relative" ref={userMenuRef}>
          <button
            onClick={() => setIsUserMenuOpen(!isUserMenuOpen)}
            className="flex items-center gap-2.5 p-1.5 sm:px-3 sm:py-1.5 text-left rounded-xl bg-[#F5F7FA] hover:bg-[#EAF4FA] border border-[#E2E8F0] transition-colors shadow-2xs"
            title="User Account"
          >
            <div className="w-7 h-7 rounded-lg bg-gradient-to-tr from-[#142B4A] to-[#1E3A5F] text-white font-bold text-xs flex items-center justify-center shrink-0 shadow-2xs">
              {initials}
            </div>
            <div className="hidden sm:flex flex-col text-left">
              <span className="text-xs font-bold text-[#142B4A] leading-tight truncate max-w-[120px]">
                {user?.name}
              </span>
              <span className="text-[10px] text-[#0F9D9A] font-semibold">{user?.role}</span>
            </div>
            <ChevronDown className="w-3.5 h-3.5 text-slate-400" />
          </button>

          {isUserMenuOpen && (
            <div className="absolute right-0 mt-2 w-64 bg-white rounded-2xl shadow-xl border border-[#E2E8F0] py-1.5 z-50 animate-in fade-in slide-in-from-top-2 duration-150 overflow-hidden">
              <div className="px-4 py-3 border-b border-slate-100 bg-[#F5F7FA]/70">
                <p className="text-sm font-bold text-[#142B4A]">{user?.name}</p>
                <p className="text-xs text-[#64748B] truncate">{user?.email}</p>
                <div className="mt-2 flex items-center gap-1.5 flex-wrap">
                  <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-[#EAF4FA] text-[#0F9D9A] border border-[#CCFBF1]">
                    {user?.role}
                  </span>
                  {role !== ROLES.SUPER_ADMIN && user?.branchName && (
                    <span className="text-[10px] font-medium text-[#64748B] bg-slate-100 px-2 py-0.5 rounded-full border border-slate-200">
                      {user?.branchName}
                    </span>
                  )}
                </div>
              </div>

              <div className="py-1">
                <Link
                  to="/profile"
                  onClick={() => setIsUserMenuOpen(false)}
                  className="flex items-center gap-2.5 px-4 py-2.5 text-xs sm:text-sm text-[#142B4A] hover:bg-[#EAF4FA] hover:text-[#0F9D9A] transition-colors"
                >
                  <User className="w-4 h-4 text-[#64748B]" />
                  <span className="font-medium">Your Profile</span>
                </Link>

                <Link
                  to="/settings"
                  onClick={() => setIsUserMenuOpen(false)}
                  className="flex items-center gap-2.5 px-4 py-2.5 text-xs sm:text-sm text-[#142B4A] hover:bg-[#EAF4FA] hover:text-[#0F9D9A] transition-colors"
                >
                  <Settings className="w-4 h-4 text-[#64748B]" />
                  <span className="font-medium">Preferences & Settings</span>
                </Link>
              </div>

              <div className="border-t border-slate-100 pt-1 mt-1">
                <button
                  onClick={handleLogout}
                  className="w-full flex items-center gap-2.5 px-4 py-2.5 text-xs sm:text-sm text-[#DC2626] hover:bg-rose-50 hover:text-[#B91C1C] transition-colors text-left font-medium"
                >
                  <LogOut className="w-4 h-4 text-[#DC2626]" />
                  <span>Sign out</span>
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </header>
  );
};
