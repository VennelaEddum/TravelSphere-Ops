import React from 'react';
import { NavLink } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import {
  LayoutDashboard,
  Building2,
  BarChart3,
  CalendarCheck,
  Users,
  Megaphone,
  Sparkles,
  Bot,
  Bell,
  ChevronLeft,
  ChevronRight,
  X,
  Shield,
  Layers
} from 'lucide-react';

const NAVIGATION_GROUPS = [
  {
    title: 'OVERVIEW',
    items: [
      { name: 'Dashboard', path: '/dashboard', icon: LayoutDashboard },
      { name: 'Franchise & User Management', path: '/franchise-management', icon: Building2 }
    ]
  },
  {
    title: 'OPERATIONAL AGENTS',
    items: [
      { name: 'Finance & Branch Performance', path: '/finance-performance', icon: BarChart3 },
      { name: 'Booking & Travel Resources', path: '/booking-resources', icon: CalendarCheck },
      { name: 'Workforce & Tasks', path: '/workforce', icon: Users },
      { name: 'Customer & Marketing', path: '/customer-marketing', icon: Megaphone }
    ]
  },
  {
    title: 'AI INTELLIGENCE & SYSTEM',
    items: [
      { name: 'Franchise Intelligence', path: '/franchise-intelligence', icon: Sparkles },
      { name: 'TravelSphere AI Assistant', path: '/ai-assistant', icon: Bot },
      { name: 'Notifications', path: '/notifications', icon: Bell },
      { name: 'Security Audit Logs', path: '/audit-logs', icon: Shield }
    ]
  }
];

export const Sidebar = ({ isMobileOpen, setIsMobileOpen, isCollapsed, setIsCollapsed }) => {
  const { canAccess, user } = useAuth();

  // Helper to extract initials
  const initials = user?.name
    ? user.name
        .split(' ')
        .map((n) => n[0])
        .slice(0, 2)
        .join('')
        .toUpperCase()
    : 'TS';

  return (
    <>
      {/* Mobile Backdrop */}
      {isMobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-[#0C1B30]/75 backdrop-blur-xs lg:hidden transition-opacity"
          onClick={() => setIsMobileOpen(false)}
        />
      )}

      {/* Sidebar Container */}
      <aside
        className={`fixed top-0 bottom-0 left-0 z-50 flex flex-col bg-gradient-to-b from-[#142B4A] via-[#11243E] to-[#0C1B30] border-r border-[#1E3A5F] text-slate-300 transition-all duration-300 ease-in-out shadow-xl
          ${isCollapsed ? 'w-20' : 'w-64'}
          ${isMobileOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'}
        `}
      >
        {/* Brand Header */}
        <div className="flex items-center justify-between h-16 px-3.5 border-b border-[#1E3A5F]/80 bg-[#0D1E36]/90 shrink-0">
          {isCollapsed ? (
            /* Collapsed: Centered Emblem */
            <div className="flex items-center justify-center w-full">
              <button
                onClick={() => setIsCollapsed(false)}
                className="w-10 h-10 rounded-xl bg-white p-1 flex items-center justify-center shadow-md ring-1 ring-white/30 hover:scale-105 transition-all"
                title="Expand sidebar"
              >
                <img
                  src="/assets/travelsphere-ops-emblem.png"
                  alt="TRAVELSPHERE OPS"
                  className="w-full h-full object-contain"
                />
              </button>
            </div>
          ) : (
            /* Expanded: Official Logo */
            <div className="flex items-center gap-2.5 overflow-hidden">
              <div className="h-10 px-2.5 py-1 rounded-xl bg-white flex items-center justify-center shadow-md ring-1 ring-white/30 shrink-0">
                <img
                  src="/assets/travelsphere-ops-logo.png"
                  alt="TRAVELSPHERE OPS"
                  className="h-full w-auto max-w-[170px] object-contain"
                />
              </div>
            </div>
          )}

          {/* Desktop Toggle Button */}
          <button
            onClick={() => setIsCollapsed(!isCollapsed)}
            className={`hidden lg:flex items-center justify-center w-7 h-7 rounded-lg text-slate-400 hover:text-white hover:bg-[#1E3A5F] transition-colors ${
              isCollapsed ? 'hidden' : ''
            }`}
            title="Collapse sidebar"
          >
            <ChevronLeft className="w-4 h-4" />
          </button>

          {/* Mobile Close Button */}
          <button
            onClick={() => setIsMobileOpen(false)}
            className="lg:hidden p-1.5 text-slate-400 hover:text-white rounded-lg hover:bg-[#1E3A5F]"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Navigation Groups */}
        <div className="flex-1 overflow-y-auto px-3 py-4 space-y-6 scrollbar-thin scrollbar-thumb-slate-700/50">
          {NAVIGATION_GROUPS.map((group) => {
            const accessibleItems = group.items.filter((item) => canAccess(item.path));
            if (accessibleItems.length === 0) return null;

            return (
              <div key={group.title} className="space-y-1">
                {!isCollapsed && (
                  <h3 className="px-3 text-[10px] font-bold tracking-wider text-slate-400 uppercase select-none">
                    {group.title}
                  </h3>
                )}
                {accessibleItems.map((item) => {
                  const Icon = item.icon;
                  return (
                    <NavLink
                      key={item.path}
                      to={item.path}
                      onClick={() => setIsMobileOpen(false)}
                      title={isCollapsed ? item.name : undefined}
                      className={({ isActive }) =>
                        `group flex items-center gap-3 px-3 py-2.5 rounded-xl text-xs font-semibold transition-all duration-150 relative ${
                          isActive
                            ? 'bg-[#0F9D9A]/20 text-white shadow-xs'
                            : 'text-slate-300 hover:bg-[#1E3A5F]/60 hover:text-white'
                        } ${isCollapsed ? 'justify-center px-0' : ''}`
                      }
                    >
                      {({ isActive }) => (
                        <>
                          {/* Active Indicator Bar */}
                          {isActive && (
                            <span className="absolute left-0 top-1/2 -translate-y-1/2 w-1 h-5 bg-[#0F9D9A] rounded-r-full shadow-sm shadow-[#0F9D9A]" />
                          )}
                          <Icon
                            className={`w-4 h-4 shrink-0 transition-colors ${
                              isActive ? 'text-[#0F9D9A]' : 'text-slate-400 group-hover:text-teal-300'
                            }`}
                          />
                          {!isCollapsed && <span className="truncate">{item.name}</span>}
                        </>
                      )}
                    </NavLink>
                  );
                })}
              </div>
            );
          })}
        </div>

        {/* Sidebar Footer with User Role Badge */}
        <div className="p-3 border-t border-[#1E3A5F]/80 bg-[#0C1B30]/90 shrink-0">
          {!isCollapsed ? (
            <div className="flex items-center justify-between gap-2 p-2 rounded-xl bg-white/5 border border-white/10">
              <div className="flex items-center gap-2.5 min-w-0">
                <div className="w-8 h-8 rounded-lg bg-gradient-to-tr from-[#0F9D9A] to-teal-400 text-white font-bold text-xs flex items-center justify-center shrink-0 shadow-xs">
                  {initials}
                </div>
                <div className="min-w-0">
                  <p className="text-xs font-bold text-white truncate leading-tight">
                    {user?.name || 'Authorized User'}
                  </p>
                  <p className="text-[10px] text-[#0F9D9A] font-medium truncate">
                    {user?.role || 'User'}
                  </p>
                </div>
              </div>
              <span className="text-[10px] px-2 py-0.5 rounded-full bg-[#0F9D9A]/20 text-teal-300 font-mono font-bold shrink-0">
                v2.0
              </span>
            </div>
          ) : (
            <div className="flex justify-center">
              <button
                onClick={() => setIsCollapsed(false)}
                className="w-8 h-8 rounded-lg bg-[#0F9D9A]/20 text-[#0F9D9A] flex items-center justify-center hover:bg-[#0F9D9A]/30 transition-colors"
                title="Expand Navigation"
              >
                <ChevronRight className="w-4 h-4" />
              </button>
            </div>
          )}
        </div>
      </aside>
    </>
  );
};
