import { ROLES } from './rolePermissions.js';

export const CM_TAB_LABELS = {
  current: 'Customer & Marketing',
  customers: 'Customer Directory & CRM',
  marketing: 'Marketing & Campaigns',
  offers: 'Offers & Discounts',
  feedback: 'Customer Feedback & Reviews'
};

export const NOTIF_TAB_LABELS = {
  current: 'Notifications Center'
};

const BASE_CRM_OWNER_OR_ADMIN = (roleLabel, branchNote) => [
  {
    title: 'Module 5 Navigation Tabs',
    description: `Switch between Customer Directory & CRM, Marketing & Campaigns, Offers & Discounts, and Customer Feedback & Reviews across ${branchNote}.`,
    tab: 'current',
    targetId: 'cm-tabs-bar'
  },
  {
    title: 'Add & Sync Customer Records',
    description: `Use Add Customer Profile to enroll travelers into ${branchNote} with explicit communication consent and channels (Email, SMS, WhatsApp), or Sync Data to refresh records.`,
    tab: 'customers',
    targetId: 'cm-customer-actions'
  },
  {
    title: 'Search & Loyalty Tier Filters',
    description: 'Search travelers by name, email, phone, or city and filter by loyalty tier while verifying Opted In / Opted Out consent status.',
    tab: 'customers',
    targetId: 'cm-customer-filters',
    fallbackTargetId: 'cm-customers-table'
  },
  {
    title: 'Customer Profiles & Booking History',
    description: 'Inspect contact preferences, consent status, AI travel package recommendations, and the Historical Trip Ledger (booking history).',
    tab: 'customers',
    focusStep: 'profile',
    targetId: 'cm-profile-history',
    fallbackTargetId: 'cm-customers-table'
  },
  {
    title: 'In-App Notifications & Confirmations',
    description:
      roleLabel === ROLES.SUPER_ADMIN
        ? 'Review booking confirmation thank-you alerts, status updates, and Super Admin upcoming-trip notifications from the shared Notification Service.'
        : 'Track booking confirmation thank-you notices and booking status updates scoped to your territory.',
    tab: 'customers',
    targetId: 'cm-notifications-summary'
  },
  {
    title: 'Smart Travel Reminders (10-Day & 3-Day)',
    description: 'Monitor automated 10-day destination guides and 3-day pre-departure reminder drafts prepared ahead of confirmed trips.',
    tab: 'customers',
    targetId: 'cm-travel-reminders'
  },
  {
    title: 'Customer Engagement & Churn Insights',
    description: 'Review AI retention insights that flag inactive travelers or negative feedback requiring follow-up.',
    tab: 'customers',
    targetId: 'cm-churn-insights'
  },
  {
    title: 'Marketing & Campaigns Tab',
    description: 'Open Marketing & Campaigns to manage promotional campaigns and conversion analytics.',
    tab: 'marketing',
    targetId: 'cm-tab-marketing'
  },
  {
    title: 'Launch Campaigns & AI Promotional Copy',
    description: `Monitor lead KPIs and ROI across ${branchNote}, or launch new campaigns with AI-generated Meta & SMS promotional copy.`,
    tab: 'marketing',
    targetId: 'cm-marketing-kpis',
    fallbackTargetId: 'cm-marketing-table'
  },
  {
    title: 'Channel Spend & Conversion Funnel',
    description: 'Compare advertising channel spend alongside the Impressions-to-Bookings conversion funnel and search/edit campaigns below.',
    tab: 'marketing',
    targetId: 'cm-marketing-analytics',
    fallbackTargetId: 'cm-marketing-table'
  },
  {
    title: 'Offers & Discounts Tab',
    description: 'Open Offers & Discounts to manage percentage and fixed-amount promotions.',
    tab: 'offers',
    targetId: 'cm-tab-offers'
  },
  {
    title: 'Create & Manage Promotional Offers',
    description: `Track offer KPIs and create percentage (%) or fixed-amount (₹) discounts with validity dates and canonical tour package links for ${branchNote}.`,
    tab: 'offers',
    targetId: 'cm-offers-kpis',
    fallbackTargetId: 'cm-offers-section'
  },
  {
    title: 'AI Offer Matching & Checkout Validator',
    description: 'Match active offers to customer preferences with rule-based AI and test discount eligibility with the Checkout Validator.',
    tab: 'offers',
    targetId: 'cm-ai-offer-matching',
    fallbackTargetId: 'cm-checkout-validator'
  },
  {
    title: 'Offers Directory & Status Controls',
    description: 'Filter offers by status or discount type, inspect validity windows, edit rules, or toggle active/inactive status.',
    tab: 'offers',
    targetId: 'cm-offers-section'
  },
  {
    title: 'Customer Feedback & Reviews Tab',
    description: 'Open Customer Feedback & Reviews to inspect NPS metrics and respond to traveler reviews.',
    tab: 'feedback',
    targetId: 'cm-tab-feedback'
  },
  {
    title: 'NPS Analytics & Official Responses',
    description: `Monitor satisfaction KPIs and branch ratings, filter reviews by sentiment, and post official responses within ${branchNote}.`,
    tab: 'feedback',
    targetId: 'cm-feedback-reviews',
    fallbackTargetId: 'cm-feedback-analytics'
  }
];

export const CUSTOMER_MARKETING_TOUR_STEPS = {
  [ROLES.SUPER_ADMIN]: BASE_CRM_OWNER_OR_ADMIN(ROLES.SUPER_ADMIN, 'all global franchise branches'),
  [ROLES.FRANCHISE_OWNER]: BASE_CRM_OWNER_OR_ADMIN(ROLES.FRANCHISE_OWNER, 'your franchise branches'),
  [ROLES.BRANCH_MANAGER]: BASE_CRM_OWNER_OR_ADMIN(ROLES.BRANCH_MANAGER, 'your assigned branch'),
  [ROLES.STAFF]: [
    {
      title: 'Staff Access & Module Navigation',
      description: 'You have personal customer support access across CRM, read-only Campaign & Offer views, and Customer Feedback monitoring.',
      tab: 'current',
      targetId: 'cm-staff-notice',
      fallbackTargetId: 'cm-tabs-bar'
    },
    {
      title: 'Enroll & Sync Assigned Customers',
      description: 'Add new customer profiles assigned to your account with explicit promotional opt-in consent and channels, or sync your customer list.',
      tab: 'customers',
      targetId: 'cm-customer-actions'
    },
    {
      title: 'Search & Loyalty Tier Filters',
      description: 'Search only customers assigned to you by name, email, phone, or city, and filter by loyalty tier or consent badge.',
      tab: 'customers',
      targetId: 'cm-customer-filters',
      fallbackTargetId: 'cm-customers-table'
    },
    {
      title: 'Customer Profiles & Booking History',
      description: 'Open any assigned customer profile to review communication consent, AI recommendations, and trip history.',
      tab: 'customers',
      focusStep: 'profile',
      targetId: 'cm-profile-history',
      fallbackTargetId: 'cm-customers-table'
    },
    {
      title: 'Notifications & Smart Travel Reminders',
      description: 'Track customer confirmations and preview automated 10-day destination and 3-day pre-departure reminder drafts.',
      tab: 'customers',
      targetId: 'cm-travel-reminders',
      fallbackTargetId: 'cm-notifications-summary'
    },
    {
      title: 'Marketing & Campaigns (Read-Only)',
      description: 'Open Marketing & Campaigns to review active branch campaigns, channel spend, and conversion metrics in read-only mode.',
      tab: 'marketing',
      targetId: 'cm-marketing-analytics',
      fallbackTargetId: 'cm-marketing-table'
    },
    {
      title: 'Offers & Discounts (Read-Only & AI Assist)',
      description: 'View active offers, run AI Offer Matching for assigned customers, and validate discount eligibility in the Checkout Validator (offer creation is restricted to managers/owners).',
      tab: 'offers',
      targetId: 'cm-ai-offer-matching',
      fallbackTargetId: 'cm-offers-section'
    },
    {
      title: 'Active Promotional Offers Catalog',
      description: 'Search and filter active percentage (%) and fixed-amount (₹) offers by status and eligible packages when assisting customer bookings.',
      tab: 'offers',
      targetId: 'cm-offers-section'
    },
    {
      title: 'Customer Feedback Monitoring',
      description: 'Review post-tour traveler ratings and filter feedback by sentiment to prioritize follow-ups (official responses are posted by managers and owners).',
      tab: 'feedback',
      targetId: 'cm-feedback-reviews',
      fallbackTargetId: 'cm-feedback-analytics'
    }
  ]
};

export const NOTIFICATION_TOUR_STEPS = {
  [ROLES.SUPER_ADMIN]: [
    {
      title: 'Super Admin Alert Actions & Reminder Engine',
      description: 'Run Evaluate Travel Reminders (10d / 3d) to trigger due destination and pre-departure notifications, refresh the log, or mark all alerts as read.',
      tab: 'current',
      targetId: 'notif-header-actions'
    },
    {
      title: 'Global Notification KPIs',
      description: 'Track unread alerts, critical escalations, your active header branch filter, and total network notifications stored in SQLite.',
      tab: 'current',
      targetId: 'notif-kpis'
    },
    {
      title: 'Category Filter Pills',
      description: 'Filter alerts quickly by Booking, Travel Reminder, Customer Travel Reminder, Customer Engagement, Marketing, Administrative, or System.',
      tab: 'current',
      targetId: 'notif-categories'
    },
    {
      title: 'Search, Read Status, Branch & From/To Date Filters',
      description: 'Combine keyword search, Read/Unread status, priority, global branch selector, and inclusive From/To dates—or click Clear Filters to reset.',
      tab: 'current',
      targetId: 'notif-filters'
    },
    {
      title: 'Notification Feed & Detail Drawer',
      description: 'Click any notification to inspect full details and navigate directly to the linked booking, customer, or campaign module.',
      tab: 'current',
      targetId: 'notif-list'
    }
  ],
  [ROLES.FRANCHISE_OWNER]: [
    {
      title: 'Franchise Notification Actions',
      description: 'Refresh franchise alerts or mark all unread notifications within your franchise territory as read.',
      tab: 'current',
      targetId: 'notif-header-actions'
    },
    {
      title: 'Franchise Territory KPIs',
      description: 'Monitor unread alerts, critical escalations, and total persistent notifications scoped strictly to your franchise.',
      tab: 'current',
      targetId: 'notif-kpis'
    },
    {
      title: 'Category Filter Pills',
      description: 'Focus on Booking, Travel Reminder, Customer Engagement, Marketing, or Branch Performance alerts across your franchise.',
      tab: 'current',
      targetId: 'notif-categories'
    },
    {
      title: 'Read Status, Branch & From/To Date Search',
      description: 'Filter by Read/Unread status, priority, branch within your franchise, and inclusive From/To calendar dates, with instant reset.',
      tab: 'current',
      targetId: 'notif-filters'
    },
    {
      title: 'Alert Feed & Record Links',
      description: 'Select any notification to read full details, toggle read status, or jump directly to the associated record.',
      tab: 'current',
      targetId: 'notif-list'
    }
  ],
  [ROLES.BRANCH_MANAGER]: [
    {
      title: 'Branch Notification Controls',
      description: 'Refresh live branch alerts or mark unread notifications in your assigned branch as read.',
      tab: 'current',
      targetId: 'notif-header-actions'
    },
    {
      title: 'Assigned Branch KPIs',
      description: 'Track unread items, critical priority alerts, and notifications scoped strictly to your branch.',
      tab: 'current',
      targetId: 'notif-kpis'
    },
    {
      title: 'Category Filter Pills',
      description: 'Switch between Booking, Travel Reminder, Customer Engagement, Operations, and Marketing alert categories.',
      tab: 'current',
      targetId: 'notif-categories'
    },
    {
      title: 'Search, Read Status & From/To Date Filters',
      description: 'Narrow branch alerts by keyword, Read/Unread state, priority, and inclusive From/To dates, with a quick Clear Filters reset.',
      tab: 'current',
      targetId: 'notif-filters'
    },
    {
      title: 'Branch Alert Feed & Drawer',
      description: 'Open any notification to inspect full details or navigate straight to the related booking or customer.',
      tab: 'current',
      targetId: 'notif-list'
    }
  ],
  [ROLES.STAFF]: [
    {
      title: 'Refresh & Mark Read Controls',
      description: 'Refresh your personal and branch notifications or mark unread items as read.',
      tab: 'current',
      targetId: 'notif-header-actions'
    },
    {
      title: 'Your Notification Summary',
      description: 'Monitor unread alerts, high-priority notices, and your assigned branch notification volume.',
      tab: 'current',
      targetId: 'notif-kpis'
    },
    {
      title: 'Category Filter Pills',
      description: 'Filter your notifications by Booking, Travel Reminder, Customer Engagement, Operations, or System updates.',
      tab: 'current',
      targetId: 'notif-categories'
    },
    {
      title: 'Search, Read/Unread & From/To Date Filters',
      description: 'Filter alerts by keyword, Read/Unread status, priority, and inclusive From/To dates, and reset filters anytime.',
      tab: 'current',
      targetId: 'notif-filters'
    },
    {
      title: 'Notification Feed & Action Links',
      description: 'Click any notification to read its message and open the related customer, booking, or task workflow.',
      tab: 'current',
      targetId: 'notif-list'
    }
  ]
};

export function getCustomerMarketingTourSteps(role) {
  const normalized = role === 'Franchise Manager' ? ROLES.BRANCH_MANAGER : role;
  return CUSTOMER_MARKETING_TOUR_STEPS[normalized] || CUSTOMER_MARKETING_TOUR_STEPS[ROLES.STAFF];
}

export function getNotificationTourSteps(role) {
  const normalized = role === 'Franchise Manager' ? ROLES.BRANCH_MANAGER : role;
  return NOTIFICATION_TOUR_STEPS[normalized] || NOTIFICATION_TOUR_STEPS[ROLES.STAFF];
}
