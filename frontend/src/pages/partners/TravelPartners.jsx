import React, { useEffect, useState } from 'react';
import {
  Handshake,
  Plus,
  Search,
  Filter,
  CheckCircle2,
  Clock,
  Star,
  Building,
  Phone,
  Mail,
  Eye,
  Edit,
  FileCheck,
  Power,
  Trash2
} from 'lucide-react';
import { PageHeader } from '../../components/common/PageHeader';
import { MetricCard } from '../../components/common/MetricCard';
import { Badge } from '../../components/common/Badge';
import { Button } from '../../components/common/Button';
import { Modal } from '../../components/common/Modal';
import { Drawer } from '../../components/common/Drawer';
import { ConfirmDialog } from '../../components/common/ConfirmDialog';
import { EmptyState } from '../../components/common/EmptyState';
import { formatNumber } from '../../utils/formatters';
import { partnersApi } from '../../api/customerMarketingApi';
import { useAuth } from '../../context/AuthContext';
import { ROLES } from '../../utils/rolePermissions';

export const TravelPartners = () => {
  const { role } = useAuth();
  const canManagePartners = [ROLES.SUPER_ADMIN, ROLES.FRANCHISE_OWNER, ROLES.BRANCH_MANAGER].includes(role);
  const [partners, setPartners] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [modalError, setModalError] = useState('');
  const [saving, setSaving] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('All');

  // Modals & Drawers
  const [isAddOpen, setIsAddOpen] = useState(false);
  const [isEditOpen, setIsEditOpen] = useState(false);
  const [isDrawerOpen, setIsDrawerOpen] = useState(false);
  const [isDeleteConfirmOpen, setIsDeleteConfirmOpen] = useState(false);
  const [partnerToDelete, setPartnerToDelete] = useState(null);
  const [deleting, setDeleting] = useState(false);

  const [selectedPartner, setSelectedPartner] = useState(null);

  // Form state
  const [formData, setFormData] = useState({
    name: '',
    category: 'Hotels & Resorts',
    location: '',
    contactPerson: '',
    email: '',
    phone: '',
    commissionRate: '12.0%',
    contractExpiry: '2027-12-31'
  });

  const normalizePartner = (p) => ({
    id: p.partner_id || p.id,
    name: p.name || '',
    category: p.category || 'Hotels & Resorts',
    location: p.location || '',
    contactPerson: p.contactPerson || p.contact_person || '',
    email: p.email || '',
    phone: p.phone || '',
    commissionRate: p.commissionRate || (p.commission_rate != null ? `${p.commission_rate}%` : '0%'),
    contractStatus: p.contractStatus || p.contract_status || 'Active',
    contractExpiry: p.contractExpiry || p.contract_expiry || '',
    rating: Number(p.rating || 0),
    tripsHandled: Number(p.tripsHandled ?? p.trips_handled ?? 0)
  });

  const loadPartners = async () => {
    setLoading(true);
    setError('');
    try {
      const response = await partnersApi.getPartners();
      setPartners((response.partners || []).map(normalizePartner));
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to load travel partners.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadPartners();
  }, []);

  const filteredPartners = partners.filter((p) => {
    const matchesSearch =
      p.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
      p.location.toLowerCase().includes(searchQuery.toLowerCase()) ||
      p.contactPerson.toLowerCase().includes(searchQuery.toLowerCase());
    const matchesCat = categoryFilter === 'All' || p.category === categoryFilter;
    return matchesSearch && matchesCat;
  });

  const totalPartners = partners.length;
  const activePartners = partners.filter((p) => p.contractStatus === 'Active').length;
  const pendingAgreements = totalPartners - activePartners;
  const partnerCategories = [...new Set([
    'Hotels & Resorts', 'Airlines', 'Transport', 'Tour Guides',
    'Local Tour Services', 'Activities & Attractions', 'Cruise Operators',
    ...partners.map((partner) => partner.category).filter(Boolean)
  ])];

  // Handlers
  const handleOpenAdd = () => {
    setModalError('');
    setFormData({
      name: '',
      category: 'Hotels & Resorts',
      location: '',
      contactPerson: '',
      email: '',
      phone: '',
      commissionRate: '12.0%',
      contractExpiry: '2027-12-31'
    });
    setIsAddOpen(true);
  };

  const handleSaveAdd = async (e) => {
    e.preventDefault();
    if (!formData.name) return;
    setModalError('');
    const commissionLabel = String(formData.commissionRate).trim();
    const numericCommission = commissionLabel.includes('%')
      ? Number(commissionLabel.replace(/[^0-9.]/g, '')) || 0
      : 0;
    setSaving(true);
    try {
      await partnersApi.createPartner({
        name: formData.name,
        category: formData.category,
        location: formData.location,
        contactPerson: formData.contactPerson,
        email: formData.email,
        phone: formData.phone,
        commissionRate: numericCommission,
        commissionLabel,
        contractStatus: 'Active',
        contractExpiry: formData.contractExpiry
      });
      await loadPartners();
      setIsAddOpen(false);
    } catch (err) {
      setModalError(err.response?.data?.detail || 'Unable to register the partner.');
    } finally {
      setSaving(false);
    }
  };

  const handleOpenEdit = (p) => {
    setModalError('');
    setSelectedPartner(p);
    setFormData({ ...p });
    setIsEditOpen(true);
  };

  const handleSaveEdit = async (e) => {
    e.preventDefault();
    setModalError('');
    const commissionLabel = String(formData.commissionRate).trim();
    const numericCommission = commissionLabel.includes('%')
      ? Number(commissionLabel.replace(/[^0-9.]/g, '')) || 0
      : 0;
    setSaving(true);
    try {
      await partnersApi.updatePartner(selectedPartner.id, {
        name: formData.name,
        category: formData.category,
        location: formData.location,
        contactPerson: formData.contactPerson,
        email: formData.email,
        phone: formData.phone,
        commissionRate: numericCommission,
        commissionLabel,
        contractStatus: formData.contractStatus,
        contractExpiry: formData.contractExpiry
      });
      await loadPartners();
      setIsEditOpen(false);
    } catch (err) {
      setModalError(err.response?.data?.detail || 'Unable to update the partner.');
    } finally {
      setSaving(false);
    }
  };

  const handleOpenView = async (p) => {
    setError('');
    try {
      const detail = await partnersApi.getPartner(p.id);
      setSelectedPartner(normalizePartner(detail));
      setIsDrawerOpen(true);
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to load partner details.');
    }
  };

  const handleTogglePartnerStatus = async (partner) => {
    setError('');
    try {
      await partnersApi.setPartnerStatus(partner.id, partner.contractStatus !== 'Active');
      await loadPartners();
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to change partner status.');
    }
  };

  const handleDeletePartner = async () => {
    if (!partnerToDelete) return;
    setError('');
    setDeleting(true);
    try {
      await partnersApi.deletePartner(partnerToDelete.id);
      if (selectedPartner?.id === partnerToDelete.id) {
        setSelectedPartner(null);
        setIsDrawerOpen(false);
      }
      setIsDeleteConfirmOpen(false);
      setPartnerToDelete(null);
      await loadPartners();
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to delete the travel partner.');
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div data-tour-id="tour-partners-header">
      <PageHeader
        title="Travel Partners & Vendor Management"
        subtitle="Manage preferred hospitality chains, airline charters, local coach fleets, certified mountaineering guides, and commission agreements."
        breadcrumbs={[
          { label: 'Overview', href: '/dashboard' },
          { label: 'Travel Partners' }
        ]}
        actions={canManagePartners && (
          <Button variant="primary" size="md" icon={Plus} onClick={handleOpenAdd}>
            Register Partner Vendor
          </Button>
        )}
      />
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {error}
        </div>
      )}
      {loading && (
        <div className="rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-500">
          Loading travel partners...
        </div>
      )}

      {/* Top 3 KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <MetricCard
          title="Total Contracted Vendors"
          value={formatNumber(totalPartners)}
          subtext="Hotels, airlines & fleet"
          icon={Handshake}
          variant="teal"
        />

        <MetricCard
          title="Active Contract Agreements"
          value={formatNumber(activePartners)}
          subtext="Verified SLA & safety compliance"
          icon={CheckCircle2}
          variant="emerald"
        />

        <MetricCard
          title="Agreements Pending Renewal"
          value={formatNumber(pendingAgreements)}
          subtext="Expiring within 60 days"
          icon={Clock}
          variant="amber"
        />
      </div>

      {/* Directory Table Card */}
      <div data-tour-id="tour-partners-table" className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
        {/* Toolbar */}
        <div className="p-4 sm:p-5 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="relative w-full sm:w-80">
            <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Search partner name, location, contact..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full pl-9 pr-3.5 py-2 text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-xl focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </div>

          <div className="flex items-center gap-2">
            <Filter className="w-4 h-4 text-slate-400" />
            <select
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              className="text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-slate-700 focus:outline-none focus:ring-2 focus:ring-teal-500"
            >
              <option value="All">All Categories</option>
              {partnerCategories.map((category) => <option key={category} value={category}>{category}</option>)}
            </select>
          </div>
        </div>

        {/* Table */}
        {filteredPartners.length === 0 ? (
          <EmptyState
            title="No vendor partners found"
            description="Adjust your search criteria or register a new travel supplier."
            onReset={() => {
              setSearchQuery('');
              setCategoryFilter('All');
            }}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-500 uppercase tracking-wider text-[10px] border-b border-slate-200">
                <tr>
                  <th className="py-3 px-4 font-semibold">Vendor Partner</th>
                  <th className="py-3 px-4 font-semibold">Category</th>
                  <th className="py-3 px-4 font-semibold">Location Hub</th>
                  <th className="py-3 px-4 font-semibold">Contact Person</th>
                  <th className="py-3 px-4 font-semibold">Commission / Fee</th>
                  <th className="py-3 px-4 font-semibold">Trips Handled</th>
                  <th className="py-3 px-4 font-semibold">Rating</th>
                  <th className="py-3 px-4 font-semibold">Contract Status</th>
                  <th className="py-3 px-4 font-semibold text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredPartners.map((p) => (
                  <tr key={p.id} className="hover:bg-slate-50/80 transition-colors">
                    <td className="py-3.5 px-4 font-bold text-slate-900">{p.name}</td>
                    <td className="py-3.5 px-4">
                      <span className="text-slate-800 font-medium">{p.category}</span>
                    </td>
                    <td className="py-3.5 px-4 text-slate-600 truncate max-w-[160px]">{p.location}</td>
                    <td className="py-3.5 px-4">
                      <span className="text-slate-900 font-medium block">{p.contactPerson}</span>
                      <span className="text-[10px] text-slate-400 block">{p.phone}</span>
                    </td>
                    <td className="py-3.5 px-4 font-semibold text-teal-800">{p.commissionRate}</td>
                    <td className="py-3.5 px-4 text-slate-700 font-medium">{p.tripsHandled} Tours</td>
                    <td className="py-3.5 px-4 font-bold text-amber-600">★ {p.rating}</td>
                    <td className="py-3.5 px-4">
                      <Badge variant={p.contractStatus === 'Active' ? 'success' : 'warning'} size="sm" dot>
                        {p.contractStatus}
                      </Badge>
                    </td>
                    <td className="py-3.5 px-4 text-right">
                      <div className="flex items-center justify-end gap-1">
                        <button
                          onClick={() => handleOpenView(p)}
                          className="p-1.5 text-slate-500 hover:text-teal-600 hover:bg-slate-100 rounded-lg"
                          title="View SLA & Contract"
                        >
                          <Eye className="w-4 h-4" />
                        </button>
                        {canManagePartners && <button
                          onClick={() => handleOpenEdit(p)}
                          className="p-1.5 text-slate-500 hover:text-blue-600 hover:bg-slate-100 rounded-lg"
                          title="Edit Partner"
                        >
                          <Edit className="w-4 h-4" />
                        </button>}
                        {canManagePartners && <button
                          onClick={() => handleTogglePartnerStatus(p)}
                          className={`p-1.5 rounded-lg ${p.contractStatus === 'Active' ? 'text-slate-500 hover:text-rose-600 hover:bg-rose-50' : 'text-emerald-600 hover:bg-emerald-50'}`}
                          title={p.contractStatus === 'Active' ? 'Deactivate partner' : 'Activate partner'}
                        >
                          <Power className="w-4 h-4" />
                        </button>}
                        {canManagePartners && <button
                          onClick={() => { setPartnerToDelete(p); setIsDeleteConfirmOpen(true); }}
                          className="p-1.5 text-slate-500 hover:text-rose-600 hover:bg-rose-50 rounded-lg"
                          title="Delete Partner"
                          aria-label={`Delete ${p.name}`}
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Add Partner Modal */}
      {canManagePartners && <Modal
        isOpen={isAddOpen}
        onClose={() => { setIsAddOpen(false); setModalError(''); }}
        title="Register Travel Vendor Partner"
        subtitle="Add a new hospitality, airline, or transport partner with contract agreements."
        footer={
          <>
            <Button variant="secondary" size="sm" onClick={() => { setIsAddOpen(false); setModalError(''); }}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" type="submit" form="create-partner-form" loading={saving}>
              Save Vendor
            </Button>
          </>
        }
      >
        <form id="create-partner-form" onSubmit={handleSaveAdd} className="space-y-4 text-xs sm:text-sm">
          {modalError && (
            <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700" role="alert">
              {modalError}
            </div>
          )}
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Company / Partner Name *</label>
            <input
              type="text"
              required
              value={formData.name}
              onChange={(e) => setFormData({ ...formData, name: e.target.value })}
              placeholder="e.g. Radisson Blu Resort Goa"
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Category</label>
              <input
                type="text"
                value={formData.category}
                onChange={(e) => setFormData({ ...formData, category: e.target.value })}
                list="travel-partner-categories"
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
              <datalist id="travel-partner-categories">
                {partnerCategories.map((category) => <option key={category} value={category} />)}
              </datalist>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Operating Location</label>
              <input
                type="text"
                value={formData.location}
                onChange={(e) => setFormData({ ...formData, location: e.target.value })}
                placeholder="e.g. South Goa"
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Contact Representative</label>
              <input
                type="text"
                value={formData.contactPerson}
                onChange={(e) => setFormData({ ...formData, contactPerson: e.target.value })}
                placeholder="Full name"
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Direct Phone</label>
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
              <label className="block text-xs font-semibold text-slate-700 mb-1">Email</label>
              <input
                type="email"
                value={formData.email}
                onChange={(e) => setFormData({ ...formData, email: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Contract Expiry</label>
              <input
                type="date"
                value={formData.contractExpiry}
                onChange={(e) => setFormData({ ...formData, contractExpiry: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
          </div>
        </form>
      </Modal>}

      {/* Edit Partner Modal */}
      {canManagePartners && <Modal
        isOpen={isEditOpen}
        onClose={() => { setIsEditOpen(false); setModalError(''); }}
        title={`Edit ${selectedPartner?.name}`}
        subtitle="Update partner coordinates or commission rate."
        footer={
          <>
            <Button variant="secondary" size="sm" onClick={() => { setIsEditOpen(false); setModalError(''); }}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" type="submit" form="edit-partner-form" loading={saving}>
              Update Partner
            </Button>
          </>
        }
      >
        <form id="edit-partner-form" onSubmit={handleSaveEdit} className="space-y-4 text-xs sm:text-sm">
          {modalError && (
            <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700" role="alert">
              {modalError}
            </div>
          )}
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Partner Name</label>
            <input
              type="text"
              required
              value={formData.name}
              onChange={(e) => setFormData({ ...formData, name: e.target.value })}
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Category</label>
              <input
                type="text"
                list="travel-partner-categories"
                value={formData.category}
                onChange={(e) => setFormData({ ...formData, category: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Location</label>
              <input
                type="text"
                value={formData.location}
                onChange={(e) => setFormData({ ...formData, location: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Commission Rate</label>
              <input
                type="text"
                value={formData.commissionRate}
                onChange={(e) => setFormData({ ...formData, commissionRate: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Phone</label>
              <input
                type="text"
                value={formData.phone}
                onChange={(e) => setFormData({ ...formData, phone: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Contact Person</label>
              <input
                type="text"
                value={formData.contactPerson}
                onChange={(e) => setFormData({ ...formData, contactPerson: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Email</label>
              <input
                type="email"
                value={formData.email}
                onChange={(e) => setFormData({ ...formData, email: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Contract Status</label>
              <select
                value={formData.contractStatus || 'Active'}
                onChange={(e) => setFormData({ ...formData, contractStatus: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              >
                <option>Active</option>
                <option>Pending Renewal</option>
                <option>Inactive</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Contract Expiry</label>
              <input
                type="date"
                value={formData.contractExpiry}
                onChange={(e) => setFormData({ ...formData, contractExpiry: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
          </div>
        </form>
      </Modal>}

      {/* Partner Details Drawer */}
      <Drawer
        isOpen={isDrawerOpen}
        onClose={() => setIsDrawerOpen(false)}
        title={selectedPartner?.name}
        subtitle={`${selectedPartner?.category} &bull; ${selectedPartner?.location}`}
      >
        {selectedPartner && (
          <div className="space-y-6 text-xs sm:text-sm">
            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 flex items-center justify-between">
              <div>
                <span className="text-xs text-slate-500 block">Performance Rating</span>
                <span className="text-xl font-bold text-amber-600">★ {selectedPartner.rating} / 5.0</span>
              </div>
              <Badge variant={selectedPartner.contractStatus === 'Active' ? 'success' : 'warning'} size="md">
                {selectedPartner.contractStatus}
              </Badge>
            </div>

            <div className="space-y-2">
              <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700">Contract & Terms</h4>
              <div className="p-3.5 rounded-xl border border-slate-100 bg-white space-y-2">
                <div className="flex justify-between">
                  <span className="text-slate-500">Commission / Fee:</span>
                  <span className="font-bold text-teal-800">{selectedPartner.commissionRate}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Contact Representative:</span>
                  <span className="font-semibold text-slate-800">{selectedPartner.contactPerson}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Email:</span>
                  <span className="text-slate-700">{selectedPartner.email}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Phone:</span>
                  <span className="text-slate-700">{selectedPartner.phone}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Contract Expiry:</span>
                  <span className="text-slate-800 font-medium">{selectedPartner.contractExpiry}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Trips Dispatched:</span>
                  <span className="font-bold text-slate-900">{selectedPartner.tripsHandled} Tours</span>
                </div>
              </div>
            </div>
          </div>
        )}
      </Drawer>
      {canManagePartners && <ConfirmDialog
        isOpen={isDeleteConfirmOpen}
        onClose={() => { if (!deleting) { setIsDeleteConfirmOpen(false); setPartnerToDelete(null); } }}
        onConfirm={handleDeletePartner}
        title="Delete Travel Partner"
        message={`Permanently delete "${partnerToDelete?.name}" from the partner directory? This action cannot be undone.`}
        confirmVariant="danger"
        confirmText="Delete Partner"
        loading={deleting}
      />}
    </div>
  );
};
