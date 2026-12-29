import React, { useEffect, useState } from 'react';
import { Plus, Route, History, Globe, Printer, CheckCircle, Trash2 } from 'lucide-react';
import { PageHeader } from '../../components/common/PageHeader';
import { Button } from '../../components/common/Button';
import { Modal } from '../../components/common/Modal';
import { ConfirmDialog } from '../../components/common/ConfirmDialog';
import { EmptyState } from '../../components/common/EmptyState';
import { itinerariesApi, packagesApi } from '../../api/customerMarketingApi';
import { useAuth } from '../../context/AuthContext';
import { ROLES } from '../../utils/rolePermissions';

export const ItineraryManagement = () => {
  const { role } = useAuth();
  const canManageItineraries = [ROLES.SUPER_ADMIN, ROLES.FRANCHISE_OWNER, ROLES.BRANCH_MANAGER].includes(role);
  const [packages, setPackages] = useState([]);
  const [itineraries, setItineraries] = useState([]);
  const [selectedPackage, setSelectedPackage] = useState('');
  const [selected, setSelected] = useState(null);
  const [printItinerary, setPrintItinerary] = useState(null);
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [isDayOpen, setIsDayOpen] = useState(false);
  const [isEditOpen, setIsEditOpen] = useState(false);
  const [isDeleteConfirmOpen, setIsDeleteConfirmOpen] = useState(false);
  const [isDeleteItineraryConfirmOpen, setIsDeleteItineraryConfirmOpen] = useState(false);
  const [editingDayId, setEditingDayId] = useState(null);
  const [dayToDelete, setDayToDelete] = useState(null);
  const [itineraryToDelete, setItineraryToDelete] = useState(null);
  const [deletingItinerary, setDeletingItinerary] = useState(false);
  const [history, setHistory] = useState([]);
  const [versions, setVersions] = useState([]);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [form, setForm] = useState({ title: '', description: '', numberOfDays: 3 });
  const [day, setDay] = useState({ dayNumber: 1, dayTitle: '', destination: '', activities: '', breakfast: '', lunch: '', dinner: '', accommodation: '', additionalNotes: '', departureTime: '', departureLocation: '', arrivalLocation: '', transport: '', guideContact: '', emergencyContact: '' });
  const packagesWithoutItineraries = packages.filter((pkg) =>
    !itineraries.some((item) => String(item.package_id) === String(pkg.package_id || pkg.id))
  );
  const getPackageDays = (packageId) => {
    const pkg = packages.find((item) => String(item.package_id || item.id) === String(packageId));
    const match = String(pkg?.duration || '').match(/(\d+)\s*days?/i);
    return match ? Number(match[1]) : null;
  };

  const load = async () => {
    setError('');
    try {
      const [packageRes, itineraryRes] = await Promise.all([
        packagesApi.getPackages(),
        itinerariesApi.getItineraries()
      ]);
      setPackages(packageRes.packages || []);
      setItineraries(itineraryRes.itineraries || []);
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to load itineraries.');
    }
  };

  useEffect(() => { load(); }, []);

  const openCreate = () => {
    setError('');
    if (packagesWithoutItineraries.length === 0) {
      setError('Every tour package already has an itinerary. Each package can have one itinerary.');
      return;
    }
    const firstPackage = packagesWithoutItineraries[0];
    const packageId = firstPackage.package_id || firstPackage.id;
    setForm({ title: '', description: '', numberOfDays: getPackageDays(packageId) || 3 });
    setSelectedPackage(packageId);
    setIsCreateOpen(true);
  };

  const createItinerary = async (event) => {
    event.preventDefault();
    setError('');
    if (!packagesWithoutItineraries.some((pkg) => String(pkg.package_id || pkg.id) === String(selectedPackage))) {
      setError('Select a tour package that does not already have an itinerary.');
      return;
    }
    try {
      await itinerariesApi.createItinerary({
        packageId: selectedPackage,
        title: form.title,
        description: form.description,
        numberOfDays: Number(form.numberOfDays),
        days: []
      });
      await load();
      setIsCreateOpen(false);
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to create the itinerary.');
    }
  };

  const editItinerary = async (item) => {
    setError('');
    try {
      const detail = await itinerariesApi.getItinerary(item.itinerary_id);
      setSelected(detail);
      setForm({ title: detail.title, description: detail.description || '', numberOfDays: detail.number_of_days });
      setIsEditOpen(true);
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to load itinerary details.');
    }
  };

  const saveItinerary = async (event) => {
    event.preventDefault();
    setError('');
    try {
      const detail = await itinerariesApi.updateItinerary(selected.itinerary_id, {
        title: form.title,
        description: form.description,
        numberOfDays: Number(form.numberOfDays)
      });
      setSelected(detail);
      await load();
      setIsEditOpen(false);
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to update the itinerary.');
    }
  };

  const openDay = async (itinerary) => {
    setError('');
    try {
      const detail = await itinerariesApi.getItinerary(itinerary.itinerary_id);
      const occupiedDays = new Set((detail.days || []).map((item) => Number(item.day_number)));
      const nextDayNumber = Array.from(
        { length: Number(detail.number_of_days) },
        (_, index) => index + 1
      ).find((number) => !occupiedDays.has(number));
      if (!nextDayNumber) {
        setError('All days in this itinerary are already filled. Increase its duration to add another day.');
        return;
      }
      setSelected(detail);
      setEditingDayId(null);
      setDay({ dayNumber: nextDayNumber, dayTitle: '', destination: '', activities: '', breakfast: '', lunch: '', dinner: '', accommodation: '', additionalNotes: '', departureTime: '', departureLocation: '', arrivalLocation: '', transport: '', guideContact: '', emergencyContact: '' });
      setIsDayOpen(true);
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to open the itinerary.');
    }
  };

  const addDay = async (event) => {
    event.preventDefault();
    setError('');
    if (!day.dayTitle.trim() || !day.destination.trim() || !day.activities.trim()) {
      setError('Day title, destination, and activities are required before the itinerary can be published.');
      return;
    }
    try {
      if (editingDayId) {
        await itinerariesApi.updateDay(editingDayId, day);
      } else {
        await itinerariesApi.addDay(selected.itinerary_id, day);
      }
      const detail = await itinerariesApi.getItinerary(selected.itinerary_id);
      setSelected(detail);
      await load();
      setIsDayOpen(false);
      setEditingDayId(null);
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to add the itinerary day.');
    }
  };

  const editDay = (item) => {
    setEditingDayId(item.day_id);
    setDay({
      dayNumber: item.day_number,
      dayTitle: item.day_title || '',
      destination: item.destination || '',
      activities: item.activities || '',
      sightseeing: item.sightseeing || '',
      breakfast: item.breakfast || '',
      lunch: item.lunch || '',
      dinner: item.dinner || '',
      accommodation: item.accommodation || '',
      additionalNotes: item.additional_notes || '',
      departureTime: item.departure_time || '',
      departureLocation: item.departure_location || '',
      arrivalLocation: item.arrival_location || '',
      transport: item.transport || '',
      guideContact: item.guide_contact || '',
      emergencyContact: item.emergency_contact || ''
    });
    setIsDayOpen(true);
  };

  const removeDay = async () => {
    if (!dayToDelete) return;
    setError('');
    try {
      await itinerariesApi.deleteDay(dayToDelete.day_id);
      const detail = await itinerariesApi.getItinerary(selected.itinerary_id);
      setSelected(detail);
      await load();
      setIsDeleteConfirmOpen(false);
      setDayToDelete(null);
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to remove the itinerary day.');
    }
  };

  const deleteItinerary = async () => {
    if (!itineraryToDelete) return;
    setError('');
    setDeletingItinerary(true);
    try {
      await itinerariesApi.deleteItinerary(itineraryToDelete.itinerary_id);
      if (selected?.itinerary_id === itineraryToDelete.itinerary_id) setSelected(null);
      setItineraryToDelete(null);
      setIsDeleteItineraryConfirmOpen(false);
      await load();
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to delete the itinerary.');
    } finally {
      setDeletingItinerary(false);
    }
  };

  const viewItinerary = async (itinerary) => {
    try {
      setSelected(await itinerariesApi.getItinerary(itinerary.itinerary_id));
      setHistory([]);
      setVersions([]);
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to load the itinerary.');
    }
  };

  const publishItinerary = async (itinerary) => {
    setError('');
    setNotice('');
    setHistory([]);
    setVersions([]);
    try {
      const result = await itinerariesApi.publishItinerary(itinerary.itinerary_id);
      await load();
      const detail = await itinerariesApi.getItinerary(itinerary.itinerary_id);
      setSelected(detail);
      setNotice(`Published version ${result.version}. ${result.snapshottedBookings} confirmed booking(s) received an itinerary snapshot.`);
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to publish the itinerary.');
    }
  };

  const markReady = async (itinerary) => {
    setError('');
    setNotice('');
    try {
      await itinerariesApi.markReady(itinerary.itinerary_id);
      await load();
      setSelected(await itinerariesApi.getItinerary(itinerary.itinerary_id));
      setNotice('Itinerary is complete and ready to publish.');
    } catch (err) {
      setError(err.response?.data?.detail || 'Complete and validate the itinerary before marking it ready.');
    }
  };

  const showHistory = async (itinerary) => {
    try {
      const result = await itinerariesApi.getHistory(itinerary.itinerary_id);
      setSelected(await itinerariesApi.getItinerary(itinerary.itinerary_id));
      setHistory(result.history || []);
      setVersions(result.versions || []);
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to load itinerary history.');
    }
  };

  const handlePackageChange = (packageId) => {
    setSelectedPackage(packageId);
    setForm((current) => ({ ...current, numberOfDays: getPackageDays(packageId) || current.numberOfDays }));
  };

  const handlePrint = (itinerary) => {
    setPrintItinerary(itinerary);
    window.requestAnimationFrame(() => {
      window.requestAnimationFrame(() => window.print());
    });
  };

  return (
    <div className="space-y-6">
      <div data-tour-id="tour-itineraries-header">
      <PageHeader
        title="Tour Itinerary Builder"
        subtitle="Create package-linked, day-wise itineraries with destinations, activities, meals, and accommodation."
        actions={canManageItineraries && <Button variant="primary" size="md" icon={Plus} onClick={openCreate}>Create Itinerary</Button>}
      />
      </div>
      {error && <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</div>}
      {notice && <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">{notice}</div>}
      {itineraries.length === 0 ? (
        <EmptyState title="No itineraries found" description="Create an itinerary and link it to an existing tour package." onReset={openCreate} />
      ) : (
        <div data-tour-id="tour-itineraries-list" className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {itineraries.map((item) => (
            <div key={item.itinerary_id} className="bg-white rounded-2xl border border-slate-200/80 p-5 space-y-3">
              <div className="flex items-start justify-between">
                <div>
                  <h3 className="font-bold text-slate-900">{item.title}</h3>
                  <p className="text-xs text-slate-500">{item.number_of_days} days • {packages.find((pkg) => (pkg.package_id || pkg.id) === item.package_id)?.name || `Package ${item.package_id}`}</p>
                  <span className={`mt-2 inline-flex rounded-full px-2 py-1 text-[10px] font-bold ${item.status === 'Published' ? 'bg-emerald-100 text-emerald-700' : item.status === 'Ready' ? 'bg-blue-100 text-blue-700' : 'bg-amber-100 text-amber-700'}`}>
                    {item.status || 'Draft'}{item.status === 'Published' ? ` · v${item.version}` : ''}
                  </span>
                  {getPackageDays(item.package_id) && getPackageDays(item.package_id) !== Number(item.number_of_days) && (
                    <p className="mt-1 text-xs text-rose-600">Package duration mismatch: package is {getPackageDays(item.package_id)} days.</p>
                  )}
                </div>
                <Route className="w-5 h-5 text-teal-600" />
              </div>
              <p className="text-sm text-slate-600">{item.description || 'No description'}</p>
              <div className="flex gap-2">
                <Button variant="secondary" size="sm" onClick={() => viewItinerary(item)}>View Days</Button>
                {canManageItineraries && <Button variant="ghost" size="sm" onClick={() => editItinerary(item)}>Edit</Button>}
                {canManageItineraries && <Button variant="ghost" size="sm" onClick={() => openDay(item)}>Add Day</Button>}
                {canManageItineraries && item.status !== 'Published' && item.status !== 'Ready' && <Button variant="secondary" size="sm" icon={CheckCircle} onClick={() => markReady(item)}>Mark Ready</Button>}
                {canManageItineraries && item.status === 'Ready' && <Button variant="primary" size="sm" icon={Globe} onClick={() => publishItinerary(item)}>Publish</Button>}
                {canManageItineraries && <Button variant="ghost" size="sm" icon={History} onClick={() => showHistory(item)}>History</Button>}
                {canManageItineraries && <Button variant="ghost" size="sm" icon={Trash2} onClick={() => { setItineraryToDelete(item); setIsDeleteItineraryConfirmOpen(true); }}>Delete</Button>}
              </div>
            </div>
          ))}
        </div>
      )}

      {selected && (
        <div className="bg-white rounded-2xl border border-slate-200/80 p-5">
          <div className="flex items-center justify-between mb-3">
            <div>
              <h3 className="font-bold text-slate-900">{selected.title}</h3>
              <p className="text-xs text-slate-500">{selected.status || 'Draft'} · Version {selected.version || 0}</p>
            </div>
            <Button variant="ghost" size="sm" icon={Printer} onClick={() => handlePrint(selected)}>Print</Button>
          </div>
          {(selected.days || []).length === 0 ? (
            <p className="text-sm text-slate-500">No itinerary days have been added.</p>
          ) : (
            <div className="space-y-2">
              {selected.days.map((item) => (
                <div key={item.day_id} className="border border-slate-100 rounded-xl p-3">
                  <div className="font-semibold text-sm text-slate-800">Day {item.day_number}: {item.day_title || 'Untitled'}</div>
                  <div className="text-xs text-slate-600 mt-1">{item.destination || 'Destination not set'} • {item.activities || 'Activities not set'}</div>
                  {item.sightseeing && <div className="text-xs text-slate-500 mt-1">Sightseeing: {item.sightseeing}</div>}
                  <div className="text-xs text-slate-500 mt-1">Meals: {item.breakfast || '-'} / {item.lunch || '-'} / {item.dinner || '-'}</div>
                  <div className="text-xs text-slate-500">Accommodation: {item.accommodation || '-'}</div>
                  {item.additional_notes && <div className="mt-2 rounded-lg bg-slate-50 px-2 py-1 text-xs text-slate-500">Internal note: {item.additional_notes}</div>}
                  {(item.departure_time || item.departure_location || item.arrival_location || item.transport || item.guide_contact || item.emergency_contact) && (
                    <div className="mt-2 space-y-1 text-xs text-slate-500">
                      {item.departure_time && <div>Departure time: {item.departure_time}</div>}
                      {(item.departure_location || item.arrival_location) && <div>Route: {item.departure_location || 'TBD'} → {item.arrival_location || 'TBD'}</div>}
                      {item.transport && <div>Transport: {item.transport}</div>}
                      {item.guide_contact && <div>Guide: {item.guide_contact}</div>}
                      {item.emergency_contact && <div>Emergency contact: {item.emergency_contact}</div>}
                    </div>
                  )}
                  {canManageItineraries && <div className="flex gap-2 mt-2">
                    <Button variant="ghost" size="sm" onClick={() => editDay(item)}>Edit Day</Button>
                    <Button variant="ghost" size="sm" onClick={() => { setDayToDelete(item); setIsDeleteConfirmOpen(true); }}>Remove Day</Button>
                  </div>}
                </div>
              ))}
            </div>
          )}
          {history.length > 0 && (
            <div className="mt-5 border-t pt-4">
              <h4 className="mb-2 font-semibold text-slate-800">Change history</h4>
              {history.map((entry) => (
                <div key={entry.history_id} className="border-l-2 border-teal-500 py-1 pl-3 text-xs text-slate-600">
                  <strong>{entry.action}</strong> · {entry.actor_name || 'System'} · {entry.created_at}
                </div>
              ))}
            </div>
          )}
          {versions.length > 0 && (
            <div className="mt-5 border-t pt-4">
              <h4 className="mb-2 font-semibold text-slate-800">Published versions</h4>
              {versions.map((version) => (
                <details key={version.version} className="mb-2 rounded-lg border border-slate-100 p-3">
                  <summary className="cursor-pointer text-xs font-semibold">Version {version.version} · {version.published_by_name || 'System'} · {version.created_at}</summary>
                  <p className="mt-2 text-xs text-slate-600">{version.snapshot.description}</p>
                  <p className="text-xs text-slate-500">{version.snapshot.days?.length || 0} published day(s)</p>
                </details>
              ))}
            </div>
          )}
        </div>
      )}

      {canManageItineraries && <Modal isOpen={isCreateOpen} onClose={() => setIsCreateOpen(false)} title="Create Tour Itinerary" subtitle="Link a day-wise itinerary to a tour package." footer={<><Button variant="secondary" size="sm" onClick={() => setIsCreateOpen(false)}>Cancel</Button><Button variant="primary" size="sm" type="submit" form="create-itinerary-form">Create</Button></>}>
        <form id="create-itinerary-form" onSubmit={createItinerary} className="space-y-4 text-sm">
          <div><label className="block text-xs font-semibold text-slate-700 mb-1">Tour Package</label><select required value={selectedPackage} onChange={(e) => handlePackageChange(e.target.value)} className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl">{packagesWithoutItineraries.map((p) => <option key={p.package_id || p.id} value={p.package_id || p.id}>{p.name} · {p.duration || 'duration unspecified'}</option>)}</select></div>
          <div><label className="block text-xs font-semibold text-slate-700 mb-1">Itinerary Title</label><input required value={form.title} onChange={(e) => setForm({...form, title: e.target.value})} className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl" /></div>
          <div><label className="block text-xs font-semibold text-slate-700 mb-1">Description</label><textarea rows={3} value={form.description} onChange={(e) => setForm({...form, description: e.target.value})} className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl" /></div>
          <div><label className="block text-xs font-semibold text-slate-700 mb-1">Number of Days</label><input type="number" min="1" value={form.numberOfDays} readOnly={!!getPackageDays(selectedPackage)} onChange={(e) => setForm({...form, numberOfDays: e.target.value})} className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl" />{getPackageDays(selectedPackage) && <p className="mt-1 text-[11px] text-slate-500">Matches the selected package duration.</p>}</div>
        </form>
      </Modal>}

      {canManageItineraries && <Modal isOpen={isEditOpen} onClose={() => setIsEditOpen(false)} title="Edit Itinerary" subtitle="Update itinerary title, description, or total duration." footer={<><Button variant="secondary" size="sm" onClick={() => setIsEditOpen(false)}>Cancel</Button><Button variant="primary" size="sm" type="submit" form="edit-itinerary-form">Save Changes</Button></>}>
        <form id="edit-itinerary-form" onSubmit={saveItinerary} className="space-y-4 text-sm">
          <div><label className="block text-xs font-semibold text-slate-700 mb-1">Itinerary Title</label><input required value={form.title} onChange={(e) => setForm({...form, title: e.target.value})} className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl" /></div>
          <div><label className="block text-xs font-semibold text-slate-700 mb-1">Description</label><textarea rows={3} value={form.description} onChange={(e) => setForm({...form, description: e.target.value})} className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl" /></div>
          <div><label className="block text-xs font-semibold text-slate-700 mb-1">Number of Days</label><input type="number" min={Math.max(1, selected?.days?.length || 1)} value={form.numberOfDays} onChange={(e) => setForm({...form, numberOfDays: e.target.value})} className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl" /></div>
        </form>
      </Modal>}

      {canManageItineraries && <Modal isOpen={isDayOpen} onClose={() => { setIsDayOpen(false); setEditingDayId(null); }} title={editingDayId ? 'Edit Itinerary Day' : 'Add Itinerary Day'} subtitle="Add destination, activities, meals, and accommodation." footer={<><Button variant="secondary" size="sm" onClick={() => { setIsDayOpen(false); setEditingDayId(null); }}>Cancel</Button><Button variant="primary" size="sm" type="submit" form="itinerary-day-form">{editingDayId ? 'Save Day' : 'Add Day'}</Button></>}>
        <form id="itinerary-day-form" onSubmit={addDay} className="space-y-3 text-sm">
          <div className="grid grid-cols-2 gap-3"><div><label className="block text-xs font-semibold text-slate-700 mb-1">Day Number</label><input type="number" min="1" max={selected?.number_of_days || undefined} value={day.dayNumber} onChange={(e) => setDay({...day, dayNumber: Number(e.target.value)})} className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl" /></div><div><label className="block text-xs font-semibold text-slate-700 mb-1">Day Title <span className="text-rose-600">*</span></label><input required value={day.dayTitle} onChange={(e) => setDay({...day, dayTitle: e.target.value})} className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl" /></div></div>
          <div><label className="block text-xs font-semibold text-slate-700 mb-1">Destination <span className="text-rose-600">*</span></label><input required value={day.destination} onChange={(e) => setDay({...day, destination: e.target.value})} className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl" /></div>
          <div><label className="block text-xs font-semibold text-slate-700 mb-1">Activities & Sightseeing <span className="text-rose-600">*</span></label><textarea required rows={2} value={day.activities} onChange={(e) => setDay({...day, activities: e.target.value})} className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl" /></div>
          <div><label className="block text-xs font-semibold text-slate-700 mb-1">Sightseeing Details</label><textarea rows={2} value={day.sightseeing || ''} onChange={(e) => setDay({...day, sightseeing: e.target.value})} className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl" /></div>
          <div className="grid grid-cols-3 gap-3"><input placeholder="Breakfast" value={day.breakfast} onChange={(e) => setDay({...day, breakfast: e.target.value})} className="px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl" /><input placeholder="Lunch" value={day.lunch} onChange={(e) => setDay({...day, lunch: e.target.value})} className="px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl" /><input placeholder="Dinner" value={day.dinner} onChange={(e) => setDay({...day, dinner: e.target.value})} className="px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl" /></div>
          <div><label className="block text-xs font-semibold text-slate-700 mb-1">Accommodation</label><input value={day.accommodation} onChange={(e) => setDay({...day, accommodation: e.target.value})} className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl" /></div>
          <div className="grid grid-cols-2 gap-3">
            <div><label className="block text-xs font-semibold text-slate-700 mb-1">Departure Time</label><input type="time" value={day.departureTime || ''} onChange={(e) => setDay({...day, departureTime: e.target.value})} className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl" /></div>
            <div><label className="block text-xs font-semibold text-slate-700 mb-1">Transport</label><input value={day.transport || ''} onChange={(e) => setDay({...day, transport: e.target.value})} placeholder="Vehicle / train / flight" className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl" /></div>
            <div><label className="block text-xs font-semibold text-slate-700 mb-1">Departure Location</label><input value={day.departureLocation || ''} onChange={(e) => setDay({...day, departureLocation: e.target.value})} className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl" /></div>
            <div><label className="block text-xs font-semibold text-slate-700 mb-1">Arrival Location</label><input value={day.arrivalLocation || ''} onChange={(e) => setDay({...day, arrivalLocation: e.target.value})} className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl" /></div>
            <div><label className="block text-xs font-semibold text-slate-700 mb-1">Guide Contact</label><input value={day.guideContact || ''} onChange={(e) => setDay({...day, guideContact: e.target.value})} className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl" /></div>
            <div><label className="block text-xs font-semibold text-slate-700 mb-1">Emergency Contact</label><input value={day.emergencyContact || ''} onChange={(e) => setDay({...day, emergencyContact: e.target.value})} className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl" /></div>
          </div>
          <div><label className="block text-xs font-semibold text-slate-700 mb-1">Internal Notes (not shown to customer)</label><textarea rows={2} value={day.additionalNotes || ''} onChange={(e) => setDay({...day, additionalNotes: e.target.value})} className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl" /></div>
        </form>
      </Modal>}
      {canManageItineraries && <ConfirmDialog
        isOpen={isDeleteConfirmOpen}
        onClose={() => { setIsDeleteConfirmOpen(false); setDayToDelete(null); }}
        onConfirm={removeDay}
        title="Remove Itinerary Day"
        message={`Remove day ${dayToDelete?.day_number} from this itinerary?`}
        confirmVariant="danger"
        confirmText="Remove Day"
      />}
      {canManageItineraries && <ConfirmDialog
        isOpen={isDeleteItineraryConfirmOpen}
        onClose={() => { if (!deletingItinerary) { setIsDeleteItineraryConfirmOpen(false); setItineraryToDelete(null); } }}
        onConfirm={deleteItinerary}
        title="Delete Itinerary"
        message={`Permanently delete "${itineraryToDelete?.title}" and its day, version, and history records? Itineraries already shared with bookings cannot be deleted.`}
        confirmVariant="danger"
        confirmText="Delete Itinerary"
        loading={deletingItinerary}
      />}
      {printItinerary && (
        <main id="itinerary-print" className="hidden">
          <header>
            <h1>{printItinerary.title}</h1>
            <p>{printItinerary.package_name || packages.find((pkg) => (pkg.package_id || pkg.id) === printItinerary.package_id)?.name || 'Tour Package'}</p>
            <p>{printItinerary.number_of_days} days · {printItinerary.status || 'Draft'}{printItinerary.status === 'Published' ? ` · Version ${printItinerary.version || 1}` : ''}</p>
            {printItinerary.description && <p>{printItinerary.description}</p>}
          </header>
          {(printItinerary.days || []).map((item) => (
            <section key={item.day_id || item.day_number}>
              <h2>Day {item.day_number}: {item.day_title || 'Untitled'}</h2>
              <p><strong>Destination:</strong> {item.destination || 'To be confirmed'}</p>
              <p><strong>Activities:</strong> {item.activities || 'To be confirmed'}</p>
              {item.sightseeing && <p><strong>Sightseeing:</strong> {item.sightseeing}</p>}
              <p><strong>Meals:</strong> Breakfast: {item.breakfast || '-'} · Lunch: {item.lunch || '-'} · Dinner: {item.dinner || '-'}</p>
              <p><strong>Accommodation:</strong> {item.accommodation || 'To be confirmed'}</p>
              {item.departure_time && <p><strong>Departure time:</strong> {item.departure_time}</p>}
              {(item.departure_location || item.arrival_location) && <p><strong>Route:</strong> {item.departure_location || 'TBD'} → {item.arrival_location || 'TBD'}</p>}
              {item.transport && <p><strong>Transport:</strong> {item.transport}</p>}
              {item.guide_contact && <p><strong>Guide contact:</strong> {item.guide_contact}</p>}
              {item.emergency_contact && <p><strong>Emergency contact:</strong> {item.emergency_contact}</p>}
            </section>
          ))}
        </main>
      )}
    </div>
  );
};
