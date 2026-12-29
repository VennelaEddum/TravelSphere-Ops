import React, { lazy, Suspense, useCallback, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Package, CalendarCheck, Handshake, ShieldAlert, Route, Play } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { ROLES } from '../../utils/rolePermissions';
import { Button } from '../../components/common/Button';
import { GuidedTour } from '../../components/common/GuidedTour';

const TourPackages = lazy(() => import('../packages/TourPackages').then((module) => ({ default: module.TourPackages })));
const BookingsManagement = lazy(() => import('../bookings/BookingsManagement').then((module) => ({ default: module.BookingsManagement })));
const TravelPartners = lazy(() => import('../partners/TravelPartners').then((module) => ({ default: module.TravelPartners })));
const ItineraryManagement = lazy(() => import('../packages/ItineraryManagement').then((module) => ({ default: module.ItineraryManagement })));

const MANAGER_MODULE3_TOUR_STEPS = [
  { title: 'Module 3 Navigation', description: 'Tour Packages, Bookings Management, Travel Partners, and Itineraries live under these tabs.', tab: 'current', targetId: 'tour-tabs' },
  { title: 'Tour Packages Tab', description: 'Open Tour Packages to manage the holiday catalogue, pricing, departures, and seat availability.', tab: 'packages', targetId: 'tour-tab-packages' },
  { title: 'Package Catalogue & Availability', description: 'Search and filter packages, then open one to edit its itinerary, pricing, and seat allotments.', tab: 'packages', targetId: 'tour-packages-table' },
  { title: 'Bookings Management Tab', description: 'Open Bookings Management to track reservations, payments, and cancellations.', tab: 'bookings', targetId: 'tour-tab-bookings' },
  { title: 'Reservation Manifest', description: 'Create bookings, update statuses, process cancellations and refunds, and export the manifest as CSV.', tab: 'bookings', targetId: 'tour-bookings-table' },
  { title: 'Travel Partners Tab', description: 'Open Travel Partners to manage vendor agreements, commissions, and contract renewals.', tab: 'partners', targetId: 'tour-tab-partners' },
  { title: 'Vendor Directory', description: 'Register partners, review contract status, and open a partner to view its full agreement details.', tab: 'partners', targetId: 'tour-partners-table' },
  { title: 'Itineraries Tab', description: 'Open Itineraries to author day-wise plans linked to a tour package.', tab: 'itineraries', targetId: 'tour-tab-itineraries' },
  { title: 'Itinerary Builder', description: 'Create or edit an itinerary, add days, then Mark Ready and Publish with full version history.', tab: 'itineraries', targetId: 'tour-itineraries-list' }
];

const STAFF_MODULE3_TOUR_STEPS = [
  { title: 'Module 3 Navigation', description: 'Tour Packages, Bookings Management, Travel Partners, and Itineraries live under these tabs.', tab: 'current', targetId: 'tour-tabs' },
  { title: 'Tour Packages Tab', description: 'Open Tour Packages to review the holiday catalogue and live seat availability.', tab: 'packages', targetId: 'tour-tab-packages' },
  { title: 'Package Availability', description: 'Search the catalogue and check departures and remaining seats before confirming a booking.', tab: 'packages', targetId: 'tour-packages-table' },
  { title: 'Bookings Management Tab', description: 'Open Bookings Management to work on reservations for your branch.', tab: 'bookings', targetId: 'tour-tab-bookings' },
  { title: 'Reservation Manifest', description: 'Create and update bookings for your branch and export the manifest as CSV.', tab: 'bookings', targetId: 'tour-bookings-table' },
  { title: 'Travel Partners Tab', description: 'Open Travel Partners to view vendor agreements and contact coordinates.', tab: 'partners', targetId: 'tour-tab-partners' },
  { title: 'Vendor Directory', description: 'Review partner categories, contract status, and contact details.', tab: 'partners', targetId: 'tour-partners-table' },
  { title: 'Itineraries Tab', description: 'Open Itineraries to review the day-wise plan for a package.', tab: 'itineraries', targetId: 'tour-tab-itineraries' },
  { title: 'Itinerary Plans', description: 'Review itinerary days; editing and publishing are handled by Branch Managers and Franchise Owners.', tab: 'itineraries', targetId: 'tour-itineraries-list' }
];

const MODULE3_TOUR_STEPS = {
  'Super Admin': MANAGER_MODULE3_TOUR_STEPS,
  'Franchise Owner': MANAGER_MODULE3_TOUR_STEPS,
  'Branch Manager': MANAGER_MODULE3_TOUR_STEPS,
  'Franchise Manager': MANAGER_MODULE3_TOUR_STEPS,
  Staff: STAFF_MODULE3_TOUR_STEPS
};

export const BookingTravelResources = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const { role, user } = useAuth();
  const currentTab = searchParams.get('tab') || 'packages';

  const [activeTab, setActiveTab] = useState(
    currentTab === 'bookings'
      ? 'bookings'
      : currentTab === 'partners'
      ? 'partners'
      : currentTab === 'itineraries'
      ? 'itineraries'
      : 'packages'
  );
  const [tourReplayKey, setTourReplayKey] = useState(0);

  const handleTabChange = useCallback((tab) => {
    setActiveTab(tab);
    setSearchParams({ tab });
  }, [setSearchParams]);

  const startTour = () => setTourReplayKey((key) => key + 1);

  const isStaff = role === ROLES.STAFF;
  const tourRole = role === 'Franchise Manager' ? 'Branch Manager' : role;
  const tourSteps = MODULE3_TOUR_STEPS[tourRole] || [];

  return (
    <div className="space-y-6">
      {/* Staff View Notice */}
      {isStaff && (
        <div className="bg-amber-50 border border-amber-200 rounded-lg p-3 text-amber-800 text-xs flex items-center justify-between">
          <div className="flex items-center gap-2">
            <ShieldAlert className="w-4 h-4 text-amber-600 shrink-0" />
            <span>
              <strong>Staff Operational Access:</strong> You are viewing branch travel resources in operational mode. Package editing and partner agreement contracts are managed by Branch Managers and Franchise Owners.
            </span>
          </div>
          <span className="font-semibold uppercase tracking-wider text-[10px] bg-amber-200 text-amber-900 px-2 py-0.5 rounded">
            Role: Staff
          </span>
        </div>
      )}

      <div className="flex items-center justify-end">
        <Button type="button" variant="secondary" size="sm" onClick={startTour}>
          <Play className="mr-1.5 h-4 w-4" />
          Start Tour
        </Button>
      </div>

      {/* Internal Navigation Header */}
      <div data-tour-id="tour-tabs" className="flex border-b border-slate-200 gap-2 overflow-x-auto bg-white px-2 pt-2 rounded-t-2xl">
        <button
          data-tour-id="tour-tab-packages"
          onClick={() => handleTabChange('packages')}
          className={`pb-3 px-4 font-bold text-sm flex items-center gap-2 border-b-2 whitespace-nowrap transition-all cursor-pointer ${
            activeTab === 'packages'
              ? 'border-[#0F9D9A] text-[#0F9D9A]'
              : 'border-transparent text-slate-500 hover:text-slate-800 hover:border-slate-300'
          }`}
        >
          <Package className="w-4 h-4" />
          <span>Tour Packages</span>
        </button>

        <button
          data-tour-id="tour-tab-bookings"
          onClick={() => handleTabChange('bookings')}
          className={`pb-3 px-4 font-bold text-sm flex items-center gap-2 border-b-2 whitespace-nowrap transition-all cursor-pointer ${
            activeTab === 'bookings'
              ? 'border-[#0F9D9A] text-[#0F9D9A]'
              : 'border-transparent text-slate-500 hover:text-slate-800 hover:border-slate-300'
          }`}
        >
          <CalendarCheck className="w-4 h-4" />
          <span>Bookings Management</span>
        </button>

        <button
          data-tour-id="tour-tab-partners"
          onClick={() => handleTabChange('partners')}
          className={`pb-3 px-4 font-bold text-sm flex items-center gap-2 border-b-2 whitespace-nowrap transition-all cursor-pointer ${
            activeTab === 'partners'
              ? 'border-[#0F9D9A] text-[#0F9D9A]'
              : 'border-transparent text-slate-500 hover:text-slate-800 hover:border-slate-300'
          }`}
        >
          <Handshake className="w-4 h-4" />
          <span>Travel Partners</span>
        </button>

        <button
          data-tour-id="tour-tab-itineraries"
          onClick={() => handleTabChange('itineraries')}
          className={`pb-3 px-4 font-semibold text-sm flex items-center gap-2 border-b-2 whitespace-nowrap transition-colors ${
            activeTab === 'itineraries'
              ? 'border-teal-600 text-teal-700'
              : 'border-transparent text-slate-500 hover:text-slate-800'
          }`}
        >
          <Route className="w-4 h-4" />
          <span>Itineraries</span>
        </button>
      </div>

      <Suspense fallback={<div className="py-12 text-center text-sm text-slate-500" role="status">Loading resources...</div>}>
        {activeTab === 'packages' && <TourPackages />}
        {activeTab === 'bookings' && <BookingsManagement />}
        {activeTab === 'partners' && <TravelPartners />}
        {activeTab === 'itineraries' && <ItineraryManagement />}
      </Suspense>

      <GuidedTour
        steps={tourSteps}
        role={tourRole}
        userId={user?.id ?? user?.userId}
        moduleKey="booking-resources"
        onNavigate={handleTabChange}
        replayKey={tourReplayKey}
      />
    </div>
  );
};
