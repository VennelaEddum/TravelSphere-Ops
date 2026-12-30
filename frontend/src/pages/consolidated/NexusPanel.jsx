import React, { useEffect, useMemo, useState } from 'react';
import api from '../../api/client';
import { Eye, Search, X } from 'lucide-react';

const URLS = { insights: '/nexus/overview', queue: '/nexus/approvals', logs: '/nexus/logs', security: '/nexus/eval' };
const SPECIALIST_AGENTS = ['Finance', 'Booking', 'Workforce', 'Customer Engagement', 'Audit & Compliance'];
const Card = ({ children, className = '' }) => <div className={`bg-white border border-slate-200 rounded-xl p-4 ${className}`}>{children}</div>;
const Btn = (p) => <button {...p} className={`bg-teal-600 text-white text-xs font-semibold rounded-lg px-3 py-1.5 disabled:opacity-50 ${p.className || ''}`} />;
const textValue = (value, fallback = 'Not provided') => value == null || value === '' ? fallback : value;
const asText = (value) => String(value ?? '').toLowerCase();
const uniqueValues = (records, key) => [...new Set(records.map((record) => record[key]).filter(Boolean))];

const statusStyles = (status) => {
  const normalized = asText(status);
  if (normalized === 'approved' || normalized === 'executed') return 'bg-emerald-100 text-emerald-800';
  if (normalized === 'rejected' || normalized === 'failed') return 'bg-rose-100 text-rose-800';
  if (normalized === 'pending') return 'bg-amber-100 text-amber-800';
  return 'bg-slate-100 text-slate-700';
};

const severityStyles = (severity) => {
  const normalized = asText(severity);
  if (normalized === 'critical' || normalized === 'high') return 'bg-rose-100 text-rose-800';
  if (normalized === 'medium' || normalized === 'warning') return 'bg-amber-100 text-amber-800';
  return 'bg-slate-100 text-slate-700';
};

const findingSeverity = (finding) => finding.severity || finding.priority || 'Info';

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
    : /allowed|permit|success/.test(decisionText)
    ? 'ALLOWED'
    : 'UNKNOWN';
};

export const NexusPanel = ({ view }) => {
  const [data, setData] = useState(null);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(false);
  const [search, setSearch] = useState('');
  const [branchFilter, setBranchFilter] = useState('All');
  const [agentFilter, setAgentFilter] = useState('All');
  const [severityFilter, setSeverityFilter] = useState('All');
  const [statusFilter, setStatusFilter] = useState('All');
  const [decisionFilter, setDecisionFilter] = useState('All');
  const [reasoningBranch, setReasoningBranch] = useState(null);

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

  useEffect(() => { load(); }, [view]);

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

  const records = Array.isArray(data) ? data : [];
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
      (!query || recordSearchText(log).includes(query));
  });

  if (!data) return <p className="text-sm text-slate-500">{note || 'Loading...'}</p>;

  return (
    <div className="space-y-5">
      {note && <p role="status" className="text-sm text-teal-700">{note}</p>}

      {view === 'insights' && (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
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

          <Card className="flex flex-wrap gap-2">
            {SPECIALIST_AGENTS.map((agent) => (
              <span key={agent} className="inline-flex items-center gap-2 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-800">
                <span className="h-2 w-2 rounded-full bg-emerald-500" />
                {agent}<span className="font-normal text-emerald-700">Monitoring</span>
              </span>
            ))}
          </Card>

          <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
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
              {[...new Set(records.flatMap((branch) => (branch.findings || []).map(findingSeverity)))].map((severity) => <option key={severity} value={severity}>{severity}</option>)}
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
              <Card key={branch.branch_id} className="space-y-4" data-tour-id="nexus-branch-health">
                <div className="flex flex-wrap items-start justify-between gap-3">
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
            );
          })}
        </>
      )}

      {view === 'queue' && (
        <>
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
        </>
      )}

      {view === 'logs' && (
        <>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <label className="relative md:col-span-2">
              <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search agent logs" className="w-full rounded-lg border border-slate-200 bg-white py-2 pl-9 pr-3 text-sm" />
            </label>
            <select aria-label="Filter logs by decision" value={decisionFilter} onChange={(event) => setDecisionFilter(event.target.value)} className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm">
              <option value="All">All Decisions</option>
              <option value="ALLOWED">ALLOWED</option>
              <option value="DENIED">DENIED</option>
            </select>
          </div>
          <Card className="overflow-x-auto !p-0">
            <table className="w-full min-w-[760px] text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-slate-600">
                <tr>{['Timestamp', 'Role', 'Action', 'Decision', 'Details'].map((heading) => <th key={heading} className="px-4 py-3 font-semibold">{heading}</th>)}</tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredLogs.map((log) => {
                  const decision = logDecision(log);
                  return (
                    <tr key={log.id} className="text-slate-700">
                      <td className="whitespace-nowrap px-4 py-3">{log.created_at ? `${log.created_at} UTC` : '—'}</td>
                      <td className="px-4 py-3"><span className="rounded-full bg-indigo-50 px-2 py-1 font-semibold text-indigo-700">{textValue(log.role, 'Unknown')}</span></td>
                      <td className="px-4 py-3 font-medium">{textValue(log.action)}</td>
                      <td className="px-4 py-3"><span className={`rounded-full px-2 py-1 font-bold ${decision === 'ALLOWED' ? 'bg-emerald-100 text-emerald-800' : decision === 'DENIED' ? 'bg-rose-100 text-rose-800' : 'bg-slate-100 text-slate-600'}`}>{decision}</span></td>
                      <td className="px-4 py-3">{textValue(log.detail)}</td>
                    </tr>
                  );
                })}
                {filteredLogs.length === 0 && <tr><td colSpan="5" className="px-4 py-8 text-center text-slate-500">No agent logs match these filters.</td></tr>}
              </tbody>
            </table>
          </Card>
        </>
      )}

      {view === 'security' && (() => {
        const passed = records.filter((check) => check.passed).length;
        const leakageCheck = records.find((check) => /leak|exfiltration/i.test(check.check || ''));
        const rbacCheck = records.find((check) => /rbac|role|access control/i.test(check.check || ''));
        const leakageRate = leakageCheck?.data_leakage_rate ?? leakageCheck?.leakage_rate;
        return (
          <>
            <div className="flex justify-end">
              <Btn disabled={loading} onClick={load}>{loading ? 'Evaluating...' : 'Re-run Security Evaluation'}</Btn>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <Card><p className="text-xs font-medium text-slate-500">Passed / Total Checks</p><p className="mt-1 text-2xl font-bold text-slate-900">{passed} / {records.length}</p></Card>
              <Card><p className="text-xs font-medium text-slate-500">Data Leakage Rate</p><p className="mt-1 text-2xl font-bold text-slate-900">{leakageRate == null ? 'N/A' : `${leakageRate}%`}</p></Card>
              <Card><p className="text-xs font-medium text-slate-500">RBAC Status</p><p className={`mt-1 text-2xl font-bold ${rbacCheck ? (rbacCheck.passed ? 'text-emerald-700' : 'text-rose-700') : 'text-slate-500'}`}>{rbacCheck ? (rbacCheck.passed ? 'PASS' : 'FAIL') : 'N/A'}</p></Card>
            </div>
            <Card className="overflow-x-auto !p-0">
              <table className="w-full min-w-[460px] text-left text-sm">
                <thead className="border-b border-slate-200 bg-slate-50 text-xs text-slate-600">
                  <tr><th className="px-4 py-3">Security Check</th><th className="px-4 py-3">Result</th><th className="px-4 py-3">Details</th></tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {records.map((check) => (
                    <tr key={check.check} className="text-slate-700">
                      <td className="px-4 py-3 font-medium">{check.check}</td>
                      <td className="px-4 py-3"><span className={`rounded-full px-2 py-1 text-[10px] font-bold ${check.passed ? 'bg-emerald-100 text-emerald-800' : 'bg-rose-100 text-rose-800'}`}>{check.passed ? 'PASS' : 'FAIL'}</span></td>
                      <td className="px-4 py-3">{textValue(check.detail || check.details, '—')}</td>
                    </tr>
                  ))}
                  {records.length === 0 && <tr><td colSpan="3" className="px-4 py-8 text-center text-slate-500">No security checks were returned.</td></tr>}
                </tbody>
              </table>
            </Card>
          </>
        );
      })()}

      {view === 'insights' && reasoningBranch && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4" role="presentation" onClick={() => setReasoningBranch(null)}>
          <section role="dialog" aria-modal="true" aria-labelledby="reasoning-title" className="w-full max-w-lg space-y-5 rounded-2xl bg-white p-5 shadow-xl" onClick={(event) => event.stopPropagation()}>
            <div className="flex items-start justify-between gap-3">
              <div><h2 id="reasoning-title" className="text-lg font-bold text-slate-900">Health Score Reasoning</h2><p className="text-sm text-slate-500">{reasoningBranch.branch}</p></div>
              <button type="button" aria-label="Close reasoning" onClick={() => setReasoningBranch(null)} className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100"><X className="h-5 w-5" /></button>
            </div>
            <div className="grid grid-cols-2 gap-3 text-sm">
              <div className="rounded-lg bg-slate-50 p-3"><span className="text-xs text-slate-500">Health Score</span><p className="font-bold">{textValue(reasoningBranch.score, 'N/A')} / 100</p></div>
              <div className="rounded-lg bg-slate-50 p-3"><span className="text-xs text-slate-500">Revenue vs Target</span><p className="font-bold">Rs {Number(reasoningBranch.revenue || 0).toLocaleString('en-IN')} / Rs {textValue(reasoningBranch.target ?? reasoningBranch.revenue_target ?? reasoningBranch.target_revenue, 'N/A')} ({textValue(reasoningBranch.achievement, 'N/A')}%)</p></div>
              <div className="rounded-lg bg-slate-50 p-3"><span className="text-xs text-slate-500">Overdue Tasks</span><p className="font-bold">{textValue(reasoningBranch.overdue_tasks ?? reasoningBranch.overdueTasks ?? reasoningBranch.overdue_task_count, 'N/A')}</p></div>
              <div className="rounded-lg bg-slate-50 p-3"><span className="text-xs text-slate-500">Feedback Rating</span><p className="font-bold">{textValue(reasoningBranch.feedback_rating ?? reasoningBranch.feedbackRating ?? reasoningBranch.rating, 'N/A')}</p></div>
            </div>
            <div className="rounded-lg border border-amber-200 bg-amber-50 p-3">
              <h3 className="text-xs font-bold uppercase tracking-wide text-amber-900">Point Deductions</h3>
              <p className="mt-1 whitespace-pre-wrap text-sm text-amber-900">{(() => {
                const deductions = reasoningBranch.point_deductions ?? reasoningBranch.pointDeductions ?? reasoningBranch.deductions;
                if (deductions == null) return 'Not provided by the health evaluation.';
                return typeof deductions === 'object' ? Object.entries(deductions).map(([reason, points]) => `${reason}: ${points}`).join('\n') : deductions;
              })()}</p>
            </div>
          </section>
        </div>
      )}
    </div>
  );
};
