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
  CreditCard,
  User,
  Calendar,
  IndianRupee,
  MapPin,
  Download,
  Trash2,
  Tag,
  Sparkles,
  Send,
  Bell,
  Loader2,
  MessageSquare,
  RotateCcw,
  Printer
} from 'lucide-react';
import { PageHeader } from '../../components/common/PageHeader';
import { MetricCard } from '../../components/common/MetricCard';
import { Badge } from '../../components/common/Badge';
import { Button } from '../../components/common/Button';
import { Modal } from '../../components/common/Modal';
import { Drawer } from '../../components/common/Drawer';
import { ConfirmDialog } from '../../components/common/ConfirmDialog';
import { EmptyState } from '../../components/common/EmptyState';
import { formatCurrency, formatNumber } from '../../utils/formatters';
import {
  bookingsApi,
  packagesApi,
  customerApi,
  offersApi,
  customerMarketingAgentApi
} from '../../api/customerMarketingApi';
import { printPdfReport } from '../../utils/pdfReport';

const getDefaultTravelDate = () => {
  const date = new Date();
  date.setDate(date.getDate() + 5);
  return date.toISOString().slice(0, 10);
};

const getFutureDateStr = (days) => {
  const date = new Date();
  date.setDate(date.getDate() + (Number(days) || 0));
  return date.toISOString().slice(0, 10);
};

const getAvailableSeats = (pkg) => {
  const seats = Number(pkg?.availableSlots ?? pkg?.available_slots ?? 0);
  return Number.isFinite(seats) ? Math.max(0, seats) : 0;
};

export const BookingsManagement = () => {
  const { user, role, selectedBranch } = useAuth();
  const canDeleteBookings = [ROLES.SUPER_ADMIN, ROLES.FRANCHISE_OWNER, ROLES.BRANCH_MANAGER].includes(role);

  // If Franchise Owner or Manager, data is scoped strictly to user's assigned branch
  const userBranch = role === ROLES.FRANCHISE_MANAGER
    ? (user?.branchName || 'Mumbai')
    : role === ROLES.FRANCHISE_OWNER
    ? 'All Branches'
    : selectedBranch;

  const [bookings, setBookings] = useState([]);
  const [packages, setPackages] = useState([]);
  const [customers, setCustomers] = useState([]);
  const [error, setError] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('All');
  const [paymentFilter, setPaymentFilter] = useState('All');
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [checkingSeatAvailability, setCheckingSeatAvailability] = useState(false);

  // Modals & Drawers
  const [isAddOpen, setIsAddOpen] = useState(false);
  const [isDrawerOpen, setIsDrawerOpen] = useState(false);
  const [isConfirmCancelOpen, setIsConfirmCancelOpen] = useState(false);
  const [isDeleteConfirmOpen, setIsDeleteConfirmOpen] = useState(false);
  const [isEditOpen, setIsEditOpen] = useState(false);

  const [selectedBooking, setSelectedBooking] = useState(null);
  const [bookingToCancel, setBookingToCancel] = useState(null);
  const [bookingToDelete, setBookingToDelete] = useState(null);
  const [deletingBooking, setDeletingBooking] = useState(false);
  const [bookingToRefund, setBookingToRefund] = useState(null);
  const [isRefundConfirmOpen, setIsRefundConfirmOpen] = useState(false);
  const [refunding, setRefunding] = useState(false);
  const [editForm, setEditForm] = useState(null);

  // Create Booking Form State
  const [formError, setFormError] = useState('');
  const [activeOffers, setActiveOffers] = useState([]);
  const [selectedOfferId, setSelectedOfferId] = useState('');
  const [offerPreview, setOfferPreview] = useState(null);
  const [validatingOffer, setValidatingOffer] = useState(false);
  const [formData, setFormData] = useState({
    customerId: '',
    customerName: '',
    customerEmail: '',
    customerPhone: '',
    packageId: '',
    packageName: '',
    branchName: userBranch === 'All Branches' ? 'Mumbai' : userBranch,
    travelDate: getDefaultTravelDate(),
    pax: 2,
    totalAmount: 0,
    status: 'Pending',
    specialRequests: ''
  });

  // AI Draft Generator State (in Drawer)
  const [draftLoading, setDraftLoading] = useState(false);
  const [draftError, setDraftError] = useState('');
  const [draftResult, setDraftResult] = useState(null);
  const [draftChannel, setDraftChannel] = useState('EMAIL');

  const normalizeBooking = (b) => ({
    id: b.booking_reference || `BK-${b.booking_id}`,
    backendId: b.booking_id,
    customerName: b.customer_name || 'Valued Customer',
    customerId: b.customer_id,
    customerEmail: b.customer_email || b.customerEmail || '',
    customerPhone: b.customer_phone || b.customerPhone || '',
    packageName: b.package_name,
    branchName: b.branch_name || (b.branch_id === 2 ? 'Pune' : 'Mumbai'),
    branchId: b.branch_id || 1,
    franchiseId: b.franchise_id || 1,
    travelDate: b.travel_date || getFutureDateStr(10),
    bookingDate: b.created_at ? b.created_at.slice(0, 10) : 'Today',
    pax: b.pax || 2,
    totalAmount: b.amount || 35000,
    paymentStatus: b.payment_status || b.paymentStatus || 'Pending',
    bookingStatus: b.status || 'Confirmed',
    assignedStaffName: b.assigned_staff_name || 'Travel Consultant',
    assignedStaffId: b.assigned_staff_id,
    specialRequests: b.special_requests || b.specialRequests || '',
    refundAmount: b.refund_amount ?? null,
    refundStatus: b.refund_status || null,
    refundReference: b.refund_reference || null,
    refundedAt: b.refunded_at || null
  });

  const loadBookings = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await bookingsApi.getBookings();
      setBookings((res.bookings || []).map(normalizeBooking));
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to load bookings.');
    } finally {
      setLoading(false);
    }
  };

  const refreshPackages = async () => {
    const packageRes = await packagesApi.getPackages();
    const latestPackages = packageRes.packages || [];
    setPackages(latestPackages);
    return latestPackages;
  };

  const loadBookingDependencies = async () => {
    try {
      const [, customerRes, offersRes] = await Promise.all([
        refreshPackages(),
        customerApi.getCustomers(),
        offersApi.getActiveOffers()
      ]);
      setCustomers(customerRes.customers || []);
      setActiveOffers(offersRes?.active_offers || offersRes?.offers || []);
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to load packages or customers.');
    }
  };

  useEffect(() => {
    loadBookings();
    loadBookingDependencies();
  }, [userBranch]);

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
  const selectedPackage = packages.find((pkg) => String(pkg.package_id || pkg.id) === String(formData.packageId));

  // Actions
  const handleOpenAdd = async () => {
    setError('');
    setCheckingSeatAvailability(true);
    try {
      const latestPackages = await refreshPackages();
      const firstBookablePackage = latestPackages.find(
        (pkg) => pkg.status === 'Active' && getAvailableSeats(pkg) > 0
      );
      setFormData({
        customerId: '',
        customerName: '',
        customerEmail: '',
        customerPhone: '',
        packageId: firstBookablePackage?.package_id || '',
        packageName: firstBookablePackage?.name || '',
        branchName: userBranch === 'All Branches' ? 'Mumbai' : userBranch,
        travelDate: getDefaultTravelDate(),
        pax: firstBookablePackage ? Math.min(2, getAvailableSeats(firstBookablePackage)) : 1,
        totalAmount: 37000,
        specialRequests: ''
      });
      setIsAddOpen(true);
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to refresh package seat availability.');
    } finally {
      setCheckingSeatAvailability(false);
    }
  };

  const handleCustomerSelect = (custIdStr) => {
    const found = customers.find((c) => String(c.customer_id) === String(custIdStr));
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
    const found = packages.find((p) => p.name === pkgName);
    setOfferPreview(null);
    setSelectedOfferId('');
    setFormData((prev) => ({
      ...prev,
      packageName: pkgName,
      totalAmount: found ? (found.price ?? found.base_price) : prev.totalAmount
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
    if (!formData.customerId) {
      setError('Select an existing customer.');
      return;
    }
    if (!formData.packageId) {
      setError('Select an active package with available slots.');
      return;
    }
    const pax = Number(formData.pax);
    if (!selectedPackage || !Number.isInteger(pax) || pax < 1 || pax > getAvailableSeats(selectedPackage)) {
      setError(`Choose between 1 and ${getAvailableSeats(selectedPackage)} available seats for this package.`);
      return;
    }
    setError('');
    setSubmitting(true);

    try {
      const travelDateFormatted = formData.travelDate && formData.travelDate.includes('-')
        ? formData.travelDate
        : getFutureDateStr(10);

      const payload = {
        customerId: Number(formData.customerId),
        customerName: formData.customerName,
        packageId: formData.packageId,
        packageName: formData.packageName,
        travelDate: travelDateFormatted,
        pax,
        branchId: user?.branchId || customers.find((c) => String(c.customer_id) === formData.customerId)?.branch_id || 1,
        status: 'Confirmed',
        paymentStatus: 'Pending',
        specialRequests: formData.specialRequests
      };

      const created = await bookingsApi.createBooking(payload);
      setBookings((current) => [normalizeBooking(created), ...current.filter((booking) => booking.backendId !== created.booking_id)]);
      await loadBookings();
      setIsAddOpen(false);
      try {
        await refreshPackages();
      } catch {
        setError('Booking was created, but the latest seat availability could not be refreshed.');
      }
      setIsAddOpen(false);
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to create the booking.');
      if (err.response?.status === 409) {
        try {
          await refreshPackages();
        } catch {
          setError(`${err.response?.data?.detail || 'Seat availability changed.'} Could not refresh the package counts.`);
        }
      }
    } finally {
      setSubmitting(false);
    }
  };

  const handleOpenView = (b) => {
    setSelectedBooking(b);
    setDraftResult(null);
    setDraftError('');
    setDraftChannel('EMAIL');
    setIsDrawerOpen(true);
  };

  const handleOpenViewDetails = async (b) => {
    if (!b.backendId) {
      handleOpenView(b);
      return;
    }
    setError('');
    try {
      const detail = await bookingsApi.getBooking(b.backendId);
      setSelectedBooking(normalizeBooking(detail));
      setIsDrawerOpen(true);
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to load booking details.');
    }
  };

  const handleConfirmStatus = async (bookingId) => {
    const target = bookings.find((b) => b.id === bookingId);
    if (!target?.backendId) return;
    setError('');
    try {
      await bookingsApi.updateBooking(target.backendId, { status: 'Confirmed' });
      await loadBookings();
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to confirm the booking.');
    }
  };

  const handlePromptCancel = (b) => {
    setBookingToCancel(b);
    setIsConfirmCancelOpen(true);
  };

  const handleConfirmCancel = async () => {
    if (!bookingToCancel) return;
    setError('');
    try {
      if (bookingToCancel.backendId) {
        await bookingsApi.updateBooking(bookingToCancel.backendId, { status: 'Cancelled' });
      }
      await loadBookings();
      setIsConfirmCancelOpen(false);
      setBookingToCancel(null);
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to cancel the booking.');
    }
  };

  const handleConfirmRefund = async () => {
    if (!bookingToRefund?.backendId) return;
    setError('');
    setRefunding(true);
    try {
      await bookingsApi.refundBooking(bookingToRefund.backendId, {});
      await loadBookings();
      if (selectedBooking?.backendId === bookingToRefund.backendId) {
        const detail = await bookingsApi.getBooking(bookingToRefund.backendId);
        setSelectedBooking(normalizeBooking(detail));
      }
      setIsRefundConfirmOpen(false);
      setBookingToRefund(null);
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to process the refund.');
    } finally {
      setRefunding(false);
    }
  };

  const handleDeleteBooking = async () => {
    if (!bookingToDelete?.backendId) return;
    setError('');
    setDeletingBooking(true);
    try {
      await bookingsApi.deleteBooking(bookingToDelete.backendId);
      if (selectedBooking?.backendId === bookingToDelete.backendId) {
        setSelectedBooking(null);
        setIsDrawerOpen(false);
      }
      setIsDeleteConfirmOpen(false);
      setBookingToDelete(null);
      await loadBookings();
      try {
        await refreshPackages();
      } catch {
        setError('Booking was deleted, but package availability could not be refreshed.');
      }
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to delete the booking.');
    } finally {
      setDeletingBooking(false);
    }
  };

  const handleUpdatePaymentStatus = async (paymentStatus) => {
    if (!selectedBooking?.backendId) return;
    setError('');
    try {
      await bookingsApi.updateBooking(selectedBooking.backendId, { paymentStatus });
      await loadBookings();
      const detail = await bookingsApi.getBooking(selectedBooking.backendId);
      setSelectedBooking(normalizeBooking(detail));
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to update payment status.');
    }
  };

  const handleOpenEdit = (booking) => {
    setEditForm({
      customerName: booking.customerName,
      packageId: packages.find((pkg) => pkg.name === booking.packageName)?.package_id || '',
      packageName: booking.packageName,
      travelDate: booking.travelDate,
      pax: booking.pax,
      specialRequests: booking.specialRequests || ''
    });
    setSelectedBooking(booking);
    setIsEditOpen(true);
  };

  const handleSaveEdit = async (event) => {
    event.preventDefault();
    if (!selectedBooking?.backendId || !editForm) return;
    setError('');
    setSubmitting(true);
    try {
      await bookingsApi.updateBooking(selectedBooking.backendId, {
        customerName: editForm.customerName,
        packageId: editForm.packageId,
        packageName: editForm.packageName,
        travelDate: editForm.travelDate,
        pax: Number(editForm.pax),
        specialRequests: editForm.specialRequests
      });
      await loadBookings();
      const detail = await bookingsApi.getBooking(selectedBooking.backendId);
      setSelectedBooking(normalizeBooking(detail));
      setIsEditOpen(false);
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to update the booking.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleComplete = async (booking) => {
    if (!booking?.backendId) return;
    setError('');
    try {
      await bookingsApi.updateBooking(booking.backendId, { status: 'Completed' });
      await loadBookings();
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to complete the booking.');
    }
  };

  const handleExport = () => {
    const header = ['Booking ID', 'Customer', 'Phone', 'Package', 'Branch', 'Travel Date', 'Pax', 'Amount', 'Payment', 'Status'];
    const rows = filteredBookings.map((b) => [
      b.id, b.customerName, b.customerPhone, b.packageName, b.branchName,
      b.travelDate, b.pax, b.totalAmount, b.paymentStatus, b.bookingStatus
    ]);
    const csv = [header, ...rows]
      .map((row) => row.map((value) => `"${String(value ?? '').replace(/"/g, '""')}"`).join(','))
      .join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `travelspere-bookings-${new Date().toISOString().slice(0, 10)}.csv`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  };

  const handlePrintReport = () => {
    printPdfReport({
      title: 'Bookings Management',
      subtitle: `Filtered reservations · Status: ${statusFilter} · Payment: ${paymentFilter} · Search: ${searchQuery.trim() || 'None'}`,
      kpis: [
        { label: 'Total Bookings', value: filteredBookings.length },
        { label: 'Confirmed', value: filteredBookings.filter((booking) => booking.bookingStatus === 'Confirmed').length },
        { label: 'Pending Verification', value: filteredBookings.filter((booking) => booking.bookingStatus === 'Pending').length },
        { label: 'Cancelled', value: filteredBookings.filter((booking) => booking.bookingStatus === 'Cancelled').length }
      ],
      columns: [
        { label: 'Booking ID', key: 'id', width: '13%', bold: true },
        {
          label: 'Customer',
          key: 'customerName',
          width: '18%',
          render: (row) => [row.customerName, row.customerPhone].filter(Boolean).join(' · ')
        },
        { label: 'Tour Package', key: 'packageName', width: '24%' },
        { label: 'Branch', key: 'branchName', width: '11%' },
        { label: 'Travel Date', key: 'travelDate', width: '10%' },
        { label: 'Amount', key: 'totalAmount', width: '11%', render: (row) => formatCurrency(row.totalAmount) },
        {
          label: 'Status & Payment',
          width: '13%',
          render: (row) => `${row.bookingStatus} · ${row.paymentStatus}`
        }
      ],
      rows: filteredBookings,
      landscape: true,
      emptyMessage: 'No bookings match the selected filters.'
    });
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
      <div data-tour-id="tour-bookings-header">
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
          <div className="flex gap-2">
            <Button variant="secondary" size="md" icon={Download} onClick={handleExport} disabled={filteredBookings.length === 0}>
              Export CSV
            </Button>
            <Button variant="secondary" size="md" icon={Printer} onClick={handlePrintReport}>
              Print / Save PDF
            </Button>
            <Button variant="primary" size="md" icon={Plus} onClick={handleOpenAdd} disabled={checkingSeatAvailability}>
              {checkingSeatAvailability ? 'Checking seats...' : 'Create New Booking'}
            </Button>
          </div>
        }
      />
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {error}
        </div>
      )}
      {loading && (
        <div className="rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-500">
          Loading bookings...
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
          subtext="Cancellations tracked for refunds"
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
              <option value="Partially Paid">Partial</option>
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
          <div data-tour-id="tour-bookings-table" className="overflow-x-auto">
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
                        variant={b.paymentStatus === 'Paid' ? 'success' : b.paymentStatus === 'Partially Paid' || b.paymentStatus === 'Partial' ? 'warning' : b.paymentStatus === 'Refunded' ? 'primary' : 'danger'}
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
                          onClick={() => handleOpenViewDetails(b)}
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

                        {b.bookingStatus !== 'Cancelled' && b.bookingStatus !== 'Completed' && (
                          <button
                            onClick={() => handleOpenEdit(b)}
                            className="p-1.5 text-slate-500 hover:text-teal-600 hover:bg-teal-50 rounded-lg"
                            title="Edit Booking"
                          >
                            <Calendar className="w-4 h-4" />
                          </button>
                        )}

                        {b.bookingStatus === 'Confirmed' && (
                          <button
                            onClick={() => handleComplete(b)}
                            className="p-1.5 text-slate-500 hover:text-blue-600 hover:bg-blue-50 rounded-lg"
                            title="Mark Completed"
                          >
                            <CheckCircle2 className="w-4 h-4" />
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
                        {b.bookingStatus === 'Cancelled' && b.paymentStatus !== 'Refunded' && canDeleteBookings && (
                          <button
                            onClick={() => { setBookingToRefund(b); setIsRefundConfirmOpen(true); }}
                            className="p-1.5 text-slate-500 hover:text-amber-600 hover:bg-amber-50 rounded-lg"
                            title="Process Refund"
                          >
                            <RotateCcw className="w-4 h-4" />
                          </button>
                        )}
                        {canDeleteBookings && b.bookingStatus === 'Pending' && (
                          <button
                            onClick={() => { setBookingToDelete(b); setIsDeleteConfirmOpen(true); }}
                            className="p-1.5 text-slate-500 hover:text-rose-600 hover:bg-rose-50 rounded-lg"
                            title="Delete Pending Booking"
                            aria-label={`Delete booking ${b.id}`}
                          >
                            <Trash2 className="w-4 h-4" />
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
            <Button variant="primary" size="sm" type="submit" form="create-booking-form" loading={submitting} disabled={loading || packages.length === 0 || customers.length === 0}>
              Confirm Booking
            </Button>
          </>
        }
      >
        <form id="create-booking-form" onSubmit={handleSaveAdd} className="space-y-4 text-xs sm:text-sm">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Customer Full Name *</label>
              <select
                required
                value={formData.customerId}
                onChange={(e) => {
                  const customer = customers.find((c) => String(c.customer_id) === e.target.value);
                  setFormData({
                    ...formData,
                    customerId: e.target.value,
                    customerName: customer?.full_name || '',
                    customerEmail: customer?.email || '',
                    customerPhone: customer?.phone || ''
                  });
                }}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-teal-500"
              >
                <option value="">Select customer</option>
                {customers.map((customer) => (
                  <option key={customer.customer_id} value={customer.customer_id}>
                    {customer.full_name}
                  </option>
                ))}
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
              required
              value={formData.packageId}
              onChange={(e) => {
                const pkg = packages.find((item) => String(item.package_id || item.id) === e.target.value);
                setFormData({
                  ...formData,
                  packageId: e.target.value,
                  packageName: pkg?.name || '',
                  pax: pkg ? Math.min(Number(formData.pax) || 1, Math.max(1, getAvailableSeats(pkg))) : 1
                });
              }}
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-teal-500"
            >
              <option value="">Select package</option>
              {packages.map((pkg) => (
                <option key={pkg.package_id || pkg.id} value={pkg.package_id || pkg.id} disabled={pkg.status !== 'Active' || Number(pkg.availableSlots ?? pkg.available_slots ?? 0) <= 0}>
                  {pkg.name} ({pkg.destination || pkg.destinations}) - {formatCurrency(pkg.price ?? pkg.base_price)} • {pkg.availableSlots ?? pkg.available_slots ?? 0} left
                </option>
              ))}
            </select>
            {selectedPackage && (
              <p className="mt-1.5 text-xs text-slate-500" role="status">
                {getAvailableSeats(selectedPackage) > 0
                  ? `${getAvailableSeats(selectedPackage)} seats currently available. Passenger count is limited to this amount.`
                  : 'No seats are currently available for this package.'}
              </p>
            )}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Travel Date *</label>
              <input
                type="date"
                min={new Date().toISOString().slice(0, 10)}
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
                max={selectedPackage ? getAvailableSeats(selectedPackage) : 0}
                disabled={!selectedPackage || getAvailableSeats(selectedPackage) === 0}
                value={formData.pax}
                onChange={(e) => {
                  const requestedPax = Math.max(1, Number(e.target.value) || 1);
                  setFormData({
                    ...formData,
                    pax: Math.min(requestedPax, getAvailableSeats(selectedPackage))
                  });
                }}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Base Amount (₹)</label>
              <input
                type="number"
                min="0"
                readOnly
                value={Number(selectedPackage?.price ?? selectedPackage?.base_price ?? 0) * Number(formData.pax || 0)}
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

      <Modal
        isOpen={isEditOpen}
        onClose={() => setIsEditOpen(false)}
        title={`Edit Booking ${selectedBooking?.id || ''}`}
        subtitle="Update reservation details. Package changes are validated against live seat availability."
        footer={
          <>
            <Button variant="secondary" size="sm" onClick={() => setIsEditOpen(false)}>Cancel</Button>
            <Button variant="primary" size="sm" type="submit" form="edit-booking-form" loading={submitting}>Save Changes</Button>
          </>
        }
      >
        {editForm && (
          <form id="edit-booking-form" onSubmit={handleSaveEdit} className="space-y-4 text-xs sm:text-sm">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Customer Name</label>
              <input required value={editForm.customerName} onChange={(e) => setEditForm({ ...editForm, customerName: e.target.value })} className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Tour Package</label>
              <select required value={editForm.packageId} onChange={(e) => {
                const pkg = packages.find((item) => String(item.package_id || item.id) === e.target.value);
                setEditForm({
                  ...editForm,
                  packageId: e.target.value,
                  packageName: pkg?.name || '',
                  pax: pkg ? Math.min(Number(editForm.pax) || 1, getAvailableSeats(pkg)) : 1
                });
              }} className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl">
                {packages.map((pkg) => (
                  <option key={pkg.package_id || pkg.id} value={pkg.package_id || pkg.id} disabled={pkg.status !== 'Active'}>
                    {pkg.name} • {getAvailableSeats(pkg)} seats
                  </option>
                ))}
              </select>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Travel Date</label>
                <input required type="date" min={new Date().toISOString().slice(0, 10)} value={editForm.travelDate} onChange={(e) => setEditForm({ ...editForm, travelDate: e.target.value })} className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl" />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Passengers</label>
                <input required type="number" min="1" value={editForm.pax} onChange={(e) => setEditForm({ ...editForm, pax: Number(e.target.value) })} className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl" />
              </div>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Special Requests</label>
              <textarea rows={3} value={editForm.specialRequests} onChange={(e) => setEditForm({ ...editForm, specialRequests: e.target.value })} className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl" />
            </div>
          </form>
        )}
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
                  <span className="text-slate-500">Booking Reference:</span>
                  <span className="font-semibold text-slate-800">{selectedBooking.id}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Database ID:</span>
                  <span className="font-semibold text-slate-800">{selectedBooking.backendId}</span>
                </div>
                <div className="flex items-center justify-between gap-3">
                  <span className="text-slate-500">Payment Status:</span>
                  {selectedBooking.paymentStatus === 'Refunded' ? (
                    <Badge variant="primary" size="sm">Refunded</Badge>
                  ) : (
                    <select
                      value={selectedBooking.paymentStatus}
                      onChange={(e) => handleUpdatePaymentStatus(e.target.value)}
                      className="text-xs bg-slate-50 border border-slate-200 rounded-lg px-2 py-1"
                    >
                      <option>Pending</option>
                      <option>Paid</option>
                      <option>Partially Paid</option>
                    </select>
                  )}
                </div>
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

            {/* Cancellation & Refund Tracking */}
            {(selectedBooking.refundStatus || selectedBooking.paymentStatus === 'Refunded') && (
              <div className="p-4 rounded-xl border border-amber-200 bg-amber-50/60 space-y-2">
                <h4 className="text-xs font-bold uppercase tracking-wider text-amber-900">Refund</h4>
                <div className="flex justify-between text-xs">
                  <span className="text-slate-600">Refund Amount:</span>
                  <span className="font-semibold text-slate-900">{formatCurrency(selectedBooking.refundAmount || 0)}</span>
                </div>
                <div className="flex justify-between text-xs">
                  <span className="text-slate-600">Ledger Status:</span>
                  <span className="font-semibold text-slate-900">{selectedBooking.refundStatus || 'Refunded'}</span>
                </div>
                {selectedBooking.refundReference && (
                  <div className="flex justify-between text-xs">
                    <span className="text-slate-600">Reference:</span>
                    <span className="font-mono text-slate-800">{selectedBooking.refundReference}</span>
                  </div>
                )}
                {selectedBooking.refundedAt && (
                  <div className="flex justify-between text-xs">
                    <span className="text-slate-600">Processed At:</span>
                    <span className="text-slate-800">{new Date(selectedBooking.refundedAt).toLocaleString()}</span>
                  </div>
                )}
              </div>
            )}
            {selectedBooking.bookingStatus === 'Cancelled' && selectedBooking.paymentStatus !== 'Refunded' && canDeleteBookings && (
              <Button
                variant="secondary"
                size="sm"
                icon={RotateCcw}
                onClick={() => { setBookingToRefund(selectedBooking); setIsRefundConfirmOpen(true); }}
              >
                Process Refund
              </Button>
            )}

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
      {canDeleteBookings && <ConfirmDialog
        isOpen={isDeleteConfirmOpen}
        onClose={() => { if (!deletingBooking) { setIsDeleteConfirmOpen(false); setBookingToDelete(null); } }}
        onConfirm={handleDeleteBooking}
        title="Delete Pending Booking"
        message={`Permanently delete pending booking ${bookingToDelete?.id} for ${bookingToDelete?.customerName}? Bookings with payments, invoices, itinerary snapshots, or audit history cannot be deleted.`}
        confirmVariant="danger"
        confirmText="Delete Booking"
        loading={deletingBooking}
      />}
      {canDeleteBookings && <ConfirmDialog
        isOpen={isRefundConfirmOpen}
        onClose={() => { if (!refunding) { setIsRefundConfirmOpen(false); setBookingToRefund(null); } }}
        onConfirm={handleConfirmRefund}
        title="Process Refund"
        message={`Record a refund for booking ${bookingToRefund?.id} for ${bookingToRefund?.customerName}? This updates the internal ledger only; no payment gateway is contacted.`}
        confirmVariant="danger"
        confirmText="Process Refund"
        loading={refunding}
      />}
    </div>
  );
};
