import api from './client.js';
import { ROLES } from '../utils/rolePermissions.js';

// Development Demo Accounts for the Four Application Roles
export const DEMO_ACCOUNTS = {
  [ROLES.SUPER_ADMIN]: {
    id: 1,
    email: 'admin@travelsphere.demo',
    password: 'Admin@123',
    name: 'Rujaal Ghate',
    role: ROLES.SUPER_ADMIN,
    title: 'Head Office Administrator',
    franchiseId: null,
    franchiseName: 'Global Network',
    branchId: null,
    branchName: 'All Branches',
    city: 'Mumbai HQ',
    assignedModules: ['all']
  },
  [ROLES.FRANCHISE_OWNER]: {
    id: 2,
    email: 'owner@travelsphere.demo',
    password: 'Owner@123',
    name: 'Vennela Eddum',
    role: ROLES.FRANCHISE_OWNER,
    title: 'Franchise Partner & Principal',
    franchiseId: 1,
    franchiseName: 'West Coast Tourism Holdings',
    branchId: null,
    branchName: 'West Coast Franchise (Mumbai & Pune)',
    city: 'Mumbai, Maharashtra',
    assignedModules: ['franchise-management', 'finance-performance', 'booking-resources', 'workforce', 'customer-marketing', 'franchise-intelligence', 'ai-assistant', 'notifications']
  },
  [ROLES.BRANCH_MANAGER]: {
    id: 3,
    email: 'manager@travelsphere.demo',
    password: 'Manager@123',
    name: 'Utkarsh Sharma',
    role: ROLES.BRANCH_MANAGER,
    title: 'Branch Operations Manager',
    franchiseId: 1,
    franchiseName: 'West Coast Tourism Holdings',
    branchId: 1,
    branchName: 'Mumbai',
    city: 'Mumbai, Maharashtra',
    assignedModules: ['booking-resources', 'workforce', 'customer-marketing', 'ai-assistant', 'notifications']
  },
  [ROLES.STAFF]: {
    id: 4,
    email: 'staff@travelsphere.demo',
    password: 'Staff@123',
    name: 'Sneha Rao',
    role: ROLES.STAFF,
    title: 'Senior Travel Consultant & Booking Specialist',
    franchiseId: 1,
    franchiseName: 'West Coast Tourism Holdings',
    branchId: 1,
    branchName: 'Mumbai',
    city: 'Mumbai, Maharashtra',
    assignedModules: ['booking-resources', 'workforce', 'customer-marketing', 'ai-assistant', 'notifications']
  }
};

// Also keep backward compatibility lookup for old alias
DEMO_ACCOUNTS['Franchise Manager'] = DEMO_ACCOUNTS[ROLES.BRANCH_MANAGER];

// Initial Mock Registration Requests for local fallback
const INITIAL_MOCK_REGISTRATIONS = [
  {
    id: 1,
    reference_id: 'REG-2026-4821',
    full_name: 'Amitabh Sen',
    email: 'amitabh.sen@bengalurux.in',
    phone: '+91 98450 12345',
    account_type: 'Franchise Owner',
    org_name: 'Sen Heritage Journeys LLP',
    branch_name: 'Bengaluru Central',
    location: 'Bengaluru, Karnataka',
    license_type: 'Master Territory Franchise',
    auth_code: null,
    status: 'PENDING',
    rejection_reason: null,
    submitted_at: '2026-11-19 14:30:00',
    reviewed_at: null,
    reviewed_by: null
  },
  {
    id: 2,
    reference_id: 'REG-2026-3190',
    full_name: 'Priyanka Kulkarni',
    email: 'priyanka.k@punetours.in',
    phone: '+91 98220 88776',
    account_type: 'Branch Manager',
    org_name: 'Western Ghats Expeditions',
    branch_name: 'Pune',
    location: 'Pune, Maharashtra',
    license_type: 'Standard Unit Franchise',
    auth_code: 'INV-PUN-2026',
    status: 'PENDING',
    rejection_reason: null,
    submitted_at: '2026-11-19 16:15:20',
    reviewed_at: null,
    reviewed_by: null
  },
  {
    id: 3,
    reference_id: 'REG-2026-2041',
    full_name: 'Rohan Deshmukh',
    email: 'rohan.deshmukh@nagpurtravel.in',
    phone: '+91 98230 44321',
    account_type: 'Franchise Owner',
    org_name: 'Vidarbha Tourism Network',
    branch_name: 'Nagpur East',
    location: 'Nagpur, Maharashtra',
    license_type: 'Standard Unit Franchise',
    auth_code: null,
    status: 'APPROVED',
    rejection_reason: null,
    submitted_at: '2026-11-18 10:20:00',
    reviewed_at: '2026-11-18 15:45:00',
    reviewed_by: 'Super Admin'
  }
];

let inMemoryRegistrations = [...INITIAL_MOCK_REGISTRATIONS];

const getStoredMockRegistrations = () => {
  try {
    if (typeof localStorage !== 'undefined') {
      const raw = localStorage.getItem('travelsphere_mock_registrations');
      if (raw) return JSON.parse(raw);
    }
  } catch (e) {
    // fallback
  }
  return inMemoryRegistrations;
};

const saveStoredMockRegistrations = (list) => {
  inMemoryRegistrations = list;
  try {
    if (typeof localStorage !== 'undefined') {
      localStorage.setItem('travelsphere_mock_registrations', JSON.stringify(list));
    }
  } catch (e) {
    // ignore
  }
};

/**
 * Perform login against backend POST /api/v1/auth/login.
 * Browser runtime never bypasses backend authentication or hardcodes login success.
 */
export const loginUser = async (email, password) => {
  const cleanEmail = email.toLowerCase().trim();
  const isNodeUnitTest =
    typeof window === 'undefined' &&
    typeof process !== 'undefined' &&
    Boolean(process.versions?.node);

  try {
    const response = await api.post('/auth/login', { email: cleanEmail, password });
    if (response.data && response.data.token) {
      return {
        token: response.data.token,
        user: response.data.user,
        isDemo: Boolean(response.data.isDemo)
      };
    }
    throw new Error('Authentication server returned an invalid login response.');
  } catch (err) {
    if (err.response && err.response.data && err.response.data.detail) {
      throw new Error(err.response.data.detail);
    }
    if (!isNodeUnitTest) {
      throw new Error(
        err.response?.status
          ? `Authentication failed (HTTP ${err.response.status}). Please verify your credentials.`
          : 'Unable to connect to authentication server. Please ensure the backend API is running.'
      );
    }
    console.warn('Backend authentication endpoint offline or unreachable. Checking development demo accounts.');
  }

  // Headless Node unit-test fallback only (never executed in browser runtime)
  const demoMatch = Object.values(DEMO_ACCOUNTS).find(
    acc => acc.email.toLowerCase() === cleanEmail
  );

  if (demoMatch) {
    if (demoMatch.password === password) {
      const demoToken = `demo_local_only_${demoMatch.role.replace(/\s+/g, '_').toLowerCase()}_${Date.now()}`;
      return {
        token: demoToken,
        user: { ...demoMatch },
        isDemo: true
      };
    } else {
      throw new Error('Invalid demo password. Please check your credentials or use quick demo login.');
    }
  }

  // Check offline mock registrations
  const mockReqs = getStoredMockRegistrations();
  const matchedReq = mockReqs.find(r => r.email.toLowerCase() === cleanEmail);
  if (matchedReq) {
    if (matchedReq.status === 'PENDING') {
      throw new Error(`Your registration request (${matchedReq.reference_id}) is currently awaiting Super Admin review. You will be able to log in once authorized.`);
    }
    if (matchedReq.status === 'REJECTED') {
      throw new Error(`Your registration application (${matchedReq.reference_id}) was not approved: ${matchedReq.rejection_reason || 'Please contact Head Office administration.'}`);
    }
  }

  throw new Error('Invalid email or password. Use demo accounts or verify backend credentials.');
};

/**
 * Register account request:
 * Submits to backend POST /api/v1/auth/register.
 */
export const registerUser = async (data) => {
  // Security guard: Super Admin is strictly forbidden in public registration
  if (data.role === ROLES.SUPER_ADMIN || data.accountType === 'Super Admin' || data.accountType === ROLES.SUPER_ADMIN) {
    throw new Error('Super Admin accounts cannot be created via public registration. Contact Head Office administration.');
  }

  if (data.role === ROLES.STAFF || data.accountType === 'Staff') {
    throw new Error('Staff accounts cannot be self-registered publicly. Staff accounts must be created or invited by an authorized Super Admin, Franchise Owner, or Branch Manager.');
  }

  // Attempt backend endpoint if available
  const isNodeUnitTest =
    typeof window === 'undefined' &&
    typeof process !== 'undefined' &&
    Boolean(process.versions?.node);

  try {
    const response = await api.post('/auth/register', data);
    if (response.data) {
      return response.data;
    }
  } catch (err) {
    if (err.response && err.response.data) {
      const errMsg = detailText(err.response.data.detail) || err.response.data.message;
      if (errMsg) throw new Error(errMsg);
    }
    if (!isNodeUnitTest) {
      throw new Error(
        err.response?.status
          ? `Registration failed (HTTP ${err.response.status}). Please verify your input and try again.`
          : 'Unable to connect to registration service. Ensure the backend API is running.'
      );
    }
    console.warn('Backend registration endpoint unreachable. Simulating registration workflow for review.');
  }

  // Duplicate email check against existing accounts
  const isDuplicate = Object.values(DEMO_ACCOUNTS).some(
    acc => acc.email.toLowerCase() === data.email.toLowerCase().trim()
  );

  if (isDuplicate) {
    throw new Error('An account with this email address already exists. Please sign in or use another email.');
  }

  // Simulated registration record awaiting Super Admin authorization
  const referenceId = `REG-${new Date().getFullYear()}-${Math.floor(1000 + Math.random() * 9000)}`;
  const submittedAt = new Date().toISOString().replace('T', ' ').substring(0, 19);

  const newMock = {
    id: Date.now(),
    reference_id: referenceId,
    full_name: data.fullName,
    email: data.email,
    phone: data.phone,
    account_type: data.accountType,
    org_name: data.orgName || '',
    branch_name: data.branchName || 'Primary Branch',
    location: data.location || 'India',
    license_type: data.licenseType || 'Standard Unit Franchise',
    auth_code: data.authCode || null,
    status: 'PENDING',
    rejection_reason: null,
    submitted_at: submittedAt,
    reviewed_at: null,
    reviewed_by: null
  };

  const currentList = getStoredMockRegistrations();
  saveStoredMockRegistrations([newMock, ...currentList]);

  return {
    success: true,
    status: 'Pending Approval',
    referenceId,
    submittedAt,
    message: 'Your registration request has been submitted successfully and is awaiting Head Office review.'
  };
};

const rethrowAuthOrHttpError = (err) => {
  if (err?.response) {
    const status = err.response.status;
    const detail = err.response.data?.detail || err.response.data?.message;
    if (status === 401) {
      throw new Error(detail || 'Authentication required. Please sign in again.');
    }
    if (status === 403) {
      throw new Error(detail || 'Access denied. You do not have permission for this action.');
    }
    if (detail) {
      throw new Error(detail);
    }
    throw new Error(`Request failed with status ${status}.`);
  }
};

/**
 * Fetch registration requests for Super Admin review
 */
export const fetchRegistrationRequests = async (statusFilter = 'ALL') => {
  try {
    const response = await api.get('/admin/registrations', {
      params: { status: statusFilter }
    });
    if (response.data && response.data.requests) {
      return response.data;
    }
  } catch (err) {
    rethrowAuthOrHttpError(err);
    throw new Error('Unable to reach the registration service.');
  }

  const allReqs = getStoredMockRegistrations();
  const filtered = statusFilter && statusFilter !== 'ALL'
    ? allReqs.filter(r => r.status.toUpperCase() === statusFilter.toUpperCase())
    : allReqs;

  const pending = allReqs.filter(r => r.status === 'PENDING').length;
  const approved = allReqs.filter(r => r.status === 'APPROVED').length;
  const rejected = allReqs.filter(r => r.status === 'REJECTED').length;

  return {
    requests: filtered,
    summary: {
      total: allReqs.length,
      pending,
      approved,
      rejected
    }
  };
};

/**
 * Super Admin approves a registration request
 */
export const approveRegistrationRequest = async (refId, reviewer = 'Super Admin', assignment = {}) => {
  try {
    // The backend records the authenticated administrator as the reviewer; only the
    // optional franchise/branch assignment is sent.
    const response = await api.post(`/admin/registrations/${refId}/approve`, {
      ...(assignment.franchiseId ? { franchiseId: assignment.franchiseId } : {}),
      ...(assignment.branchId ? { branchId: assignment.branchId } : {})
    });
    if (response.data) {
      return response.data;
    }
  } catch (err) {
    if (err.response && err.response.data && err.response.data.detail) {
      throw new Error(err.response.data.detail);
    }
    console.warn('Backend unavailable, updating local mock state.');
  }

  const allReqs = getStoredMockRegistrations();
  const updated = allReqs.map(r => {
    if (r.reference_id === refId) {
      return {
        ...r,
        status: 'APPROVED',
        reviewed_at: new Date().toISOString().replace('T', ' ').substring(0, 19),
        reviewed_by: reviewer,
        rejection_reason: null
      };
    }
    return r;
  });
  saveStoredMockRegistrations(updated);

  return {
    success: true,
    status: 'APPROVED',
    reference_id: refId,
    message: `Registration request ${refId} approved successfully.`
  };
};

/**
 * Super Admin rejects a registration request
 */
export const rejectRegistrationRequest = async (refId, reason = 'Application does not meet eligibility criteria', reviewer = 'Super Admin') => {
  try {
    const response = await api.post(`/admin/registrations/${refId}/reject`, { reason });
    if (response.data) {
      return response.data;
    }
  } catch (err) {
    if (err.response && err.response.data && err.response.data.detail) {
      throw new Error(err.response.data.detail);
    }
    console.warn('Backend unavailable, updating local mock state.');
  }

  const allReqs = getStoredMockRegistrations();
  const updated = allReqs.map(r => {
    if (r.reference_id === refId) {
      return {
        ...r,
        status: 'REJECTED',
        rejection_reason: reason,
        reviewed_at: new Date().toISOString().replace('T', ' ').substring(0, 19),
        reviewed_by: reviewer
      };
    }
    return r;
  });
  saveStoredMockRegistrations(updated);

  return {
    success: true,
    status: 'REJECTED',
    reference_id: refId,
    reason,
    message: `Registration request ${refId} rejected.`
  };
};

/**
 * Fetch workforce tasks with role-enforced scoping
 */
export const fetchWorkforceTasks = async (branchId = null, franchiseId = null) => {
  try {
    const params = {};
    if (branchId) params.requested_branch_id = branchId;
    if (franchiseId) params.requested_franchise_id = franchiseId;
    const response = await api.get('/workforce/tasks', { params });
    if (response.data) return response.data;
  } catch (err) {
    rethrowAuthOrHttpError(err);
    throw new Error('Unable to reach the tasks service.');
  }

  return {
    tasks: [
      {
        task_id: 1,
        title: 'Verify Visa Documents for Swiss Alps Tour',
        description: 'Review passport validity and visa requirements for Mr. Mehra group (3 pax)',
        assigned_to: 4,
        assignee_name: 'Sneha Rao',
        assignee_role: 'Staff',
        branch_name: 'Mumbai',
        due_date: '2026-11-22',
        priority: 'High',
        status: 'In Progress'
      },
      {
        task_id: 2,
        title: 'Follow up with Kerala Backwaters Leads',
        description: 'Contact 5 warm leads from weekend campaign enquiry form',
        assigned_to: 4,
        assignee_name: 'Sneha Rao',
        assignee_role: 'Staff',
        branch_name: 'Mumbai',
        due_date: '2026-11-21',
        priority: 'Medium',
        status: 'Pending'
      },
      {
        task_id: 3,
        title: 'Reconfirm Luxury Coach for Goa Explorer',
        description: 'Call partner Coastal Translines for bus booking confirmation',
        assigned_to: 4,
        assignee_name: 'Sneha Rao',
        assignee_role: 'Staff',
        branch_name: 'Mumbai',
        due_date: '2026-11-23',
        priority: 'Low',
        status: 'Completed'
      },
      {
        task_id: 4,
        title: 'Conduct Weekly Mumbai Branch Safety Briefing',
        description: 'Hold mandatory operations sync with ground tour coordinators',
        assigned_to: 3,
        assignee_name: 'Utkarsh Sharma',
        assignee_role: 'Branch Manager',
        branch_name: 'Mumbai',
        due_date: '2026-11-24',
        priority: 'High',
        status: 'Pending'
      }
    ],
    count: 4,
    data_scope: 'Local Data',
    authorized_role: 'Demo'
  };
};

/**
 * Fetch bookings with role-enforced scoping
 */
export const fetchScopedBookings = async (branchId = null, franchiseId = null) => {
  try {
    const params = {};
    if (branchId) params.requested_branch_id = branchId;
    if (franchiseId) params.requested_franchise_id = franchiseId;
    const response = await api.get('/bookings', { params });
    if (response.data) return response.data;
  } catch (err) {
    rethrowAuthOrHttpError(err);
    throw new Error('Unable to reach the bookings service.');
  }

  return {
    bookings: [
      {
        booking_id: 1,
        booking_reference: 'TS-BK-2026-901',
        customer_name: 'Aarav Sharma',
        package_name: 'Majestic Rajasthan Royal Tour',
        branch_name: 'Mumbai',
        assigned_staff_name: 'Sneha Rao',
        travel_date: '2026-12-05',
        pax: 2,
        amount: 78000,
        status: 'Confirmed'
      },
      {
        booking_id: 2,
        booking_reference: 'TS-BK-2026-902',
        customer_name: 'Deepak & Neha Mehta',
        package_name: 'Kerala Backwaters & Houseboat Extravaganza',
        branch_name: 'Mumbai',
        assigned_staff_name: 'Sneha Rao',
        travel_date: '2026-12-12',
        pax: 4,
        amount: 115000,
        status: 'Confirmed'
      },
      {
        booking_id: 3,
        booking_reference: 'TS-BK-2026-903',
        customer_name: 'Priya Nair',
        package_name: 'Goa Coastal Heritage & Water Sports',
        branch_name: 'Mumbai',
        assigned_staff_name: 'Sneha Rao',
        travel_date: '2026-11-28',
        pax: 2,
        amount: 42000,
        status: 'Confirmed'
      }
    ],
    count: 3,
    data_scope: 'Local Scope'
  };
};

/**
 * Update a workforce task's status (RBAC enforced server-side).
 */
export const updateTaskStatus = async (taskId, status) => {
  try {
    const response = await api.patch(`/workforce/tasks/${taskId}/status`, { status });
    if (response.data) return response.data;
  } catch (err) {
    rethrowAuthOrHttpError(err);
    throw new Error(err.response?.data?.detail || 'Unable to update task status.');
  }
};

/**
 * Create a workforce task assigned to a user within the caller's scope.
 */
export const createTask = async (payload) => {
  try {
    const response = await api.post('/workforce/tasks', payload);
    if (response.data) return response.data;
  } catch (err) {
    rethrowAuthOrHttpError(err);
    throw new Error(err.response?.data?.detail || 'Unable to create task.');
  }
};

/**
 * Update a booking's status (confirm / complete / cancel) within caller scope.
 */
export const updateBookingStatus = async (bookingId, status) => {
  try {
    const response = await api.patch(`/bookings/${bookingId}/status`, { status });
    if (response.data) return response.data;
  } catch (err) {
    rethrowAuthOrHttpError(err);
    throw new Error(err.response?.data?.detail || 'Unable to update booking status.');
  }
};

/**
 * Create a booking within the caller's branch/franchise scope.
 */
export const createBooking = async (payload) => {
  try {
    const response = await api.post('/bookings', payload);
    if (response.data) return response.data;
  } catch (err) {
    rethrowAuthOrHttpError(err);
    throw new Error(err.response?.data?.detail || 'Unable to create booking.');
  }
};

/**
 * Send query to role-aware TravelSphere AI Assistant
 */
export const sendAssistantChat = async (message, context = {}) => {
  try {
    const response = await api.post('/assistant/chat', { message, context });
    if (response.data) return response.data;
  } catch (err) {
    rethrowAuthOrHttpError(err);
    throw new Error('Unable to reach the TravelSphere AI Assistant service.');
  }

  return {
    reply: `**[TravelSphere Ops AI - Operations Scope]**\n\nI have received your request: "${message}". As an intelligent operations co-pilot, I monitor tour slot inventory, regional SLA compliance, and workforce task deadlines.`,
    data_scope: 'Demonstration Assistant',
    authorized_role: 'Current User',
    is_demo: true
  };
};

/**
 * Fetch all users for User Management
 */
export const fetchAllUsers = async (roleFilter = 'ALL') => {
  try {
    const response = await api.get('/admin/users', { params: { role_filter: roleFilter } });
    if (response.data && response.data.users) return response.data.users;
  } catch (err) {
    rethrowAuthOrHttpError(err);
    throw new Error('Unable to reach the users service.');
  }

  return Object.values(DEMO_ACCOUNTS).map(acc => ({
    id: acc.id,
    email: acc.email,
    full_name: acc.name,
    role: acc.role,
    title: acc.title,
    branch_name: acc.branchName,
    franchise_name: acc.franchiseName || 'West Coast Tourism Holdings',
    is_active: 1
  }));
};

/**
 * Fetch users directory with dynamic job title metadata and multi-filter support
 */
export const fetchUsersDirectory = async ({
  roleFilter = 'ALL',
  titleFilter = 'ALL',
  statusFilter = 'ALL',
  search = ''
} = {}) => {
  const params = {
    role_filter: roleFilter || 'ALL',
    title_filter: titleFilter || 'ALL',
    status_filter: statusFilter || 'ALL'
  };
  if (search && search.trim()) {
    params.search = search.trim();
  }
  return wrap(() => api.get('/admin/users', { params }), 'Unable to reach the users service.');
};

/**
 * Toggle user account status (activate/deactivate)
 */
export const toggleUserActive = async (userId) => {
  try {
    const response = await api.post(`/admin/users/${userId}/toggle-status`);
    if (response.data) return response.data;
  } catch (err) {
    rethrowAuthOrHttpError(err);
    throw new Error('Unable to update user status. Backend unreachable.');
  }
  return { success: true, user_id: userId, message: 'Status updated (simulation).' };
};

/**
 * Provision new Staff account
 */
export const createStaffAccount = async (staffData) => {
  try {
    const response = await api.post('/admin/users/create-staff', staffData);
    if (response.data) return response.data;
  } catch (err) {
    if (err.response && err.response.data && err.response.data.detail) {
      throw new Error(err.response.data.detail);
    }
    console.warn('Backend create staff unavailable.');
  }
  return { success: true, message: `Staff account provisioned for ${staffData.fullName}.` };
};

/**
 * Fetch franchise directory
 */
export const fetchFranchiseDirectory = async () => {
  try {
    const response = await api.get('/admin/franchises');
    if (response.data && response.data.franchises) return response.data.franchises;
  } catch (err) {
    rethrowAuthOrHttpError(err);
    throw new Error('Unable to reach the franchises service.');
  }
  return [];
};


/**
 * Sign out: revoke the token server-side (best effort - local cleanup always happens).
 */
export const logoutUser = async (token) => {
  try {
    // Token passed explicitly: local storage is cleared immediately after this call.
    await api.post('/auth/logout', null, token ? { headers: { Authorization: `Bearer ${token}` } } : undefined);
  } catch (err) {
    // Offline / already expired: nothing to revoke.
  }
};

// ---------------------------------------------------------------------------
// Franchise & branch management (Module 1) - live backend, no mock fallback.
// Errors carry the backend's `detail` so the UI can show permission messages.
// ---------------------------------------------------------------------------
const apiError = (err, fallback) => new Error(err?.response?.data?.detail || fallback);
const detailText = (d) => (typeof d === 'string' ? d : Array.isArray(d) ? d.map((x) => x.msg).join('; ') : null);
const wrap = async (call, fallback) => {
  try {
    return (await call()).data;
  } catch (err) {
    const d = detailText(err?.response?.data?.detail);
    throw new Error(d || fallback);
  }
};

export const fetchFranchisesLive = async () =>
  (await wrap(() => api.get('/admin/franchises'), 'Could not load franchises.')).franchises || [];

export const createFranchise = (payload) =>
  wrap(() => api.post('/admin/franchises', payload), 'Could not create the franchise.');

export const updateFranchise = (id, payload) =>
  wrap(() => api.put(`/admin/franchises/${id}`, payload), 'Could not update the franchise.');

export const deleteFranchise = (id) =>
  wrap(() => api.delete(`/admin/franchises/${id}`), 'Could not delete the franchise.');

export const fetchBranchesLive = async () =>
  (await wrap(() => api.get('/admin/branches'), 'Could not load branches.')).branches || [];

export const createBranch = (payload) =>
  wrap(() => api.post('/admin/branches', payload), 'Could not create the branch.');

export const updateBranch = (id, payload) =>
  wrap(() => api.put(`/admin/branches/${id}`, payload), 'Could not update the branch.');

export const deleteBranch = (id) =>
  wrap(() => api.delete(`/admin/branches/${id}`), 'Could not delete the branch.');

export const assignBranchManager = (branchId, userId) =>
  wrap(() => api.post(`/admin/branches/${branchId}/assign-manager`, { userId }), 'Could not assign the manager.');

export const fetchActivityLogs = async (paramsOrLimit = 50) => {
  const params = typeof paramsOrLimit === 'number'
    ? { limit: paramsOrLimit }
    : (paramsOrLimit || {});
  return (await wrap(() => api.get('/admin/activity-logs', { params }), 'Could not load the audit log.'));
};

export const fetchActivityLogEntries = async (limit = 50) =>
  (await fetchActivityLogs(limit)).logs || [];

// ---------------------------------------------------------------------------
// Module 1: OTP Verification, Invitations, Profile & Admin User Updates
// ---------------------------------------------------------------------------
export const verifyRegistrationOtp = ({ email, otp, referenceId }) =>
  wrap(() => api.post('/auth/otp/verify', { email, otp, purpose: 'REGISTRATION', referenceId }), 'OTP verification failed.');

export const resendRegistrationOtp = ({ email, referenceId }) =>
  wrap(() => api.post('/auth/otp/resend', { email, purpose: 'REGISTRATION', referenceId }), 'Could not resend OTP.');

export const fetchRegistrationStatus = (referenceId, email) =>
  wrap(() => api.get('/auth/registration-status', { params: { referenceId, email } }), 'Could not check registration status.');

export const previewInvitation = (token) =>
  wrap(() => api.get('/auth/invitations/preview', { params: { token } }), 'Invitation link is invalid or expired.');

export const sendInvitationOtp = (token) =>
  wrap(() => api.post('/auth/invitations/send-otp', { token }), 'Could not send verification OTP.');

export const resendInvitationOtp = (token) =>
  wrap(() => api.post('/auth/invitations/resend-otp', { token }), 'Could not resend verification OTP.');

export const verifyInvitationOtp = (token, otp) =>
  wrap(() => api.post('/auth/invitations/verify-otp', { token, otp }), 'OTP verification failed.');

export const acceptInvitation = ({ token, fullName, phone, password }) =>
  wrap(() => api.post('/auth/invitations/accept', { token, fullName, phone, password }), 'Could not complete invitation acceptance.');

export const fetchMyProfile = () =>
  wrap(() => api.get('/auth/me'), 'Could not load user profile.');

export const updateMyProfile = (payload) =>
  wrap(() => api.put('/auth/profile', payload), 'Could not update profile.');

export const adminUpdateUser = (userId, payload) =>
  wrap(() => api.put(`/admin/users/${userId}`, payload), 'Could not update user.');

export const fetchEmailStatus = () =>
  wrap(() => api.get('/admin/email-status'), 'Could not check email delivery configuration.');

export const testEmailConnection = () =>
  wrap(() => api.post('/admin/email-test-connection'), 'Could not test SMTP connection.');

export const fetchInvitations = (status = 'ALL', search = '') =>
  wrap(() => api.get('/admin/invitations', { params: { status, search: search || undefined } }), 'Could not load invitations.');

export const createInvitation = (payload) =>
  wrap(() => api.post('/admin/invitations', payload), 'Could not send invitation.');

export const resendInvitation = (invitationId) =>
  wrap(() => api.post(`/admin/invitations/${invitationId}/resend`), 'Could not resend invitation.');

export const cancelInvitation = (invitationId) =>
  wrap(() => api.post(`/admin/invitations/${invitationId}/cancel`), 'Could not cancel invitation.');
