import React, { useEffect, useState } from 'react';
import api from '../../api/client';

const URLS = { insights: '/nexus/overview', queue: '/nexus/approvals', logs: '/nexus/logs', security: '/nexus/eval' };
const Card = ({ children }) => <div className="bg-white border border-slate-200 rounded-xl p-4">{children}</div>;
const Btn = (p) => <button {...p} className="bg-teal-600 text-white text-xs font-semibold rounded-lg px-3 py-1.5 disabled:opacity-50" />;

export const NexusPanel = ({ view }) => {
  const [data, setData] = useState(null);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const load = () => api.get(URLS[view]).then((r) => setData(r.data)).catch((e) => setNote(e.response?.data?.detail || 'Cannot reach the backend.'));
  useEffect(() => { load(); }, []);

  const act = async (url, body, ok) => {
    setBusy(true);
    try { await api.post(url, body); setNote(ok); await load(); }
    catch (e) { setNote(e.response?.data?.detail || 'Action failed.'); }
    setBusy(false);
  };

  if (!data) return <p className="text-sm text-slate-500">{note || 'Loading...'}</p>;
  return (
    <div className="space-y-3">
      {note && <p className="text-sm text-teal-700">{note}</p>}
      {data.length === 0 && <Card>Nothing to show yet.</Card>}
      {view === 'insights' && data.map((b) => (
        <Card key={b.branch_id}>
          <div className="flex justify-between font-bold"><span>{b.branch}</span><span>Health {b.score ?? 'n/a'}/100</span></div>
          <p className="text-xs text-slate-500">Revenue Rs {b.revenue.toLocaleString('en-IN')} | Target achieved {b.achievement ?? 'n/a'}% | Bookings {b.bookings}</p>
          {b.findings.map((f) => (
            <div key={f.agent} className="flex justify-between gap-3 items-center border-t mt-2 pt-2 text-sm">
              <span><strong>{f.name}:</strong> {f.title}. {f.detail}</span>
              <Btn disabled={busy || f.pending} onClick={() => act('/nexus/approvals', { branch_id: b.branch_id, agent: f.agent }, 'Sent. Open the AI Approval Queue tab to approve it.')}>{f.pending ? 'Sent for Approval' : 'Submit for Approval'}</Btn>
            </div>
          ))}
        </Card>
      ))}
      {view === 'queue' && data.map((a) => (
        <Card key={a.id}>
          <div className="flex justify-between gap-3 text-sm">
            <span><strong>{a.title}</strong> ({a.branch})<br />{a.detail}<br /><span className="text-xs text-slate-500">{a.status}{a.task_id ? ` | Task #${a.task_id}` : ''}</span></span>
            {a.status === 'Pending' && (
              <span className="flex gap-2 items-center">
                <Btn disabled={busy} onClick={() => act(`/nexus/approvals/${a.id}/decision`, { approve: true }, 'Approved and task created.')}>Approve</Btn>
                <Btn disabled={busy} onClick={() => act(`/nexus/approvals/${a.id}/decision`, { approve: false }, 'Rejected.')}>Reject</Btn>
              </span>
            )}
          </div>
        </Card>
      ))}
      {view === 'logs' && data.map((l) => <Card key={l.id}><p className="text-xs">{l.created_at} UTC | {l.role} | <strong>{l.action}</strong> | {l.detail}</p></Card>)}
      {view === 'security' && data.map((c) => <Card key={c.check}><p className="text-sm">{c.passed ? 'PASS' : 'FAIL'}: {c.check}</p></Card>)}
    </div>
  );
};
