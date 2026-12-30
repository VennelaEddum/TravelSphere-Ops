import React, { useEffect, useState } from 'react';
import {
  Shield,
  Search,
  RefreshCw,
  Filter,
  CheckCircle2,
  XCircle,
  Calendar,
  RotateCcw,
  Printer
} from 'lucide-react';
import { PageHeader } from '../../components/common/PageHeader';
import { Badge } from '../../components/common/Badge';
import { Button } from '../../components/common/Button';
import { fetchActivityLogs } from '../../api/authApi';
import { printPdfReport } from '../../utils/pdfReport';

export const AuditLogs = () => {
  const [logs, setLogs] = useState([]);
  const [totalMatching, setTotalMatching] = useState(0);
  const [availableActions, setAvailableActions] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const [search, setSearch] = useState('');
  const [actionFilter, setActionFilter] = useState('ALL');
  const [outcomeFilter, setOutcomeFilter] = useState('ALL');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [limit, setLimit] = useState(100);

  const loadLogs = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchActivityLogs({
        limit,
        search: search.trim() || undefined,
        action: actionFilter !== 'ALL' ? actionFilter : undefined,
        outcome: outcomeFilter !== 'ALL' ? outcomeFilter : undefined,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
      });
      setLogs(data.logs || []);
      setTotalMatching(data.total_matching ?? (data.logs || []).length);
      if (Array.isArray(data.available_actions)) {
        setAvailableActions(data.available_actions);
      }
    } catch (err) {
      setError(err.message || 'Unable to load platform audit logs.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadLogs();
  }, [actionFilter, outcomeFilter, dateFrom, dateTo, limit]);

  const handleSearchSubmit = (e) => {
    e.preventDefault();
    loadLogs();
  };

  const resetFilters = () => {
    setSearch('');
    setActionFilter('ALL');
    setOutcomeFilter('ALL');
    setDateFrom('');
    setDateTo('');
    setLimit(100);
  };

  const handlePrintReport = () => {
    const actionCounts = logs.reduce((counts, log) => {
      const action = log.action || 'Unknown';
      counts[action] = (counts[action] || 0) + 1;
      return counts;
    }, {});
    const filterSummary = [
      `Action: ${actionFilter}`,
      `Outcome: ${outcomeFilter}`,
      `Search: ${search.trim() || 'None'}`,
      `From: ${dateFrom || 'Any'}`,
      `To: ${dateTo || 'Any'}`
    ].join(' · ');

    printPdfReport({
      title: 'Security & Platform Audit Logs',
      subtitle: `Filtered security audit events · ${filterSummary}`,
      kpis: [
        { label: 'Total Logs Shown', value: logs.length },
        { label: 'Scope / Filters', value: filterSummary },
        { label: 'Success', value: logs.filter((log) => log.outcome === 'SUCCESS').length },
        { label: 'Denied', value: logs.filter((log) => log.outcome === 'DENIED').length },
        ...Object.entries(actionCounts).map(([action, count]) => ({ label: `Action: ${action}`, value: count }))
      ],
      columns: [
        { label: 'Timestamp', key: 'created_at', width: '15%' },
        {
          label: 'Actor / Role',
          width: '16%',
          render: (row) => [row.user_email || 'Anonymous / System', row.role].filter(Boolean).join(' · ')
        },
        { label: 'Action', key: 'action', width: '18%' },
        {
          label: 'Target / Entity',
          width: '15%',
          render: (row) => row.resource_type
            ? `${row.resource_type}${row.resource_id ? ` #${row.resource_id}` : ''}`
            : '—'
        },
        { label: 'Details', key: 'details', width: '36%' }
      ],
      rows: logs,
      landscape: true,
      emptyMessage: 'No audit log entries match the selected filters.'
    });
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Security & Platform Audit Logs"
        subtitle="Real-time UTC audit trail backed by SQLite activity_logs tracking authentication, OTP verification, invitations, approvals, role updates, and access denials."
        breadcrumbs={[
          { label: 'Overview', href: '/dashboard' },
          { label: 'Security Audit Logs' }
        ]}
        badge={
          <Badge variant="navy" size="sm">
            Super Admin Only
          </Badge>
        }
        actions={
          <div className="flex items-center gap-2">
            <Button variant="secondary" size="md" icon={Printer} onClick={handlePrintReport}>
              Print / Save PDF
            </Button>
            <Button variant="secondary" size="md" icon={RefreshCw} onClick={loadLogs} disabled={loading}>
              {loading ? 'Refreshing...' : 'Refresh'}
            </Button>
          </div>
        }
      />

      {error && (
        <div className="p-4 rounded-2xl bg-rose-50 border border-rose-200 text-rose-700 text-sm">
          {error}
        </div>
      )}

      {/* Filter Toolbar */}
      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-xs p-4 space-y-3">
        <form onSubmit={handleSearchSubmit} className="grid grid-cols-1 md:grid-cols-12 gap-3">
          <div className="md:col-span-4 relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search user email, action, resource ID, details..."
              className="w-full pl-9 pr-3 py-2 text-xs sm:text-sm bg-[#F5F7FA] border border-slate-200 rounded-xl focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#0F9D9A]"
            />
          </div>

          <div className="md:col-span-3 flex items-center gap-1.5">
            <Filter className="w-4 h-4 text-slate-400 shrink-0" />
            <select
              value={actionFilter}
              onChange={(e) => setActionFilter(e.target.value)}
              className="w-full px-3 py-2 text-xs sm:text-sm bg-[#F5F7FA] border border-slate-200 rounded-xl text-slate-700"
            >
              <option value="ALL">All Actions</option>
              {availableActions.map((act) => (
                <option key={act} value={act}>{act}</option>
              ))}
            </select>
          </div>

          <div className="md:col-span-2">
            <select
              value={outcomeFilter}
              onChange={(e) => setOutcomeFilter(e.target.value)}
              className="w-full px-3 py-2 text-xs sm:text-sm bg-[#F5F7FA] border border-slate-200 rounded-xl text-slate-700"
            >
              <option value="ALL">All Outcomes</option>
              <option value="SUCCESS">SUCCESS</option>
              <option value="DENIED">DENIED</option>
            </select>
          </div>

          <div className="md:col-span-3 flex items-center gap-2">
            <Button type="submit" variant="primary" size="sm" className="flex-1 justify-center">
              Search
            </Button>
            <Button type="button" variant="secondary" size="sm" icon={RotateCcw} onClick={resetFilters}>
              Reset
            </Button>
          </div>
        </form>

        <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-slate-100 text-xs text-slate-600">
          <div className="flex flex-wrap items-center gap-3">
            <label className="flex items-center gap-1.5">
              <Calendar className="w-3.5 h-3.5 text-slate-400" />
              <span>From (UTC):</span>
              <input
                type="date"
                value={dateFrom}
                onChange={(e) => setDateFrom(e.target.value)}
                className="px-2.5 py-1 bg-[#F5F7FA] border border-slate-200 rounded-lg text-xs"
              />
            </label>
            <label className="flex items-center gap-1.5">
              <span>To (UTC):</span>
              <input
                type="date"
                value={dateTo}
                onChange={(e) => setDateTo(e.target.value)}
                className="px-2.5 py-1 bg-[#F5F7FA] border border-slate-200 rounded-lg text-xs"
              />
            </label>
          </div>

          <div className="flex items-center gap-3">
            <span>
              Showing <strong className="text-[#142B4A]">{logs.length}</strong> of{' '}
              <strong className="text-[#142B4A]">{totalMatching}</strong> matching events
            </span>
            <select
              value={limit}
              onChange={(e) => setLimit(Number(e.target.value))}
              className="px-2.5 py-1 bg-[#F5F7FA] border border-slate-200 rounded-lg text-xs"
            >
              <option value={50}>50 rows</option>
              <option value={100}>100 rows</option>
              <option value={250}>250 rows</option>
              <option value={500}>500 rows</option>
            </select>
          </div>
        </div>
      </div>

      {/* Audit Table */}
      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-xs overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-500 uppercase tracking-wider text-[10px] border-b border-slate-200">
              <tr>
                <th className="py-3 px-4 font-semibold">Timestamp (UTC)</th>
                <th className="py-3 px-4 font-semibold">Action</th>
                <th className="py-3 px-4 font-semibold">Outcome</th>
                <th className="py-3 px-4 font-semibold">Actor</th>
                <th className="py-3 px-4 font-semibold">Resource</th>
                <th className="py-3 px-4 font-semibold">Details</th>
                <th className="py-3 px-4 font-semibold">IP</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-slate-700">
              {logs.map((row) => (
                <tr key={row.log_id} className="hover:bg-slate-50/80">
                  <td className="py-3 px-4 font-mono whitespace-nowrap text-slate-600">{row.created_at}</td>
                  <td className="py-3 px-4 font-mono font-bold text-[#142B4A]">{row.action}</td>
                  <td className="py-3 px-4">
                    <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold ${
                      row.outcome === 'SUCCESS'
                        ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                        : 'bg-rose-50 text-rose-700 border border-rose-200'
                    }`}>
                      {row.outcome === 'SUCCESS' ? <CheckCircle2 className="w-3 h-3" /> : <XCircle className="w-3 h-3" />}
                      {row.outcome}
                    </span>
                  </td>
                  <td className="py-3 px-4">
                    <div className="font-semibold text-slate-900">{row.user_email || 'Anonymous / System'}</div>
                    {row.role && <div className="text-[10px] text-slate-400">{row.role}</div>}
                  </td>
                  <td className="py-3 px-4 font-mono text-[11px] text-slate-600">
                    {row.resource_type ? `${row.resource_type}${row.resource_id ? ` #${row.resource_id}` : ''}` : '—'}
                  </td>
                  <td className="py-3 px-4 max-w-xs truncate" title={row.details || ''}>{row.details || '—'}</td>
                  <td className="py-3 px-4 font-mono text-[11px] text-slate-500">{row.ip_address || '—'}</td>
                </tr>
              ))}
              {!logs.length && (
                <tr>
                  <td colSpan={7} className="py-10 text-center text-slate-400">
                    <Shield className="w-8 h-8 mx-auto mb-2 text-slate-300" />
                    No audit log entries match the selected filters.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
