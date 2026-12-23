import React, { useState, useEffect, useCallback } from 'react';
import { useAuth } from '../../context/AuthContext';
import { ROLES } from '../../utils/rolePermissions';
import {
  CalendarCheck,
  Plus,
  Search,
  Filter,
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
  Download
} from 'lucide-react';
import { PageHeader } from '../../components/common/PageHeader';
import { MetricCard } from '../../components/common/MetricCard';
import { Badge } from '../../components/common/Badge';
import { Button } from '../../components/common/Button';
import { Modal } from '../../components/common/Modal';
import { Drawer } from '../../components/common/Drawer';
import { ConfirmDialog } from '../../components/common/ConfirmDialog';
import { EmptyState } from '../../components/common/EmptyState';
import { fetchScopedBookings, createBooking, updateBookingStatus } from '../../api/authApi';
import { getFinanceBranches, getFinanceErrorMessage } from '../../api/financeApi';
import { formatCurrency, formatNumber, formatDate } from '../../utils/formatters';

// Map a scoped API booking row into the shape rendered by this page.
const mapApiBooking = (b) => ({
  id: b.booking_reference || `BK-${b.booking_id}`,
  bookingId: b.booking_id,
  customerName: b.customer_name,
  packageName: b.package_name,
  branchName: b.branch_name || `Branch #${b.branch_id}`,
  branchId: b.branch_id,
  travelDate: b.travel_date,
  createdAt: b.created_at,
  pax: b.pax,
  totalAmount: b.amount,
  bookingStatus: b.status,
  assignedStaff: b.assigned_staff_name || null,
});

export const BookingsManagement = () => {
  const { user, role } = useAuth();
  const isStaff = role === ROLES.STAFF;

  const [bookings, setBookings] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(null);
  const [actionError, setActionError] = useState(null);
  const [saving, setSaving] = useState(false);
  const [branchOptions, setBranchOptions] = useState([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('All');

  const loadBookings = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const res = await fetchScopedBookings(user?.branchId ?? null, user?.franchiseId ?? null);
      setBookings((res?.bookings || []).map(mapApiBooking));
    } catch (err) {
      setLoadError(err.message || 'Unable to load bookings.');
    } finally {
      setLoading(false);
    }
  }, [user?.branchId, user?.franchiseId]);

  useEffect(() => {
    loadBookings();
  }, [loadBookings]);

  // Branch options for the create form (Super Admin / Franchise Owner only;
  // Staff and Branch Manager are pinned to their own branch by the backend).
  useEffect(() => {
    if (isStaff || role === ROLES.BRANCH_MANAGER) return;
    getFinanceBranches({})
      .then((res) => setBranchOptions(res?.branches || []))
      .catch(() => setBranchOptions([]));
  }, [isStaff, role]);

  // Modals & Drawers
  const [isAddOpen, setIsAddOpen] = useState(false);
  const [isDrawerOpen, setIsDrawerOpen] = useState(false);
  const [isConfirmCancelOpen, setIsConfirmCancelOpen] = useState(false);

  const [selectedBooking, setSelectedBooking] = useState(null);
  const [bookingToCancel, setBookingToCancel] = useState(null);

  // Form state
  const emptyForm = {
    customerName: '',
    packageName: '',
    branchId: user?.branchId ? String(user.branchId) : '',
    travelDate: '',
    pax: 2,
    totalAmount: '',
  };
  const [formData, setFormData] = useState(emptyForm);

  // Backend already enforces role/branch/franchise scoping on /bookings.
  const branchScopedBookings = bookings;

  // Search & Filter
  const filteredBookings = branchScopedBookings.filter((b) => {
    const matchesSearch =
      b.id.toLowerCase().includes(searchQuery.toLowerCase()) ||
      b.customerName.toLowerCase().includes(searchQuery.toLowerCase()) ||
      b.packageName.toLowerCase().includes(searchQuery.toLowerCase()) ||
      b.branchName.toLowerCase().includes(searchQuery.toLowerCase());

    const matchesStatus = statusFilter === 'All' || b.bookingStatus === statusFilter;
    return matchesSearch && matchesStatus;
  });

  const totalCount = branchScopedBookings.length;
  const confirmedCount = branchScopedBookings.filter((b) => b.bookingStatus === 'Confirmed').length;
  const pendingCount = branchScopedBookings.filter((b) => b.bookingStatus === 'Pending').length;
  const cancelledCount = branchScopedBookings.filter((b) => b.bookingStatus === 'Cancelled').length;

  // Actions
  const handleOpenAdd = () => {
    setFormData({ ...emptyForm });
    setActionError(null);
    setIsAddOpen(true);
  };

  const handleSaveAdd = async (e) => {
    e.preventDefault();
    if (!formData.customerName.trim() || !formData.packageName.trim() || !formData.branchId || !formData.travelDate || !formData.totalAmount) {
      setActionError('Please fill in customer name, package, branch, travel date and amount.');
      return;
    }
    setSaving(true);
    setActionError(null);
    try {
      await createBooking({
        customer_name: formData.customerName.trim(),
        package_name: formData.packageName.trim(),
        branch_id: Number(formData.branchId),
        travel_date: formData.travelDate,
        pax: Number(formData.pax) || 1,
        amount: Number(formData.totalAmount),
        status: 'Pending',
      });
      setIsAddOpen(false);
      await loadBookings();
    } catch (err) {
      setActionError(err.message || 'Unable to create booking.');
    } finally {
      setSaving(false);
    }
  };

  const handleOpenView = (b) => {
    setSelectedBooking(b);
    setIsDrawerOpen(true);
  };

  const handleConfirmStatus = async (booking) => {
    setActionError(null);
    try {
      await updateBookingStatus(booking.bookingId, 'Confirmed');
      await loadBookings();
    } catch (err) {
      setActionError(getFinanceErrorMessage(err) || 'Unable to confirm booking.');
    }
  };

  const handlePromptCancel = (b) => {
    setBookingToCancel(b);
    setIsConfirmCancelOpen(true);
  };

  const handleConfirmCancel = async () => {
    if (!bookingToCancel) return;
    setActionError(null);
    try {
      await updateBookingStatus(bookingToCancel.bookingId, 'Cancelled');
      setIsConfirmCancelOpen(false);
      setBookingToCancel(null);
      await loadBookings();
    } catch (err) {
      setActionError(getFinanceErrorMessage(err) || 'Unable to cancel booking.');
      setIsConfirmCancelOpen(false);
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
          user?.branchName && (
            <Badge variant="primary" size="sm">
              Scope: {user.branchName}
            </Badge>
          )
        }
        actions={
          <Button variant="primary" size="md" icon={Plus} onClick={handleOpenAdd}>
            Create New Booking
          </Button>
        }
      />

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
          </div>
        </div>

        {actionError && (
          <div className="mx-4 mt-3 p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs font-medium">
            {actionError}
          </div>
        )}

        {/* Table */}
        {loading ? (
          <div className="p-10 text-center text-sm text-slate-500">Loading bookings…</div>
        ) : loadError ? (
          <EmptyState
            title="Unable to load bookings"
            description={loadError}
            onReset={loadBookings}
          />
        ) : filteredBookings.length === 0 ? (
          <EmptyState
            title="No bookings match your filter criteria"
            description="Adjust your search query or reset the status filters to view reservations."
            onReset={() => {
              setSearchQuery('');
              setStatusFilter('All');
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
                      {b.assignedStaff && <span className="text-[11px] text-slate-400 block">Staff: {b.assignedStaff}</span>}
                    </td>
                    <td className="py-3.5 px-4 font-medium text-slate-700 truncate max-w-[200px]">
                      {b.packageName}
                    </td>
                    <td className="py-3.5 px-4 text-slate-600">{b.branchName}</td>
                    <td className="py-3.5 px-4 text-slate-600">{formatDate(b.travelDate)}</td>
                    <td className="py-3.5 px-4 text-slate-700 font-semibold">{b.pax} pax</td>
                    <td className="py-3.5 px-4 font-bold text-slate-900">{formatCurrency(b.totalAmount)}</td>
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
                          title="View Manifest"
                        >
                          <Eye className="w-4 h-4" />
                        </button>

                        {b.bookingStatus === 'Pending' && !isStaff && (
                          <button
                            onClick={() => handleConfirmStatus(b)}
                            className="p-1.5 text-emerald-600 hover:bg-emerald-50 rounded-lg"
                            title="Confirm Booking"
                          >
                            <Check className="w-4 h-4" />
                          </button>
                        )}

                        {b.bookingStatus !== 'Cancelled' && !isStaff && (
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
        subtitle="Book travelers for scheduled regional tour package."
        footer={
          <>
            <Button variant="secondary" size="sm" onClick={() => setIsAddOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" onClick={handleSaveAdd} disabled={saving}>
              {saving ? 'Saving…' : 'Confirm Booking'}
            </Button>
          </>
        }
      >
        <form onSubmit={handleSaveAdd} className="space-y-4 text-xs sm:text-sm">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Customer Full Name *</label>
            <input
              type="text"
              required
              value={formData.customerName}
              onChange={(e) => setFormData({ ...formData, customerName: e.target.value })}
              placeholder="e.g. Priya Sharma"
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Package / Itinerary Name *</label>
            <input
              type="text"
              required
              value={formData.packageName}
              onChange={(e) => setFormData({ ...formData, packageName: e.target.value })}
              placeholder="e.g. Goa Coastal Weekend Break"
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Branch *</label>
            {branchOptions.length > 0 ? (
              <select
                required
                value={formData.branchId}
                onChange={(e) => setFormData({ ...formData, branchId: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-teal-500"
              >
                <option value="">Select branch…</option>
                {branchOptions.map((b) => (
                  <option key={b.branch_id} value={b.branch_id}>{b.branch_name}</option>
                ))}
              </select>
            ) : (
              <input
                type="number"
                required
                value={formData.branchId}
                onChange={(e) => setFormData({ ...formData, branchId: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-teal-500"
              />
            )}
          </div>

          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Travel Date *</label>
              <input
                type="date"
                required
                value={formData.travelDate}
                onChange={(e) => setFormData({ ...formData, travelDate: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Passengers (Pax)</label>
              <input
                type="number"
                min="1"
                max="50"
                value={formData.pax}
                onChange={(e) => setFormData({ ...formData, pax: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Total Amount (₹) *</label>
              <input
                type="number"
                min="0"
                required
                value={formData.totalAmount}
                onChange={(e) => setFormData({ ...formData, totalAmount: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
          </div>

          {actionError && (
            <p className="text-xs text-rose-600 font-medium">{actionError}</p>
          )}
        </form>
      </Modal>

      {/* Booking Details Drawer */}
      <Drawer
        isOpen={isDrawerOpen}
        onClose={() => setIsDrawerOpen(false)}
        title={`Booking ${selectedBooking?.id}`}
        subtitle={`${selectedBooking?.customerName} &bull; ${selectedBooking?.packageName}`}
      >
        {selectedBooking && (
          <div className="space-y-6 text-xs sm:text-sm">
            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 flex items-center justify-between">
              <div>
                <span className="text-xs text-slate-500 block">Total Fare Paid</span>
                <span className="text-xl font-bold text-slate-900">{formatCurrency(selectedBooking.totalAmount)}</span>
              </div>
              <Badge variant={selectedBooking.bookingStatus === 'Confirmed' ? 'success' : 'warning'} size="md">
                {selectedBooking.bookingStatus}
              </Badge>
            </div>

            <div className="space-y-2.5">
              <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700">Passenger & Booking Info</h4>
              <div className="p-3.5 rounded-xl border border-slate-100 bg-white space-y-2">
                <div className="flex justify-between">
                  <span className="text-slate-500">Customer Name:</span>
                  <span className="font-semibold text-slate-800">{selectedBooking.customerName}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Package / Itinerary:</span>
                  <span className="text-slate-700">{selectedBooking.packageName}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Assigned Staff:</span>
                  <span className="text-slate-700">{selectedBooking.assignedStaff || 'Unassigned'}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Number of Passengers:</span>
                  <span className="font-semibold text-slate-800">{selectedBooking.pax} Adults</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Scheduled Travel Date:</span>
                  <span className="font-medium text-teal-600">{formatDate(selectedBooking.travelDate)}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Booked On:</span>
                  <span className="text-slate-700">{selectedBooking.createdAt ? formatDate(selectedBooking.createdAt.slice(0, 10)) : '—'}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Originating Branch:</span>
                  <span className="text-slate-800">{selectedBooking.branchName}</span>
                </div>
              </div>
            </div>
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
