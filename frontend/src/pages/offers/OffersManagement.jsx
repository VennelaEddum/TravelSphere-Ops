import React, { useState, useEffect } from 'react';
import { useAuth } from '../../context/AuthContext';
import { ROLES } from '../../utils/rolePermissions';
import {
  Tag,
  Plus,
  Search,
  Filter,
  CheckCircle2,
  Clock,
  Ban,
  Percent,
  IndianRupee,
  Calendar,
  Sparkles,
  ArrowRight,
  ShieldAlert,
  Edit2,
  Power,
  Calculator,
  Gift,
  Building2,
  PackageCheck
} from 'lucide-react';
import { PageHeader } from '../../components/common/PageHeader';
import { MetricCard } from '../../components/common/MetricCard';
import { Badge } from '../../components/common/Badge';
import { Button } from '../../components/common/Button';
import { Modal } from '../../components/common/Modal';
import { EmptyState } from '../../components/common/EmptyState';
import { formatCurrency, formatNumber } from '../../utils/formatters';
import { offersApi, customerApi, customerMarketingAgentApi } from '../../api/customerMarketingApi';

const KNOWN_PACKAGES = [
  'Himachal Snow Paradise & Solang Valley',
  'Kerala Backwaters & Houseboat Extravaganza',
  'Kashmir Paradise Odyssey & Dal Lake',
  'Goa Coastal Heritage & Sunset Cruise',
  'Majestic Rajasthan Royal Palaces Tour',
  'Andaman Islands Coral Reef Odyssey'
];

const INITIAL_OFFERS_FALLBACK = [
  {
    offer_id: 1,
    title: 'Kerala Backwaters Monsoon Special',
    description: 'Flat 15% promotional discount on houseboat luxury departures.',
    discount_type: 'PERCENTAGE',
    discount_value: 15.0,
    min_booking_amount: 50000,
    max_discount_amount: 12000,
    start_date: '2026-06-01',
    end_date: '2026-12-31',
    status: 'ACTIVE',
    applicable_packages: ['Kerala Backwaters & Houseboat Extravaganza']
  },
  {
    offer_id: 2,
    title: 'Winter Himalayan Early Bird',
    description: 'Flat ₹5,000 cash discount on Solang adventure bookings.',
    discount_type: 'FIXED',
    discount_value: 5000.0,
    min_booking_amount: 60000,
    max_discount_amount: null,
    start_date: '2026-10-01',
    end_date: '2027-02-28',
    status: 'ACTIVE',
    applicable_packages: ['Himachal Snow Paradise & Solang Valley']
  }
];

export const OffersManagement = () => {
  const { user, role, selectedBranch } = useAuth();
  const isStaff = role === ROLES.STAFF;

  const [offers, setOffers] = useState(INITIAL_OFFERS_FALLBACK);
  const [loading, setLoading] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('All');
  const [typeFilter, setTypeFilter] = useState('All');

  // Modal State
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [editingOffer, setEditingOffer] = useState(null);
  const [formError, setFormError] = useState('');
  const [formData, setFormData] = useState({
    title: '',
    description: '',
    discountType: 'PERCENTAGE',
    discountValue: 10,
    minBookingAmount: 30000,
    maxDiscountAmount: 10000,
    startDate: '2026-11-01',
    endDate: '2026-12-31',
    status: 'ACTIVE',
    applicablePackages: [KNOWN_PACKAGES[0]]
  });

  // AI Recommendation State
  const [customersList, setCustomersList] = useState([
    { customer_id: 1, full_name: 'Aarav Sharma', tier: 'Platinum' },
    { customer_id: 2, full_name: 'Deepak & Neha Mehta', tier: 'Gold' }
  ]);
  const [selectedCustomerId, setSelectedCustomerId] = useState(1);
  const [aiRecs, setAiRecs] = useState(null);
  const [loadingAi, setLoadingAi] = useState(false);

  // Real-Time Checkout Validator State
  const [valOfferId, setValOfferId] = useState('');
  const [valPackage, setValPackage] = useState(KNOWN_PACKAGES[0]);
  const [valAmount, setValAmount] = useState(75000);
  const [valResult, setValResult] = useState(null);
  const [loadingVal, setLoadingVal] = useState(false);

  const loadOffers = async () => {
    setLoading(true);
    try {
      const [res, custRes] = await Promise.all([
        offersApi.getOffers(),
        customerApi.getCustomers()
      ]);
      if (res && res.offers && res.offers.length > 0) {
        setOffers(res.offers);
      }
      if (custRes && custRes.customers && custRes.customers.length > 0) {
        setCustomersList(custRes.customers);
        if (!custRes.customers.some((c) => c.customer_id === selectedCustomerId)) {
          setSelectedCustomerId(custRes.customers[0].customer_id);
        }
      }
    } catch (e) {
      console.warn('Using initial offers fallback:', e.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadOffers();
  }, [role, selectedBranch]);

  // Filtered offers
  const filteredOffers = offers.filter((o) => {
    const matchesSearch =
      o.title.toLowerCase().includes(searchQuery.toLowerCase()) ||
      (o.description || '').toLowerCase().includes(searchQuery.toLowerCase());
    const matchesStatus = statusFilter === 'All' || o.status === statusFilter;
    const matchesType = typeFilter === 'All' || o.discount_type === typeFilter;
    return matchesSearch && matchesStatus && matchesType;
  });

  const activeCount = offers.filter((o) => o.status === 'ACTIVE').length;
  const inactiveCount = offers.filter((o) => o.status !== 'ACTIVE').length;

  const handleOpenCreate = () => {
    setEditingOffer(null);
    setFormError('');
    setFormData({
      title: '',
      description: '',
      discountType: 'PERCENTAGE',
      discountValue: 12,
      minBookingAmount: 35000,
      maxDiscountAmount: 8000,
      startDate: new Date().toISOString().slice(0, 10),
      endDate: '2026-12-31',
      status: 'ACTIVE',
      applicablePackages: [KNOWN_PACKAGES[0]]
    });
    setIsModalOpen(true);
  };

  const handleOpenEdit = (off) => {
    setEditingOffer(off);
    setFormError('');
    setFormData({
      title: off.title,
      description: off.description || '',
      discountType: off.discount_type,
      discountValue: off.discount_value,
      minBookingAmount: off.min_booking_amount || 0,
      maxDiscountAmount: off.max_discount_amount || '',
      startDate: off.start_date,
      endDate: off.end_date,
      status: off.status,
      applicablePackages: off.applicable_packages || []
    });
    setIsModalOpen(true);
  };

  const handleSaveOffer = async (e) => {
    e.preventDefault();
    if (!formData.title || !formData.discountValue) return;
    setFormError('');

    const payload = {
      title: formData.title,
      description: formData.description,
      discountType: formData.discountType,
      discountValue: Number(formData.discountValue),
      minBookingAmount: Number(formData.minBookingAmount) || 0,
      maxDiscountAmount: formData.maxDiscountAmount ? Number(formData.maxDiscountAmount) : null,
      startDate: formData.startDate,
      endDate: formData.endDate,
      status: formData.status,
      applicablePackages: formData.applicablePackages,
      branchId: user?.branchId || 1
    };

    try {
      if (editingOffer) {
        const updated = await offersApi.updateOffer(editingOffer.offer_id, payload);
        setOffers(offers.map((o) => (o.offer_id === editingOffer.offer_id ? updated : o)));
      } else {
        const created = await offersApi.createOffer(payload);
        setOffers([created, ...offers]);
      }
      setIsModalOpen(false);
    } catch (err) {
      if (err?.response) {
        const detail = err.response.data?.detail;
        const msg = Array.isArray(detail) ? detail.map((d) => d.msg).join('; ') : (detail || 'Validation failed.');
        setFormError(msg);
        return;
      }
      console.error('Error saving offer on backend:', err.message);
      // Fallback local update only when backend is offline
      if (editingOffer) {
        setOffers(
          offers.map((o) =>
            o.offer_id === editingOffer.offer_id
              ? {
                  ...o,
                  ...payload,
                  discount_type: payload.discountType,
                  discount_value: payload.discountValue,
                  applicable_packages: payload.applicablePackages
                }
              : o
          )
        );
      } else {
        const newOff = {
          offer_id: Math.floor(100 + Math.random() * 900),
          ...payload,
          discount_type: payload.discountType,
          discount_value: payload.discountValue,
          applicable_packages: payload.applicablePackages
        };
        setOffers([newOff, ...offers]);
      }
      setIsModalOpen(false);
    }
  };

  const handleToggleDeactivate = async (off) => {
    const newStatus = off.status === 'ACTIVE' ? 'INACTIVE' : 'ACTIVE';
    try {
      if (newStatus === 'INACTIVE') {
        await offersApi.deactivateOffer(off.offer_id);
      } else {
        await offersApi.updateOffer(off.offer_id, { status: 'ACTIVE' });
      }
      setOffers(offers.map((o) => (o.offer_id === off.offer_id ? { ...o, status: newStatus } : o)));
    } catch (err) {
      console.warn('Fallback status update:', err.message);
      setOffers(offers.map((o) => (o.offer_id === off.offer_id ? { ...o, status: newStatus } : o)));
    }
  };

  const handleFetchAiRecs = async () => {
    setLoadingAi(true);
    try {
      const res = await customerMarketingAgentApi.getOfferRecommendations(selectedCustomerId);
      setAiRecs(res);
    } catch (err) {
      console.error('Failed to get AI recommendations:', err);
    } finally {
      setLoadingAi(false);
    }
  };

  const handleValidateCheckout = async (e) => {
    e.preventDefault();
    setLoadingVal(true);
    try {
      const payload = {
        offerId: valOfferId ? Number(valOfferId) : (offers[0]?.offer_id || 1),
        packageName: valPackage,
        bookingAmount: Number(valAmount) || 50000,
        travelDate: new Date().toISOString().slice(0, 10)
      };
      const result = await offersApi.validateOffer(payload);
      setValResult(result);
    } catch (err) {
      console.error('Validation failed:', err);
      setValResult({
        valid: false,
        reason: 'Error connecting to validation engine.'
      });
    } finally {
      setLoadingVal(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Offers & Discounts Engine"
        subtitle="Manage promotional discount campaigns, package-specific incentives, and real-time checkout validations."
        breadcrumbs={[
          { label: 'Overview', href: '/dashboard' },
          { label: 'Customer & Marketing', href: '/customer-marketing' },
          { label: 'Offers & Discounts' }
        ]}
        badge={
          isStaff ? (
            <Badge variant="warning" size="sm">
              Staff: Read-Only Mode
            </Badge>
          ) : (
            <Badge variant="primary" size="sm">
              Scope: {user?.branchName || 'Network-Wide'}
            </Badge>
          )
        }
        actions={
          !isStaff && (
            <Button variant="primary" size="md" icon={Plus} onClick={handleOpenCreate}>
              Create New Offer
            </Button>
          )
        }
      />

      {/* KPI Cards */}
      <div data-tour="cm-offers-kpis" className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricCard
          title="Total Offers Configured"
          value={formatNumber(offers.length)}
          subtext="Promotions in territory scope"
          icon={Tag}
          variant="teal"
        />
        <MetricCard
          title="Active Promotions"
          value={formatNumber(activeCount)}
          subtext="Eligible at booking checkout"
          icon={CheckCircle2}
          variant="emerald"
        />
        <MetricCard
          title="Inactive / Expired"
          value={formatNumber(inactiveCount)}
          subtext="Archived or past end date"
          icon={Clock}
          variant="navy"
        />
        <MetricCard
          title="Tour Packages Covered"
          value={formatNumber(KNOWN_PACKAGES.length)}
          subtext="Approved network itineraries"
          icon={PackageCheck}
          variant="indigo"
        />
      </div>

      {/* Customer AI Offer Recommendations Section */}
      <div
        data-tour="cm-ai-offer-matching"
        className="bg-gradient-to-r from-teal-900 to-slate-900 rounded-2xl p-5 text-white shadow-md"
      >
        <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-4 mb-4">
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-xl bg-teal-500/20 border border-teal-400/30 text-teal-300">
              <Sparkles className="w-5 h-5" />
            </div>
            <div>
              <h3 className="font-bold text-sm sm:text-base flex items-center gap-2">
                <span>Personalized AI Offer Matching Engine</span>
                <span className="text-[10px] uppercase font-semibold px-2 py-0.5 rounded bg-teal-800 text-teal-200">
                  Rule-Based Engine (Non-LLM)
                </span>
              </h3>
              <p className="text-xs text-slate-300">
                Matches active offers to customer preferred regions, previous trips, and VIP tiers with strict PII minimization.
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 w-full md:w-auto">
            <select
              value={selectedCustomerId}
              onChange={(e) => setSelectedCustomerId(Number(e.target.value))}
              className="bg-slate-800/80 border border-slate-700 text-white text-xs rounded-xl px-3 py-2 focus:ring-2 focus:ring-teal-400 max-w-xs"
            >
              {customersList.map((c) => (
                <option key={c.customer_id} value={c.customer_id}>
                  Customer #{c.customer_id}: {c.full_name} ({c.tier || 'Silver'})
                </option>
              ))}
            </select>
            <Button
              variant="primary"
              size="sm"
              icon={Sparkles}
              onClick={handleFetchAiRecs}
              disabled={loadingAi}
            >
              {loadingAi ? 'Matching...' : 'Evaluate Matches'}
            </Button>
          </div>
        </div>

        {aiRecs && (
          <div className="mt-4 pt-4 border-t border-slate-700/60 space-y-3">
            <div className="flex items-center justify-between text-xs text-slate-300">
              <span>
                Recommendations for: <strong>{aiRecs.customer_name}</strong> (Tier: {aiRecs.tier})
              </span>
              <span className="italic text-[11px] text-teal-300">{aiRecs.notice}</span>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {aiRecs.recommended_offers && aiRecs.recommended_offers.length > 0 ? (
                aiRecs.recommended_offers.map((r, i) => (
                  <div key={i} className="p-3.5 rounded-xl bg-slate-800/90 border border-slate-700 text-xs space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-white text-sm">{r.title}</span>
                      <span className="px-2 py-0.5 rounded-full bg-teal-500/20 text-teal-300 font-bold text-xs border border-teal-500/30">
                        {r.match_score}
                      </span>
                    </div>
                    <div className="flex items-center gap-2 text-slate-300 text-[11px]">
                      <Gift className="w-3.5 h-3.5 text-teal-400" />
                      <span>
                        {r.discount_type === 'PERCENTAGE'
                          ? `Flat ${r.discount_value}% OFF`
                          : `₹${r.discount_value.toLocaleString()} Cash Discount`}
                      </span>
                    </div>
                    <ul className="text-[11px] text-slate-300 space-y-1 list-disc list-inside">
                      {r.match_reasons && r.match_reasons.map((reason, idx) => (
                        <li key={idx}>{reason}</li>
                      ))}
                    </ul>
                  </div>
                ))
              ) : (
                <div className="col-span-2 text-center text-xs text-slate-400 py-3">
                  No active promotional offers match this customer's preferences.
                </div>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Real-Time Checkout Validator Card */}
      <div data-tour="cm-checkout-validator" className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-5">
        <div className="flex items-center gap-3 mb-4">
          <div className="p-2 rounded-xl bg-indigo-50 border border-indigo-200 text-indigo-700">
            <Calculator className="w-5 h-5" />
          </div>
          <div>
            <h3 className="font-bold text-slate-900 text-sm">Real-Time Checkout Offer Validator</h3>
            <p className="text-xs text-slate-500">Test discount calculations against minimum booking spend and package eligibility.</p>
          </div>
        </div>

        <form onSubmit={handleValidateCheckout} className="grid grid-cols-1 sm:grid-cols-4 gap-3 items-end">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Select Offer</label>
            <select
              value={valOfferId}
              onChange={(e) => setValOfferId(e.target.value)}
              className="w-full text-xs border border-slate-300 rounded-xl px-3 py-2 bg-slate-50 focus:bg-white"
            >
              {offers.map((o) => (
                <option key={o.offer_id} value={o.offer_id}>
                  {o.title} ({o.discount_type === 'PERCENTAGE' ? `${o.discount_value}%` : `₹${o.discount_value}`})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Tour Package</label>
            <select
              value={valPackage}
              onChange={(e) => setValPackage(e.target.value)}
              className="w-full text-xs border border-slate-300 rounded-xl px-3 py-2 bg-slate-50 focus:bg-white"
            >
              {KNOWN_PACKAGES.map((p) => (
                <option key={p} value={p}>{p}</option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Booking Amount (₹)</label>
            <input
              type="number"
              value={valAmount}
              onChange={(e) => setValAmount(e.target.value)}
              className="w-full text-xs border border-slate-300 rounded-xl px-3 py-2 bg-slate-50 focus:bg-white"
              min="1000"
            />
          </div>

          <div>
            <Button type="submit" variant="primary" size="md" className="w-full justify-center" disabled={loadingVal}>
              {loadingVal ? 'Calculating...' : 'Validate Checkout'}
            </Button>
          </div>
        </form>

        {valResult && (
          <div className={`mt-4 p-3.5 rounded-xl border text-xs flex flex-wrap items-center justify-between gap-3 ${
            valResult.valid ? 'bg-emerald-50 border-emerald-200 text-emerald-900' : 'bg-rose-50 border-rose-200 text-rose-900'
          }`}>
            <div className="flex items-center gap-2">
              {valResult.valid ? <CheckCircle2 className="w-4 h-4 text-emerald-600" /> : <Ban className="w-4 h-4 text-rose-600" />}
              <span>
                <strong>{valResult.valid ? 'Eligible Offer Applied:' : 'Validation Ineligible:'}</strong>{' '}
                {valResult.reason || valResult.title}
              </span>
            </div>
            {valResult.valid && (
              <div className="flex items-center gap-4 font-bold text-xs">
                <span>Discount: -{formatCurrency(valResult.calculatedDiscount)}</span>
                <span className="text-emerald-700 bg-emerald-100 px-2 py-0.5 rounded">
                  Final Payable: {formatCurrency(valResult.finalAmount)}
                </span>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Main Offers Table & Filter Card */}
      <div
        data-tour="cm-offers-section"
        className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden"
      >
        {/* Controls Bar */}
        <div className="p-4 border-b border-slate-100 flex flex-col sm:flex-row items-center justify-between gap-3 bg-slate-50/50">
          <div className="relative w-full sm:w-80">
            <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Search offer titles or keywords..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full pl-9 pr-3.5 py-2 text-xs bg-white border border-slate-200 rounded-xl focus:ring-2 focus:ring-teal-500"
            />
          </div>

          <div className="flex items-center gap-2 w-full sm:w-auto">
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="text-xs bg-white border border-slate-200 rounded-xl px-3 py-2 text-slate-700"
            >
              <option value="All">All Statuses</option>
              <option value="ACTIVE">ACTIVE</option>
              <option value="INACTIVE">INACTIVE</option>
              <option value="EXPIRED">EXPIRED</option>
            </select>

            <select
              value={typeFilter}
              onChange={(e) => setTypeFilter(e.target.value)}
              className="text-xs bg-white border border-slate-200 rounded-xl px-3 py-2 text-slate-700"
            >
              <option value="All">All Types</option>
              <option value="PERCENTAGE">Percentage (%)</option>
              <option value="FIXED">Fixed Amount (₹)</option>
            </select>
          </div>
        </div>

        {/* Table */}
        {filteredOffers.length === 0 ? (
          <EmptyState
            title="No promotional offers found"
            description="Create your first promotional discount offer to drive bookings."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50/80 text-slate-500 font-semibold uppercase tracking-wider text-[11px]">
                  <th className="py-3 px-4">Offer Name & Details</th>
                  <th className="py-3 px-4">Discount Structure</th>
                  <th className="py-3 px-4">Spend Bounds</th>
                  <th className="py-3 px-4">Validity Window</th>
                  <th className="py-3 px-4">Applicable Packages</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-slate-700">
                {filteredOffers.map((off) => (
                  <tr key={off.offer_id} className="hover:bg-slate-50/60 transition-colors">
                    <td className="py-3.5 px-4 font-medium text-slate-900 max-w-[220px]">
                      <div className="font-bold">{off.title}</div>
                      <div className="text-[11px] text-slate-500 line-clamp-1">{off.description}</div>
                    </td>

                    <td className="py-3.5 px-4">
                      <div className="font-bold text-teal-700 flex items-center gap-1">
                        {off.discount_type === 'PERCENTAGE' ? (
                          <>
                            <Percent className="w-3.5 h-3.5" />
                            <span>{off.discount_value}% OFF</span>
                          </>
                        ) : (
                          <>
                            <IndianRupee className="w-3.5 h-3.5" />
                            <span>₹{off.discount_value.toLocaleString()} OFF</span>
                          </>
                        )}
                      </div>
                      <div className="text-[10px] text-slate-400 uppercase">{off.discount_type}</div>
                    </td>

                    <td className="py-3.5 px-4 text-slate-600">
                      <div>Min: ₹{off.min_booking_amount ? off.min_booking_amount.toLocaleString() : '0'}</div>
                      {off.max_discount_amount && (
                        <div className="text-[10px] text-slate-400">Cap: ₹{off.max_discount_amount.toLocaleString()}</div>
                      )}
                    </td>

                    <td className="py-3.5 px-4 text-slate-600">
                      <div>{off.start_date}</div>
                      <div className="text-[10px] text-slate-400">to {off.end_date}</div>
                    </td>

                    <td className="py-3.5 px-4 max-w-[200px]">
                      <div className="flex flex-wrap gap-1">
                        {off.applicable_packages && off.applicable_packages.length > 0 ? (
                          off.applicable_packages.map((pkg, i) => (
                            <span key={i} className="text-[10px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 font-medium">
                              {pkg}
                            </span>
                          ))
                        ) : (
                          <span className="text-[10px] text-slate-400 italic">All Tour Packages</span>
                        )}
                      </div>
                    </td>

                    <td className="py-3.5 px-4">
                      <Badge variant={off.status === 'ACTIVE' ? 'emerald' : 'rose'} size="sm">
                        {off.status}
                      </Badge>
                    </td>

                    <td className="py-3.5 px-4 text-right">
                      <div className="flex items-center justify-end gap-1.5">
                        {!isStaff ? (
                          <>
                            <button
                              onClick={() => handleOpenEdit(off)}
                              className="p-1.5 text-slate-400 hover:text-teal-600 hover:bg-slate-100 rounded-lg"
                              title="Edit Offer"
                            >
                              <Edit2 className="w-3.5 h-3.5" />
                            </button>
                            <button
                              onClick={() => handleToggleDeactivate(off)}
                              className={`p-1.5 rounded-lg ${
                                off.status === 'ACTIVE'
                                  ? 'text-slate-400 hover:text-rose-600 hover:bg-rose-50'
                                  : 'text-emerald-600 hover:bg-emerald-50'
                              }`}
                              title={off.status === 'ACTIVE' ? 'Deactivate Offer' : 'Activate Offer'}
                            >
                              <Power className="w-3.5 h-3.5" />
                            </button>
                          </>
                        ) : (
                          <span className="text-[11px] text-slate-400 italic">Read-only</span>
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

      {/* Create / Edit Modal */}
      <Modal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        title={editingOffer ? 'Edit Promotional Offer' : 'Create New Promotional Offer'}
        subtitle="Configure discount rules, date limits, and linked tour packages"
        size="md"
      >
        <form onSubmit={handleSaveOffer} className="space-y-4 text-xs">
          {formError && (
            <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs font-medium">
              {formError}
            </div>
          )}
          <div>
            <label className="block font-semibold text-slate-700 mb-1">Offer Title *</label>
            <input
              type="text"
              required
              value={formData.title}
              onChange={(e) => setFormData({ ...formData, title: e.target.value })}
              placeholder="e.g. Winter Himachal Solang Extravaganza"
              className="w-full border border-slate-300 rounded-xl px-3 py-2 focus:ring-2 focus:ring-teal-500"
            />
          </div>

          <div>
            <label className="block font-semibold text-slate-700 mb-1">Description</label>
            <textarea
              rows="2"
              value={formData.description}
              onChange={(e) => setFormData({ ...formData, description: e.target.value })}
              placeholder="Detailed description of promotional offer terms..."
              className="w-full border border-slate-300 rounded-xl px-3 py-2 focus:ring-2 focus:ring-teal-500"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block font-semibold text-slate-700 mb-1">Discount Type *</label>
              <select
                value={formData.discountType}
                onChange={(e) => setFormData({ ...formData, discountType: e.target.value })}
                className="w-full border border-slate-300 rounded-xl px-3 py-2 bg-white"
              >
                <option value="PERCENTAGE">Percentage (%)</option>
                <option value="FIXED">Fixed Amount (₹)</option>
              </select>
            </div>

            <div>
              <label className="block font-semibold text-slate-700 mb-1">
                Discount Value {formData.discountType === 'PERCENTAGE' ? '(%)' : '(₹)'} *
              </label>
              <input
                type="number"
                required
                min="1"
                max={formData.discountType === 'PERCENTAGE' ? 100 : undefined}
                value={formData.discountValue}
                onChange={(e) => setFormData({ ...formData, discountValue: e.target.value })}
                className="w-full border border-slate-300 rounded-xl px-3 py-2"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block font-semibold text-slate-700 mb-1">Min Booking Spend (₹)</label>
              <input
                type="number"
                min="0"
                value={formData.minBookingAmount}
                onChange={(e) => setFormData({ ...formData, minBookingAmount: e.target.value })}
                className="w-full border border-slate-300 rounded-xl px-3 py-2"
              />
            </div>

            <div>
              <label className="block font-semibold text-slate-700 mb-1">Max Discount Cap (₹)</label>
              <input
                type="number"
                min="0"
                placeholder="Optional"
                value={formData.maxDiscountAmount}
                onChange={(e) => setFormData({ ...formData, maxDiscountAmount: e.target.value })}
                className="w-full border border-slate-300 rounded-xl px-3 py-2"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block font-semibold text-slate-700 mb-1">Start Date *</label>
              <input
                type="date"
                required
                value={formData.startDate}
                onChange={(e) => setFormData({ ...formData, startDate: e.target.value })}
                className="w-full border border-slate-300 rounded-xl px-3 py-2"
              />
            </div>

            <div>
              <label className="block font-semibold text-slate-700 mb-1">End Date *</label>
              <input
                type="date"
                required
                value={formData.endDate}
                onChange={(e) => setFormData({ ...formData, endDate: e.target.value })}
                className="w-full border border-slate-300 rounded-xl px-3 py-2"
              />
            </div>
          </div>

          <div>
            <label className="block font-semibold text-slate-700 mb-1">Eligible Tour Packages</label>
            <div className="p-2.5 rounded-xl border border-slate-200 max-h-36 overflow-y-auto space-y-1.5 bg-slate-50/50">
              {KNOWN_PACKAGES.map((pkg) => {
                const isChecked = formData.applicablePackages.includes(pkg);
                return (
                  <label key={pkg} className="flex items-center gap-2 cursor-pointer text-slate-700 text-xs">
                    <input
                      type="checkbox"
                      checked={isChecked}
                      onChange={(e) => {
                        if (e.target.checked) {
                          setFormData({ ...formData, applicablePackages: [...formData.applicablePackages, pkg] });
                        } else {
                          setFormData({
                            ...formData,
                            applicablePackages: formData.applicablePackages.filter((p) => p !== pkg)
                          });
                        }
                      }}
                      className="rounded text-teal-600 focus:ring-teal-500"
                    />
                    <span>{pkg}</span>
                  </label>
                );
              })}
            </div>
          </div>

          <div className="flex justify-end gap-2 pt-3 border-t border-slate-200">
            <Button type="button" variant="ghost" size="md" onClick={() => setIsModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" size="md">
              {editingOffer ? 'Update Offer' : 'Save & Publish Offer'}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
