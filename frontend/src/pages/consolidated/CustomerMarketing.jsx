import React, { useState, useMemo, useCallback, useRef } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  Users,
  Megaphone,
  Star,
  ShieldAlert,
  Tag,
  CheckCircle2,
  RotateCcw,
  X
} from 'lucide-react';
import { CustomerManagement } from '../customers/CustomerManagement';
import { MarketingCampaigns } from '../marketing/MarketingCampaigns';
import { CustomerFeedback } from '../feedback/CustomerFeedback';
import { OffersManagement } from '../offers/OffersManagement';
import {
  CustomerMarketingTour,
  FloatingTakeTourButton
} from '../../components/tour/CustomerMarketingTour';
import { useAuth } from '../../context/AuthContext';
import { ROLES } from '../../utils/rolePermissions';

const TAB_LABELS = {
  customers: 'Tab 1: Customer Directory & CRM',
  marketing: 'Tab 2: Marketing & Campaigns',
  offers: 'Tab 3: Offers & Discounts',
  feedback: 'Tab 4: Customer Feedback & Reviews'
};

/**
 * Builds the 18-step continuous functional tour across all 4 tabs,
 * dynamically adapting descriptions and feature scopes to the logged-in role.
 */
function buildCustomerMarketingTourSteps(role) {
  const isStaff = role === ROLES.STAFF;

  return [
    {
      id: 'welcome',
      tab: 'customers',
      tabLabel: 'Module 5 Guided Walkthrough',
      focusStep: null,
      selector: null,
      title: 'Welcome to Customer Engagement & Marketing!',
      description:
        "Let's explore how TravelSphere Ops helps you manage customers, automate notifications, schedule travel reminders, and improve customer engagement through intelligent marketing assistance."
    },
    {
      id: 'customer-add-manage',
      tab: 'customers',
      tabLabel: TAB_LABELS.customers,
      focusStep: null,
      selector: '[data-tour="cm-customer-actions"]',
      fallbackSelector: '[data-tour="cm-customers-table"]',
      title: 'Add & Manage Customer Records',
      description:
        'Click Add Customer Profile to enroll travelers with branch assignment, explicit promotional opt-in consent, and preferred channels (Email, SMS, WhatsApp), or Sync Data to refresh records.'
    },
    {
      id: 'customer-directory-crud',
      tab: 'customers',
      tabLabel: TAB_LABELS.customers,
      focusStep: null,
      selector: '[data-tour="cm-customers-table"]',
      title: 'View & Update Customer Information',
      description:
        'Search customers by name, email, phone, or city, filter by loyalty tier, verify Opted In / Opted Out consent badges, and edit customer profiles directly from the directory.'
    },
    {
      id: 'customer-profiles-history',
      tab: 'customers',
      tabLabel: TAB_LABELS.customers,
      focusStep: 'profile',
      selector: '[data-tour="cm-profile-history"]',
      fallbackSelector: '[data-tour="cm-customers-table"]',
      title: 'Customer Profiles & Booking History',
      description:
        'Open any customer profile to inspect contact preferences, communication consent, personalized AI travel package & message drafts, and the Historical Trip Ledger (booking history).'
    },
    {
      id: 'notifications',
      tab: 'customers',
      tabLabel: TAB_LABELS.customers,
      focusStep: null,
      selector: '[data-tour="cm-notifications-summary"]',
      title: 'Customer Engagement & In-App Notifications',
      description:
        'Track booking confirmation thank-you notifications, booking status updates, and role-scoped customer activity alerts powered by the centralized in-app Notification Service.'
    },
    {
      id: 'smart-travel-reminders',
      tab: 'customers',
      tabLabel: TAB_LABELS.customers,
      focusStep: null,
      selector: '[data-tour="cm-travel-reminders"]',
      title: 'Smart Travel Reminders (10-Day & 3-Day)',
      description:
        'Automated 10-day destination guides and 3-day pre-departure reminders help customers prepare for upcoming confirmed trips while staying ready as staff-preview drafts.'
    },
    {
      id: 'churn-insights',
      tab: 'customers',
      tabLabel: TAB_LABELS.customers,
      focusStep: null,
      selector: '[data-tour="cm-churn-insights"]',
      title: 'Customer Engagement & Churn-Risk Insights',
      description:
        'AI retention insights evaluate booking recency and feedback sentiment to highlight travelers requiring timely follow-up and personalized retention touchpoints.'
    },
    {
      id: 'marketing-kpis',
      tab: 'marketing',
      tabLabel: TAB_LABELS.marketing,
      focusStep: null,
      selector: '[data-tour="cm-marketing-kpis"]',
      fallbackSelector: '[data-tour="cm-marketing-table"]',
      title: 'Campaign KPIs & Multi-Channel Copy',
      description: isStaff
        ? 'Monitor active branch lead campaigns, advertising spend, captured enquiries, and booking conversion rates in read-only staff view.'
        : 'Track active lead campaigns, spend ROI, and conversion rates, or click Launch Campaign to create a campaign and generate AI Meta & SMS promotional copy.'
    },
    {
      id: 'marketing-analytics',
      tab: 'marketing',
      tabLabel: TAB_LABELS.marketing,
      focusStep: null,
      selector: '[data-tour="cm-marketing-analytics"]',
      fallbackSelector: '[data-tour="cm-marketing-table"]',
      title: 'Channel Spend & Conversion Funnel',
      description:
        'Compare advertising budget allocation across Meta, Google, Email, Influencer, and Print channels alongside the end-to-end Impressions-to-Bookings conversion funnel.'
    },
    {
      id: 'marketing-table',
      tab: 'marketing',
      tabLabel: TAB_LABELS.marketing,
      focusStep: null,
      selector: '[data-tour="cm-marketing-table"]',
      title: 'Campaign Ledger, Filters & Updates',
      description: isStaff
        ? 'Search campaigns by title, channel, or target branch and filter by channel to inspect campaign performance metrics.'
        : 'Search and filter campaigns by channel, inspect leads, conversions, and ROI, and update campaign titles or budgets inline.'
    },
    {
      id: 'offers-kpis',
      tab: 'offers',
      tabLabel: TAB_LABELS.offers,
      focusStep: null,
      selector: '[data-tour="cm-offers-kpis"]',
      fallbackSelector: '[data-tour="cm-offers-section"]',
      title: isStaff
        ? 'Promotional Offers Overview (Read-Only)'
        : 'Offers Overview & Create Offer Controls',
      description: isStaff
        ? 'View total promotions, currently active checkout offers, expired campaigns, and covered tour packages in staff read-only mode.'
        : 'Monitor active vs expired offers and package coverage, or click Create New Offer to configure percentage (%) or fixed-amount (₹) promotions.'
    },
    {
      id: 'offers-ai-matching',
      tab: 'offers',
      tabLabel: TAB_LABELS.offers,
      focusStep: null,
      selector: '[data-tour="cm-ai-offer-matching"]',
      fallbackSelector: '[data-tour="cm-offers-section"]',
      title: 'AI-Based Offer Matching Engine',
      description:
        'Select any customer and click Evaluate Matches to get rule-based AI offer recommendations matched to preferred regions, trip history, and loyalty tier.'
    },
    {
      id: 'offers-checkout-validator',
      tab: 'offers',
      tabLabel: TAB_LABELS.offers,
      focusStep: null,
      selector: '[data-tour="cm-checkout-validator"]',
      fallbackSelector: '[data-tour="cm-offers-section"]',
      title: 'Real-Time Checkout Offer Validator',
      description:
        'Choose an offer, tour package, and booking amount to test minimum spend bounds, maximum discount caps, package eligibility, and final payable totals.'
    },
    {
      id: 'offers-directory',
      tab: 'offers',
      tabLabel: TAB_LABELS.offers,
      focusStep: null,
      selector: '[data-tour="cm-offers-section"]',
      title: isStaff
        ? 'Active Offers Catalog & Eligibility'
        : 'Manage Offer Validity, Packages & Status',
      description: isStaff
        ? 'Search promotional offers and filter by status (ACTIVE/INACTIVE) or discount type (Percentage/Fixed) to assist customer bookings.'
        : 'Filter offers by status or discount type, review start/end validity windows and linked tour packages, edit rules, or toggle active/inactive status.'
    },
    {
      id: 'feedback-kpis',
      tab: 'feedback',
      tabLabel: TAB_LABELS.feedback,
      focusStep: null,
      selector: '[data-tour="cm-feedback-kpis"]',
      fallbackSelector: '[data-tour="cm-feedback-reviews"]',
      title: 'Customer Satisfaction & NPS Metrics',
      description:
        'Track average customer rating, Net Promoter Score (NPS), positive sentiment percentage, active detractors needing follow-up, and branch service satisfaction.'
    },
    {
      id: 'feedback-analytics',
      tab: 'feedback',
      tabLabel: TAB_LABELS.feedback,
      focusStep: null,
      selector: '[data-tour="cm-feedback-analytics"]',
      fallbackSelector: '[data-tour="cm-feedback-reviews"]',
      title: 'Rating Star Breakdown & Branch Comparison',
      description:
        'Visualize 1-to-5 star review distributions and benchmark average customer ratings across franchise branches.'
    },
    {
      id: 'feedback-reviews',
      tab: 'feedback',
      tabLabel: TAB_LABELS.feedback,
      focusStep: null,
      selector: '[data-tour="cm-feedback-reviews"]',
      title: 'Traveler Reviews, Sentiment & Responses',
      description: isStaff
        ? 'Search traveler reviews by customer or package and filter by Positive, Neutral, or Negative sentiment to prioritize support follow-ups.'
        : 'Filter traveler reviews by sentiment, inspect grievance details, and click Post Official Response to publish branch replies.'
    },
    {
      id: 'completion',
      tab: 'feedback',
      tabLabel: 'Tour Complete',
      focusStep: null,
      selector: null,
      title: "You're All Set!",
      description:
        "You've successfully explored the Customer Engagement & Marketing module. You can now manage customer information, understand notifications, explore travel reminders, and use marketing assistance confidently."
    }
  ];
}

export const CustomerMarketing = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const { role } = useAuth();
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
  const activeTabRef = useRef(activeTab);
  activeTabRef.current = activeTab;
  const setSearchParamsRef = useRef(setSearchParams);
  setSearchParamsRef.current = setSearchParams;

  // Interactive Tour State (strictly scoped to Customer Engagement & Marketing page)
  const [tourOpen, setTourOpen] = useState(false);
  const [tourRunKey, setTourRunKey] = useState(0);
  const [tourInitialStepIndex, setTourInitialStepIndex] = useState(0);
  const [activeTourFocus, setActiveTourFocus] = useState(null);
  const [tourFinishedNotice, setTourFinishedNotice] = useState(false);

  const tourSteps = useMemo(() => buildCustomerMarketingTourSteps(role), [role]);

  const handleTabChange = useCallback((tab) => {
    setActiveTab(tab);
    setSearchParamsRef.current({ tab });
  }, []);

  const handlePrepareStep = useCallback((stepMeta) => {
    if (!stepMeta) return;
    if (stepMeta.tab && stepMeta.tab !== activeTabRef.current) {
      setActiveTab(stepMeta.tab);
      setSearchParamsRef.current({ tab: stepMeta.tab });
    }
    setActiveTourFocus(stepMeta.focusStep || null);
  }, []);

  // Context-aware launch: if user is viewing Marketing, Offers, or Feedback tab,
  // start right on that tab's functional tour (while still allowing Next/Previous across all 4 tabs).
  const handleStartTour = useCallback(() => {
    setTourFinishedNotice(false);
    setActiveTourFocus(null);
    const cur = activeTabRef.current;
    let startIdx = 0;
    if (cur !== 'customers') {
      const idx = tourSteps.findIndex((s) => s.tab === cur && s.selector);
      if (idx >= 0) startIdx = idx;
    } else {
      setActiveTab('customers');
      setSearchParamsRef.current({ tab: 'customers' });
    }
    setTourInitialStepIndex(startIdx);
    setTourRunKey((k) => k + 1);
    setTourOpen(true);
  }, [tourSteps]);

  const handleRestartTour = useCallback(() => {
    setTourFinishedNotice(false);
    setActiveTourFocus(null);
    setActiveTab('customers');
    setSearchParamsRef.current({ tab: 'customers' });
    setTourInitialStepIndex(0);
    setTourRunKey((k) => k + 1);
    setTourOpen(true);
  }, []);

  const handleSkipTour = useCallback(() => {
    setTourOpen(false);
    setActiveTourFocus(null);
  }, []);

  const handleFinishTour = useCallback(() => {
    setTourOpen(false);
    setActiveTourFocus(null);
    setTourFinishedNotice(true);
  }, []);

  const isStaff = role === ROLES.STAFF;

  return (
    <div className="space-y-6 pb-20 sm:pb-16">
      {/* Staff View Notice if applicable */}
      {isStaff && (
        <div className="bg-sky-50 border border-sky-200 rounded-lg p-3 text-sky-800 text-xs flex items-center justify-between">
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

      {/* Internal Navigation Bar across the 4 Module 5 Tabs */}
      <div
        data-tour="cm-tabs-bar"
        className="flex gap-2 overflow-x-auto border-b border-slate-200 bg-white px-3 pt-2 rounded-t-2xl"
      >
        <button
          onClick={() => handleTabChange('customers')}
          data-tour="cm-tab-customers"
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
          data-tour="cm-tab-marketing"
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
          data-tour="cm-tab-offers"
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
          data-tour="cm-tab-feedback"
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

      {/* Tour Completed Banner with Restart Option */}
      {tourFinishedNotice && (
        <div
          data-tour="cm-tour-complete-banner"
          className="p-3.5 rounded-2xl bg-emerald-50 border border-emerald-200 text-emerald-900 text-xs flex flex-wrap items-center justify-between gap-3 shadow-xs"
        >
          <div className="flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-[#16A34A] shrink-0" />
            <span className="font-semibold">
              You&apos;re All Set! Customer Engagement &amp; Marketing Tour completed across all 4 tabs.
            </span>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleRestartTour}
              data-tour="cm-tour-complete-restart"
              className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg bg-white border border-emerald-300 text-emerald-800 font-bold hover:bg-emerald-100 transition-colors cursor-pointer"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              <span>Restart Tour</span>
            </button>
            <button
              type="button"
              onClick={() => setTourFinishedNotice(false)}
              className="p-1 rounded-lg text-emerald-700 hover:bg-emerald-100 cursor-pointer"
              title="Dismiss"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>
      )}

      {/* Render Consolidated View */}
      {activeTab === 'customers' && <CustomerManagement tourFocusStep={activeTourFocus} />}
      {activeTab === 'marketing' && <MarketingCampaigns />}
      {activeTab === 'offers' && <OffersManagement />}
      {activeTab === 'feedback' && <CustomerFeedback />}

      {/* Permanently Fixed Floating "Take a Tour" Button (Module 5 Only) */}
      <FloatingTakeTourButton onClick={handleStartTour} isTourOpen={tourOpen} />

      {/* Fixed-Position Cross-Tab Guided Tour */}
      <CustomerMarketingTour
        key={tourRunKey}
        isOpen={tourOpen}
        steps={tourSteps}
        initialStepIndex={tourInitialStepIndex}
        onPrepareStep={handlePrepareStep}
        onFinish={handleFinishTour}
        onSkip={handleSkipTour}
        onRestart={handleRestartTour}
      />
    </div>
  );
};
