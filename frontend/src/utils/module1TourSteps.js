export const EMPTY_JOB_TITLE_FILTER = '__EMPTY__';

export const INVITATIONS_TAB_LABELS = {
  invitations: 'Email Invitations'
};

export const EMAIL_INVITATIONS_TOUR_STEPS = [
  {
    id: 'invitations-overview',
    tab: 'invitations',
    tabLabel: 'Email Invitations',
    targetId: 'invitations-overview',
    title: 'Email Invitations Overview',
    description:
      'Invite new partners, managers, and staff securely by email. Super Admins assign the recipient role and franchise/branch scope upfront so invited users complete 6-digit OTP verification and password setup without altering permissions.'
  },
  {
    id: 'invitations-stats',
    tab: 'invitations',
    tabLabel: 'Email Invitations',
    targetId: 'invitations-stats',
    title: 'Invitation Statistics',
    description:
      'Track Total Invitations, Pending / Verifying requests awaiting OTP or account setup, Accepted onboardings, and Expired or Cancelled invitations at a glance.'
  },
  {
    id: 'invitations-status-filter',
    tab: 'invitations',
    tabLabel: 'Email Invitations',
    targetId: 'invitations-status-filter',
    title: 'Invitation Filters',
    description:
      'Filter the invitation registry by lifecycle status—All Invitations, Pending, Email Verified, Accepted, Expired, or Cancelled—to focus quickly on follow-ups.'
  },
  {
    id: 'invitations-refresh-btn',
    tab: 'invitations',
    tabLabel: 'Email Invitations',
    targetId: 'invitations-refresh-btn',
    title: 'Refresh Button',
    description:
      'Reload live invitation statuses, summary counts, and backend SMTP availability directly from the server.'
  },
  {
    id: 'invitations-send-btn',
    tab: 'invitations',
    tabLabel: 'Email Invitations',
    targetId: 'invitations-send-btn',
    title: 'Send Email Invitation',
    description:
      'Open the invitation composer to enter a recipient email, assign their role, franchise, and branch scope, set an expiry window, and dispatch an invitation link.'
  },
  {
    id: 'invitations-table',
    tab: 'invitations',
    tabLabel: 'Email Invitations',
    targetId: 'invitations-table',
    title: 'Invitation Details Table',
    description:
      'Inspect every recipient email, assigned role and scope, OTP email verification status, lifecycle status, UTC timestamps, and resend or cancel actions.'
  },
  {
    id: 'invitations-smtp-status',
    tab: 'invitations',
    tabLabel: 'Email Invitations',
    targetId: 'invitations-smtp-status',
    title: 'SMTP Configuration',
    description:
      'Live SMTP configuration is required to deliver invitation links and OTP codes. Check whether SMTP variables are configured, run Test SMTP Connection without sending an email, or open the setup guide.'
  }
];

export const buildModule1MultiTabTourSteps = (isSuperAdmin = false) => [
  {
    id: 'module1-tabs-overview',
    tab: 'directory',
    tabLabel: 'Franchise Directory',
    targetId: 'module1-tabs',
    title: 'Tab Bar Overview',
    description:
      'Use these tabs to navigate the franchise directory, user administration, network setup, and—when permitted—registration approvals and email invitations.'
  },
  {
    id: 'module1-franchise-directory',
    tab: 'directory',
    tabLabel: 'Franchise Directory',
    targetId: 'module1-directory-overview',
    title: 'Franchise Directory',
    description:
      'Review franchise directory KPI cards, search and filter outlets by status, and inspect franchise and branch records in the directory table.'
  },
  {
    id: 'module1-user-management',
    tab: 'users',
    tabLabel: 'User Management',
    targetId: 'module1-users-overview',
    title: 'User Management',
    description:
      'Find users and refine the list by Role, Job Title, and Account Status. Use the row actions to update account status or manage user access where permitted.'
  },
  ...(isSuperAdmin
    ? [
        {
          id: 'module1-registration-approvals',
          tab: 'approvals',
          tabLabel: 'Registration Approvals',
          targetId: 'module1-approvals-overview',
          title: 'Invitations & Approvals: Registration Approvals',
          description:
            'Review pending registration requests and process approvals from the registration queue.'
        },
        {
          id: 'module1-email-invitations',
          tab: 'invitations',
          tabLabel: 'Email Invitations',
          targetId: 'module1-invitations-overview',
          title: 'Invitations & Approvals: Email Invitations',
          description:
            'Invite users by email, track invitation status, and manage outstanding invitations through the email invitation workflow.'
        }
      ]
    : []),
  {
    id: 'module1-franchises-branches',
    tab: 'network',
    tabLabel: 'Franchises & Branches',
    targetId: 'module1-network-overview',
    title: 'Franchises & Branches',
    description:
      'Manage network setup and branch operations according to your role permissions.'
  }
];

/**
 * Derive sorted distinct job title options dynamically from real user records and
 * optional backend metadata. Never invents or hardcodes job titles.
 */
export const deriveJobTitleOptions = (users = [], backendTitles = null, backendHasEmpty = null) => {
  const seen = new Map();
  let hasEmptyTitle = Boolean(backendHasEmpty);

  if (Array.isArray(backendTitles)) {
    for (const raw of backendTitles) {
      const cleaned = typeof raw === 'string' ? raw.trim() : '';
      if (!cleaned) continue;
      const key = cleaned.toLowerCase();
      if (!seen.has(key)) seen.set(key, cleaned);
    }
  }

  for (const user of Array.isArray(users) ? users : []) {
    const cleaned = typeof user?.title === 'string' ? user.title.trim() : '';
    if (!cleaned) {
      hasEmptyTitle = true;
      continue;
    }
    const key = cleaned.toLowerCase();
    if (!seen.has(key)) seen.set(key, cleaned);
  }

  const titles = Array.from(seen.values()).sort((a, b) => a.localeCompare(b));
  return { titles, hasEmptyTitle };
};

/**
 * Apply Search, Role, Job Title, and Account Status filters simultaneously.
 */
export const filterUserRecords = (
  users = [],
  { search = '', roleFilter = 'ALL', titleFilter = 'ALL', statusFilter = 'ALL' } = {}
) => {
  const q = (search || '').toLowerCase().trim();
  const normalizedTitleFilter = (titleFilter || 'ALL').trim();

  return (Array.isArray(users) ? users : []).filter((u) => {
    const matchesSearch =
      !q ||
      u.full_name?.toLowerCase().includes(q) ||
      u.email?.toLowerCase().includes(q) ||
      u.branch_name?.toLowerCase().includes(q) ||
      u.role?.toLowerCase().includes(q) ||
      u.title?.toLowerCase().includes(q);

    const matchesRole = roleFilter === 'ALL' || u.role === roleFilter;

    const userTitle = typeof u.title === 'string' ? u.title.trim() : '';
    const matchesTitle =
      normalizedTitleFilter === 'ALL'
        ? true
        : normalizedTitleFilter === EMPTY_JOB_TITLE_FILTER
        ? !userTitle
        : userTitle.toLowerCase() === normalizedTitleFilter.toLowerCase();

    const matchesStatus =
      statusFilter === 'ALL' ||
      (statusFilter === 'ACTIVE' && Boolean(u.is_active)) ||
      (statusFilter === 'INACTIVE' && !u.is_active);

    return matchesSearch && matchesRole && matchesTitle && matchesStatus;
  });
};

/**
 * Resolve the single primary SMTP status state from `/admin/email-status` and
 * optional live `/admin/email-test-connection` output. Never exposes secrets.
 */
export const resolveSmtpBannerState = (emailStatus, connectionResult = null) => {
  if (!emailStatus) {
    return {
      state: 'loading',
      title: 'Checking SMTP Delivery Status',
      description: 'Verifying backend email environment configuration...',
      missingVariables: [],
      troubleshooting: [],
      testedConnected: null
    };
  }

  if (!emailStatus.configured || emailStatus.status === 'not_configured') {
    const missing = Array.isArray(emailStatus.missingVariables) && emailStatus.missingVariables.length
      ? emailStatus.missingVariables
      : ['SMTP_HOST', 'SMTP_PORT', 'SMTP_FROM_EMAIL'];
    return {
      state: 'not_configured',
      title: 'SMTP Email Delivery Not Configured',
      description:
        emailStatus.message ||
        'Email delivery service is not configured. Actual invitation and OTP emails cannot be delivered until required SMTP environment variables are set.',
      missingVariables: missing,
      optionalAuthVariables: emailStatus.optionalAuthVariables || ['SMTP_USERNAME', 'SMTP_PASSWORD'],
      troubleshooting: [
        'Configure SMTP_HOST, SMTP_PORT, SMTP_USERNAME, SMTP_PASSWORD, and SMTP_FROM_EMAIL in the server .env file.',
        emailStatus.restartNotice || 'Restart the FastAPI backend after updating .env or environment variables.'
      ],
      testedConnected: false
    };
  }

  if (connectionResult && connectionResult.connected === false) {
    return {
      state: 'connection_failed',
      title:
        connectionResult.errorCategory === 'AUTH_FAILED'
          ? 'SMTP Authentication Failed'
          : 'SMTP Connection Failed',
      description:
        connectionResult.message ||
        'The configured SMTP server could not be reached or authenticated.',
      missingVariables: [],
      optionalAuthVariables: emailStatus.optionalAuthVariables || [],
      troubleshooting: Array.isArray(connectionResult.troubleshooting)
        ? connectionResult.troubleshooting
        : [
            'Confirm SMTP_HOST and SMTP_PORT match your mail provider or local dev SMTP server.',
            'Verify SMTP_USERNAME and SMTP_PASSWORD without exposing credentials in frontend code.',
            emailStatus.restartNotice || 'Restart the FastAPI backend after updating .env or environment variables.'
          ],
      testedConnected: false
    };
  }

  const isLocalDev =
    Boolean(emailStatus.isLocalDev) ||
    emailStatus.status === 'local_dev' ||
    emailStatus.mode === 'local_dev';

  if (isLocalDev) {
    const connected = Boolean(connectionResult && connectionResult.connected === true);
    return {
      state: connected ? 'local_dev_verified' : 'local_dev',
      title: connected
        ? 'Local Development SMTP (Capture Server Reachable)'
        : 'Local Development SMTP (Not Real Email Delivery)',
      description:
        (connected && connectionResult?.message) ||
        emailStatus.message ||
        'Emails are captured locally (e.g. dev_smtp_server.py at 127.0.0.1:1025) and are NOT delivered to real inboxes.',
      missingVariables: [],
      optionalAuthVariables: [],
      troubleshooting: [
        'Local capture writes .eml files under logs/dev_emails/ for testing only; recipients will never receive emails in real inboxes.',
        'Switch to an external SMTP provider (e.g. smtp.gmail.com with a Gmail App Password) to send real invitation and OTP emails.'
      ],
      testedConnected: connected ? true : null
    };
  }

  if (connectionResult && connectionResult.connected === true) {
    return {
      state: 'configured_verified',
      title: 'Real SMTP Configured (Handshake Verified)',
      description:
        connectionResult.message ||
        'External SMTP server handshake succeeded without sending a test email. Actual inbox delivery is confirmed only when an invitation email is transmitted and accepted.',
      missingVariables: [],
      optionalAuthVariables: emailStatus.optionalAuthVariables || [],
      troubleshooting: [],
      testedConnected: true
    };
  }

  return {
    state: 'configured',
    title: 'Real SMTP Configured (Delivery Unconfirmed)',
    description:
      emailStatus.message ||
      'External SMTP settings are configured. Do not assume email delivery succeeded until a message is sent and accepted, or run Test SMTP Connection to verify reachability.',
    missingVariables: [],
    optionalAuthVariables: emailStatus.optionalAuthVariables || [],
    troubleshooting: [
      emailStatus.restartNotice || 'Restart the FastAPI backend if .env was recently modified.'
    ],
    testedConnected: null
  };
};
