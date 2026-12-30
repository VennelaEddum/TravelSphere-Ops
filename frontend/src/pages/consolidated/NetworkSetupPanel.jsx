import React, { useCallback, useEffect, useState } from 'react';
import { Building2, GitBranch, Plus, Pencil, UserCog, RefreshCw, Trash2 } from 'lucide-react';
import { Button } from '../../components/common/Button';
import { Badge } from '../../components/common/Badge';
import { Modal } from '../../components/common/Modal';
import { useAuth } from '../../context/AuthContext';
import { ROLES } from '../../utils/rolePermissions';
import {
  fetchFranchisesLive,
  createFranchise,
  updateFranchise,
  deleteFranchise,
  fetchBranchesLive,
  createBranch,
  updateBranch,
  deleteBranch,
  assignBranchManager,
  fetchAllUsers
} from '../../api/authApi';

const inputCls = 'w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-sm';
const labelCls = 'block text-xs font-semibold text-slate-700 mb-1';

/**
 * Live (database-backed) franchise & branch administration.
 * The backend enforces who may do what; this UI simply hides actions the role cannot use
 * and surfaces the server's permission messages.
 */
export const NetworkSetupPanel = ({ onMessage }) => {
  const { user } = useAuth();
  const isAdmin = user?.role === ROLES.SUPER_ADMIN;

  const [franchises, setFranchises] = useState([]);
  const [branches, setBranches] = useState([]);
  const [managers, setManagers] = useState([]);
  const [loading, setLoading] = useState(false);

  const [franchiseModal, setFranchiseModal] = useState(null); // null | {mode:'create'|'edit', data}
  const [branchModal, setBranchModal] = useState(null);
  const [assignModal, setAssignModal] = useState(null); // branch
  const [assignUserId, setAssignUserId] = useState('');
  const [deleteTarget, setDeleteTarget] = useState(null); // { type: 'franchise'|'branch', id, name }

  const notify = (type, text) => onMessage && onMessage({ type, text });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [f, b, u] = await Promise.all([
        fetchFranchisesLive(),
        fetchBranchesLive(),
        fetchAllUsers(ROLES.BRANCH_MANAGER)
      ]);
      setFranchises(f);
      setBranches(b);
      setManagers((u || []).filter((m) => m.is_active));
    } catch (err) {
      notify('error', err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const run = async (fn, okText, close) => {
    try {
      await fn();
      notify('success', okText);
      close(null);
      await load();
    } catch (err) {
      notify('error', err.message);
    }
  };

  const submitFranchise = (e) => {
    e.preventDefault();
    const d = franchiseModal.data;
    if (franchiseModal.mode === 'create') {
      const payload = { franchiseName: d.franchiseName, headquarters: d.headquarters || undefined };
      if (d.code) payload.code = d.code;
      return run(() => createFranchise(payload), 'Franchise created.', setFranchiseModal);
    }
    const payload = isAdmin
      ? { franchiseName: d.franchiseName, headquarters: d.headquarters, status: d.status }
      : { headquarters: d.headquarters };
    return run(() => updateFranchise(d.franchise_id, payload), 'Franchise updated.', setFranchiseModal);
  };

  const submitBranch = (e) => {
    e.preventDefault();
    const d = branchModal.data;
    if (branchModal.mode === 'create') {
      return run(
        () => createBranch({ branchName: d.branchName, city: d.city, franchiseId: Number(d.franchiseId) }),
        'Branch created.',
        setBranchModal
      );
    }
    return run(
      () => updateBranch(d.branch_id, { branchName: d.branchName, city: d.city, isActive: !!d.is_active }),
      'Branch updated.',
      setBranchModal
    );
  };

  const submitAssign = (e) => {
    e.preventDefault();
    if (!assignUserId) return;
    return run(
      () => assignBranchManager(assignModal.branch_id, Number(assignUserId)),
      'Branch manager assigned.',
      setAssignModal
    );
  };

  const defaultFranchiseId = franchises[0]?.franchise_id ?? '';

  return (
    <div className="space-y-8">
      <div className="flex justify-end">
        <Button variant="secondary" size="sm" icon={RefreshCw} onClick={load} disabled={loading}>
          {loading ? 'Refreshing…' : 'Refresh'}
        </Button>
      </div>

      {/* FRANCHISES */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="font-bold text-slate-800 flex items-center gap-2">
            <Building2 className="w-4 h-4 text-teal-600" /> Franchises
          </h3>
          {isAdmin && (
            <Button
              variant="primary"
              size="sm"
              icon={Plus}
              onClick={() => setFranchiseModal({ mode: 'create', data: { franchiseName: '', code: '', headquarters: '' } })}
            >
              Add Franchise
            </Button>
          )}
        </div>
        <div className="overflow-x-auto border border-slate-200 rounded-2xl">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-xs text-slate-500 uppercase">
              <tr>
                <th className="text-left p-3">Franchise</th>
                <th className="text-left p-3">Code</th>
                <th className="text-left p-3">HQ</th>
                <th className="text-left p-3">Owner</th>
                <th className="text-left p-3">Branches</th>
                <th className="text-left p-3">Status</th>
                <th className="p-3" />
              </tr>
            </thead>
            <tbody>
              {franchises.map((f) => (
                <tr key={f.franchise_id} className="border-t border-slate-100">
                  <td className="p-3 font-semibold text-slate-800">{f.franchise_name}</td>
                  <td className="p-3 font-mono text-xs">{f.code}</td>
                  <td className="p-3">{f.headquarters || '—'}</td>
                  <td className="p-3">{f.owner_name || <span className="text-slate-400">Unassigned</span>}</td>
                  <td className="p-3">{f.branches?.length ?? 0}</td>
                  <td className="p-3">
                    <Badge variant={f.status === 'Active' ? 'success' : 'default'} size="sm">{f.status}</Badge>
                  </td>
                  <td className="p-3 text-right space-x-3 whitespace-nowrap">
                    <button
                      className="text-teal-700 hover:text-teal-900"
                      title="Edit franchise"
                      onClick={() => setFranchiseModal({ mode: 'edit', data: { ...f } })}
                    >
                      <Pencil className="w-4 h-4" />
                    </button>
                    {isAdmin && (
                      <button
                        className="text-rose-600 hover:text-rose-800"
                        title="Delete franchise (requires zero linked branches/users/bookings)"
                        onClick={() => setDeleteTarget({ type: 'franchise', id: f.franchise_id, name: f.franchise_name })}
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    )}
                  </td>
                </tr>
              ))}
              {!franchises.length && (
                <tr><td colSpan={7} className="p-6 text-center text-slate-400">No franchises in your scope.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      {/* BRANCHES */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="font-bold text-slate-800 flex items-center gap-2">
            <GitBranch className="w-4 h-4 text-teal-600" /> Branches
          </h3>
          <Button
            variant="primary"
            size="sm"
            icon={Plus}
            onClick={() =>
              setBranchModal({ mode: 'create', data: { branchName: '', city: '', franchiseId: defaultFranchiseId } })
            }
          >
            Add Branch
          </Button>
        </div>
        <div className="overflow-x-auto border border-slate-200 rounded-2xl">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-xs text-slate-500 uppercase">
              <tr>
                <th className="text-left p-3">Branch</th>
                <th className="text-left p-3">City</th>
                <th className="text-left p-3">Franchise</th>
                <th className="text-left p-3">Manager(s)</th>
                <th className="text-left p-3">Active users</th>
                <th className="text-left p-3">Status</th>
                <th className="p-3" />
              </tr>
            </thead>
            <tbody>
              {branches.map((b) => (
                <tr key={b.branch_id} className="border-t border-slate-100">
                  <td className="p-3 font-semibold text-slate-800">{b.branch_name}</td>
                  <td className="p-3">{b.city || '—'}</td>
                  <td className="p-3">{b.franchise_name}</td>
                  <td className="p-3">{b.manager_names || <span className="text-slate-400">Unassigned</span>}</td>
                  <td className="p-3">{b.active_users}</td>
                  <td className="p-3">
                    <Badge variant={b.is_active ? 'success' : 'default'} size="sm">
                      {b.is_active ? 'Active' : 'Inactive'}
                    </Badge>
                  </td>
                  <td className="p-3 text-right space-x-3 whitespace-nowrap">
                    <button
                      className="text-teal-700 hover:text-teal-900"
                      title="Assign branch manager"
                      onClick={() => { setAssignUserId(''); setAssignModal(b); }}
                    >
                      <UserCog className="w-4 h-4" />
                    </button>
                    <button
                      className="text-teal-700 hover:text-teal-900"
                      title="Edit branch"
                      onClick={() => setBranchModal({ mode: 'edit', data: { ...b } })}
                    >
                      <Pencil className="w-4 h-4" />
                    </button>
                    <button
                      className="text-rose-600 hover:text-rose-800"
                      title="Delete branch (requires zero linked records)"
                      onClick={() => setDeleteTarget({ type: 'branch', id: b.branch_id, name: b.branch_name })}
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </td>
                </tr>
              ))}
              {!branches.length && (
                <tr><td colSpan={7} className="p-6 text-center text-slate-400">No branches in your scope.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      {/* Franchise modal */}
      <Modal
        isOpen={!!franchiseModal}
        onClose={() => setFranchiseModal(null)}
        title={franchiseModal?.mode === 'create' ? 'Add Franchise' : 'Edit Franchise'}
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setFranchiseModal(null)}>Cancel</Button>
            <Button variant="primary" onClick={submitFranchise}>Save</Button>
          </div>
        }
      >
        {franchiseModal && (
          <form onSubmit={submitFranchise} className="space-y-3">
            {(isAdmin || franchiseModal.mode === 'create') && (
              <div>
                <label className={labelCls}>Franchise name *</label>
                <input required minLength={3} className={inputCls} value={franchiseModal.data.franchise_name ?? franchiseModal.data.franchiseName ?? ''}
                  onChange={(e) => setFranchiseModal({ ...franchiseModal, data: { ...franchiseModal.data, franchiseName: e.target.value, franchise_name: e.target.value } })} />
              </div>
            )}
            {franchiseModal.mode === 'create' && (
              <div>
                <label className={labelCls}>Code (optional – auto-generated)</label>
                <input className={inputCls} placeholder="FRAN-XYZ-04" value={franchiseModal.data.code ?? ''}
                  onChange={(e) => setFranchiseModal({ ...franchiseModal, data: { ...franchiseModal.data, code: e.target.value } })} />
              </div>
            )}
            <div>
              <label className={labelCls}>Headquarters</label>
              <input className={inputCls} value={franchiseModal.data.headquarters ?? ''}
                onChange={(e) => setFranchiseModal({ ...franchiseModal, data: { ...franchiseModal.data, headquarters: e.target.value } })} />
            </div>
            {isAdmin && franchiseModal.mode === 'edit' && (
              <div>
                <label className={labelCls}>Status</label>
                <select className={inputCls} value={franchiseModal.data.status}
                  onChange={(e) => setFranchiseModal({ ...franchiseModal, data: { ...franchiseModal.data, status: e.target.value } })}>
                  <option>Active</option><option>Inactive</option><option>Suspended</option>
                </select>
              </div>
            )}
          </form>
        )}
      </Modal>

      {/* Branch modal */}
      <Modal
        isOpen={!!branchModal}
        onClose={() => setBranchModal(null)}
        title={branchModal?.mode === 'create' ? 'Add Branch' : 'Edit Branch'}
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setBranchModal(null)}>Cancel</Button>
            <Button variant="primary" onClick={submitBranch}>Save</Button>
          </div>
        }
      >
        {branchModal && (
          <form onSubmit={submitBranch} className="space-y-3">
            <div>
              <label className={labelCls}>Branch name *</label>
              <input required minLength={2} className={inputCls}
                value={branchModal.data.branchName ?? branchModal.data.branch_name ?? ''}
                onChange={(e) => setBranchModal({ ...branchModal, data: { ...branchModal.data, branchName: e.target.value, branch_name: e.target.value } })} />
            </div>
            <div>
              <label className={labelCls}>City</label>
              <input className={inputCls} value={branchModal.data.city ?? ''}
                onChange={(e) => setBranchModal({ ...branchModal, data: { ...branchModal.data, city: e.target.value } })} />
            </div>
            {branchModal.mode === 'create' ? (
              <div>
                <label className={labelCls}>Franchise *</label>
                <select required className={inputCls} value={branchModal.data.franchiseId}
                  onChange={(e) => setBranchModal({ ...branchModal, data: { ...branchModal.data, franchiseId: e.target.value } })}>
                  {franchises.filter((f) => f.status === 'Active').map((f) => (
                    <option key={f.franchise_id} value={f.franchise_id}>{f.franchise_name}</option>
                  ))}
                </select>
              </div>
            ) : (
              <label className="flex items-center gap-2 text-sm text-slate-700">
                <input type="checkbox" checked={!!branchModal.data.is_active}
                  onChange={(e) => setBranchModal({ ...branchModal, data: { ...branchModal.data, is_active: e.target.checked ? 1 : 0 } })} />
                Branch is active
              </label>
            )}
          </form>
        )}
      </Modal>

      {/* Assign manager modal */}
      <Modal
        isOpen={!!assignModal}
        onClose={() => setAssignModal(null)}
        title={`Assign manager – ${assignModal?.branch_name ?? ''}`}
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setAssignModal(null)}>Cancel</Button>
            <Button variant="primary" onClick={submitAssign} disabled={!assignUserId}>Assign</Button>
          </div>
        }
      >
        {assignModal && (
          <form onSubmit={submitAssign} className="space-y-3">
            <label className={labelCls}>Active Branch Manager accounts</label>
            <select className={inputCls} value={assignUserId} onChange={(e) => setAssignUserId(e.target.value)}>
              <option value="">Select a manager…</option>
              {managers
                .filter((m) => !m.franchise_id || m.franchise_id === assignModal.franchise_id)
                .map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.full_name} – {m.branch_name || 'unassigned'}
                  </option>
                ))}
            </select>
            <p className="text-xs text-slate-500">
              Only managers belonging to this branch's franchise are listed. The assignment moves the manager to this branch.
            </p>
          </form>
        )}
      </Modal>

      {/* Safe Delete Confirmation Modal */}
      <Modal
        isOpen={!!deleteTarget}
        onClose={() => setDeleteTarget(null)}
        title={`Delete ${deleteTarget?.type === 'franchise' ? 'Franchise' : 'Branch'}`}
        subtitle={`Are you sure you want to delete "${deleteTarget?.name}"?`}
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setDeleteTarget(null)}>Cancel</Button>
            <Button
              variant="danger"
              onClick={() =>
                run(
                  () => (deleteTarget.type === 'franchise' ? deleteFranchise(deleteTarget.id) : deleteBranch(deleteTarget.id)),
                  `${deleteTarget.type === 'franchise' ? 'Franchise' : 'Branch'} deleted.`,
                  setDeleteTarget
                )
              }
            >
              Delete
            </Button>
          </div>
        }
      >
        <p className="text-xs text-slate-600">
          For data integrity, deletion is only allowed when no users, bookings, customers, or tasks depend on this record.
          If dependencies exist, deactivate the record via Edit instead.
        </p>
      </Modal>
    </div>
  );
};

export default NetworkSetupPanel;
