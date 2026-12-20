import React, { useState, useEffect } from 'react';
import { useAuth } from '../../context/AuthContext';
import { ROLES } from '../../utils/rolePermissions';
import {
  CalendarCheck,
  Plus,
  Search,
  CheckCircle2,
  Clock,
  Ban,
  Eye,
  Check,
  X,
  Sparkles,
  Tag,
  Send,
  Bell,
  Loader2,
  MessageSquare
} from 'lucide-react';
import { PageHeader } from '../../components/common/PageHeader';
import { MetricCard } from '../../components/common/MetricCard';
import { Badge } from '../../components/common/Badge';
import { Button } from '../../components/common/Button';
import { Modal } from '../../components/common/Modal';
import { Drawer } from '../../components/common/Drawer';
import { ConfirmDialog } from '../../components/common/ConfirmDialog';
import { EmptyState } from '../../components/common/EmptyState';
import { INITIAL_BOOKINGS } from '../../mock/bookingData';
import { INITIAL_PACKAGES } from '../../mock/packageData';
import { formatCurrency, formatNumber } from '../../utils/formatters';
import {
  bookingsApi,
  customerApi,
  offersApi,
  customerMarketingAgentApi
} from '../../api/customerMarketingApi';

const CANONICAL_PACKAGES = [
  { id: 'PKG-02', name: 'Kerala Backwaters & Houseboat Extravaganza', destination: 'Kerala', price: 105000 },
  { id: 'PKG-01', name: 'Himachal Snow Paradise & Solang Valley', destination: 'Himachal', price: 98000 },
  { id: 'PKG-03', name: 'Kashmir Paradise Odyssey & Dal Lake', destination: 'Kashmir', price: 115000 },
  { id: 'PKG-04', name: 'Goa Coastal Heritage & Sunset Cruise', destination: 'Goa', price: 45000 },
  { id: 'PKG-05', name: 'Majestic Rajasthan Royal Palaces Tour', destination: 'Rajasthan', price: 85000 },
  { id: 'PKG-06', name: 'Andaman Islands Coral Reef Odyssey', destination: 'Andaman', price: 125000 }
];

const ALL_PACKAGES = [
  ...CANONICAL_PACKAGES,
  ...INITIAL_PACKAGES.filter(
    (ip) => !CANONICAL_PACKAGES.some((cp) => cp.name.toLowerCase() === ip.name.toLowerCase())
  )
];

const getFutureDateStr = (daysAhead) => {
  const d = new Date();
  d.setDate(d.getDate() + daysAhead);
  return d.toISOString().slice(0, 10);
};

export const BookingsManagement = () => {
  const { user, role, selectedBranch } = useAuth();

  const userBranch = (role === ROLES.FRANCHISE_OWNER || role === ROLES.BRANCH_MANAGER)
    ? (user?.branchName || 'Mumbai')
    : selectedBranch;

  const [bookings, setBookings] = useState(INITIAL_BOOKINGS);
  const [customersList, setCustomersList] = useState([]);
  const [activeOffers, setActiveOffers] = useState([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('All');
  const [paymentFilter, setPaymentFilter] = useState('All');
  const [loading, setLoading] = useState(false);
  const [actionBanner, setActionBanner] = useState(null);

  // Modals & Drawers
  const [isAddOpen, setIsAddOpen] = useState(false);
  const [isDrawerOpen, setIsDrawerOpen] = useState(false);
  const [isConfirmCancelOpen, setIsConfirmCancelOpen] = useState(false);

  const [selectedBooking, setSelectedBooking] = useState(null);
  const [bookingToCancel, setBookingToCancel] = useState(null);

  // Create Booking Form State
  const [formError, setFormError] = useState('');
  const [selectedOfferId, setSelectedOfferId] = useState('');
  const [offerPreview, setOfferPreview] = useState(null);
  const [validatingOffer, setValidatingOffer] = useState(false);
  const [formData, setFormData] = useState({
    customerId: '',
    customerName: '',
    customerEmail: '',
    customerPhone: '',
    packageName: CANONICAL_PACKAGES[0].name,
    branchId: 1,
    branchName: 'Mumbai',
    travelDate: getFutureDateStr(10),
    pax: 2,
    totalAmount: CANONICAL_PACKAGES[0].price,
    status: 'Pending',
    specialRequests: ''
  });

  // AI Draft Generator State (in Drawer)
  const [draftLoading, setDraftLoading] = useState(false);
  const [draftError, setDraftError] = useState('');
  const [draftResult, setDraftResult] = useState(null);
  const [draftChannel, setDraftChannel] = useState('EMAIL');

  const normalizeBooking = (b) => ({
    id: b.booking_reference || `BK-${b.booking_id || Math.floor(1000 + Math.random() * 9000)}`,
    backendId: b.booking_id,
    customerName: b.customer_name || 'Valued Customer',
    customerId: b.customer_id || 1,
    customerEmail: b.customer_email || 'client@travelsphere.ops',
    customerPhone: b.customer_phone || '+91 98000 00000',
    packageName: b.package_name,
    branchName: b.branch_name || (b.branch_id === 2 ? 'Pune' : 'Mumbai'),
    branchId: b.branch_id || 1,
    franchiseId: b.franchise_id || 1,
    travelDate: b.travel_date || getFutureDateStr(10),
    bookingDate: b.created_at ? b.created_at.slice(0, 10) : 'Today',
    pax: b.pax || 2,
    totalAmount: b.amount || 35000,
    paymentStatus: (b.status === 'Confirmed' || b.status === 'Completed') ? 'Paid' : b.status === 'Cancelled' ? 'Refunded' : 'Pending',
    bookingStatus: b.status || 'Confirmed',
    assignedStaffName: b.assigned_staff_name || 'Travel Consultant',
    assignedStaffId: b.assigned_staff_id,
    specialRequests: 'Standard tour logistics & airport transfers included.'
  });

  const loadBookings = async () => {
    setLoading(true);
    try {
      const [bkRes, custRes, offRes] = await Promise.all([
        bookingsApi.getBookings(),
        customerApi.getCustomers(),
        offersApi.getActiveOffers()
      ]);
      if (bkRes && bkRes.bookings && bkRes.bookings.length > 0) {
        setBookings(bkRes.bookings.map(normalizeBooking));
      }
      if (custRes && custRes.customers) {
        setCustomersList(custRes.customers);
      }
      if (offRes && offRes.active_offers) {
        setActiveOffers(offRes.active_offers);
      }
    } catch (err) {
      console.warn('Using initial bookings fallback:', err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadBookings();
  }, [userBranch, selectedBranch]);

  // Backend /bookings already enforces 4-role RBAC scoping; only filter by header dropdown for Super Admin
  const branchScopedBookings = (role !== ROLES.SUPER_ADMIN || selectedBranch === 'All Branches')
    ? bookings
    : bookings.filter((b) => b.branchName === selectedBranch);

  // Search & Filter
  const filteredBookings = branchScopedBookings.filter((b) => {
    const matchesSearch =
      b.id.toLowerCase().includes(searchQuery.toLowerCase()) ||
      b.customerName.toLowerCase().includes(searchQuery.toLowerCase()) ||
      b.packageName.toLowerCase().includes(searchQuery.toLowerCase()) ||
      b.branchName.toLowerCase().includes(searchQuery.toLowerCase());

    const matchesStatus = statusFilter === 'All' || b.bookingStatus === statusFilter;
    const matchesPayment = paymentFilter === 'All' || b.paymentStatus === paymentFilter;
    return matchesSearch && matchesStatus && matchesPayment;
  });

  const totalCount = branchScopedBookings.length;
  const confirmedCount = branchScopedBookings.filter((b) => b.bookingStatus === 'Confirmed').length;
  const pendingCount = branchScopedBookings.filter((b) => b.bookingStatus === 'Pending').length;
  const cancelledCount = branchScopedBookings.filter((b) => b.bookingStatus === 'Cancelled').length;

  // Actions
  const handleOpenAdd = () => {
    setFormError('');
    setSelectedOfferId('');
    setOfferPreview(null);
    const firstCust = customersList[0];
    setFormData({
      customerId: firstCust ? String(firstCust.customer_id) : '1',
      customerName: firstCust ? firstCust.full_name : '',
      customerEmail: firstCust ? firstCust.email : '',
      customerPhone: firstCust ? (firstCust.phone || '') : '',
      packageName: CANONICAL_PACKAGES[0].name,
      branchId: firstCust?.branch_id || user?.branchId || 1,
      branchName: firstCust?.branch_name || (userBranch === 'All Branches' ? 'Mumbai' : userBranch),
      travelDate: getFutureDateStr(10),
      pax: 2,
      totalAmount: CANONICAL_PACKAGES[0].price,
      status: 'Pending',
      specialRequests: ''
    });
    setIsAddOpen(true);
  };

  const handleCustomerSelect = (custIdStr) => {
    const found = customersList.find((c) => String(c.customer_id) === String(custIdStr));
    if (found) {
      setFormData((prev) => ({
        ...prev,
        customerId: String(found.customer_id),
        customerName: found.full_name,
        customerEmail: found.email || '',
        customerPhone: found.phone || '',
        branchId: found.branch_id || prev.branchId,
        branchName: found.branch_name || prev.branchName
      }));
    } else {
      setFormData((prev) => ({ ...prev, customerId: custIdStr }));
    }
  };

  const handlePackageChange = (pkgName) => {
    const found = ALL_PACKAGES.find((p) => p.name === pkgName);
    setOfferPreview(null);
    setSelectedOfferId('');
    setFormData((prev) => ({
      ...prev,
      packageName: pkgName,
      totalAmount: found ? found.price : prev.totalAmount
    }));
  };

  const handleValidateOfferForBooking = async (offerIdVal) => {
    setSelectedOfferId(offerIdVal);
    if (!offerIdVal) {
      setOfferPreview(null);
      return;
    }
    setValidatingOffer(true);
    try {
      const res = await offersApi.validateOffer({
        offerId: Number(offerIdVal),
        packageName: formData.packageName,
        bookingAmount: Number(formData.totalAmount) || 50000,
        travelDate: formData.travelDate
      });
      setOfferPreview(res);
    } catch (err) {
      setOfferPreview({ valid: false, reason: 'Could not validate offer.' });
    } finally {
      setValidatingOffer(false);
    }
  };

  const handleSaveAdd = async (e) => {
    e.preventDefault();
    setFormError('');
    if (!formData.customerId) {
      setFormError('Please select a registered customer from the CRM directory.');
      return;
    }

    const finalPayable =
      offerPreview && offerPreview.valid
        ? offerPreview.finalAmount
        : Number(formData.totalAmount) || 35000;

    try {
      const travelDateFormatted = formData.travelDate && formData.travelDate.includes('-')
        ? formData.travelDate
        : getFutureDateStr(10);

      const payload = {
        customerId: Number(formData.customerId),
        customerName: formData.customerName || undefined,
        packageName: formData.packageName,
        travelDate: travelDateFormatted,
        pax: Number(formData.pax) || 2,
        amount: finalPayable,
        branchId: Number(formData.branchId) || user?.branchId || 1,
        status: formData.status || 'Pending'
      };

      const created = await bookingsApi.createBooking(payload);
      if (created) {
        const normalized = normalizeBooking(created);
        setBookings([normalized, ...bookings]);
        setActionBanner({
          type: 'success',
          text:
            payload.status === 'Confirmed'
              ? `Booking ${normalized.id} created & confirmed! Automated thank-you and upcoming-trip notifications dispatched.`
              : `Booking ${normalized.id} saved as Pending. Click the Confirm checkmark or open details to confirm & trigger notifications.`
        });
      }
      setIsAddOpen(false);
    } catch (err) {
      if (err?.response) {
        const detail = err.response.data?.detail;
        const msg = Array.isArray(detail) ? detail.map((d) => d.msg).join('; ') : (detail || 'Could not create booking.');
        setFormError(msg);
        return;
      }
      console.error('Failed to create booking on backend:', err.message);
      const newBooking = {
        id: `BK-${Math.floor(1000 + Math.random() * 9000)}`,
        customerId: Number(formData.customerId) || 1,
        customerName: formData.customerName,
        customerEmail: formData.customerEmail || 'customer@gmail.com',
        customerPhone: formData.customerPhone || '+91 98000 00000',
        packageName: formData.packageName,
        branchName: formData.branchName,
        bookingDate: 'Today',
        travelDate: formData.travelDate,
        pax: Number(formData.pax),
        totalAmount: finalPayable,
        paymentStatus: formData.status === 'Confirmed' ? 'Paid' : 'Pending',
        bookingStatus: formData.status || 'Pending',
        specialRequests: formData.specialRequests || 'Standard package inclusions.'
      };
      setBookings([newBooking, ...bookings]);
      setIsAddOpen(false);
    }
  };

  const handleOpenView = (b) => {
    setSelectedBooking(b);
    setDraftResult(null);
    setDraftError('');
    setDraftChannel('EMAIL');
    setIsDrawerOpen(true);
  };

  const handleConfirmStatus = async (bookingId) => {
    const target = bookings.find((b) => b.id === bookingId);
    if (target?.backendId) {
      try {
        await bookingsApi.updateBooking(target.backendId, { status: 'Confirmed' });
        setActionBanner({
          type: 'success',
          text: `Booking ${bookingId} confirmed! Thank-you notification, status alert, Super Admin alert & eligible travel reminders dispatched.`
        });
      } catch (e) {
        setActionBanner({
          type: 'error',
          text: e?.response?.data?.detail || 'Failed to confirm booking.'
        });
        return;
      }
    }
    setBookings((prev) =>
      prev.map((b) => (b.id === bookingId ? { ...b, bookingStatus: 'Confirmed', paymentStatus: 'Paid' } : b))
    );
    if (selectedBooking?.id === bookingId) {
      setSelectedBooking((prev) => ({ ...prev, bookingStatus: 'Confirmed', paymentStatus: 'Paid' }));
    }
  };

  const handlePromptCancel = (b) => {
    setBookingToCancel(b);
    setIsConfirmCancelOpen(true);
  };

  const handleConfirmCancel = async () => {
    if (!bookingToCancel) return;
    if (bookingToCancel.backendId) {
      try {
        await bookingsApi.updateBooking(bookingToCancel.backendId, { status: 'Cancelled' });
        setActionBanner({
          type: 'success',
          text: `Booking ${bookingToCancel.id} cancelled and status change notification logged.`
        });
      } catch (e) {
        setActionBanner({
          type: 'error',
          text: e?.response?.data?.detail || 'Failed to cancel booking.'
        });
        setIsConfirmCancelOpen(false);
        return;
      }
    }
    setBookings((prev) =>
      prev.map((b) =>
        b.id === bookingToCancel.id ? { ...b, bookingStatus: 'Cancelled', paymentStatus: 'Refunded' } : b
      )
    );
    setIsConfirmCancelOpen(false);
    setBookingToCancel(null);
  };

  const handleGenerateThankYou = async () => {
    if (!selectedBooking) return;
    setDraftLoading(true);
    setDraftError('');
    try {
      const res = await customerMarketingAgentApi.generateThankYou(
        selectedBooking.backendId || selectedBooking.id
      );
      setDraftResult({ kind: 'THANK_YOU', data: res });
    } catch (err) {
      setDraftError(err?.response?.data?.detail || 'Failed to generate thank-you message draft.');
    } finally {
      setDraftLoading(false);
    }
  };

  const handleGenerateReminder = async (reminderType) => {
    if (!selectedBooking) return;
    setDraftLoading(true);
    setDraftError('');
    try {
      const res = await customerMarketingAgentApi.generateReminder(
        selectedBooking.backendId || selectedBooking.id,
        reminderType
      );
      setDraftResult({ kind: reminderType, data: res });
    } catch (err) {
      setDraftError(err?.response?.data?.detail || 'Failed to generate travel reminder draft.');
    } finally {
      setDraftLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Bookings Management"
        subtitle="Track customer reservation manifests, payments, ticket issuance, and cancellation processing."
        breadcrumbs={[
          { label: 'Overview', href: '/dashboard' },
          { label: 'Bookings Management' }
        ]}
        badge={
          userBranch !== 'All Branches' && (
            <Badge variant="primary" size="sm">
              Scope: {userBranch}
            </Badge>
          )
        }
        actions={
          <Button variant="primary" size="md" icon={Plus} onClick={handleOpenAdd}>
            Create New Booking
          </Button>
        }
      />

      {actionBanner && (
        <div
          className={`p-3.5 rounded-2xl border text-xs font-medium flex items-center justify-between gap-2 ${
            actionBanner.type === 'success'
              ? 'bg-emerald-50 border-emerald-200 text-emerald-900'
              : 'bg-rose-50 border-rose-200 text-rose-900'
          }`}
        >
          <span>{actionBanner.text}</span>
          <button onClick={() => setActionBanner(null)} className="font-bold px-2">
            ×
          </button>
        </div>
      )}

      {/* Top 4 KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricCard
          title="Total Bookings"
          value={formatNumber(totalCount)}
          subtext="Reservations in branch scope"
          icon={CalendarCheck}
          variant="teal"
        />

        <MetricCard
          title="Confirmed Bookings"
          value={formatNumber(confirmedCount)}
          subtext="Vouchers issued & active"
          icon={CheckCircle2}
          variant="emerald"
        />

        <MetricCard
          title="Pending Verification"
          value={formatNumber(pendingCount)}
          subtext="Awaiting KYC / payment"
          icon={Clock}
          variant="amber"
        />

        <MetricCard
          title="Cancelled Bookings"
          value={formatNumber(cancelledCount)}
          subtext="Refunds processed"
          icon={Ban}
          variant="rose"
        />
      </div>

      {/* Bookings Table Card */}
      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
        {/* Table Toolbar */}
        <div className="p-4 sm:p-5 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="relative w-full sm:w-80">
            <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Search booking ID, customer, package..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full pl-9 pr-3.5 py-2 text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-xl focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </div>

          <div className="flex items-center gap-2.5 flex-wrap">
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-slate-700 focus:outline-none focus:ring-2 focus:ring-teal-500"
            >
              <option value="All">All Booking Statuses</option>
              <option value="Confirmed">Confirmed</option>
              <option value="Pending">Pending</option>
              <option value="Completed">Completed</option>
              <option value="Cancelled">Cancelled</option>
            </select>

            <select
              value={paymentFilter}
              onChange={(e) => setPaymentFilter(e.target.value)}
              className="text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-slate-700 focus:outline-none focus:ring-2 focus:ring-teal-500"
            >
              <option value="All">All Payments</option>
              <option value="Paid">Fully Paid</option>
              <option value="Partial">Partial</option>
              <option value="Pending">Payment Pending</option>
            </select>
          </div>
        </div>

        {/* Table */}
        {filteredBookings.length === 0 ? (
          <EmptyState
            title="No bookings match your filter criteria"
            description="Adjust your search query or reset the status filters to view reservations."
            onReset={() => {
              setSearchQuery('');
              setStatusFilter('All');
              setPaymentFilter('All');
            }}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-500 uppercase tracking-wider text-[10px] border-b border-slate-200">
                <tr>
                  <th className="py-3 px-4 font-semibold">Booking ID</th>
                  <th className="py-3 px-4 font-semibold">Customer</th>
                  <th className="py-3 px-4 font-semibold">Package Tour</th>
                  <th className="py-3 px-4 font-semibold">Branch</th>
                  <th className="py-3 px-4 font-semibold">Travel Date</th>
                  <th className="py-3 px-4 font-semibold">Pax</th>
                  <th className="py-3 px-4 font-semibold">Total Amount</th>
                  <th className="py-3 px-4 font-semibold">Payment</th>
                  <th className="py-3 px-4 font-semibold">Status</th>
                  <th className="py-3 px-4 font-semibold text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredBookings.map((b) => (
                  <tr key={b.id} className="hover:bg-slate-50/80 transition-colors">
                    <td className="py-3.5 px-4 font-mono font-bold text-slate-800">{b.id}</td>
                    <td className="py-3.5 px-4">
                      <span className="font-bold text-slate-900 block">{b.customerName}</span>
                      <span className="text-[11px] text-slate-400 block">{b.customerPhone}</span>
                    </td>
                    <td className="py-3.5 px-4 font-medium text-slate-700 truncate max-w-[200px]">
                      {b.packageName}
                    </td>
                    <td className="py-3.5 px-4 text-slate-600">{b.branchName}</td>
                    <td className="py-3.5 px-4 text-slate-600">{b.travelDate}</td>
                    <td className="py-3.5 px-4 text-slate-700 font-semibold">{b.pax} pax</td>
                    <td className="py-3.5 px-4 font-bold text-slate-900">{formatCurrency(b.totalAmount)}</td>
                    <td className="py-3.5 px-4">
                      <Badge
                        variant={b.paymentStatus === 'Paid' ? 'success' : b.paymentStatus === 'Partial' ? 'warning' : 'danger'}
                        size="sm"
                      >
                        {b.paymentStatus}
                      </Badge>
                    </td>
                    <td className="py-3.5 px-4">
                      <Badge
                        variant={
                          b.bookingStatus === 'Confirmed'
                            ? 'success'
                            : b.bookingStatus === 'Completed'
                            ? 'primary'
                            : b.bookingStatus === 'Pending'
                            ? 'warning'
                            : 'danger'
                        }
                        size="sm"
                        dot
                      >
                        {b.bookingStatus}
                      </Badge>
                    </td>
                    <td className="py-3.5 px-4 text-right">
                      <div className="flex items-center justify-end gap-1">
                        <button
                          onClick={() => handleOpenView(b)}
                          className="p-1.5 text-slate-500 hover:text-teal-600 hover:bg-slate-100 rounded-lg"
                          title="View Manifest & AI Messages"
                        >
                          <Eye className="w-4 h-4" />
                        </button>

                        {b.bookingStatus === 'Pending' && (
                          <button
                            onClick={() => handleConfirmStatus(b.id)}
                            className="p-1.5 text-emerald-600 hover:bg-emerald-50 rounded-lg"
                            title="Confirm Booking"
                          >
                            <Check className="w-4 h-4" />
                          </button>
                        )}

                        {b.bookingStatus !== 'Cancelled' && (
                          <button
                            onClick={() => handlePromptCancel(b)}
                            className="p-1.5 text-slate-400 hover:text-rose-600 hover:bg-rose-50 rounded-lg"
                            title="Cancel Booking"
                          >
                            <X className="w-4 h-4" />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Create New Booking Modal */}
      <Modal
        isOpen={isAddOpen}
        onClose={() => setIsAddOpen(false)}
        title="Create New Booking"
        subtitle="Link a registered customer, choose a tour package, and optionally validate an active discount offer."
        footer={
          <>
            <Button variant="secondary" size="sm" onClick={() => setIsAddOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" onClick={handleSaveAdd}>
              {formData.status === 'Confirmed' ? 'Create & Confirm Booking' : 'Save Pending Booking'}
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

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Registered Customer *</label>
              <select
                value={formData.customerId}
                onChange={(e) => handleCustomerSelect(e.target.value)}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-teal-500"
              >
                {customersList.length === 0 ? (
                  <option value="1">Customer #1: Default Traveler</option>
                ) : (
                  customersList.map((c) => (
                    <option key={c.customer_id} value={String(c.customer_id)}>
                      #{c.customer_id} — {c.full_name} ({c.branch_name || c.city || 'Branch'})
                    </option>
                  ))
                )}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Initial Status</label>
              <select
                value={formData.status}
                onChange={(e) => setFormData({ ...formData, status: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-teal-500"
              >
                <option value="Pending">Pending (Confirm later)</option>
                <option value="Confirmed">Confirmed (Dispatch thank-you immediately)</option>
              </select>
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Select Tour Package *</label>
            <select
              value={formData.packageName}
              onChange={(e) => handlePackageChange(e.target.value)}
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-teal-500"
            >
              {ALL_PACKAGES.map((pkg) => (
                <option key={pkg.id + pkg.name} value={pkg.name}>
                  {pkg.name} ({pkg.destination}) - {formatCurrency(pkg.price)}
                </option>
              ))}
            </select>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Travel Date *</label>
              <input
                type="date"
                required
                value={formData.travelDate}
                onChange={(e) => setFormData({ ...formData, travelDate: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
              <div className="flex gap-1.5 mt-1">
                <button
                  type="button"
                  onClick={() => setFormData({ ...formData, travelDate: getFutureDateStr(10) })}
                  className="text-[10px] px-1.5 py-0.5 rounded bg-teal-50 text-teal-700 border border-teal-200 hover:bg-teal-100"
                >
                  +10 Days
                </button>
                <button
                  type="button"
                  onClick={() => setFormData({ ...formData, travelDate: getFutureDateStr(3) })}
                  className="text-[10px] px-1.5 py-0.5 rounded bg-amber-50 text-amber-700 border border-amber-200 hover:bg-amber-100"
                >
                  +3 Days
                </button>
              </div>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Passengers (Pax)</label>
              <input
                type="number"
                min="1"
                max="20"
                value={formData.pax}
                onChange={(e) => setFormData({ ...formData, pax: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Base Amount (₹)</label>
              <input
                type="number"
                value={formData.totalAmount}
                onChange={(e) => {
                  setOfferPreview(null);
                  setFormData({ ...formData, totalAmount: e.target.value });
                }}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
          </div>

          {/* Optional Offer Application */}
          {activeOffers.length > 0 && (
            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 space-y-2">
              <label className="flex items-center gap-1.5 text-xs font-semibold text-slate-700">
                <Tag className="w-3.5 h-3.5 text-teal-600" />
                Apply Promotional Offer (Optional)
              </label>
              <select
                value={selectedOfferId}
                onChange={(e) => handleValidateOfferForBooking(e.target.value)}
                className="w-full px-3 py-2 bg-white border border-slate-200 rounded-xl text-xs"
              >
                <option value="">No promotional offer applied</option>
                {activeOffers.map((off) => (
                  <option key={off.offer_id} value={off.offer_id}>
                    {off.title} (
                    {off.discount_type === 'PERCENTAGE'
                      ? `${off.discount_value}% OFF`
                      : `₹${off.discount_value} OFF`}
                    )
                  </option>
                ))}
              </select>
              {validatingOffer && <p className="text-[11px] text-slate-500">Validating offer...</p>}
              {offerPreview && (
                <div
                  className={`text-xs p-2 rounded-lg border ${
                    offerPreview.valid
                      ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                      : 'bg-rose-50 border-rose-200 text-rose-700'
                  }`}
                >
                  {offerPreview.valid
                    ? `Applied: -${formatCurrency(offerPreview.calculatedDiscount)} | Final Payable: ${formatCurrency(offerPreview.finalAmount)}`
                    : offerPreview.reason}
                </div>
              )}
            </div>
          )}

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Special Requests & Inclusions</label>
            <textarea
              rows={2}
              value={formData.specialRequests}
              onChange={(e) => setFormData({ ...formData, specialRequests: e.target.value })}
              placeholder="Dietary preferences, hotel room requests, or airport transfer details..."
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
            />
          </div>
        </form>
      </Modal>

      {/* Booking Details Drawer */}
      <Drawer
        isOpen={isDrawerOpen}
        onClose={() => setIsDrawerOpen(false)}
        title={`Booking ${selectedBooking?.id}`}
        subtitle={`${selectedBooking?.customerName} • ${selectedBooking?.packageName}`}
      >
        {selectedBooking && (
          <div className="space-y-6 text-xs sm:text-sm">
            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 flex items-center justify-between gap-2">
              <div>
                <span className="text-xs text-slate-500 block">Total Fare</span>
                <span className="text-xl font-bold text-slate-900">{formatCurrency(selectedBooking.totalAmount)}</span>
              </div>
              <div className="flex items-center gap-2">
                {selectedBooking.bookingStatus === 'Pending' && (
                  <Button
                    variant="primary"
                    size="sm"
                    icon={Check}
                    onClick={() => handleConfirmStatus(selectedBooking.id)}
                  >
                    Confirm Booking
                  </Button>
                )}
                <Badge variant={selectedBooking.bookingStatus === 'Confirmed' ? 'success' : 'warning'} size="md">
                  {selectedBooking.bookingStatus}
                </Badge>
              </div>
            </div>

            <div className="space-y-2.5">
              <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700">Passenger & Booking Info</h4>
              <div className="p-3.5 rounded-xl border border-slate-100 bg-white space-y-2">
                <div className="flex justify-between">
                  <span className="text-slate-500">Customer Name:</span>
                  <span className="font-semibold text-slate-800">{selectedBooking.customerName}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Number of Passengers:</span>
                  <span className="font-semibold text-slate-800">{selectedBooking.pax} Adults</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Scheduled Travel Date:</span>
                  <span className="font-medium text-teal-600">{selectedBooking.travelDate}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Originating Branch:</span>
                  <span className="text-slate-800">{selectedBooking.branchName}</span>
                </div>
              </div>
            </div>

            {/* AI Engagement & Travel Reminder Generator (Preview Only) */}
            <div className="p-4 rounded-xl border border-teal-200 bg-teal-50/40 space-y-3">
              <div className="flex items-center justify-between">
                <h4 className="text-xs font-bold uppercase tracking-wider text-teal-900 flex items-center gap-1.5">
                  <Sparkles className="w-4 h-4 text-teal-600" />
                  Customer Engagement AI Drafts
                </h4>
                <Badge variant="primary" size="sm">Preview Only</Badge>
              </div>
              <p className="text-[11px] text-slate-600">
                Generate personalized thank-you notes or upcoming travel reminders for staff review (no external Email/SMS/WhatsApp sent).
              </p>
              <div className="flex flex-wrap gap-2">
                <Button
                  variant="primary"
                  size="sm"
                  icon={Send}
                  onClick={handleGenerateThankYou}
                  disabled={draftLoading}
                >
                  Thank-You Draft
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  icon={Bell}
                  onClick={() => handleGenerateReminder('DESTINATION_10D')}
                  disabled={draftLoading}
                >
                  10-Day Reminder
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  icon={Clock}
                  onClick={() => handleGenerateReminder('PRE_DEPARTURE_3D')}
                  disabled={draftLoading}
                >
                  3-Day Reminder
                </Button>
              </div>

              {draftLoading && (
                <div className="flex items-center gap-2 text-xs text-teal-700 py-2">
                  <Loader2 className="w-4 h-4 animate-spin" />
                  <span>Generating personalized draft...</span>
                </div>
              )}

              {draftError && (
                <div className="p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-rose-700 text-xs">
                  {draftError}
                </div>
              )}

              {draftResult && !draftLoading && (
                <div className="p-3.5 rounded-xl bg-white border border-slate-200 space-y-3 text-xs">
                  <div className="flex items-center justify-between border-b border-slate-100 pb-2">
                    <span className="font-bold text-slate-800 flex items-center gap-1.5">
                      <MessageSquare className="w-3.5 h-3.5 text-teal-600" />
                      {draftResult.kind === 'THANK_YOU'
                        ? 'Thank-You Message Draft'
                        : draftResult.kind === 'DESTINATION_10D'
                        ? '10-Day Destination Reminder Draft'
                        : '3-Day Pre-Departure Reminder Draft'}
                    </span>
                    <div className="flex gap-1">
                      {['EMAIL', 'SMS', 'WHATSAPP'].map((ch) => (
                        <button
                          key={ch}
                          type="button"
                          onClick={() => setDraftChannel(ch)}
                          className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                            draftChannel === ch
                              ? 'bg-teal-600 text-white'
                              : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                          }`}
                        >
                          {ch}
                        </button>
                      ))}
                    </div>
                  </div>

                  {draftChannel === 'EMAIL' && (
                    <div className="space-y-1.5">
                      <div className="font-semibold text-slate-700">
                        Subject: {draftResult.data.email_subject}
                      </div>
                      <pre className="whitespace-pre-wrap font-sans text-slate-600 bg-slate-50 p-2.5 rounded-lg border border-slate-100 leading-relaxed">
                        {draftResult.data.email_body}
                      </pre>
                    </div>
                  )}
                  {draftChannel === 'SMS' && (
                    <div className="text-slate-700 bg-slate-50 p-2.5 rounded-lg border border-slate-100">
                      {draftResult.data.sms_body}
                    </div>
                  )}
                  {draftChannel === 'WHATSAPP' && (
                    <pre className="whitespace-pre-wrap font-sans text-slate-700 bg-slate-50 p-2.5 rounded-lg border border-slate-100 leading-relaxed">
                      {draftResult.data.whatsapp_body}
                    </pre>
                  )}

                  <div className="text-[10px] text-amber-700 bg-amber-50 border border-amber-200 px-2.5 py-1.5 rounded-lg">
                    {draftResult.data.disclaimer}
                  </div>
                </div>
              )}
            </div>

            {selectedBooking.specialRequests && (
              <div>
                <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 mb-1.5">Special Requests</h4>
                <p className="p-3 rounded-xl bg-slate-50 border border-slate-100 text-slate-600 leading-relaxed text-xs">
                  {selectedBooking.specialRequests}
                </p>
              </div>
            )}
          </div>
        )}
      </Drawer>

      {/* Confirm Cancellation Dialog */}
      <ConfirmDialog
        isOpen={isConfirmCancelOpen}
        onClose={() => setIsConfirmCancelOpen(false)}
        onConfirm={handleConfirmCancel}
        title="Confirm Booking Cancellation"
        message={`Are you sure you want to cancel booking ${bookingToCancel?.id} for ${bookingToCancel?.customerName}? This will notify the customer and trigger the refund SLA workflow.`}
        confirmVariant="danger"
        confirmText="Cancel Reservation"
      />
    </div>
  );
};
