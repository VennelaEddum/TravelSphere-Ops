import React, { lazy, Suspense, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Package, CalendarCheck, Handshake, ShieldAlert, Route } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { ROLES } from '../../utils/rolePermissions';

const TourPackages = lazy(() => import('../packages/TourPackages').then((module) => ({ default: module.TourPackages })));
const BookingsManagement = lazy(() => import('../bookings/BookingsManagement').then((module) => ({ default: module.BookingsManagement })));
const TravelPartners = lazy(() => import('../partners/TravelPartners').then((module) => ({ default: module.TravelPartners })));
const ItineraryManagement = lazy(() => import('../packages/ItineraryManagement').then((module) => ({ default: module.ItineraryManagement })));

export const BookingTravelResources = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const { role } = useAuth();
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

  const handleTabChange = (tab) => {
    setActiveTab(tab);
    setSearchParams({ tab });
  };

  const isStaff = role === ROLES.STAFF;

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

      {/* Sample-data notice: packages & partners tabs are not yet backend-synced */}
      {(activeTab === 'packages' || activeTab === 'partners') && (
        <div className="bg-slate-50 border border-slate-200 rounded-lg p-3 text-slate-600 text-xs flex items-center gap-2">
          <ShieldAlert className="w-4 h-4 text-slate-400 shrink-0" />
          <span>
            <strong>Sample data:</strong> {activeTab === 'packages' ? 'Tour package' : 'Travel partner'} records shown here are preview fixtures and are not yet synced to the server database. The Bookings tab uses live records.
          </span>
        </div>
      )}

      {/* Internal Navigation Header */}
      <div className="flex border-b border-slate-200 gap-2 overflow-x-auto bg-white px-2 pt-2 rounded-t-2xl">
        <button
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
    </div>
  );
};
