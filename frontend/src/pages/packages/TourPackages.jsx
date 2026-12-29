import React, { useEffect, useState } from 'react';
import {
  Palmtree,
  Plus,
  Search,
  Filter,
  Calendar,
  Clock,
  IndianRupee,
  Users,
  Eye,
  Edit,
  Power,
  CheckCircle2,
  AlertCircle,
  MapPin,
  Sparkles,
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
import { formatCurrency, formatNumber } from '../../utils/formatters';
import { packagesApi } from '../../api/customerMarketingApi';
import { useAuth } from '../../context/AuthContext';
import { ROLES } from '../../utils/rolePermissions';

const HAMPI_IMAGE_CREDIT_URL = 'https://commons.wikimedia.org/wiki/File:Wide_angle_of_Galigopuram_of_Virupaksha_Temple,_Hampi_(04)_(cropped).jpg';

const getGalleryImageUrls = (value) => {
  const entries = Array.isArray(value) ? value : String(value || '').split(/\r?\n/);
  return entries.map((entry) => String(entry).trim()).filter(Boolean);
};

const isValidImageUrl = (value) => {
  try {
    const url = new URL(value);
    return url.protocol === 'https:' && Boolean(url.hostname);
  } catch {
    return false;
  }
};

const PackageImage = ({ src, alt, className = '' }) => {
  const [unavailable, setUnavailable] = useState(false);
  useEffect(() => setUnavailable(false), [src]);
  if (!src || unavailable) {
    return (
      <div className={`${className} flex items-center justify-center bg-slate-100 text-xs text-slate-500`} role="img" aria-label={`${alt}: image unavailable`}>
        Image unavailable
      </div>
    );
  }
  return <img src={src} alt={alt} loading="lazy" decoding="async" className={className} onError={() => setUnavailable(true)} />;
};

const PackageImageFields = ({ formData, setFormData }) => {
  const galleryImages = getGalleryImageUrls(formData.galleryImages);
  return (
    <div className="space-y-3">
      <div>
        <label className="block text-xs font-semibold text-slate-700 mb-1">Primary Image URL (HTTPS)</label>
        <input
          type="url"
          value={formData.image || ''}
          onChange={(event) => setFormData({ ...formData, image: event.target.value })}
          placeholder="https://example.com/package-image.jpg"
          className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-xs"
        />
        <PackageImage src={formData.image} alt={`${formData.name || 'Package'} primary preview`} className="mt-2 h-32 w-full rounded-xl object-contain" />
      </div>
      <div>
        <label className="block text-xs font-semibold text-slate-700 mb-1">Gallery Image URLs (one HTTPS URL per line, up to 12)</label>
        <textarea
          rows={3}
          value={Array.isArray(formData.galleryImages) ? formData.galleryImages.join('\n') : formData.galleryImages || ''}
          onChange={(event) => setFormData({ ...formData, galleryImages: event.target.value })}
          className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-xs"
        />
        {galleryImages.length > 0 && (
          <div className="mt-2 grid grid-cols-3 gap-2">
            {galleryImages.map((url, index) => (
              <PackageImage key={`${url}-${index}`} src={url} alt={`${formData.name || 'Package'} gallery preview ${index + 1}`} className="h-20 w-full rounded-lg object-cover" />
            ))}
          </div>
        )}
      </div>
    </div>
  );
};

const PackagePolicyFields = ({ formData, setFormData }) => (
  <>
    <div className="grid grid-cols-2 gap-3">
      {[
        ['minimumGroupSize', 'Minimum Group Size'],
        ['maximumGroupSize', 'Maximum Group Size']
      ].map(([field, label]) => (
        <div key={field}>
          <label className="block text-xs font-semibold text-slate-700 mb-1">{label}</label>
          <input
            type="number"
            min="1"
            required
            value={formData[field]}
            onChange={(event) => setFormData({ ...formData, [field]: event.target.value })}
            className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
          />
        </div>
      ))}
    </div>
    <div className="grid grid-cols-2 gap-3">
      {[
        ['accommodationCategory', 'Accommodation Category'],
        ['mealPlan', 'Meal Plan'],
        ['transportationDetails', 'Transportation Details']
      ].map(([field, label]) => (
        <div key={field}>
          <label className="block text-xs font-semibold text-slate-700 mb-1">{label}</label>
          <input
            type="text"
            value={formData[field] || ''}
            onChange={(event) => setFormData({ ...formData, [field]: event.target.value })}
            className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
          />
        </div>
      ))}
    </div>
    <div className="grid grid-cols-2 gap-3">
      {[
        ['exclusions', 'Exclusions (one per line)'],
        ['termsConditions', 'Terms & Conditions'],
        ['cancellationPolicy', 'Cancellation Policy']
      ].map(([field, label]) => (
        <div key={field}>
          <label className="block text-xs font-semibold text-slate-700 mb-1">{label}</label>
          <textarea
            rows={3}
            value={Array.isArray(formData[field]) ? formData[field].join('\n') : formData[field] || ''}
            onChange={(event) => setFormData({ ...formData, [field]: event.target.value })}
            className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
          />
        </div>
      ))}
    </div>
  </>
);

const getDefaultDepartureDate = () => {
  const date = new Date();
  date.setDate(date.getDate() + 30);
  return date.toISOString().slice(0, 10);
};

export const TourPackages = () => {
  const { role } = useAuth();
  const canManagePackages = role !== ROLES.STAFF;
  const [packages, setPackages] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('All');
  const packageCategories = [...new Set([
    'Beach & Leisure',
    'Nature & Wellness',
    'Adventure & Mountains',
    'Culture & Heritage',
    'Romance & Scenic',
    'Island Adventure',
    'Wildlife & Safaris',
    'Pilgrimage & Spiritual',
    'Adventure & Trekking',
    'Island & Beach',
    'Wellness & Ayurveda',
    'Mountains & Nature',
    'City & Culinary',
    'International Escapes',
    ...packages.map((pkg) => pkg.category).filter(Boolean)
  ])];
  const destinationOptions = [
    'Goa', 'Kerala', 'Himachal Pradesh', 'Kashmir', 'Rajasthan',
    'Andaman Islands', 'Delhi - Agra - Jaipur', 'Ranthambore',
    'Varanasi', 'Ladakh', 'Hampi', 'Lakshadweep', 'Rishikesh',
    'Sikkim & Darjeeling', 'Mumbai', 'Nepal'
  ];

  // Modals & Drawer
  const [isAddOpen, setIsAddOpen] = useState(false);
  const [isEditOpen, setIsEditOpen] = useState(false);
  const [isDrawerOpen, setIsDrawerOpen] = useState(false);
  const [isConfirmOpen, setIsConfirmOpen] = useState(false);
  const [isDeleteConfirmOpen, setIsDeleteConfirmOpen] = useState(false);
  const [isDeletingPackage, setIsDeletingPackage] = useState(false);

  const [selectedPackage, setSelectedPackage] = useState(null);
  const [actionPackage, setActionPackage] = useState(null);
  const [packageToDelete, setPackageToDelete] = useState(null);

  // Form state
  const [formData, setFormData] = useState({
    name: '',
    code: '',
    destination: '',
    category: 'Beach & Leisure',
    duration: '5 Days / 4 Nights',
    price: 25000,
    totalSlots: 30,
    nextDeparture: getDefaultDepartureDate(),
    image: '',
    galleryImages: [],
    description: '',
    highlights: [],
    inclusions: [],
    exclusions: [],
    termsConditions: '',
    cancellationPolicy: '',
    accommodationCategory: '',
    mealPlan: '',
    transportationDetails: '',
    minimumGroupSize: 1,
    maximumGroupSize: 100
  });

  const normalizePackage = (pkg) => ({
    id: pkg.package_id || pkg.id,
    code: pkg.code || pkg.package_id || '',
    name: pkg.name || '',
    destination: pkg.destination || pkg.destinations || '',
    category: pkg.category || 'General',
    duration: pkg.duration || '5 Days / 4 Nights',
    price: Number(pkg.price ?? pkg.base_price ?? 0),
    totalSlots: Number(pkg.totalSlots ?? pkg.total_slots ?? 0),
    bookedSlots: Number(pkg.bookedSlots ?? pkg.booked_slots ?? 0),
    availableSlots: Number(pkg.availableSlots ?? pkg.available_slots ?? 0),
    status: pkg.status || (pkg.is_active ? 'Active' : 'Seasonal'),
    nextDeparture: pkg.nextDeparture || pkg.next_departure || 'To be announced',
    image: pkg.image || '',
    galleryImages: Array.isArray(pkg.galleryImages) ? pkg.galleryImages : [],
    description: pkg.description || '',
    highlights: Array.isArray(pkg.highlights) ? pkg.highlights : [],
    inclusions: Array.isArray(pkg.inclusions) ? pkg.inclusions : [],
    exclusions: Array.isArray(pkg.exclusions) ? pkg.exclusions : [],
    termsConditions: pkg.termsConditions || pkg.terms_conditions || '',
    cancellationPolicy: pkg.cancellationPolicy || pkg.cancellation_policy || '',
    accommodationCategory: pkg.accommodationCategory || pkg.accommodation_category || '',
    mealPlan: pkg.mealPlan || pkg.meal_plan || '',
    transportationDetails: pkg.transportationDetails || pkg.transportation_details || '',
    minimumGroupSize: Number(pkg.minimumGroupSize ?? pkg.minimum_group_size ?? 1),
    maximumGroupSize: Number(pkg.maximumGroupSize ?? pkg.maximum_group_size ?? 100)
  });

  const loadPackages = async () => {
    setLoading(true);
    setError('');
    try {
      const response = await packagesApi.getPackages();
      setPackages((response.packages || []).map(normalizePackage));
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to load tour packages.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadPackages();
  }, []);

  // Filtered packages
  const filteredPackages = packages.filter((pkg) => {
    const matchesSearch =
      pkg.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
      pkg.destination.toLowerCase().includes(searchQuery.toLowerCase()) ||
      pkg.code.toLowerCase().includes(searchQuery.toLowerCase());
    const matchesCategory = categoryFilter === 'All' || pkg.category === categoryFilter;
    return matchesSearch && matchesCategory;
  });

  const totalPackages = packages.length;
  const activePackages = packages.filter((p) => p.status === 'Active').length;
  const availableSeats = packages.reduce((acc, p) => acc + p.availableSlots, 0);
  const upcomingDepartures = packages.filter((pkg) => {
    const departure = new Date(pkg.nextDeparture);
    const now = new Date();
    const inThirtyDays = new Date();
    inThirtyDays.setDate(now.getDate() + 30);
    return !Number.isNaN(departure.getTime()) && departure >= now && departure <= inThirtyDays;
  }).length;

  // Handlers
  const handleOpenAdd = () => {
    setFormData({
      name: '',
      code: `PKG-NEW-${Date.now().toString().slice(-3)}`,
      destination: '',
      category: 'Beach & Leisure',
      duration: '5 Days / 4 Nights',
      price: 28000,
      totalSlots: 30,
      nextDeparture: getDefaultDepartureDate(),
      image: '',
      galleryImages: [],
      description: 'Exclusive regional guided itinerary with deluxe hotel stays and sightseeing.',
      highlights: [],
      inclusions: [],
      exclusions: [],
      termsConditions: '',
      cancellationPolicy: '',
      accommodationCategory: '',
      mealPlan: '',
      transportationDetails: '',
      minimumGroupSize: 1,
      maximumGroupSize: 100
    });
    setIsAddOpen(true);
  };

  const handleSaveAdd = async (e) => {
    e.preventDefault();
    if (!formData.name || !formData.destination) return;
    setError('');
    if (Number(formData.minimumGroupSize) > Number(formData.maximumGroupSize)) {
      setError('Minimum group size cannot exceed maximum group size.');
      return;
    }
    const galleryImages = getGalleryImageUrls(formData.galleryImages);
    if ((formData.image && !isValidImageUrl(formData.image.trim())) || galleryImages.some((url) => !isValidImageUrl(url))) {
      setError('Package images must be valid HTTPS URLs.');
      return;
    }
    if (galleryImages.length > 12) {
      setError('A package can have at most 12 gallery images.');
      return;
    }
    try {
      await packagesApi.createPackage({
        name: formData.name,
        code: formData.code,
        destination: formData.destination,
        category: formData.category,
        duration: formData.duration,
        price: Number(formData.price),
        totalSlots: Number(formData.totalSlots),
        bookedSlots: 0,
        status: 'Active',
        nextDeparture: formData.nextDeparture,
        image: formData.image.trim() || null,
        galleryImages,
        description: formData.description,
        highlights: String(formData.highlights || '').split(/\r?\n/).map((value) => value.trim()).filter(Boolean),
        inclusions: String(formData.inclusions || '').split(/\r?\n/).map((value) => value.trim()).filter(Boolean),
        exclusions: String(formData.exclusions || '').split(/\r?\n/).map((value) => value.trim()).filter(Boolean),
        termsConditions: formData.termsConditions,
        cancellationPolicy: formData.cancellationPolicy,
        accommodationCategory: formData.accommodationCategory,
        mealPlan: formData.mealPlan,
        transportationDetails: formData.transportationDetails,
        minimumGroupSize: Number(formData.minimumGroupSize),
        maximumGroupSize: Number(formData.maximumGroupSize)
      });
      await loadPackages();
      setIsAddOpen(false);
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to create the package.');
    }
  };

  const handleOpenEdit = (pkg) => {
    setSelectedPackage(pkg);
    setFormData({ ...pkg });
    setIsEditOpen(true);
  };

  const handleSaveEdit = async (e) => {
    e.preventDefault();
    setError('');
    if (Number(formData.minimumGroupSize) > Number(formData.maximumGroupSize)) {
      setError('Minimum group size cannot exceed maximum group size.');
      return;
    }
    const galleryImages = getGalleryImageUrls(formData.galleryImages);
    if ((formData.image && !isValidImageUrl(formData.image.trim())) || galleryImages.some((url) => !isValidImageUrl(url))) {
      setError('Package images must be valid HTTPS URLs.');
      return;
    }
    if (galleryImages.length > 12) {
      setError('A package can have at most 12 gallery images.');
      return;
    }
    try {
      await packagesApi.updatePackage(selectedPackage.id, {
        name: formData.name,
        code: formData.code,
        destination: formData.destination,
        category: formData.category,
        duration: formData.duration,
        price: Number(formData.price),
        totalSlots: Number(formData.totalSlots),
        status: formData.status,
        nextDeparture: formData.nextDeparture,
        image: formData.image.trim() || null,
        galleryImages,
        description: formData.description,
        highlights: Array.isArray(formData.highlights) ? formData.highlights : String(formData.highlights || '').split(/\r?\n/).map((value) => value.trim()).filter(Boolean),
        inclusions: Array.isArray(formData.inclusions) ? formData.inclusions : String(formData.inclusions || '').split(/\r?\n/).map((value) => value.trim()).filter(Boolean),
        exclusions: Array.isArray(formData.exclusions) ? formData.exclusions : String(formData.exclusions || '').split(/\r?\n/).map((value) => value.trim()).filter(Boolean),
        termsConditions: formData.termsConditions,
        cancellationPolicy: formData.cancellationPolicy,
        accommodationCategory: formData.accommodationCategory,
        mealPlan: formData.mealPlan,
        transportationDetails: formData.transportationDetails,
        minimumGroupSize: Number(formData.minimumGroupSize),
        maximumGroupSize: Number(formData.maximumGroupSize)
      });
      await loadPackages();
      setIsEditOpen(false);
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to update the package.');
    }
  };

  const handleOpenView = (pkg) => {
    setSelectedPackage(pkg);
    setIsDrawerOpen(true);
  };

  const handleToggleStatus = (pkg) => {
    setActionPackage(pkg);
    setIsConfirmOpen(true);
  };

  const confirmToggleStatus = async () => {
    if (!actionPackage) return;
    setError('');
    try {
      await packagesApi.setPackageStatus(
        actionPackage.id,
        actionPackage.status === 'Active' ? 'Seasonal' : 'Active'
      );
      await loadPackages();
      setIsConfirmOpen(false);
      setActionPackage(null);
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to change package status.');
      setIsConfirmOpen(false);
    }
  };

  const confirmDeletePackage = async () => {
    if (!packageToDelete) return;
    setError('');
    setIsDeletingPackage(true);
    try {
      await packagesApi.deletePackage(packageToDelete.id);
      await loadPackages();
      if (selectedPackage?.id === packageToDelete.id) {
        setSelectedPackage(null);
        setIsDrawerOpen(false);
      }
      setIsDeleteConfirmOpen(false);
      setPackageToDelete(null);
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to delete the package.');
    } finally {
      setIsDeletingPackage(false);
    }
  };

  return (
    <div className="space-y-6">
      <div data-tour-id="tour-packages-header">
      <PageHeader
        title="Tour Packages & Availability Agent"
        subtitle="Manage holiday packages, pricing, departure schedules, and real-time seat allotments across Goa, Kerala, Himachal, and Kashmir."
        breadcrumbs={[
          { label: 'Overview', href: '/dashboard' },
          { label: 'Tour Packages' }
        ]}
        actions={canManagePackages && (
          <Button variant="primary" size="md" icon={Plus} onClick={handleOpenAdd}>
            Create New Package
          </Button>
        )}
      />
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {typeof error === 'string' ? error : 'An unexpected error occurred.'}
        </div>
      )}
      {loading && (
        <div className="rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-500">
          Loading tour packages...
        </div>
      )}

      {/* Top 4 KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricCard
          title="Total Packages Catalog"
          value={formatNumber(totalPackages)}
          subtext="Domestic & regional tours"
          icon={Palmtree}
          variant="teal"
        />

        <MetricCard
          title="Active Bookable Packages"
          value={formatNumber(activePackages)}
          subtext="Open for customer booking"
          icon={CheckCircle2}
          variant="emerald"
        />

        <MetricCard
          title="Total Available Seats"
          value={`${formatNumber(availableSeats)} Seats`}
          subtext="Unsold across all packages"
          icon={Users}
          variant="indigo"
        />

        <MetricCard
          title="Upcoming Departures"
          value={`${formatNumber(upcomingDepartures)} Packages`}
          subtext="Next 30 days schedule"
          icon={Calendar}
          variant="navy"
        />
      </div>

      {/* Filter and Search Bar */}
      <div className="p-4 bg-white rounded-2xl border border-slate-200/80 shadow-sm flex flex-col sm:flex-row items-center justify-between gap-3">
        <div className="relative w-full sm:w-96">
          <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            placeholder="Search package name, destination, code..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full pl-9 pr-3.5 py-2 text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-xl focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
          />
        </div>

        <div className="flex items-center gap-2 w-full sm:w-auto">
          <Filter className="w-4 h-4 text-slate-400" />
          <select
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            className="text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-slate-700 focus:outline-none focus:ring-2 focus:ring-teal-500 w-full sm:w-auto"
          >
            <option value="All">All Categories</option>
            {packageCategories.map((category) => <option key={category} value={category}>{category}</option>)}
          </select>
        </div>
      </div>

      {/* Packages Grid */}
      {filteredPackages.length === 0 ? (
        <EmptyState
          title="No packages match your search"
          description="Try clearing your filters to see the complete holiday tour catalog."
          onReset={() => {
            setSearchQuery('');
            setCategoryFilter('All');
          }}
        />
      ) : (
        <div data-tour-id="tour-packages-table" className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {filteredPackages.map((pkg) => {
            const fillPercent = ((pkg.totalSlots - pkg.availableSlots) / pkg.totalSlots) * 100;
            const isLowInventory = pkg.availableSlots <= 4;

            return (
              <div
                key={pkg.id}
                className="bg-white rounded-2xl border border-slate-200/80 shadow-sm hover:shadow-md transition-all overflow-hidden flex flex-col group"
              >
                {/* Image & Badges */}
                <div className="relative h-48 w-full overflow-hidden bg-slate-100">
                  <PackageImage
                    src={pkg.image}
                    alt={pkg.name}
                    className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-500"
                  />
                  {pkg.image.includes('Virupaksha_Temple') && (
                    <a
                      href={HAMPI_IMAGE_CREDIT_URL}
                      target="_blank"
                      rel="noreferrer"
                      className="absolute bottom-2 left-2 rounded bg-white/90 px-1.5 py-1 text-[9px] text-slate-700"
                      title="Photo by iMahesh, licensed under CC BY-SA 4.0"
                    >
                      Photo: iMahesh / CC BY-SA 4.0
                    </a>
                  )}
                  <div className="absolute top-3 left-3 flex gap-2">
                    <Badge variant="navy" size="sm" className="bg-navy-950/80 backdrop-blur-xs text-white">
                      {pkg.destination}
                    </Badge>
                  </div>
                  <div className="absolute top-3 right-3">
                    <Badge variant={pkg.status === 'Active' ? 'success' : 'default'} size="sm">
                      {pkg.status}
                    </Badge>
                  </div>

                  <div className="absolute bottom-3 right-3 bg-white/95 backdrop-blur-xs px-2.5 py-1 rounded-lg text-slate-900 font-bold text-sm shadow-sm flex items-center">
                    {formatCurrency(pkg.price)}
                    <span className="text-[10px] text-slate-500 font-normal ml-1">/ person</span>
                  </div>
                </div>

                {/* Content */}
                <div className="p-5 flex-1 flex flex-col justify-between space-y-4">
                  <div>
                    <div className="flex items-center justify-between text-[11px] text-slate-400 mb-1">
                      <span>{pkg.code}</span>
                      <span>{pkg.category}</span>
                    </div>

                    <h3 className="text-base font-bold text-slate-900 leading-snug group-hover:text-teal-600 transition-colors">
                      {pkg.name}
                    </h3>

                    <p className="text-xs text-slate-500 mt-1.5 line-clamp-2 leading-relaxed">
                      {pkg.description}
                    </p>

                    <div className="flex items-center gap-4 text-xs text-slate-600 mt-3 pt-3 border-t border-slate-100">
                      <span className="flex items-center gap-1.5">
                        <Clock className="w-3.5 h-3.5 text-slate-400" />
                        {pkg.duration}
                      </span>
                      <span className="flex items-center gap-1.5">
                        <Calendar className="w-3.5 h-3.5 text-slate-400" />
                        Next: {pkg.nextDeparture}
                      </span>
                    </div>
                  </div>

                  {/* Seat Availability Tracker */}
                  <div className="space-y-1.5 pt-2">
                    <div className="flex items-center justify-between text-xs">
                      <span className="text-slate-500">Seat Availability:</span>
                      <span className={`font-bold ${isLowInventory ? 'text-rose-600' : 'text-slate-800'}`}>
                        {pkg.availableSlots} of {pkg.totalSlots} slots left
                      </span>
                    </div>
                    <div className="w-full bg-slate-100 h-2 rounded-full overflow-hidden">
                      <div
                        className={`h-full rounded-full transition-all duration-300 ${
                          isLowInventory ? 'bg-rose-500' : fillPercent >= 75 ? 'bg-amber-500' : 'bg-teal-500'
                        }`}
                        style={{ width: `${fillPercent}%` }}
                      />
                    </div>
                  </div>

                  {/* Action Buttons */}
                  <div className="pt-2 border-t border-slate-100 flex items-center justify-between gap-2">
                    <Button
                      variant="secondary"
                      size="sm"
                      icon={Eye}
                      onClick={() => handleOpenView(pkg)}
                      className="flex-1"
                    >
                      Details
                    </Button>

                    {canManagePackages && (
                      <>
                        <Button
                          variant="ghost"
                          size="sm"
                          icon={Edit}
                          onClick={() => handleOpenEdit(pkg)}
                        >
                          Edit
                        </Button>

                        <button
                          onClick={() => handleToggleStatus(pkg)}
                          className={`p-2 rounded-lg text-xs font-medium border ${
                            pkg.status === 'Active'
                              ? 'border-slate-200 text-slate-600 hover:text-rose-600 hover:bg-rose-50'
                              : 'border-emerald-200 text-emerald-700 bg-emerald-50 hover:bg-emerald-100'
                          }`}
                          title={pkg.status === 'Active' ? 'Set as Seasonal' : 'Activate Package'}
                        >
                          <Power className="w-4 h-4" />
                        </button>
                        <button
                          onClick={() => {
                            setPackageToDelete(pkg);
                            setIsDeleteConfirmOpen(true);
                          }}
                          className="p-2 rounded-lg text-rose-600 hover:bg-rose-50 border border-transparent hover:border-rose-200"
                          title="Delete package"
                          aria-label={`Delete ${pkg.name}`}
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Add Package Modal */}
      {canManagePackages && <Modal
        isOpen={isAddOpen}
        onClose={() => setIsAddOpen(false)}
        title="Add New Tour Package"
        subtitle="Publish a new travel package with departure schedule and seat allocations."
        footer={
          <>
            <Button variant="secondary" size="sm" onClick={() => setIsAddOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" type="submit" form="add-tour-package-form">
              Save Package
            </Button>
          </>
        }
      >
        <form id="add-tour-package-form" onSubmit={handleSaveAdd} className="space-y-4 text-xs sm:text-sm">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Package Title *</label>
            <input
              type="text"
              required
              value={formData.name}
              onChange={(e) => setFormData({ ...formData, name: e.target.value })}
              placeholder="e.g. Kashmir Autumn Chinar Explorer"
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Package Code</label>
            <input
              type="text"
              required
              value={formData.code}
              onChange={(e) => setFormData({ ...formData, code: e.target.value })}
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
            />
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Destination *</label>
              <input
                type="text"
                required
                value={formData.destination}
                onChange={(e) => setFormData({ ...formData, destination: e.target.value })}
                list="tour-package-destinations"
                placeholder="e.g. Kashmir"
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
              />
              <datalist id="tour-package-destinations">
                {destinationOptions.map((destination) => <option key={destination} value={destination} />)}
              </datalist>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Category</label>
              <input
                type="text"
                value={formData.category}
                onChange={(e) => setFormData({ ...formData, category: e.target.value })}
                list="tour-package-categories"
                placeholder="e.g. Wildlife & Safaris"
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
              />
              <datalist id="tour-package-categories">
                {packageCategories.map((category) => <option key={category} value={category} />)}
              </datalist>
            </div>
          </div>

          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Duration</label>
              <input
                type="text"
                value={formData.duration}
                onChange={(e) => setFormData({ ...formData, duration: e.target.value })}
                placeholder="5 Days / 4 Nights"
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Price (₹)</label>
              <input
                type="number"
                min="0"
                step="0.01"
                value={formData.price}
                onChange={(e) => setFormData({ ...formData, price: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Total Slots</label>
              <input
                type="number"
                min="0"
                value={formData.totalSlots}
                onChange={(e) => setFormData({ ...formData, totalSlots: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
          </div>

          <PackageImageFields formData={formData} setFormData={setFormData} />

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Next Departure</label>
            <input
              type="date"
              value={formData.nextDeparture}
              onChange={(e) => setFormData({ ...formData, nextDeparture: e.target.value })}
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-xs"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Short Description</label>
            <textarea
              rows={3}
              value={formData.description}
              onChange={(e) => setFormData({ ...formData, description: e.target.value })}
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Highlights (one per line)</label>
              <textarea
                rows={3}
                value={Array.isArray(formData.highlights) ? formData.highlights.join('\n') : formData.highlights}
                onChange={(e) => setFormData({ ...formData, highlights: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Inclusions (one per line)</label>
              <textarea
                rows={3}
                value={Array.isArray(formData.inclusions) ? formData.inclusions.join('\n') : formData.inclusions}
                onChange={(e) => setFormData({ ...formData, inclusions: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
          </div>
          <PackagePolicyFields formData={formData} setFormData={setFormData} />
        </form>
      </Modal>}

      {/* Edit Package Modal */}
      {canManagePackages && <Modal
        isOpen={isEditOpen}
        onClose={() => setIsEditOpen(false)}
        title={`Edit ${selectedPackage?.name}`}
        subtitle="Modify package pricing, duration, or available departure slots."
        footer={
          <>
            <Button variant="secondary" size="sm" onClick={() => setIsEditOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" type="submit" form="edit-tour-package-form">
              Update Package
            </Button>
          </>
        }
      >
        <form id="edit-tour-package-form" onSubmit={handleSaveEdit} className="space-y-4 text-xs sm:text-sm">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Package Title</label>
            <input
              type="text"
              value={formData.name}
              onChange={(e) => setFormData({ ...formData, name: e.target.value })}
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Package Code</label>
            <input
              type="text"
              value={formData.code}
              onChange={(e) => setFormData({ ...formData, code: e.target.value })}
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Destination</label>
              <input
                type="text"
                required
                value={formData.destination}
                onChange={(e) => setFormData({ ...formData, destination: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Category</label>
              <input
                type="text"
                list="tour-package-categories"
                value={formData.category}
                onChange={(e) => setFormData({ ...formData, category: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Duration</label>
              <input
                type="text"
                value={formData.duration}
                onChange={(e) => setFormData({ ...formData, duration: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Price (₹)</label>
              <input
                type="number"
                min="0"
                step="0.01"
                value={formData.price}
                onChange={(e) => setFormData({ ...formData, price: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Total Slots</label>
              <input
                type="number"
                min={selectedPackage?.bookedSlots || 0}
                value={formData.totalSlots}
                onChange={(e) => setFormData({ ...formData, totalSlots: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
          </div>
          <PackageImageFields formData={formData} setFormData={setFormData} />
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Next Departure</label>
            <input
              type="date"
              value={formData.nextDeparture}
              onChange={(e) => setFormData({ ...formData, nextDeparture: e.target.value })}
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Description</label>
            <textarea
              rows={3}
              value={formData.description}
              onChange={(e) => setFormData({ ...formData, description: e.target.value })}
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Highlights (one per line)</label>
              <textarea
                rows={3}
                value={Array.isArray(formData.highlights) ? formData.highlights.join('\n') : formData.highlights}
                onChange={(e) => setFormData({ ...formData, highlights: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Inclusions (one per line)</label>
              <textarea
                rows={3}
                value={Array.isArray(formData.inclusions) ? formData.inclusions.join('\n') : formData.inclusions}
                onChange={(e) => setFormData({ ...formData, inclusions: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
          </div>
          <PackagePolicyFields formData={formData} setFormData={setFormData} />
        </form>
      </Modal>}

      {/* Package Details Drawer */}
      <Drawer
        isOpen={isDrawerOpen}
        onClose={() => setIsDrawerOpen(false)}
        title={selectedPackage?.name}
        subtitle={`${selectedPackage?.destination} &bull; ${selectedPackage?.duration}`}
      >
        {selectedPackage && (
          <div className="space-y-6 text-xs sm:text-sm">
            <PackageImage
              src={selectedPackage.image}
              alt={selectedPackage.name}
              className="w-full h-48 object-cover rounded-2xl shadow-sm"
            />
            {selectedPackage.image.includes('Virupaksha_Temple') && (
              <a
                href={HAMPI_IMAGE_CREDIT_URL}
                target="_blank"
                rel="noreferrer"
                className="text-xs text-slate-500 underline"
              >
                Photo by iMahesh, licensed under CC BY-SA 4.0 (Wikimedia Commons)
              </a>
            )}
            {selectedPackage.galleryImages.length > 0 && (
              <div className="grid grid-cols-2 gap-3">
                {selectedPackage.galleryImages.map((url, index) => (
                  <PackageImage
                    key={`${url}-${index}`}
                    src={url}
                    alt={`${selectedPackage.name} gallery image ${index + 1}`}
                    className="h-32 w-full rounded-xl object-cover"
                  />
                ))}
              </div>
            )}

            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 flex items-center justify-between">
              <div>
                <span className="text-xs text-slate-500 block">Package Price</span>
                <span className="text-xl font-bold text-slate-900">{formatCurrency(selectedPackage.price)}</span>
                <span className="text-[11px] text-slate-400"> / traveler</span>
              </div>
              <Badge variant={selectedPackage.status === 'Active' ? 'success' : 'default'} size="md">
                {selectedPackage.status}
              </Badge>
            </div>

            <div>
              <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 mb-2">Overview</h4>
              <p className="text-slate-600 leading-relaxed">{selectedPackage.description}</p>
            </div>

            {selectedPackage.highlights && (
              <div>
                <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 mb-2">Itinerary Highlights</h4>
                <div className="space-y-1.5">
                  {selectedPackage.highlights.map((h, i) => (
                    <div key={i} className="flex items-center gap-2 text-slate-700">
                      <CheckCircle2 className="w-3.5 h-3.5 text-teal-600 shrink-0" />
                      <span>{h}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {selectedPackage.inclusions && (
              <div>
                <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 mb-2">Package Inclusions</h4>
                <div className="p-3.5 rounded-xl bg-teal-50/50 border border-teal-100 space-y-1 text-slate-700">
                  {selectedPackage.inclusions.map((inc, i) => (
                    <div key={i} className="flex items-center gap-2 text-xs">
                      <Sparkles className="w-3 h-3 text-teal-600 shrink-0" />
                      <span>{inc}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
            {selectedPackage.exclusions?.length > 0 && (
              <div>
                <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 mb-2">Exclusions</h4>
                <div className="space-y-1 text-slate-700">
                  {selectedPackage.exclusions.map((item, index) => <p key={index}>{item}</p>)}
                </div>
              </div>
            )}
            <div className="grid grid-cols-2 gap-3 text-slate-700">
              {[
                ['Accommodation', selectedPackage.accommodationCategory],
                ['Meal Plan', selectedPackage.mealPlan],
                ['Transportation', selectedPackage.transportationDetails],
                ['Group Size', `${selectedPackage.minimumGroupSize}–${selectedPackage.maximumGroupSize} travelers`],
                ['Terms & Conditions', selectedPackage.termsConditions],
                ['Cancellation Policy', selectedPackage.cancellationPolicy]
              ].filter(([, value]) => value).map(([label, value]) => (
                <div key={label}>
                  <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 mb-1">{label}</h4>
                  <p className="whitespace-pre-line">{value}</p>
                </div>
              ))}
            </div>
          </div>
        )}
      </Drawer>

      {/* Confirm Status Dialog */}
      {canManagePackages && <ConfirmDialog
        isOpen={isConfirmOpen}
        onClose={() => setIsConfirmOpen(false)}
        onConfirm={confirmToggleStatus}
        title={`${actionPackage?.status === 'Active' ? 'Set as Seasonal' : 'Activate'} Package`}
        message={`Are you sure you want to change the status of ${actionPackage?.name}?`}
        confirmVariant={actionPackage?.status === 'Active' ? 'danger' : 'primary'}
        confirmText="Confirm Change"
      />}
      {canManagePackages && <ConfirmDialog
        isOpen={isDeleteConfirmOpen}
        onClose={() => {
          if (!isDeletingPackage) {
            setIsDeleteConfirmOpen(false);
            setPackageToDelete(null);
          }
        }}
        onConfirm={confirmDeletePackage}
        title="Delete Tour Package"
        message={`Delete ${packageToDelete?.name || 'this package'} permanently? Packages linked to bookings, itineraries, or offers cannot be deleted.`}
        confirmText="Delete Package"
        loading={isDeletingPackage}
      />}
    </div>
  );
};
