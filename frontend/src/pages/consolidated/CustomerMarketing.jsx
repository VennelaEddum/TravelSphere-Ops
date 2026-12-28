import React, { useState, useMemo, useCallback, useRef } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  Users,
  Megaphone,
  Star,
  ShieldAlert,
  Tag,
  Play
} from 'lucide-react';
import { CustomerManagement } from '../customers/CustomerManagement';
import { MarketingCampaigns } from '../marketing/MarketingCampaigns';
import { CustomerFeedback } from '../feedback/CustomerFeedback';
import { OffersManagement } from '../offers/OffersManagement';
import { Button } from '../../components/common/Button';
import { GuidedTour } from '../../components/common/GuidedTour';
import { useAuth } from '../../context/AuthContext';
import { ROLES } from '../../utils/rolePermissions';
import {
  CM_TAB_LABELS,
  getCustomerMarketingTourSteps
} from '../../utils/module5TourSteps';

export const CustomerMarketing = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const { user, role } = useAuth();
  const currentTab = searchParams.get('tab') || 'customers';

  const [activeTab, setActiveTab] = useState(
    currentTab === 'marketing'
      ? 'marketing'
      : currentTab === 'feedback'
      ? 'feedback'
      : currentTab === 'offers'
      ? 'offers'
      : 'customers'
  );
  const setSearchParamsRef = useRef(setSearchParams);
  setSearchParamsRef.current = setSearchParams;

  const [tourReplayKey, setTourReplayKey] = useState(0);
  const [activeTourFocus, setActiveTourFocus] = useState(null);

  const tourSteps = useMemo(() => getCustomerMarketingTourSteps(role), [role]);

  const handleTabChange = useCallback((tab) => {
    setActiveTab(tab);
    setSearchParamsRef.current({ tab });
  }, []);

  const handleTourStepChange = useCallback((step, isOpen) => {
    if (!isOpen || !step) {
      setActiveTourFocus(null);
      return;
    }
    setActiveTourFocus(step.focusStep || null);
  }, []);

  const startTour = useCallback(() => {
    setActiveTourFocus(null);
    setTourReplayKey((key) => key + 1);
  }, []);

  const isStaff = role === ROLES.STAFF;

  return (
    <div className="space-y-6">
      {/* Staff View Notice if applicable */}
      {isStaff && (
        <div
          data-tour-id="cm-staff-notice"
          className="bg-sky-50 border border-sky-200 rounded-lg p-3 text-sky-800 text-xs flex items-center justify-between"
        >
          <div className="flex items-center gap-2">
            <ShieldAlert className="w-4 h-4 text-sky-600 shrink-0" />
            <span>
              <strong>Staff View:</strong> You have read and customer support access. Campaign creation and broad marketing budget adjustments are reserved for Branch Managers and Franchise Owners.
            </span>
          </div>
          <span className="font-semibold uppercase tracking-wider text-[10px] bg-sky-200 text-sky-900 px-2 py-0.5 rounded">
            Role: Staff
          </span>
        </div>
      )}

      {/* Internal Navigation Bar across the 4 Module 5 Tabs + Start Tour Control */}
      <div
        data-tour-id="cm-tabs-bar"
        className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-slate-200 bg-white px-3 pt-2 rounded-t-2xl"
      >
        <div className="flex gap-2 overflow-x-auto">
          <button
            onClick={() => handleTabChange('customers')}
            data-tour-id="cm-tab-customers"
            className={`pb-3 px-4 font-bold text-sm flex items-center gap-2 border-b-2 whitespace-nowrap transition-all cursor-pointer ${
              activeTab === 'customers'
                ? 'border-[#0F9D9A] text-[#0F9D9A]'
                : 'border-transparent text-slate-500 hover:text-slate-800 hover:border-slate-300'
            }`}
          >
            <Users className="w-4 h-4" />
            <span>Customer Directory &amp; CRM</span>
          </button>

          <button
            onClick={() => handleTabChange('marketing')}
            data-tour-id="cm-tab-marketing"
            className={`pb-3 px-4 font-bold text-sm flex items-center gap-2 border-b-2 whitespace-nowrap transition-all cursor-pointer ${
              activeTab === 'marketing'
                ? 'border-[#0F9D9A] text-[#0F9D9A]'
                : 'border-transparent text-slate-500 hover:text-slate-800 hover:border-slate-300'
            }`}
          >
            <Megaphone className="w-4 h-4" />
            <span>Marketing &amp; Campaigns</span>
          </button>

          <button
            onClick={() => handleTabChange('offers')}
            data-tour-id="cm-tab-offers"
            className={`pb-3 px-4 font-bold text-sm flex items-center gap-2 border-b-2 whitespace-nowrap transition-all cursor-pointer ${
              activeTab === 'offers'
                ? 'border-[#0F9D9A] text-[#0F9D9A]'
                : 'border-transparent text-slate-500 hover:text-slate-800 hover:border-slate-300'
            }`}
          >
            <Tag className="w-4 h-4" />
            <span>Offers &amp; Discounts</span>
          </button>

          <button
            onClick={() => handleTabChange('feedback')}
            data-tour-id="cm-tab-feedback"
            className={`pb-3 px-4 font-bold text-sm flex items-center gap-2 border-b-2 whitespace-nowrap transition-all cursor-pointer ${
              activeTab === 'feedback'
                ? 'border-[#0F9D9A] text-[#0F9D9A]'
                : 'border-transparent text-slate-500 hover:text-slate-800 hover:border-slate-300'
            }`}
          >
            <Star className="w-4 h-4" />
            <span>Customer Feedback &amp; Reviews</span>
          </button>
        </div>

        <div className="pb-2 sm:pb-2.5 flex items-center justify-end shrink-0">
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={startTour}
            data-tour-id="cm-start-tour-btn"
          >
            <Play className="mr-1.5 h-4 w-4" />
            Start Tour
          </Button>
        </div>
      </div>

      {/* Render Consolidated View */}
      {activeTab === 'customers' && <CustomerManagement tourFocusStep={activeTourFocus} />}
      {activeTab === 'marketing' && <MarketingCampaigns />}
      {activeTab === 'offers' && <OffersManagement />}
      {activeTab === 'feedback' && <CustomerFeedback />}

      {/* Role-Aware Guided Tour (matching Module 4 Workforce pattern) */}
      <GuidedTour
        steps={tourSteps}
        role={role}
        userId={user?.id ?? user?.userId}
        moduleKey="customer_marketing"
        tabLabels={CM_TAB_LABELS}
        onNavigate={handleTabChange}
        onStepChange={handleTourStepChange}
        replayKey={tourReplayKey}
      />
    </div>
  );
};
