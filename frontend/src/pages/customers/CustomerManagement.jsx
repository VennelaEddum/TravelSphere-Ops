import React, { useState, useEffect, useRef } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { ROLES } from '../../utils/rolePermissions';
import {
  Users,
  UserPlus,
  Search,
  Filter,
  Mail,
  Phone,
  MapPin,
  Calendar,
  Award,
  CreditCard,
  Eye,
  Edit,
  Sparkles,
  Luggage,
  CheckCircle2,
  AlertTriangle,
  Send,
  Loader2,
  RefreshCw,
  Gift,
  ShieldCheck,
  ShieldAlert,
  MessageSquare,
  Bell,
  Clock,
  ArrowRight,
  Printer
} from 'lucide-react';
import { PageHeader } from '../../components/common/PageHeader';
import { MetricCard } from '../../components/common/MetricCard';
import { Badge } from '../../components/common/Badge';
import { Button } from '../../components/common/Button';
import { Modal } from '../../components/common/Modal';
import { Drawer } from '../../components/common/Drawer';
import { EmptyState } from '../../components/common/EmptyState';
import { INITIAL_CUSTOMERS } from '../../mock/customerData';
import { formatCurrency, formatNumber } from '../../utils/formatters';
import { customerApi, customerMarketingAgentApi, notificationsApi } from '../../api/customerMarketingApi';
import { printPdfReport } from '../../utils/pdfReport';

export const CustomerManagement = ({ tourFocusStep = null }) => {
  const { user, role, selectedBranch } = useAuth();

  // Branch filtering based on role
  const branchScope = (role === ROLES.FRANCHISE_OWNER || role === ROLES.BRANCH_MANAGER)
    ? (user?.branchName || 'Mumbai')
    : selectedBranch;

  const [customers, setCustomers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');
  const [tierFilter, setTierFilter] = useState('All');

  // AI Agent States & Notifications Snapshot
  const [churnRisks, setChurnRisks] = useState([]);
  const [aiRecommendations, setAiRecommendations] = useState(null);
  const [loadingRecs, setLoadingRecs] = useState(false);
  const [reengageStatus, setReengageStatus] = useState(null);
  const [moduleNotifs, setModuleNotifs] = useState([]);
  const tourOpenedDrawerRef = useRef(false);

  // Modals & Drawers
  const [isAddOpen, setIsAddOpen] = useState(false);
  const [isEditOpen, setIsEditOpen] = useState(false);
  const [isDrawerOpen, setIsDrawerOpen] = useState(false);
  const [selectedCustomer, setSelectedCustomer] = useState(null);
  const [formError, setFormError] = useState('');

  // Form state
  const [formData, setFormData] = useState({
    name: '',
    email: '',
    phone: '',
    city: '',
    branchId: 1,
    tier: 'Silver',
    preferredDestinations: 'Goa, Kerala',
    communicationConsent: false,
    communicationPreferences: { email: false, sms: false, whatsapp: false }
  });

  // Normalizer helper
  const normalizeCustomer = (c) => ({
    id: c.customer_id || c.id,
    name: c.full_name || c.name,
    email: c.email,
    phone: c.phone || '+91 98000 00000',
    city: c.city || 'Mumbai',
    tier: c.tier || 'Bronze',
    status: c.status || 'Active',
    totalTrips: c.bookings_count ?? c.totalTrips ?? 0,
    lifetimeValue: Number(c.total_spend ?? c.lifetimeValue ?? 0),
    preferredDestinations: Array.isArray(c.preferred_destinations)
      ? c.preferred_destinations
      : typeof c.preferred_destinations === 'string'
      ? c.preferred_destinations.split(',').map((s) => s.trim())
      : (c.preferredDestinations || []),
    assignedBranch: c.branch_name || c.assignedBranch || 'Mumbai',
    branch_id: c.branch_id || 1,
    joinedDate: c.created_at ? c.created_at.slice(0, 10) : (c.joinedDate || 'Recently'),
    lastTrip: c.last_booking_date ? `Trip on ${c.last_booking_date}` : (c.lastTrip || 'No recent trip'),
    history: c.booking_history || c.history || [],
    communicationConsent: Boolean(c.communication_consent ?? c.communicationConsent ?? false),
    communicationPreferences: typeof c.communication_preferences === 'object' && c.communication_preferences !== null
      ? c.communication_preferences
      : typeof c.communicationPreferences === 'object' && c.communicationPreferences !== null
      ? c.communicationPreferences
      : { email: false, sms: false, whatsapp: false },
    consentDate: c.consent_date || c.consentDate || null
  });

  // Load Customers & Churn Risk from Backend
  const loadData = async () => {
    setLoading(true);
    try {
      const res = await customerApi.getCustomers();
      if (res && res.customers) {
        setCustomers(res.customers.map(normalizeCustomer));
      } else {
        setCustomers(INITIAL_CUSTOMERS.map(normalizeCustomer));
      }
    } catch (e) {
      console.warn('Fallback to local customer mock:', e);
      setCustomers(INITIAL_CUSTOMERS.map(normalizeCustomer));
    }

    try {
      const churnRes = await customerMarketingAgentApi.getChurnRisks();
      if (churnRes && churnRes.at_risk_customers) {
        setChurnRisks(churnRes.at_risk_customers);
      }
    } catch (e) {
      console.warn('AI churn risks failed to load:', e);
    }

    try {
      const notifRes = await notificationsApi.getNotifications({ limit: 30 });
      if (notifRes && notifRes.notifications) {
        setModuleNotifs(notifRes.notifications);
      }
    } catch (e) {
      console.warn('Notifications snapshot failed to load:', e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [selectedBranch, role]);

  // Backend /customers enforces 4-role RBAC isolation. Only filter by selectedBranch for Super Admin.
  const branchScopedCustomers = (role !== ROLES.SUPER_ADMIN || selectedBranch === 'All Branches')
    ? customers
    : customers.filter((c) => c.assignedBranch === selectedBranch || !c.assignedBranch);

  const filteredCustomers = branchScopedCustomers.filter((c) => {
    const matchesSearch =
      (c.name || '').toLowerCase().includes(searchQuery.toLowerCase()) ||
      (c.email || '').toLowerCase().includes(searchQuery.toLowerCase()) ||
      (c.phone || '').toLowerCase().includes(searchQuery.toLowerCase()) ||
      (c.city || '').toLowerCase().includes(searchQuery.toLowerCase());
    const matchesTier = tierFilter === 'All' || c.tier === tierFilter;
    return matchesSearch && matchesTier;
  });

  useEffect(() => {
    if (tourFocusStep === 'profile') {
      if (!isDrawerOpen && filteredCustomers.length > 0) {
        tourOpenedDrawerRef.current = true;
        handleOpenView(filteredCustomers[0]);
      }
    } else if (tourOpenedDrawerRef.current) {
      tourOpenedDrawerRef.current = false;
      setIsDrawerOpen(false);
    }
  }, [tourFocusStep, filteredCustomers.length]);

  const totalCount = branchScopedCustomers.length;
  const repeatCount = branchScopedCustomers.filter((c) => c.totalTrips > 1).length;
  const newCount = totalCount - repeatCount;
  const avgLtv = branchScopedCustomers.reduce((acc, c) => acc + (c.lifetimeValue || 0), 0) / (totalCount || 1);

  const handlePrintReport = () => {
    const repeatCustomers = filteredCustomers.filter((customer) => customer.totalTrips > 1).length;
    const firstTimeCustomers = filteredCustomers.length - repeatCustomers;
    const filteredAverageLtv = filteredCustomers.reduce(
      (total, customer) => total + (customer.lifetimeValue || 0),
      0
    ) / (filteredCustomers.length || 1);

    printPdfReport({
      title: 'Customer Relationship Management (CRM)',
      subtitle: `Customer records · Scope: ${branchScope} · Tier: ${tierFilter} · Search: ${searchQuery.trim() || 'None'}`,
      kpis: [
        { label: 'Total Travelers', value: filteredCustomers.length },
        { label: 'Repeat Holidaymakers', value: repeatCustomers },
        { label: 'First-Time Customers', value: firstTimeCustomers },
        { label: 'Average LTV', value: formatCurrency(filteredAverageLtv) }
      ],
      columns: [
        {
          label: 'Customer',
          key: 'name',
          width: '19%',
          render: (row) => `${row.name} · Joined ${row.joinedDate}`
        },
        {
          label: 'Contact',
          width: '23%',
          render: (row) => [row.phone, row.email].filter(Boolean).join(' · ')
        },
        {
          label: 'Branch',
          width: '12%',
          render: (row) => [row.city, row.assignedBranch].filter(Boolean).join(' · ')
        },
        { label: 'Loyalty / Tier', key: 'tier', width: '12%' },
        {
          label: 'Trips & Spend',
          width: '16%',
          render: (row) => `${row.totalTrips} trips · ${formatCurrency(row.lifetimeValue)}`
        },
        {
          label: 'Status / Consent',
          width: '18%',
          render: (row) => `${row.status} · ${row.communicationConsent ? 'Opted In' : 'Opted Out'}`
        }
      ],
      rows: filteredCustomers,
      landscape: true,
      emptyMessage: 'No customer records match the selected filters.'
    });
  };

  // Handlers
  const handleOpenAdd = () => {
    setFormError('');
    const defaultBranchId =
      user?.branchId ||
      (selectedBranch === 'Pune'
        ? 2
        : selectedBranch === 'Hyderabad'
        ? 3
        : selectedBranch === 'Nagpur'
        ? 4
        : selectedBranch === 'Bengaluru'
        ? 5
        : 1);
    setFormData({
      name: '',
      email: '',
      phone: '',
      city: branchScope === 'All Branches' ? 'Mumbai' : branchScope,
      branchId: defaultBranchId,
      tier: 'Silver',
      preferredDestinations: 'Goa, Kerala',
      communicationConsent: false,
      communicationPreferences: { email: false, sms: false, whatsapp: false }
    });
    setIsAddOpen(true);
  };

  const handleSaveAdd = async (e) => {
    e.preventDefault();
    if (!formData.name) return;
    setFormError('');

    const payload = {
      fullName: formData.name,
      email: formData.email || `traveler_${Date.now()}@travelsphere.demo`,
      phone: formData.phone,
      city: formData.city,
      branchId: Number(formData.branchId) || user?.branchId || 1,
      tier: formData.tier,
      preferredDestinations: formData.preferredDestinations,
      communicationConsent: Boolean(formData.communicationConsent),
      communicationPreferences: formData.communicationConsent
        ? {
            email: Boolean(formData.communicationPreferences?.email),
            sms: Boolean(formData.communicationPreferences?.sms),
            whatsapp: Boolean(formData.communicationPreferences?.whatsapp)
          }
        : { email: false, sms: false, whatsapp: false }
    };

    try {
      await customerApi.createCustomer(payload);
      await loadData();
    } catch (err) {
      if (err?.response) {
        const detail = err.response.data?.detail;
        const msg = Array.isArray(detail) ? detail.map((d) => d.msg).join('; ') : (detail || 'Could not save customer profile.');
        setFormError(msg);
        return;
      }
      console.warn('Saving locally due to offline backend:', err);
      const newCust = normalizeCustomer({
        customer_id: Date.now(),
        full_name: formData.name,
        email: formData.email,
        phone: formData.phone,
        city: formData.city,
        tier: formData.tier,
        total_spend: 35000,
        bookings_count: 1,
        preferred_destinations: formData.preferredDestinations,
        branch_name: branchScope === 'All Branches' ? 'Mumbai' : branchScope,
        communication_consent: formData.communicationConsent ? 1 : 0,
        communication_preferences: formData.communicationConsent
          ? formData.communicationPreferences
          : { email: false, sms: false, whatsapp: false }
      });
      setCustomers([newCust, ...customers]);
    }
    setIsAddOpen(false);
  };

  const handleOpenEdit = (c) => {
    setFormError('');
    setSelectedCustomer(c);
    setFormData({
      name: c.name,
      email: c.email,
      phone: c.phone,
      city: c.city,
      branchId: c.branch_id || 1,
      tier: c.tier,
      preferredDestinations: Array.isArray(c.preferredDestinations) ? c.preferredDestinations.join(', ') : c.preferredDestinations,
      communicationConsent: Boolean(c.communicationConsent),
      communicationPreferences: {
        email: Boolean(c.communicationPreferences?.email),
        sms: Boolean(c.communicationPreferences?.sms),
        whatsapp: Boolean(c.communicationPreferences?.whatsapp)
      }
    });
    setIsEditOpen(true);
  };

  const handleSaveEdit = async (e) => {
    e.preventDefault();
    setFormError('');
    const payload = {
      fullName: formData.name,
      phone: formData.phone,
      tier: formData.tier,
      preferredDestinations: formData.preferredDestinations,
      ...(role === ROLES.SUPER_ADMIN || role === ROLES.FRANCHISE_OWNER
        ? { branchId: Number(formData.branchId) || selectedCustomer?.branch_id || 1 }
        : {}),
      communicationConsent: Boolean(formData.communicationConsent),
      communicationPreferences: formData.communicationConsent
        ? {
            email: Boolean(formData.communicationPreferences?.email),
            sms: Boolean(formData.communicationPreferences?.sms),
            whatsapp: Boolean(formData.communicationPreferences?.whatsapp)
          }
        : { email: false, sms: false, whatsapp: false }
    };
    try {
      await customerApi.updateCustomer(selectedCustomer.id, payload);
      await loadData();
    } catch (err) {
      if (err?.response) {
        const detail = err.response.data?.detail;
        const msg = Array.isArray(detail) ? detail.map((d) => d.msg).join('; ') : (detail || 'Could not update customer profile.');
        setFormError(msg);
        return;
      }
      setCustomers(
        customers.map((c) =>
          c.id === selectedCustomer.id
            ? {
                ...c,
                name: formData.name,
                phone: formData.phone,
                tier: formData.tier,
                preferredDestinations: typeof formData.preferredDestinations === 'string'
                  ? formData.preferredDestinations.split(',').map((s) => s.trim())
                  : formData.preferredDestinations,
                communicationConsent: Boolean(formData.communicationConsent),
                communicationPreferences: formData.communicationConsent
                  ? formData.communicationPreferences
                  : { email: false, sms: false, whatsapp: false }
              }
            : c
        )
      );
    }
    setIsEditOpen(false);
  };

  const handleOpenView = async (c) => {
    setSelectedCustomer(c);
    setIsDrawerOpen(true);
    setAiRecommendations(null);
    setReengageStatus(null);
    setLoadingRecs(true);

    try {
      // Fetch full details with linked bookings
      const detail = await customerApi.getCustomerDetail(c.id);
      if (detail) {
        setSelectedCustomer((prev) => ({
          ...prev,
          history: detail.booking_history || prev?.history || [],
          totalTrips: detail.bookings_count ?? prev?.totalTrips ?? 0,
          lifetimeValue: detail.total_spend ?? prev?.lifetimeValue ?? 0,
          communicationConsent: Boolean(detail.communication_consent ?? detail.communicationConsent ?? prev?.communicationConsent ?? false),
          communicationPreferences: typeof detail.communication_preferences === 'object' && detail.communication_preferences !== null
            ? detail.communication_preferences
            : typeof detail.communicationPreferences === 'object' && detail.communicationPreferences !== null
            ? detail.communicationPreferences
            : (prev?.communicationPreferences || { email: false, sms: false, whatsapp: false }),
          consentDate: detail.consent_date || detail.consentDate || prev?.consentDate || null
        }));
      }

      // Fetch AI Package recommendations
      const recs = await customerMarketingAgentApi.getRecommendations(c.id);
      if (recs && recs.top_matches) {
        setAiRecommendations(recs.top_matches);
      }
    } catch (e) {
      console.warn('Failed to load detail or AI recs:', e);
    } finally {
      setLoadingRecs(false);
    }
  };

  const handleDispatchReengage = async () => {
    if (!selectedCustomer) return;
    setReengageStatus('dispatching');
    try {
      const res = await customerMarketingAgentApi.triggerReengagement({
        customerId: selectedCustomer.id,
        discountPercentage: 15,
        customMessage: `Special VIP 15% loyalty waiver credited for ${selectedCustomer.name} on their next holiday.`
      });
      setReengageStatus('success');
      setTimeout(() => setReengageStatus(null), 4000);
    } catch (e) {
      setReengageStatus('error');
    }
  };

  const bookingEngagementNotifs = moduleNotifs.filter((n) =>
    ['Booking', 'Customer Engagement', 'Operations'].includes(n.category)
  );
  const reminderNotifs = moduleNotifs.filter((n) =>
    ['Travel Reminder', 'Customer Travel Reminder'].includes(n.category)
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="Customer Relationship Management (CRM)"
        subtitle="Manage customer profiles, loyalty tiers, lifetime travel values, and trip histories across franchise outlets."
        breadcrumbs={[
          { label: 'Overview', href: '/dashboard' },
          { label: 'Customer Management' }
        ]}
        badge={
          branchScope !== 'All Branches' && (
            <Badge variant="primary" size="sm">
              Scope: {branchScope}
            </Badge>
          )
        }
        actions={
          <div className="flex items-center gap-2" data-tour="cm-customer-actions">
            <Button variant="secondary" size="md" icon={RefreshCw} onClick={loadData}>
              Sync Data
            </Button>
            <Button variant="secondary" size="md" icon={Printer} onClick={handlePrintReport}>
              Print / Save PDF
            </Button>
            <Button variant="primary" size="md" icon={UserPlus} onClick={handleOpenAdd}>
              Add Customer Profile
            </Button>
          </div>
        }
      />

      {/* AI Customer Marketing Intelligence & Churn-Risk Insights Banner */}
      {churnRisks.length > 0 ? (
        <div
          data-tour="cm-churn-insights"
          className="bg-gradient-to-r from-amber-50 to-orange-50 border border-amber-200/80 rounded-2xl p-4 sm:p-5 shadow-xs flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4"
        >
          <div className="flex items-start gap-3.5">
            <div className="p-2.5 rounded-xl bg-amber-100/80 text-amber-700 mt-0.5">
              <Sparkles className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h3 className="text-sm font-bold text-amber-950">
                  AI Retention Agent: {churnRisks.length} Customer(s) Flagged at Churn Risk
                </h3>
                <Badge variant="warning" size="sm">Action Recommended</Badge>
              </div>
              <p className="text-xs text-amber-800/90 mt-1">
                Detected extended inactivity or service feedback delay. Top risk:{' '}
                <span className="font-semibold">{churnRisks[0]?.full_name} ({churnRisks[0]?.city})</span> &bull;{' '}
                {churnRisks[0]?.churn_analysis?.suggested_action}
              </p>
            </div>
          </div>
          <Button
            variant="warning"
            size="sm"
            icon={Gift}
            onClick={() => handleOpenView(churnRisks[0])}
          >
            Review & Re-engage
          </Button>
        </div>
      ) : (
        <div
          data-tour="cm-churn-insights"
          className="bg-emerald-50/70 border border-emerald-200/80 rounded-2xl p-4 shadow-xs flex items-center justify-between gap-3"
        >
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-xl bg-emerald-100 text-emerald-700">
              <Sparkles className="w-4 h-4" />
            </div>
            <div>
              <h3 className="text-xs sm:text-sm font-bold text-[#142B4A]">
                Customer Engagement & Churn-Risk Insights
              </h3>
              <p className="text-xs text-[#64748B]">
                All monitored customer accounts currently maintain healthy booking activity (0 high-risk alerts).
              </p>
            </div>
          </div>
          <Badge variant="success" size="sm">Healthy Engagement</Badge>
        </div>
      )}

      {/* Top 4 KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricCard
          title="Total Registered Travelers"
          value={formatNumber(totalCount)}
          subtext="Persistent SQLite customer profiles"
          icon={Users}
          variant="teal"
        />

        <MetricCard
          title="Repeat Holidaymakers"
          value={formatNumber(repeatCount)}
          subtext={`${((repeatCount / (totalCount || 1)) * 100).toFixed(0)}% Retention rate`}
          icon={Award}
          variant="emerald"
        />

        <MetricCard
          title="First-Time Customers"
          value={formatNumber(newCount)}
          subtext="Enrolled this quarter"
          icon={UserPlus}
          variant="navy"
        />

        <MetricCard
          title="Average Lifetime Value"
          value={formatCurrency(avgLtv)}
          subtext="Cumulative traveler spend"
          icon={CreditCard}
          variant="indigo"
        />
      </div>

      {/* Automated Notifications & Smart Travel Reminders Strip */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div
          data-tour="cm-notifications-summary"
          className="bg-white rounded-2xl border border-[#E2E8F0] p-4 shadow-xs flex items-start justify-between gap-3"
        >
          <div className="flex items-start gap-3 min-w-0">
            <div className="p-2.5 rounded-xl bg-[#EAF4FA] text-[#0F9D9A] shrink-0">
              <Bell className="w-4 h-4" />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2 flex-wrap">
                <h3 className="text-xs sm:text-sm font-bold text-[#142B4A]">
                  In-App Notifications & Confirmations
                </h3>
                <Badge variant="primary" size="sm">
                  {bookingEngagementNotifs.length} Recent
                </Badge>
              </div>
              <p className="text-xs text-[#64748B] mt-1 line-clamp-1">
                {bookingEngagementNotifs[0]?.title || 'Booking confirmations, thank-you notices, status updates & Super Admin alerts.'}
              </p>
            </div>
          </div>
          <Link
            to="/notifications"
            className="text-xs font-bold text-[#0F9D9A] hover:text-[#0c8481] inline-flex items-center gap-1 shrink-0 mt-0.5"
          >
            <span>View</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>

        <div
          data-tour="cm-travel-reminders"
          className="bg-white rounded-2xl border border-[#E2E8F0] p-4 shadow-xs flex items-start justify-between gap-3"
        >
          <div className="flex items-start gap-3 min-w-0">
            <div className="p-2.5 rounded-xl bg-amber-50 text-amber-600 shrink-0">
              <Clock className="w-4 h-4" />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2 flex-wrap">
                <h3 className="text-xs sm:text-sm font-bold text-[#142B4A]">
                  Smart Travel Reminders (10-Day & 3-Day)
                </h3>
                <Badge variant="warning" size="sm">
                  {reminderNotifs.length} Active
                </Badge>
              </div>
              <p className="text-xs text-[#64748B] mt-1 line-clamp-1">
                {reminderNotifs[0]?.title || 'Automated 10-day destination & 3-day pre-departure staff-preview reminders.'}
              </p>
            </div>
          </div>
          <Link
            to="/booking-resources?tab=bookings"
            className="text-xs font-bold text-[#0F9D9A] hover:text-[#0c8481] inline-flex items-center gap-1 shrink-0 mt-0.5"
          >
            <span>Bookings</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>
      </div>

      {/* Customers Table Card */}
      <div
        data-tour="cm-customers-table"
        className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden"
      >
        {/* Toolbar */}
        <div
          data-tour-id="cm-customer-filters"
          className="p-4 sm:p-5 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
        >
          <div className="relative w-full sm:w-80">
            <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Search by customer name, email, phone, city..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full pl-9 pr-3.5 py-2 text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-xl focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </div>

          <div className="flex items-center gap-2">
            <Filter className="w-4 h-4 text-slate-400" />
            <select
              value={tierFilter}
              onChange={(e) => setTierFilter(e.target.value)}
              className="text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-slate-700 focus:outline-none focus:ring-2 focus:ring-teal-500"
            >
              <option value="All">All Loyalty Tiers</option>
              <option value="Platinum">Platinum Tier</option>
              <option value="Gold">Gold Tier</option>
              <option value="Silver">Silver Tier</option>
              <option value="Bronze">Bronze Tier</option>
            </select>
          </div>
        </div>

        {/* Table */}
        {loading ? (
          <div className="p-12 flex flex-col items-center justify-center text-slate-400 gap-2">
            <Loader2 className="w-6 h-6 animate-spin text-teal-600" />
            <span className="text-xs">Loading customer directory from server...</span>
          </div>
        ) : filteredCustomers.length === 0 ? (
          <EmptyState
            title="No customer records found"
            description="Adjust your search filters or add a new customer profile."
            onReset={() => {
              setSearchQuery('');
              setTierFilter('All');
            }}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-500 uppercase tracking-wider text-[10px] border-b border-slate-200">
                <tr>
                  <th className="py-3 px-4 font-semibold">Customer</th>
                  <th className="py-3 px-4 font-semibold">Contact Info</th>
                  <th className="py-3 px-4 font-semibold">City / Branch</th>
                  <th className="py-3 px-4 font-semibold">Loyalty Tier</th>
                  <th className="py-3 px-4 font-semibold">Consent</th>
                  <th className="py-3 px-4 font-semibold">Bookings</th>
                  <th className="py-3 px-4 font-semibold">Lifetime Value</th>
                  <th className="py-3 px-4 font-semibold">Status</th>
                  <th className="py-3 px-4 font-semibold text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredCustomers.map((c) => (
                  <tr key={c.id} className="hover:bg-slate-50/80 transition-colors">
                    <td className="py-3.5 px-4">
                      <span className="font-bold text-slate-900 block">{c.name}</span>
                      <span className="text-[10px] text-slate-400">Joined {c.joinedDate}</span>
                    </td>
                    <td className="py-3.5 px-4">
                      <span className="text-slate-800 block">{c.phone}</span>
                      <span className="text-[11px] text-slate-500 block truncate max-w-[160px]">{c.email}</span>
                    </td>
                    <td className="py-3.5 px-4">
                      <span className="text-slate-800 font-medium block">{c.city}</span>
                      <span className="text-[10px] text-slate-400 block">{c.assignedBranch}</span>
                    </td>
                    <td className="py-3.5 px-4">
                      <Badge
                        variant={c.tier === 'Platinum' ? 'navy' : c.tier === 'Gold' ? 'warning' : 'default'}
                        size="sm"
                      >
                        {c.tier}
                      </Badge>
                    </td>
                    <td className="py-3.5 px-4">
                      {c.communicationConsent ? (
                        <div className="space-y-0.5">
                          <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-teal-700 bg-teal-50 border border-teal-200/80 px-2 py-0.5 rounded-full">
                            <ShieldCheck className="w-3 h-3 text-teal-600" /> Opted In
                          </span>
                          <span className="block text-[10px] text-slate-500">
                            {[
                              c.communicationPreferences?.email && 'Email',
                              c.communicationPreferences?.sms && 'SMS',
                              c.communicationPreferences?.whatsapp && 'WA'
                            ].filter(Boolean).join(', ') || 'No channels'}
                          </span>
                        </div>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-[11px] font-medium text-slate-500 bg-slate-100 border border-slate-200 px-2 py-0.5 rounded-full">
                          <ShieldAlert className="w-3 h-3 text-slate-400" /> Opted Out
                        </span>
                      )}
                    </td>
                    <td className="py-3.5 px-4 text-slate-800 font-semibold">{c.totalTrips} booked</td>
                    <td className="py-3.5 px-4 font-bold text-slate-900">{formatCurrency(c.lifetimeValue)}</td>
                    <td className="py-3.5 px-4">
                      <Badge
                        variant={c.status === 'Churn Risk' ? 'rose' : 'success'}
                        size="sm"
                      >
                        {c.status}
                      </Badge>
                    </td>
                    <td className="py-3.5 px-4 text-right">
                      <div className="flex items-center justify-end gap-1">
                        <button
                          onClick={() => handleOpenView(c)}
                          className="p-1.5 text-slate-500 hover:text-teal-600 hover:bg-slate-100 rounded-lg"
                          title="View History & AI Recommendations"
                        >
                          <Eye className="w-4 h-4" />
                        </button>

                        <button
                          onClick={() => handleOpenEdit(c)}
                          className="p-1.5 text-slate-500 hover:text-blue-600 hover:bg-slate-100 rounded-lg"
                          title="Edit Customer"
                        >
                          <Edit className="w-4 h-4" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Add Customer Modal */}
      <Modal
        isOpen={isAddOpen}
        onClose={() => setIsAddOpen(false)}
        title="Add Customer Profile"
        subtitle="Enroll a new traveler into the franchise customer directory."
        footer={
          <>
            <Button variant="secondary" size="sm" onClick={() => setIsAddOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" onClick={handleSaveAdd}>
              Save Profile
            </Button>
          </>
        }
      >
        <form onSubmit={handleSaveAdd} className="space-y-4 text-xs sm:text-sm">
          {formError && (
            <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs font-medium">
              {formError}
            </div>
          )}
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Full Name *</label>
            <input
              type="text"
              required
              value={formData.name}
              onChange={(e) => setFormData({ ...formData, name: e.target.value })}
              placeholder="e.g. Meera Nambiar"
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Email</label>
              <input
                type="email"
                value={formData.email}
                onChange={(e) => setFormData({ ...formData, email: e.target.value })}
                placeholder="meera@domain.com"
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Phone Number</label>
              <input
                type="text"
                value={formData.phone}
                onChange={(e) => setFormData({ ...formData, phone: e.target.value })}
                placeholder="+91 99000 00000"
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">City</label>
              <input
                type="text"
                value={formData.city}
                onChange={(e) => setFormData({ ...formData, city: e.target.value })}
                placeholder="e.g. Mumbai"
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Loyalty Tier</label>
              <select
                value={formData.tier}
                onChange={(e) => setFormData({ ...formData, tier: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              >
                <option value="Bronze">Bronze</option>
                <option value="Silver">Silver</option>
                <option value="Gold">Gold</option>
                <option value="Platinum">Platinum</option>
              </select>
            </div>
          </div>

          {(role === ROLES.SUPER_ADMIN || role === ROLES.FRANCHISE_OWNER) && (
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Assigned Franchise Branch *</label>
              <select
                value={formData.branchId}
                onChange={(e) => setFormData({ ...formData, branchId: Number(e.target.value) })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              >
                <option value={1}>Mumbai (West Coast Tourism Holdings)</option>
                <option value={2}>Pune (West Coast Tourism Holdings)</option>
                {role === ROLES.SUPER_ADMIN && (
                  <>
                    <option value={3}>Hyderabad (Deccan Travel Enterprises)</option>
                    <option value={4}>Nagpur (Vidarbha Holiday Network)</option>
                    <option value={5}>Bengaluru (Deccan Travel Enterprises)</option>
                  </>
                )}
              </select>
            </div>
          )}

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Preferred Destinations (comma separated)</label>
            <input
              type="text"
              value={formData.preferredDestinations}
              onChange={(e) => setFormData({ ...formData, preferredDestinations: e.target.value })}
              placeholder="e.g. Goa, Kerala, Kashmir"
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
            />
          </div>

          {/* Communication Consent & Channel Preferences */}
          <div className="p-3.5 bg-slate-50 border border-slate-200 rounded-xl space-y-3">
            <div className="flex items-start gap-2.5">
              <input
                type="checkbox"
                id="add-communication-consent"
                checked={formData.communicationConsent}
                onChange={(e) => {
                  const checked = e.target.checked;
                  setFormData({
                    ...formData,
                    communicationConsent: checked,
                    communicationPreferences: checked
                      ? formData.communicationPreferences
                      : { email: false, sms: false, whatsapp: false }
                  });
                }}
                className="mt-0.5 w-4 h-4 text-teal-600 rounded border-slate-300 focus:ring-teal-500 cursor-pointer"
              />
              <label htmlFor="add-communication-consent" className="text-xs font-semibold text-slate-800 cursor-pointer">
                I agree to receive promotional communication.
                <span className="block text-[11px] font-normal text-slate-500 mt-0.5">
                  Authorizes direct promotional itineraries, seasonal loyalty discounts, and marketing campaign updates.
                </span>
              </label>
            </div>

            <div className="pl-6 border-t border-slate-200/70 pt-2.5">
              <span className="block text-[11px] font-semibold text-slate-700 mb-1.5">
                Preferred Channels {formData.communicationConsent ? '(Select authorized channels)' : '(Consent required to enable channels)'}
              </span>
              <div className="flex flex-wrap items-center gap-4">
                <label className={`flex items-center gap-1.5 text-xs ${formData.communicationConsent ? 'text-slate-700 cursor-pointer' : 'text-slate-400 cursor-not-allowed'}`}>
                  <input
                    type="checkbox"
                    disabled={!formData.communicationConsent}
                    checked={Boolean(formData.communicationConsent && formData.communicationPreferences?.email)}
                    onChange={(e) => setFormData({
                      ...formData,
                      communicationPreferences: {
                        ...formData.communicationPreferences,
                        email: e.target.checked
                      }
                    })}
                    className="w-3.5 h-3.5 text-teal-600 rounded border-slate-300 focus:ring-teal-500"
                  />
                  Email
                </label>

                <label className={`flex items-center gap-1.5 text-xs ${formData.communicationConsent ? 'text-slate-700 cursor-pointer' : 'text-slate-400 cursor-not-allowed'}`}>
                  <input
                    type="checkbox"
                    disabled={!formData.communicationConsent}
                    checked={Boolean(formData.communicationConsent && formData.communicationPreferences?.sms)}
                    onChange={(e) => setFormData({
                      ...formData,
                      communicationPreferences: {
                        ...formData.communicationPreferences,
                        sms: e.target.checked
                      }
                    })}
                    className="w-3.5 h-3.5 text-teal-600 rounded border-slate-300 focus:ring-teal-500"
                  />
                  SMS
                </label>

                <label className={`flex items-center gap-1.5 text-xs ${formData.communicationConsent ? 'text-slate-700 cursor-pointer' : 'text-slate-400 cursor-not-allowed'}`}>
                  <input
                    type="checkbox"
                    disabled={!formData.communicationConsent}
                    checked={Boolean(formData.communicationConsent && formData.communicationPreferences?.whatsapp)}
                    onChange={(e) => setFormData({
                      ...formData,
                      communicationPreferences: {
                        ...formData.communicationPreferences,
                        whatsapp: e.target.checked
                      }
                    })}
                    className="w-3.5 h-3.5 text-teal-600 rounded border-slate-300 focus:ring-teal-500"
                  />
                  WhatsApp
                </label>
              </div>
            </div>
          </div>
        </form>
      </Modal>

      {/* Edit Customer Modal */}
      <Modal
        isOpen={isEditOpen}
        onClose={() => setIsEditOpen(false)}
        title={`Edit ${selectedCustomer?.name}`}
        subtitle="Update contact coordinates or loyalty classification."
        footer={
          <>
            <Button variant="secondary" size="sm" onClick={() => setIsEditOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" onClick={handleSaveEdit}>
              Update Profile
            </Button>
          </>
        }
      >
        <form onSubmit={handleSaveEdit} className="space-y-4 text-xs sm:text-sm">
          {formError && (
            <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs font-medium">
              {formError}
            </div>
          )}
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Full Name</label>
            <input
              type="text"
              value={formData.name}
              onChange={(e) => setFormData({ ...formData, name: e.target.value })}
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Phone Number</label>
              <input
                type="text"
                value={formData.phone}
                onChange={(e) => setFormData({ ...formData, phone: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Loyalty Tier</label>
              <select
                value={formData.tier}
                onChange={(e) => setFormData({ ...formData, tier: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              >
                <option value="Bronze">Bronze</option>
                <option value="Silver">Silver</option>
                <option value="Gold">Gold</option>
                <option value="Platinum">Platinum</option>
              </select>
            </div>
          </div>

          {(role === ROLES.SUPER_ADMIN || role === ROLES.FRANCHISE_OWNER) && (
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Assigned Franchise Branch *</label>
              <select
                value={formData.branchId}
                onChange={(e) => setFormData({ ...formData, branchId: Number(e.target.value) })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              >
                <option value={1}>Mumbai (West Coast Tourism Holdings)</option>
                <option value={2}>Pune (West Coast Tourism Holdings)</option>
                {role === ROLES.SUPER_ADMIN && (
                  <>
                    <option value={3}>Hyderabad (Deccan Travel Enterprises)</option>
                    <option value={4}>Nagpur (Vidarbha Holiday Network)</option>
                    <option value={5}>Bengaluru (Deccan Travel Enterprises)</option>
                  </>
                )}
              </select>
            </div>
          )}

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Preferred Destinations (comma separated)</label>
            <input
              type="text"
              value={formData.preferredDestinations}
              onChange={(e) => setFormData({ ...formData, preferredDestinations: e.target.value })}
              placeholder="e.g. Goa, Kerala, Kashmir"
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
            />
          </div>

          {/* Communication Consent & Channel Preferences */}
          <div className="p-3.5 bg-slate-50 border border-slate-200 rounded-xl space-y-3">
            <div className="flex items-start gap-2.5">
              <input
                type="checkbox"
                id="edit-communication-consent"
                checked={formData.communicationConsent}
                onChange={(e) => {
                  const checked = e.target.checked;
                  setFormData({
                    ...formData,
                    communicationConsent: checked,
                    communicationPreferences: checked
                      ? formData.communicationPreferences
                      : { email: false, sms: false, whatsapp: false }
                  });
                }}
                className="mt-0.5 w-4 h-4 text-teal-600 rounded border-slate-300 focus:ring-teal-500 cursor-pointer"
              />
              <label htmlFor="edit-communication-consent" className="text-xs font-semibold text-slate-800 cursor-pointer">
                I agree to receive promotional communication.
                <span className="block text-[11px] font-normal text-slate-500 mt-0.5">
                  Authorizes direct promotional itineraries, seasonal loyalty discounts, and marketing campaign updates.
                </span>
              </label>
            </div>

            <div className="pl-6 border-t border-slate-200/70 pt-2.5">
              <span className="block text-[11px] font-semibold text-slate-700 mb-1.5">
                Preferred Channels {formData.communicationConsent ? '(Select authorized channels)' : '(Consent required to enable channels)'}
              </span>
              <div className="flex flex-wrap items-center gap-4">
                <label className={`flex items-center gap-1.5 text-xs ${formData.communicationConsent ? 'text-slate-700 cursor-pointer' : 'text-slate-400 cursor-not-allowed'}`}>
                  <input
                    type="checkbox"
                    disabled={!formData.communicationConsent}
                    checked={Boolean(formData.communicationConsent && formData.communicationPreferences?.email)}
                    onChange={(e) => setFormData({
                      ...formData,
                      communicationPreferences: {
                        ...formData.communicationPreferences,
                        email: e.target.checked
                      }
                    })}
                    className="w-3.5 h-3.5 text-teal-600 rounded border-slate-300 focus:ring-teal-500"
                  />
                  Email
                </label>

                <label className={`flex items-center gap-1.5 text-xs ${formData.communicationConsent ? 'text-slate-700 cursor-pointer' : 'text-slate-400 cursor-not-allowed'}`}>
                  <input
                    type="checkbox"
                    disabled={!formData.communicationConsent}
                    checked={Boolean(formData.communicationConsent && formData.communicationPreferences?.sms)}
                    onChange={(e) => setFormData({
                      ...formData,
                      communicationPreferences: {
                        ...formData.communicationPreferences,
                        sms: e.target.checked
                      }
                    })}
                    className="w-3.5 h-3.5 text-teal-600 rounded border-slate-300 focus:ring-teal-500"
                  />
                  SMS
                </label>

                <label className={`flex items-center gap-1.5 text-xs ${formData.communicationConsent ? 'text-slate-700 cursor-pointer' : 'text-slate-400 cursor-not-allowed'}`}>
                  <input
                    type="checkbox"
                    disabled={!formData.communicationConsent}
                    checked={Boolean(formData.communicationConsent && formData.communicationPreferences?.whatsapp)}
                    onChange={(e) => setFormData({
                      ...formData,
                      communicationPreferences: {
                        ...formData.communicationPreferences,
                        whatsapp: e.target.checked
                      }
                    })}
                    className="w-3.5 h-3.5 text-teal-600 rounded border-slate-300 focus:ring-teal-500"
                  />
                  WhatsApp
                </label>
              </div>
            </div>
          </div>
        </form>
      </Modal>

      {/* Customer Profile & Trip History Drawer */}
      <Drawer
        isOpen={isDrawerOpen}
        onClose={() => {
          tourOpenedDrawerRef.current = false;
          setIsDrawerOpen(false);
        }}
        title={selectedCustomer?.name}
        subtitle={`${selectedCustomer?.city} • ${selectedCustomer?.tier} Member`}
      >
        {selectedCustomer && (
          <div className="space-y-6 text-xs sm:text-sm">
            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 flex items-center justify-between">
              <div>
                <span className="text-xs text-slate-500 block">Total Lifetime Spend</span>
                <span className="text-xl font-bold text-slate-900">{formatCurrency(selectedCustomer.lifetimeValue)}</span>
              </div>
              <Badge variant={selectedCustomer.tier === 'Platinum' ? 'navy' : 'warning'} size="md">
                {selectedCustomer.tier} Tier
              </Badge>
            </div>

            {/* AI Retention & Re-engagement Section */}
            <div className="p-4 rounded-xl border border-teal-200/80 bg-teal-50/50 space-y-3">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Sparkles className="w-4 h-4 text-teal-600" />
                  <span className="font-bold text-teal-950">AI Engagement & Retention</span>
                </div>
                {selectedCustomer.status === 'Churn Risk' && (
                  <Badge variant="rose" size="sm">Churn Risk Flagged</Badge>
                )}
              </div>
              <p className="text-slate-600 text-xs">
                AI Agent analyzes travel patterns and reviews to recommend personalized incentives and retention perks.
              </p>
              {reengageStatus === 'success' ? (
                <div className="p-2.5 rounded-lg bg-emerald-100 text-emerald-800 font-semibold text-xs flex items-center gap-2">
                  <CheckCircle2 className="w-4 h-4" />
                  15% VIP re-engagement offer recorded as an in-app operational touchpoint. No external message was sent.
                </div>
              ) : (
                <Button
                  variant="primary"
                  size="sm"
                  icon={Send}
                  onClick={handleDispatchReengage}
                  disabled={reengageStatus === 'dispatching'}
                >
                  {reengageStatus === 'dispatching' ? 'Recording...' : 'Record 15% VIP Loyalty Comeback Touchpoint'}
                </Button>
              )}
            </div>

            {/* AI Curated Travel Recommendations */}
            <div className="space-y-2.5">
              <div className="flex items-center justify-between">
                <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
                  <Sparkles className="w-3.5 h-3.5 text-teal-600" />
                  AI Recommended Packages
                </h4>
                {loadingRecs && <Loader2 className="w-3.5 h-3.5 animate-spin text-slate-400" />}
              </div>

              {aiRecommendations && aiRecommendations.length > 0 ? (
                <div className="space-y-2">
                  {aiRecommendations.map((pkg, idx) => (
                    <div key={idx} className="p-3 rounded-xl border border-slate-200/90 bg-white hover:border-teal-300 transition-all shadow-xs space-y-1.5">
                      <div className="flex items-center justify-between">
                        <span className="font-bold text-slate-900">{pkg.package_name}</span>
                        <Badge variant="teal" size="sm">{pkg.match_score} Match</Badge>
                      </div>
                      <div className="flex items-center justify-between text-slate-500 text-[11px]">
                        <span>{pkg.category}</span>
                        <span className="font-semibold text-slate-800">{formatCurrency(pkg.base_price)}</span>
                      </div>
                      <p className="text-[11px] text-teal-800 bg-teal-50 px-2 py-1 rounded-md">
                        💡 {pkg.match_reasons?.join(', ')}
                      </p>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="p-3 text-slate-400 text-xs text-center border border-dashed rounded-xl">
                  {loadingRecs ? 'Generating intelligent package matches...' : 'No package recommendations available.'}
                </div>
              )}
            </div>

            {/* Contact, Preferences & Booking History */}
            <div data-tour="cm-profile-history" className="space-y-4">
              <div className="space-y-2">
                <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700">Contact & Preferences</h4>
              <div className="p-3.5 rounded-xl border border-slate-100 bg-white space-y-2">
                <div className="flex justify-between">
                  <span className="text-slate-500">Phone:</span>
                  <span className="font-semibold text-slate-800">{selectedCustomer.phone}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Email:</span>
                  <span className="text-slate-700">{selectedCustomer.email}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Branch Location:</span>
                  <span className="font-semibold text-slate-800">{selectedCustomer.assignedBranch}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Total Bookings:</span>
                  <span className="font-bold text-slate-800">{selectedCustomer.totalTrips} Trips</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Favorite Destinations:</span>
                  <span className="text-teal-700 font-medium">
                    {Array.isArray(selectedCustomer.preferredDestinations)
                      ? selectedCustomer.preferredDestinations.join(', ')
                      : selectedCustomer.preferredDestinations}
                  </span>
                </div>
              </div>
            </div>

            {/* Communication Consent & Transparency */}
            <div className="space-y-2">
              <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
                <ShieldCheck className="w-3.5 h-3.5 text-teal-600" />
                Communication Consent & Preferences
              </h4>
              <div className="p-3.5 rounded-xl border border-slate-200/80 bg-white space-y-2.5">
                <div className="flex justify-between items-center">
                  <span className="text-slate-500">Promotional Consent:</span>
                  {selectedCustomer.communicationConsent ? (
                    <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-teal-700 bg-teal-50 border border-teal-200/80 px-2.5 py-0.5 rounded-full">
                      <ShieldCheck className="w-3 h-3 text-teal-600" /> Opted In
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 text-[11px] font-medium text-slate-500 bg-slate-100 border border-slate-200 px-2.5 py-0.5 rounded-full">
                      <ShieldAlert className="w-3 h-3 text-slate-400" /> Opted Out
                    </span>
                  )}
                </div>
                <div className="flex justify-between items-center">
                  <span className="text-slate-500">Authorized Channels:</span>
                  <span className="font-semibold text-slate-800 text-xs">
                    {selectedCustomer.communicationConsent ? (
                      [
                        selectedCustomer.communicationPreferences?.email && 'Email',
                        selectedCustomer.communicationPreferences?.sms && 'SMS',
                        selectedCustomer.communicationPreferences?.whatsapp && 'WhatsApp'
                      ].filter(Boolean).join(', ') || 'No channels selected'
                    ) : (
                      <span className="text-slate-400 font-normal">Direct marketing restricted</span>
                    )}
                  </span>
                </div>
                {selectedCustomer.consentDate && (
                  <div className="flex justify-between items-center text-[11px] text-slate-400 pt-2 border-t border-slate-100">
                    <span>Consent Recorded:</span>
                    <span>{selectedCustomer.consentDate}</span>
                  </div>
                )}
              </div>
            </div>

            {/* Past Booking History */}
            {selectedCustomer.history?.length > 0 && (
              <div className="space-y-2.5">
                <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700">Historical Trip Ledger</h4>
                <div className="space-y-2">
                  {selectedCustomer.history.map((h, i) => (
                    <div key={i} className="p-3 rounded-xl border border-slate-100 bg-slate-50 text-xs flex items-center justify-between">
                      <div>
                        <span className="font-semibold text-slate-900 block">{h.package_name || h.package}</span>
                        <span className="text-[11px] text-slate-400">
                          {h.booking_reference || h.id} &bull; {h.travel_date || h.date}
                        </span>
                      </div>
                      <div className="text-right">
                        <span className="font-bold text-slate-800 block">{formatCurrency(h.amount)}</span>
                        <Badge variant={h.status === 'Confirmed' ? 'success' : 'default'} size="sm">
                          {h.status}
                        </Badge>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
            </div>
          </div>
        )}
      </Drawer>
    </div>
  );
};
