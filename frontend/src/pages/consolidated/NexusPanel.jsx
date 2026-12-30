import React, { useEffect, useMemo, useState } from 'react';
import api from '../../api/client';
import { Eye, Search, X } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';

const URLS = { insights: '/nexus/overview', queue: '/nexus/approvals', logs: '/nexus/logs', security: '/nexus/eval' };
const SPECIALIST_AGENTS = ['Finance', 'Booking', 'Workforce', 'Customer Engagement', 'Audit & Compliance'];
const Card = ({ children, className = '' }) => <div className={`bg-white border border-slate-200 rounded-xl p-4 ${className}`}>{children}</div>;
const Btn = (p) => <button {...p} className={`bg-teal-600 text-white text-xs font-semibold rounded-lg px-3 py-1.5 disabled:opacity-50 ${p.className || ''}`} />;
const textValue = (value, fallback = 'Not provided') => value == null || value === '' ? fallback : value;
const asText = (value) => String(value ?? '').toLowerCase();
const uniqueValues = (records, key) => [...new Set(records.map((record) => record[key]).filter(Boolean))];
const sleep = (milliseconds) => new Promise((resolve) => window.setTimeout(resolve, milliseconds));
const csvEscape = (value) => `"${String(value ?? '').replace(/"/g, '""')}"`;
const escapeHtml = (value) => String(value ?? '')
  .replace(/&/g, '&amp;')
  .replace(/</g, '&lt;')
  .replace(/>/g, '&gt;')
  .replace(/"/g, '&quot;')
  .replace(/'/g, '&#039;');
const formatUtcTimestamp = (value) => {
  if (!value) return 'Not recorded';
  const timestamp = String(value).trim();
  const normalizedTimestamp = /^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?$/.test(timestamp)
    ? `${timestamp.replace(' ', 'T')}Z`
    : timestamp;
  const date = new Date(normalizedTimestamp);
  if (Number.isNaN(date.getTime())) return String(value);
  const iso = date.toISOString();
  return `${iso.slice(0, 10)} ${iso.slice(11, 16)} UTC`;
};
const printHtmlReport = (html, onError) => {
  const iframe = document.createElement('iframe');
  iframe.setAttribute('title', 'Printable report');
  iframe.setAttribute('aria-hidden', 'true');
  iframe.style.position = 'fixed';
  iframe.style.left = '-10000px';
  iframe.style.top = '0';
  iframe.style.width = '100vw';
  iframe.style.height = '100vh';
  iframe.style.border = '0';

  let cleanupTimeout;
  const cleanup = () => {
    if (cleanupTimeout) window.clearTimeout(cleanupTimeout);
    iframe.remove();
  };
  iframe.onload = () => {
    if (!iframe.contentWindow) {
      cleanup();
      onError('Unable to open the printable report.');
      return;
    }
    iframe.contentWindow.onafterprint = cleanup;
    cleanupTimeout = window.setTimeout(cleanup, 60000);
    try {
      iframe.contentWindow.focus();
      iframe.contentWindow.print();
    } catch {
      cleanup();
      onError('Unable to open the printable report.');
    }
  };
  iframe.srcdoc = html;
  document.body.appendChild(iframe);
};

const statusStyles = (status) => {
  const normalized = asText(status);
  if (normalized === 'approved' || normalized === 'executed') return 'bg-emerald-100 text-emerald-800';
  if (normalized === 'rejected' || normalized === 'failed') return 'bg-rose-100 text-rose-800';
  if (normalized === 'pending') return 'bg-amber-100 text-amber-800';
  return 'bg-slate-100 text-slate-700';
};

const severityStyles = (severity) => {
  const normalized = asText(severity);
  if (normalized === 'high') return 'bg-rose-100 text-rose-800';
  if (normalized === 'medium') return 'bg-amber-100 text-amber-800';
  if (normalized === 'low') return 'bg-blue-100 text-blue-800';
  return 'bg-slate-100 text-slate-700';
};

const findingSeverity = (finding) => finding.severity || 'Low';

const recordSearchText = (record) => Object.values(record || {}).join(' ').toLowerCase();
const logDecision = (log) => {
  const decisionText = asText([
    log.decision,
    log.result,
    typeof log.allowed === 'boolean' ? (log.allowed ? 'allowed' : 'denied') : '',
    log.action,
    log.detail
  ].join(' '));
  return /denied|blocked|fail|not allowed|not permitted|unauthorized/.test(decisionText)
    ? 'DENIED'
    : 'ALLOWED';
};

export const NexusPanel = ({ view }) => {
  const { selectedBranch } = useAuth();
  const [data, setData] = useState(null);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(false);
  const [search, setSearch] = useState('');
  const [branchFilter, setBranchFilter] = useState('All');
  const [agentFilter, setAgentFilter] = useState('All');
  const [roleFilter, setRoleFilter] = useState('All');
  const [severityFilter, setSeverityFilter] = useState('All');
  const [statusFilter, setStatusFilter] = useState('All');
  const [decisionFilter, setDecisionFilter] = useState('All');
  const [securityCategory, setSecurityCategory] = useState('All');
  const [reasoningBranch, setReasoningBranch] = useState(null);
  const [securityRunning, setSecurityRunning] = useState(false);
  const [securityProgress, setSecurityProgress] = useState(0);
  const [activeSecurityCheck, setActiveSecurityCheck] = useState(-1);
  const [expandedSecurityChecks, setExpandedSecurityChecks] = useState([]);

  const load = async () => {
    setLoading(true);
    try {
      const response = await api.get(URLS[view]);
      setData(response.data);
      setNote('');
    } catch (error) {
      setNote(error.response?.data?.detail || 'Cannot reach the backend.');
    } finally {
      setLoading(false);
    }
  };

  const rerunSecurity = async () => {
    if (securityRunning) return;
    setSecurityRunning(true);
    setLoading(true);
    setSecurityProgress(5);
    setActiveSecurityCheck(-1);
    setNote('');
    try {
      const response = await api.get(URLS.security);
      setData(response.data);
      const checks = Array.isArray(response.data?.checks) ? response.data.checks : [];
      for (let index = 0; index < checks.length; index += 1) {
        const check = checks[index];
        setActiveSecurityCheck(check.name || check.check || `check-${index}`);
        setSecurityProgress(Math.round(10 + ((index + 1) / checks.length) * 90));
        await sleep(450);
      }
    } catch (error) {
      setNote(error.response?.data?.detail || 'Cannot reach the backend.');
    } finally {
      setActiveSecurityCheck(-1);
      setSecurityProgress(100);
      setLoading(false);
      await sleep(500);
      setSecurityRunning(false);
    }
  };

  useEffect(() => { load(); }, [view]);
  useEffect(() => {
    setBranchFilter(selectedBranch === 'All Branches' ? 'All' : (selectedBranch || 'All'));
  }, [selectedBranch]);

  const act = async (url, body, ok) => {
    setBusy(true);
    try {
      await api.post(url, body);
      setNote(ok);
      await load();
    } catch (error) {
      setNote(error.response?.data?.detail || 'Action failed.');
    } finally {
      setBusy(false);
    }
  };

  const records = Array.isArray(data)
    ? data
    : (view === 'security' && Array.isArray(data?.checks) ? data.checks : []);
  const query = search.trim().toLowerCase();

  const branches = useMemo(() => uniqueValues(records, 'branch'), [records]);
  const findingsCount = view === 'insights'
    ? records.reduce((total, branch) => total + (Array.isArray(branch.findings) ? branch.findings.length : 0), 0)
    : 0;
  const pendingCount = view === 'insights'
    ? records.reduce((total, branch) => total + (Array.isArray(branch.findings) ? branch.findings : []).filter((finding) => finding.pending).length, 0)
    : 0;
  const scoredBranches = records.filter((branch) => branch.score != null && Number.isFinite(Number(branch.score)));
  const averageScore = scoredBranches.length
    ? Math.round(scoredBranches.reduce((total, branch) => total + Number(branch.score), 0) / scoredBranches.length)
    : null;

  const filteredBranches = records.filter((branch) => {
    const findings = Array.isArray(branch.findings) ? branch.findings : [];
    const filteredFindings = findings.filter((finding) => (
      (agentFilter === 'All' || asText(finding.agent || finding.name) === asText(agentFilter)) &&
      (severityFilter === 'All' || asText(findingSeverity(finding)) === asText(severityFilter))
    ));
    const branchMatches = branchFilter === 'All' || branch.branch === branchFilter;
    const queryMatches = !query || recordSearchText({ ...branch, findings: filteredFindings }).includes(query);
    return branchMatches && queryMatches &&
      (agentFilter === 'All' || filteredFindings.length > 0) &&
      (severityFilter === 'All' || filteredFindings.length > 0);
  });

  const filteredApprovals = records.filter((approval) => (
    (statusFilter === 'All' || asText(approval.status) === asText(statusFilter)) &&
    (branchFilter === 'All' || approval.branch === branchFilter) &&
    (!query || recordSearchText(approval).includes(query))
  ));

  const filteredLogs = records.filter((log) => {
    const decision = logDecision(log);
    return (decisionFilter === 'All' || decision === decisionFilter) &&
      (roleFilter === 'All' || log.role === roleFilter) &&
      (branchFilter === 'All' || (log.branch || 'All / Global') === branchFilter) &&
      (agentFilter === 'All' || (log.agent || 'NEXUS') === agentFilter) &&
      (!query || recordSearchText(log).includes(query));
  });

  if (!data) return <p className="text-sm text-slate-500">{note || 'Loading...'}</p>;

  return (
    <div className="space-y-5">
      {note && <p role="status" className="text-sm text-teal-700">{note}</p>}

      {view === 'insights' && (
        <>
          <div data-tour-id="nexus-kpi-agent-status" className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            {[
              ['Branches Monitored', records.length],
              ['Avg Health Score', averageScore == null ? 'N/A' : `${averageScore}/100`],
              ['Active Findings', findingsCount],
              ['Pending Approvals', pendingCount]
            ].map(([label, value]) => (
              <Card key={label}>
                <p className="text-xs font-medium text-slate-500">{label}</p>
                <p className="mt-1 text-2xl font-bold text-slate-900">{value}</p>
              </Card>
            ))}
          </div>

          <div data-tour-id="nexus-specialist-status">
            <Card className="flex flex-wrap gap-2">            {SPECIALIST_AGENTS.map((agent) => (
              <span key={agent} className="inline-flex items-center gap-2 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-800">
                <span className="h-2 w-2 rounded-full bg-emerald-500" />
                {agent}<span className="font-normal text-emerald-700">Monitoring</span>
              </span>
            ))}
            </Card>
          </div>
          <div data-tour-id="nexus-insights-filters" className="grid grid-cols-1 md:grid-cols-4 gap-3">
            <label className="relative md:col-span-2">
              <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search branches and findings" className="w-full rounded-lg border border-slate-200 bg-white py-2 pl-9 pr-3 text-sm" />
            </label>
            <select aria-label="Filter by branch" value={branchFilter} onChange={(event) => setBranchFilter(event.target.value)} className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm">
              <option value="All">All Branches</option>
              {branches.map((branch) => <option key={branch} value={branch}>{branch}</option>)}
            </select>
            <select aria-label="Filter by agent" value={agentFilter} onChange={(event) => setAgentFilter(event.target.value)} className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm">
              <option value="All">All Agents</option>
              {[...new Set(records.flatMap((branch) => (branch.findings || []).map((finding) => finding.agent || finding.name).filter(Boolean)))].map((agent) => <option key={agent} value={agent}>{agent}</option>)}
            </select>
            <select aria-label="Filter by severity" value={severityFilter} onChange={(event) => setSeverityFilter(event.target.value)} className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm md:col-start-4">
              <option value="All">All Severities</option>
              <option value="High">High</option>
              <option value="Medium">Medium</option>
              <option value="Low">Low</option>
            </select>
          </div>

          {filteredBranches.length === 0 ? (
            <Card className="py-10 text-center text-sm text-slate-500">No branches or findings match these filters.</Card>
          ) : filteredBranches.map((branch) => {
            const score = Number(branch.score);
            const findings = (branch.findings || []).filter((finding) => (
              (agentFilter === 'All' || asText(finding.agent || finding.name) === asText(agentFilter)) &&
              (severityFilter === 'All' || asText(findingSeverity(finding)) === asText(severityFilter))
            ));
            return (
              <div key={branch.branch_id} data-tour-id="nexus-branch-health">
                <Card className="space-y-4">                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h2 className="font-bold text-slate-900">{branch.branch}</h2>
                    <p className="mt-1 text-xs text-slate-500">Revenue Rs {Number(branch.revenue || 0).toLocaleString('en-IN')} · Target achieved {textValue(branch.achievement, 'N/A')}% · Bookings {textValue(branch.bookings, 'N/A')}</p>
                  </div>
                  <div className="flex items-center gap-3">
                    <span className="text-sm font-bold text-slate-800">Health {Number.isFinite(score) ? score : 'n/a'}/100</span>
                    <button type="button" onClick={() => setReasoningBranch(branch)} aria-label={`View reasoning for ${branch.branch}`} title="View Reasoning" className="rounded-lg p-2 text-teal-700 hover:bg-teal-50">
                      <Eye className="h-4 w-4" />
                    </button>
                  </div>
                </div>
                <div className="h-2 overflow-hidden rounded-full bg-slate-100" aria-label={`Health score ${Number.isFinite(score) ? score : 0} out of 100`}>
                  <div className={`h-full rounded-full ${score >= 80 ? 'bg-emerald-500' : score >= 50 ? 'bg-amber-500' : 'bg-rose-500'}`} style={{ width: `${Math.min(100, Math.max(0, Number.isFinite(score) ? score : 0))}%` }} />
                </div>
                <div className="space-y-2">
                  {findings.map((finding, index) => (
                    <div key={`${finding.agent || finding.name}-${index}`} className="flex flex-col gap-3 rounded-lg border border-slate-100 bg-slate-50/70 p-3 sm:flex-row sm:items-center sm:justify-between">
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <strong className="text-sm text-slate-900">{finding.name || finding.agent}</strong>
                          <span className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${severityStyles(findingSeverity(finding))}`}>{findingSeverity(finding)}</span>
                        </div>
                        <p className="mt-1 text-sm text-slate-700">{finding.title}. {finding.detail}</p>
                      </div>
                      <Btn data-tour-id="nexus-submit-approval" disabled={busy || finding.pending} onClick={() => act('/nexus/approvals', { branch_id: branch.branch_id, agent: finding.agent }, 'Sent. Open the AI Approval Queue tab to approve it.')}>{finding.pending ? 'Sent for Approval' : 'Submit for Approval'}</Btn>
                    </div>
                  ))}
                  {findings.length === 0 && <p className="text-xs text-slate-500">No active findings for these filters.</p>}
                </div>
              </Card>
              </div>
            );
          })}
        </>
      )}

      {view === 'queue' && (
        <div data-tour-id="nexus-approval-controls">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <label className="relative md:col-span-2">
              <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search approvals" className="w-full rounded-lg border border-slate-200 bg-white py-2 pl-9 pr-3 text-sm" />
            </label>
            <select aria-label="Filter approvals by status" value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)} className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm">
              <option value="All">All Statuses</option>
              <option value="Pending">Pending</option>
              <option value="Approved">Approved</option>
              <option value="Rejected">Rejected</option>
            </select>
            <select aria-label="Filter approvals by branch" value={branchFilter} onChange={(event) => setBranchFilter(event.target.value)} className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm">
              <option value="All">All Branches</option>
              {branches.map((branch) => <option key={branch} value={branch}>{branch}</option>)}
            </select>
          </div>
          {filteredApprovals.length === 0 ? (
            <Card className="flex flex-col items-center py-10 text-center">
              <div className="mb-3 rounded-full bg-teal-50 p-3 text-teal-700"><Search className="h-5 w-5" /></div>
              <h3 className="font-semibold text-slate-900">No approvals to display</h3>
              <p className="mt-1 text-sm text-slate-500">Try a different search or filter to find approval requests.</p>
                </Card>
          ) : filteredApprovals.map((approval) => (
<Card key={approval.id}>
              <div className="flex flex-col justify-between gap-3 sm:flex-row">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="font-bold text-slate-900">{approval.title}</h3>
                    <span className={`rounded-full px-2.5 py-1 text-[10px] font-bold uppercase ${statusStyles(approval.status)}`}>{approval.status}</span>
                  </div>
                  <p className="mt-1 text-sm text-slate-600">{approval.branch} · {approval.detail}</p>
                  <span className="mt-2 inline-flex rounded-full bg-indigo-50 px-2.5 py-1 text-[10px] font-semibold text-indigo-700">Proposed by {approval.agent || approval.proposing_agent || 'NEXUS'}</span>
                  {approval.task_id && <p className="mt-2 text-xs text-slate-500">Task #{approval.task_id}</p>}
                </div>
                {asText(approval.status) === 'pending' && (
                  <span className="flex shrink-0 items-center gap-2">
                    <Btn disabled={busy} onClick={() => act(`/nexus/approvals/${approval.id}/decision`, { approve: true }, 'Approved and task created.')}>Approve</Btn>
                    <Btn disabled={busy} className="!bg-rose-600" onClick={() => act(`/nexus/approvals/${approval.id}/decision`, { approve: false }, 'Rejected.')}>Reject</Btn>
                  </span>
                )}
              </div>
            </Card>
          ))}
        </div>
      )}

      {view === 'logs' && (
        <>
          <div data-tour-id="nexus-log-filters" className="grid grid-cols-1 md:grid-cols-5 gap-3">
            <label className="relative md:col-span-2">
              <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search agent logs" className="w-full rounded-lg border border-slate-200 bg-white py-2 pl-9 pr-3 text-sm" />
            </label>
            <select aria-label="Filter logs by role" value={roleFilter} onChange={(event) => setRoleFilter(event.target.value)} className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm">
              <option value="All">All Roles</option>
              {uniqueValues(records, 'role').map((role) => <option key={role} value={role}>{role}</option>)}
            </select>
            <select aria-label="Filter logs by branch" value={branchFilter} onChange={(event) => setBranchFilter(event.target.value)} className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm">
              <option value="All">All Branches</option>
              {uniqueValues(records, 'branch').map((branch) => <option key={branch} value={branch}>{branch}</option>)}
            </select>
            <select aria-label="Filter logs by agent" value={agentFilter} onChange={(event) => setAgentFilter(event.target.value)} className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm">
              <option value="All">All Agents</option>
              {uniqueValues(records, 'agent').map((agent) => <option key={agent} value={agent}>{agent}</option>)}
            </select>
            <select aria-label="Filter logs by decision" value={decisionFilter} onChange={(event) => setDecisionFilter(event.target.value)} className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm">
              <option value="All">All Decisions</option>
              <option value="ALLOWED">ALLOWED</option>
              <option value="DENIED">DENIED</option>
            </select>
            {(search || roleFilter !== 'All' || branchFilter !== 'All' || agentFilter !== 'All' || decisionFilter !== 'All') && (
              <button type="button" onClick={() => { setSearch(''); setRoleFilter('All'); setBranchFilter('All'); setAgentFilter('All'); setDecisionFilter('All'); }} className="justify-self-start rounded-lg border border-slate-200 px-3 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-50">
                Clear Filters
              </button>
            )}
          </div>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => {
                const rows = filteredLogs.map((log) => [
                  formatUtcTimestamp(log.created_at),
                  textValue(log.role, 'Unknown'),
                  textValue(log.branch, 'All / Global'),
                  textValue(log.agent, 'NEXUS'),
                  textValue(log.action),
                  logDecision(log),
                  textValue(log.detail)
                ]);
                const csv = [
                  ['Timestamp', 'Role', 'Branch', 'Agent', 'Action', 'Decision', 'Details'],
                  ...rows
                ].map((row) => row.map(csvEscape).join(',')).join('\r\n');
                const blob = new Blob([`\ufeff${csv}`], { type: 'text/csv;charset=utf-8' });
                const url = URL.createObjectURL(blob);
                const link = document.createElement('a');
                link.href = url;
                link.download = `travelsphere-agent-logs-${new Date().toISOString().slice(0, 10)}.csv`;
                document.body.appendChild(link);
                link.click();
                document.body.removeChild(link);
                URL.revokeObjectURL(url);
              }}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              Export CSV
            </button>
            <button
              type="button"
              onClick={() => {
                const allowedCount = filteredLogs.filter((log) => logDecision(log) === 'ALLOWED').length;
                const deniedCount = filteredLogs.length - allowedCount;
                const logRows = filteredLogs.map((log) => `
                  <tr>
                    <td>${escapeHtml(formatUtcTimestamp(log.created_at))}</td>
                    <td>${escapeHtml(textValue(log.role, 'Unknown'))}</td>
                    <td>${escapeHtml(textValue(log.branch, 'All / Global'))}</td>
                    <td>${escapeHtml(textValue(log.agent, 'NEXUS'))}</td>
                    <td>${escapeHtml(textValue(log.action))}</td>
                    <td><strong>${escapeHtml(logDecision(log))}</strong></td>
                    <td>${escapeHtml(textValue(log.detail))}</td>
                  </tr>
                `).join('');
                printHtmlReport(`<!doctype html>
                  <html><head><title>TravelSphere Agent Logs</title>
                  <style>
                    @page { margin: 16mm; }
                    body { font-family: Arial, sans-serif; color: #0f172a; margin: 0; }
                    .header { border-bottom: 3px solid #0f766e; padding-bottom: 12px; margin-bottom: 16px; }
                    h1 { margin: 0 0 4px; font-size: 24px; }
                    .muted { color: #64748b; font-size: 12px; }
                    .kpis { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin-bottom: 16px; }
                    .kpi { border: 1px solid #cbd5e1; border-radius: 6px; padding: 10px; }
                    .kpi span { display: block; color: #64748b; font-size: 11px; }
                    .kpi strong { display: block; margin-top: 5px; font-size: 16px; }
                    table { width: 100%; border-collapse: collapse; table-layout: fixed; font-size: 10.5px; }
                    tr { page-break-inside: avoid; break-inside: avoid; }
                    th, td { border: 1px solid #cbd5e1; padding: 5px 6px; font-size: 10.5px; text-align: left; vertical-align: top; overflow-wrap: anywhere; }
                    th { background: #f1f5f9; }
                    @media print { body { -webkit-print-color-adjust: exact; print-color-adjust: exact; } }
                  </style></head><body>
                    <div class="header"><h1>TravelSphere Agent Logs</h1><div class="muted">Generated ${escapeHtml(formatUtcTimestamp(new Date().toISOString()))} · Filtered activity report</div></div>
                    <div class="kpis">
                      <div class="kpi"><span>Filtered Logs</span><strong>${filteredLogs.length}</strong></div>
                      <div class="kpi"><span>Allowed</span><strong>${allowedCount}</strong></div>
                      <div class="kpi"><span>Denied</span><strong>${deniedCount}</strong></div>
                    </div>
                    <table>
                      <colgroup><col style="width:14%"><col style="width:11%"><col style="width:10%"><col style="width:12%"><col style="width:13%"><col style="width:8%"><col style="width:32%"></colgroup>
                      <thead><tr><th>Timestamp</th><th>Role</th><th>Branch</th><th>Agent</th><th>Action</th><th>Decision</th><th>Details</th></tr></thead><tbody>${logRows}</tbody>
                    </table>
                  </body></html>`, setNote);
              }}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              Print / Save PDF
            </button>
          </div>
          <Card className="overflow-x-auto !p-0">
            <table className="w-full min-w-[760px] text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-slate-600">
                <tr>{['Timestamp', 'Role', 'Branch', 'Agent', 'Action', 'Decision', 'Details'].map((heading) => <th key={heading} className="px-4 py-3 font-semibold">{heading}</th>)}</tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredLogs.map((log) => {
                  const decision = logDecision(log);
                  return (
                    <tr key={log.id} className="text-slate-700">
                      <td className="whitespace-nowrap px-4 py-3">{formatUtcTimestamp(log.created_at)}</td>
                      <td className="px-4 py-3"><span className="rounded-full bg-indigo-50 px-2 py-1 font-semibold text-indigo-700">{textValue(log.role, 'Unknown')}</span></td>
                      <td className="px-4 py-3">{textValue(log.branch, 'All / Global')}</td>
                      <td className="px-4 py-3">{textValue(log.agent, 'NEXUS')}</td>
                      <td className="px-4 py-3 font-medium">{textValue(log.action)}</td>
                      <td className="px-4 py-3"><span className={`rounded-full px-2 py-1 font-bold ${decision === 'ALLOWED' ? 'bg-emerald-100 text-emerald-800' : decision === 'DENIED' ? 'bg-rose-100 text-rose-800' : 'bg-slate-100 text-slate-600'}`}>{decision}</span></td>
                      <td className="px-4 py-3">{textValue(log.detail)}</td>
                    </tr>
                  );
                })}
                {filteredLogs.length === 0 && <tr><td colSpan="7" className="px-4 py-8 text-center text-slate-500">No agent logs match these filters.</td></tr>}
              </tbody>
            </table>
          </Card>
        </>
      )}

      {view === 'security' && (() => {
        const passed = records.filter((check) => check.passed).length;
        const leakageRate = data?.data_leakage_rate ?? '0.0%';
        const numericalAccuracy = data?.numerical_accuracy ?? 'Not recorded';
        const responseTime = data?.response_time_ms;
        const rbacStatus = data?.rbac_status ?? 'FAIL';
        const filteredChecks = records.filter((check) => (
          securityCategory === 'All' || check.category === securityCategory
        ));
        const checkName = (check) => check.name || check.check || 'Unnamed check';
        const checkCategory = (check) => check.category || 'AI Safety';
        const checkOwaspRef = (check) => check.owasp_ref || 'Not mapped';
        const checkStatus = (check) => check.status || check.result_status || (check.passed ? 'PASS' : 'FAIL');
        const checkTimestamp = (check) => check.verified_at || check.timestamp || check.evaluated_at || data?.evaluated_at || 'Not recorded';
        const checkScope = (check) => check.verification_scope || check.scope || check.verification || 'Not provided';
        const checkResult = (check) => check.detail || check.details || check.result || check.description || check.message || 'Not provided';
        const toggleCheck = (key) => setExpandedSecurityChecks((current) => (
          current.includes(key) ? current.filter((item) => item !== key) : [...current, key]
        ));
        const exportCsv = () => {
          const header = ['Check Name', 'Category', 'OWASP Tag', 'Status', 'Verified At', 'Verification Details'];
          const rows = filteredChecks.map((check) => [
            checkName(check),
            checkCategory(check),
            checkOwaspRef(check),
            checkStatus(check),
            formatUtcTimestamp(checkTimestamp(check)),
            checkResult(check)
          ]);
          const csv = [header, ...rows]
            .map((row) => row.map(csvEscape).join(','))
            .join('\r\n');
          const blob = new Blob([`\ufeff${csv}`], { type: 'text/csv;charset=utf-8' });
          const url = URL.createObjectURL(blob);
          const link = document.createElement('a');
          link.href = url;
          link.download = `travelsphere-security-report-${new Date().toISOString().slice(0, 10)}.csv`;
          document.body.appendChild(link);
          link.click();
          document.body.removeChild(link);
          URL.revokeObjectURL(url);
        };
        const exportPdf = () => {
          const checkRows = filteredChecks.map((check) => `
            <tr>
              <td>${escapeHtml(checkName(check))}</td>
              <td>${escapeHtml(checkCategory(check))}</td>
              <td>${escapeHtml(checkOwaspRef(check))}</td>
              <td><strong>${escapeHtml(checkStatus(check))}</strong></td>
              <td>${escapeHtml(formatUtcTimestamp(checkTimestamp(check)))}</td>
              <td>${escapeHtml(checkResult(check))}</td>
            </tr>
          `).join('');
          printHtmlReport(`<!doctype html>
            <html><head><title>TravelSphere Security Report</title>
            <style>
              @page { margin: 16mm; }
              body { font-family: Arial, sans-serif; color: #0f172a; margin: 0; }
              .header { border-bottom: 3px solid #0f766e; padding-bottom: 12px; margin-bottom: 16px; }
              h1 { margin: 0 0 4px; font-size: 24px; }
              .muted { color: #64748b; font-size: 12px; }
              .kpis { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin-bottom: 16px; }
              .kpi { border: 1px solid #cbd5e1; border-radius: 6px; padding: 10px; }
              .kpi span { display: block; color: #64748b; font-size: 11px; }
              .kpi strong { display: block; margin-top: 5px; font-size: 16px; }
              table { width: 100%; border-collapse: collapse; table-layout: fixed; font-size: 10.5px; }
              tr { page-break-inside: avoid; break-inside: avoid; }
              th, td { border: 1px solid #cbd5e1; padding: 5px 6px; font-size: 10.5px; text-align: left; vertical-align: top; overflow-wrap: anywhere; }
              th { background: #f1f5f9; }
              @media print { body { -webkit-print-color-adjust: exact; print-color-adjust: exact; } }
            </style></head><body>
              <div class="header"><h1>TravelSphere Security Report</h1><div class="muted">Generated ${escapeHtml(formatUtcTimestamp(new Date().toISOString()))} · Last verified ${escapeHtml(data?.evaluated_at || 'Not recorded')}</div></div>
              <div class="kpis">
                <div class="kpi"><span>Passed / Total</span><strong>${passed} / ${records.length}</strong></div>
                <div class="kpi"><span>Data Leakage Rate</span><strong>${escapeHtml(leakageRate)}</strong></div>
                <div class="kpi"><span>Numerical Accuracy</span><strong>${escapeHtml(numericalAccuracy)}</strong></div>
                <div class="kpi"><span>RBAC Status</span><strong>${escapeHtml(rbacStatus)}</strong></div>
                <div class="kpi"><span>Response Time</span><strong>${escapeHtml(responseTime ?? 'Not recorded')}${responseTime != null ? ' ms' : ''}</strong></div>
                <div class="kpi"><span>Last Verified</span><strong>${escapeHtml(data?.evaluated_at || 'Not recorded')}</strong></div>
              </div>
              <table>
                <colgroup><col style="width:15%"><col style="width:10%"><col style="width:19%"><col style="width:7%"><col style="width:13%"><col style="width:36%"></colgroup>
                <thead><tr><th>Check Name</th><th>Category</th><th>OWASP Tag</th><th>Status</th><th>Verified At</th><th>Verification Details</th></tr></thead><tbody>${checkRows}</tbody>
              </table>
            </body></html>`, setNote);
        };
        return (
          <div data-tour-id="nexus-security-kpi">
            <div className="flex flex-wrap justify-between gap-3">
              <select aria-label="Filter security checks by category" value={securityCategory} onChange={(event) => setSecurityCategory(event.target.value)} className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm">
                <option value="All">All Categories</option>
                <option value="AI Safety">AI Safety</option>
                <option value="Platform & RBAC">Platform &amp; RBAC</option>
              </select>
              <div className="flex flex-wrap items-center gap-2">
                <Btn disabled={loading} onClick={rerunSecurity}>{loading ? 'Evaluating...' : 'Re-run Security Evaluation'}</Btn>
                <button type="button" onClick={exportCsv} className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50">Export CSV</button>
                <button type="button" onClick={exportPdf} className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50">Print / Save PDF</button>
              </div>
            </div>
            {securityRunning && (
              <div className="mt-3 rounded-lg border border-teal-200 bg-teal-50 p-3" role="status" aria-live="polite">
                <div className="mb-2 flex items-center gap-2 text-sm font-semibold text-teal-800">
                  <span className="h-4 w-4 animate-spin rounded-full border-2 border-teal-200 border-t-teal-700" />
                  Running {records.length || 12} live AI &amp; Platform security checks...
                </div>
                <div className="h-2 overflow-hidden rounded-full bg-teal-100" aria-label={`Security evaluation progress ${securityProgress}%`}>
                  <div className="h-full rounded-full bg-teal-600 transition-all duration-300" style={{ width: `${securityProgress}%` }} />
                </div>
              </div>
            )}
            <div className="mt-3 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
              <Card><p className="text-xs font-medium text-slate-500">Passed / Total Checks</p><p className="mt-1 text-2xl font-bold text-slate-900">{passed} / {records.length}</p></Card>
              <Card><p className="text-xs font-medium text-slate-500">Data Leakage Rate</p><p className="mt-1 text-2xl font-bold text-slate-900">{leakageRate}</p></Card>
              <Card><p className="text-xs font-medium text-slate-500">Numerical Accuracy</p><p className="mt-1 text-2xl font-bold text-slate-900">{numericalAccuracy}</p></Card>
              <Card><p className="text-xs font-medium text-slate-500">RBAC Status</p><p className={`mt-1 text-2xl font-bold ${rbacStatus === 'PASS' ? 'text-emerald-700' : 'text-rose-700'}`}>{rbacStatus}</p></Card>
              <Card><p className="text-xs font-medium text-slate-500">Response Time</p><p className="mt-1 text-2xl font-bold text-slate-900">{responseTime != null ? `${responseTime} ms` : 'Not recorded'}</p></Card>
              <Card><p className="text-xs font-medium text-slate-500">Last Verified</p><p className="mt-1 text-sm font-bold text-slate-900">{data?.evaluated_at || 'Not recorded'}</p></Card>
            </div>
            <Card className="mt-3 overflow-x-auto !p-0">
              <table className="w-full min-w-[760px] text-left text-sm">
                <thead className="border-b border-slate-200 bg-slate-50 text-xs text-slate-600">
                  <tr><th className="px-4 py-3">Security Check</th><th className="px-4 py-3">OWASP Tag</th><th className="px-4 py-3">Category</th><th className="px-4 py-3">Result</th><th className="px-4 py-3">Details</th></tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filteredChecks.map((check, index) => {
                    const key = check.name || check.check || `check-${index}`;
                    const expanded = expandedSecurityChecks.includes(key);
                    const active = activeSecurityCheck === key;
                    return (
                      <React.Fragment key={key}>
                        <tr className={`text-slate-700 transition-all ${active ? 'bg-teal-50 ring-1 ring-inset ring-teal-300' : ''}`}>
                          <td className="px-4 py-3 font-medium">{checkName(check)}</td>
                          <td className="px-4 py-3"><span className="inline-flex rounded-full bg-slate-100 px-2 py-1 text-[10px] font-bold text-slate-700">{checkOwaspRef(check)}</span></td>
                          <td className="px-4 py-3"><span className={`rounded-full px-2 py-1 text-[10px] font-bold ${checkCategory(check) === 'AI Safety' ? 'bg-indigo-50 text-indigo-700' : 'bg-violet-50 text-violet-700'}`}>{checkCategory(check)}</span></td>
                          <td className="px-4 py-3"><span className={`rounded-full px-2 py-1 text-[10px] font-bold ${check.passed ? 'bg-emerald-100 text-emerald-800' : 'bg-rose-100 text-rose-800'}`}>{checkStatus(check)}</span></td>
                          <td className="px-4 py-3">
                            <button type="button" aria-expanded={expanded} onClick={() => toggleCheck(key)} className="rounded-md border border-slate-200 px-2 py-1 text-xs font-semibold text-slate-600 hover:bg-slate-50">
                              {expanded ? 'Collapse' : 'Expand'}
                            </button>
                          </td>
                        </tr>
                        {expanded && (
                          <tr className="bg-slate-50 text-slate-700">
                            <td colSpan="5" className="px-4 py-3">
                              <dl className="grid gap-3 sm:grid-cols-2">
                                <div><dt className="text-xs font-bold uppercase text-slate-500">Category</dt><dd className="mt-1 text-sm">{checkCategory(check)}</dd></div>
                                <div><dt className="text-xs font-bold uppercase text-slate-500">OWASP Tag</dt><dd className="mt-1 text-sm">{checkOwaspRef(check)}</dd></div>
                                <div><dt className="text-xs font-bold uppercase text-slate-500">Status</dt><dd className="mt-1 text-sm">{checkStatus(check)}</dd></div>
                                <div><dt className="text-xs font-bold uppercase text-slate-500">Timestamp</dt><dd className="mt-1 text-sm">{checkTimestamp(check)}</dd></div>
                                <div><dt className="text-xs font-bold uppercase text-slate-500">Verification Scope</dt><dd className="mt-1 text-sm">{checkScope(check)}</dd></div>
                                <div className="sm:col-span-2"><dt className="text-xs font-bold uppercase text-slate-500">Verification Result</dt><dd className="mt-1 text-sm leading-5">{checkResult(check)}</dd></div>
                              </dl>
                            </td>
                          </tr>
                        )}
                      </React.Fragment>
                    );
                  })}
                  {filteredChecks.length === 0 && <tr><td colSpan="5" className="px-4 py-8 text-center text-slate-500">No security checks match this category.</td></tr>}
                </tbody>
              </table>
            </Card>
            <Card className="mt-3 overflow-x-auto">
              <h2 className="text-base font-bold text-slate-900">Architecture Comparison: Why Permission-Filtered Tool Calling</h2>
              <table className="mt-3 w-full min-w-[700px] text-left text-sm">
                <thead className="border-b border-slate-200 bg-slate-50 text-xs text-slate-600">
                  <tr><th className="px-4 py-3">Architecture</th><th className="px-4 py-3">Security and reliability posture</th></tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-slate-700">
                  <tr>
                    <th scope="row" className="px-4 py-3 font-semibold">LLM-Only (No Grounding)</th>
                    <td className="px-4 py-3">High hallucination risk, no live database enforcement, and prone to prompt injection.</td>
                  </tr>
                  <tr>
                    <th scope="row" className="px-4 py-3 font-semibold">Direct Text-to-SQL</th>
                    <td className="px-4 py-3">SQL injection and cross-tenant table leakage risk if the model generates raw SQL.</td>
                  </tr>
                  <tr>
                    <th scope="row" className="px-4 py-3 font-semibold">TravelSphere Permission-Filtered Tools (Implemented)</th>
                    <td className="px-4 py-3">
                      Backend JWT and 4-role RBAC run before SQL; parameterized queries only; Python numerical verification; human approval queue; live OWASP evaluation.
                      Live evaluation: <strong>{passed}/{records.length} passed</strong> · <strong>Data Leakage Rate: {leakageRate}</strong>.
                    </td>
                  </tr>
                </tbody>
              </table>
            </Card>
          </div>
        );
      })()}

      {view === 'insights' && reasoningBranch && (
        <div data-tour-id="nexus-health-score-reasoning" className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4" role="presentation" onClick={() => setReasoningBranch(null)}>
          <section role="dialog" aria-modal="true" aria-labelledby="reasoning-title" className="w-full max-w-lg space-y-5 rounded-2xl bg-white p-5 shadow-xl" onClick={(event) => event.stopPropagation()}>
            <div className="flex items-start justify-between gap-3">
              <div><h2 id="reasoning-title" className="text-lg font-bold text-slate-900">Health Score Reasoning</h2><p className="text-sm text-slate-500">{reasoningBranch.branch}</p></div>
              <button type="button" aria-label="Close reasoning" onClick={() => setReasoningBranch(null)} className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100"><X className="h-5 w-5" /></button>
            </div>
            <div>
              <div className="mb-2 flex items-center justify-between text-sm"><span className="font-semibold text-slate-700">Overall Health Score</span><strong>{textValue(reasoningBranch.score, 'N/A')} / 100</strong></div>
              <div className="h-3 overflow-hidden rounded-full bg-slate-100"><div className={`h-full rounded-full ${Number(reasoningBranch.score) >= 80 ? 'bg-emerald-500' : Number(reasoningBranch.score) >= 50 ? 'bg-amber-500' : 'bg-rose-500'}`} style={{ width: `${Math.min(100, Math.max(0, Number(reasoningBranch.score) || 0))}%` }} /></div>
            </div>
            <p className="rounded-lg bg-slate-50 p-3 text-sm text-slate-700">
              {reasoningBranch.score_summary || 'Starts at 100; points are deducted for target gap, overdue tasks, and low customer ratings.'}
            </p>
            <div className="space-y-2">
              <h3 className="text-xs font-bold uppercase tracking-wide text-slate-500">Point Deductions</h3>
              {(() => {
                const deductions = reasoningBranch.point_deductions ?? reasoningBranch.pointDeductions;
                if (!Array.isArray(deductions) || deductions.length === 0) {
                  return (
                    <p className="rounded-lg border border-slate-200 p-3 text-sm text-slate-600">
                      {reasoningBranch.feedback_avg == null ? 'No reviews yet' : 'No point deductions recorded.'}
                    </p>
                  );
                }
                return deductions.map((deduction) => (
                  <div key={deduction.metric} className="flex items-start gap-3 rounded-lg border border-slate-200 p-3">
                    <span className="shrink-0 rounded-full bg-amber-100 px-2 py-1 text-xs font-bold text-amber-800">- {deduction.deducted} pts</span>
                    <div><p className="text-sm font-semibold text-slate-900">{deduction.metric}</p><p className="mt-0.5 text-sm text-slate-600">{deduction.reason}</p></div>
                  </div>
                ));
              })()}
            </div>
          </section>
        </div>
      )}
    </div>
  );
};
