import React, { useState } from 'react';
import { Outlet } from 'react-router-dom';
import { Sidebar } from './Sidebar';
import { Header } from './Header';
import { TraviaChat } from '../common/TraviaChat';
import { TraviaBot } from '../common/TraviaBot';

export const Layout = () => {
  const [isMobileOpen, setIsMobileOpen] = useState(false);
  const [isCollapsed, setIsCollapsed] = useState(false);
  const [chatOpen, setChatOpen] = useState(false);

  return (
    <div className="min-h-screen bg-[#F5F7FA] flex flex-col font-sans text-[#142B4A]">
      {chatOpen && (
        <div className="fixed bottom-24 right-4 z-50 w-[92vw] max-w-sm h-[65vh] max-h-[calc(100vh-7rem)] bg-slate-50 border border-slate-300 rounded-2xl shadow-xl p-3">
          <TraviaChat />
        </div>
      )}
      <TraviaBot open={chatOpen} onClick={() => setChatOpen(!chatOpen)} />

      {/* Sidebar Navigation */}
      <Sidebar
        isMobileOpen={isMobileOpen}
        setIsMobileOpen={setIsMobileOpen}
        isCollapsed={isCollapsed}
        setIsCollapsed={setIsCollapsed}
      />

      {/* Main Content Shell */}
      <div
        className={`flex-1 flex flex-col transition-all duration-300 ease-in-out ${
          isCollapsed ? 'lg:pl-20' : 'lg:pl-64'
        }`}
      >
        {/* Top Navigation Header */}
        <Header
          onOpenMobileMenu={() => setIsMobileOpen(true)}
          isCollapsed={isCollapsed}
        />

        {/* Page Content Body */}
        <main className="flex-1 p-4 sm:p-6 lg:p-8 pb-28 sm:pb-28 lg:pb-28 max-w-7xl w-full mx-auto animate-in fade-in duration-150">
          <Outlet />
        </main>

        {/* Enterprise SaaS Footer */}
        <footer className="py-4 px-6 border-t border-[#E2E8F0] bg-white text-xs text-[#64748B]">
          <div className="max-w-7xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <img
                src="/assets/travelsphere-ops-logo.png"
                alt="TRAVELSPHERE OPS"
                className="h-5 w-auto object-contain"
              />
              <span>&copy; {new Date().getFullYear()} TRAVELSPHERE OPS. All rights reserved.</span>
            </div>
            <div className="flex items-center gap-3 text-slate-400">
              <span className="hidden md:inline font-medium text-slate-500">
                Manage Every Journey. Empower Every Franchise.
              </span>
              <span className="hidden md:inline">&bull;</span>
              <span className="font-semibold text-[#0F9D9A]">Enterprise v2.0</span>
            </div>
          </div>
        </footer>
      </div>
    </div>
  );
};
