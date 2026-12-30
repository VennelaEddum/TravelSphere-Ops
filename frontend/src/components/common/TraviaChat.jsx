import React, { useEffect, useRef, useState } from 'react';
import { Bot, Send, Sparkles, Maximize2, Minimize2 } from 'lucide-react';
import api from '../../api/client';
import { useAuth } from '../../context/AuthContext';

const md = (t) => t.split(/\*\*(.+?)\*\*/g).map((s, i) => (i % 2 ? <strong key={i}>{s}</strong> : s));
const STEPS = ['Understanding your question', 'Checking your access', 'Reading live records', 'Writing the answer'];
const NEXT = {
  'Finance Agent': ['Weakest branch', 'How can Nagpur improve?'],
  'Booking Agent': ['Show bookings', 'Show revenue'],
  'Workforce Agent': ['Pending approvals', 'Customer feedback'],
  NEXUS: ['Submit plan for Nagpur', 'Pending approvals'],
};

const Typed = ({ text, animate, onTick }) => {
  const [n, setN] = useState(animate ? 0 : text.length);
  useEffect(() => {
    if (n >= text.length) return undefined;
    const t = setTimeout(() => { setN(n + 4); onTick(); }, 15);
    return () => clearTimeout(t);
  }, [n, text]);
  return md(text.slice(0, n));
};

export const TraviaChat = () => {
  const { role, user, selectedBranch } = useAuth();
  const staff = role === 'Staff';
  const [items, setItems] = useState([]);
  const [text, setText] = useState('');
  const [expanded, setExpanded] = useState(false);
  const [pending, setPending] = useState('');
  const [step, setStep] = useState(0);
  const [fresh, setFresh] = useState(false);
  const [error, setError] = useState('');
  const [submitted, setSubmitted] = useState({});
  const end = useRef(null);
  const scroll = () => { end.current?.scrollIntoView({ block: 'nearest' }); };
  const load = async (response) => {
    try {
      const r = await api.get('/nexus/history');
      const rows = [...r.data];
      if (response) {
        const lastAssistant = rows.map((item) => item.sender).lastIndexOf('assistant');
        const responseWasStored = lastAssistant > 0
          && rows[lastAssistant].text === response.reply
          && rows[lastAssistant - 1].sender === 'user'
          && rows[lastAssistant - 1].text === response.question;
        if (responseWasStored) {
          rows[lastAssistant] = {
            ...rows[lastAssistant],
            data_scope: response.data_scope,
            tools_used: response.tools_used,
            mode: response.mode,
            proposed_action: response.proposed_action
          };
        } else {
          rows.push(
            { sender: 'user', text: response.question },
            {
              sender: 'assistant',
              text: response.reply,
              source: response.data_scope,
              data_scope: response.data_scope,
              tools_used: response.tools_used,
              mode: response.mode,
              proposed_action: response.proposed_action
            }
          );
        }
      }
      setItems(rows);
    } catch {
      setError('Cannot reach the backend.');
      if (response) {
        setItems((current) => [
          ...current,
          { sender: 'user', text: response.question },
          {
            sender: 'assistant',
            text: response.reply,
            source: response.data_scope,
            data_scope: response.data_scope,
            tools_used: response.tools_used,
            mode: response.mode,
            proposed_action: response.proposed_action
          }
        ]);
      }
    }
  };

  useEffect(() => { load(); }, []);
  useEffect(scroll, [items, pending, step]);
  useEffect(() => {
    if (!pending) return undefined;
    const t = setInterval(() => setStep((s) => Math.min(s + 1, STEPS.length - 1)), 700);
    return () => clearInterval(t);
  }, [pending]);

  const send = async (question = text) => {
    if (!question.trim() || pending) return;
    setPending(question); setText(''); setError(''); setStep(0); setFresh(false);
    try {
      const { data } = await api.post(
        '/nexus/chat',
        { message: question, selectedBranch },
        { timeout: 45000 }
      );
      setFresh(true);
      await load({ ...data, question });
    } catch { setError('TRAVIA could not answer. Please try again.'); setText(question); }
    setPending('');
  };

  const last = items[items.length - 1];
  const tool = last?.source?.split('| ')[1];
  const chips = staff ? ['My tasks', 'My bookings', 'Tour packages'] : NEXT[tool] || ['Show revenue', 'Weakest branch', 'Tour packages'];
  const mine = 'self-end bg-teal-600 text-white rounded-2xl rounded-br-sm px-4 py-2 text-sm max-w-[85%]';
  const submitAction = async (message, index) => {
    try {
      await api.post('/nexus/approvals', message.proposed_action);
      setSubmitted((current) => ({ ...current, [index]: true }));
      setError('');
    } catch {
      setError('Could not submit this action for approval.');
    }
  };

  return (
    <div className={`fixed bottom-24 right-4 z-50 flex flex-col gap-3 bg-slate-50 border border-slate-300 rounded-2xl shadow-xl p-3 ${expanded ? 'w-[calc(100vw-2rem)] max-w-3xl h-[85vh] max-h-[calc(100vh-7rem)]' : 'w-[92vw] max-w-sm h-[65vh] max-h-[calc(100vh-7rem)]'}`}>
      <div className="flex justify-between items-center shrink-0">
        <div className="flex items-center gap-2">
          <span className="bg-gradient-to-br from-teal-500 to-slate-900 text-white rounded-full p-2"><Sparkles className="w-4 h-4" /></span>
          <div><p className="text-sm font-bold text-slate-900">TRAVIA AI</p><p className="text-[11px] text-slate-500">{role} scope{selectedBranch ? ` · ${selectedBranch}` : ''}</p></div>
        </div>
        <div className="flex items-center gap-3">
          <button onClick={() => setExpanded((value) => !value)} aria-label={expanded ? 'Collapse chat' : 'Expand chat'} className="text-teal-700">
            {expanded ? <Minimize2 className="w-4 h-4" /> : <Maximize2 className="w-4 h-4" />}
          </button>
          <button onClick={() => api.delete('/nexus/history').then(() => { setItems([]); setSubmitted({}); setError(''); })} className="text-xs font-semibold text-teal-700">New chat</button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto flex flex-col gap-3 min-h-0">
        {items.length === 0 && !pending && (
          <p className="text-center text-sm text-slate-500 mt-8">Hi {user?.name?.split(' ')[0] || 'there'}, what should we look at today?</p>
        )}
        {items.map((m, i) => m.sender === 'user' ? <div key={i} className={mine}>{m.text}</div> : (
          <div key={i} className="flex gap-2">
            <Bot className="w-5 h-5 text-teal-600 shrink-0 mt-2" />
            <div className="bg-white border border-slate-200 rounded-2xl rounded-tl-sm px-4 py-3 text-sm whitespace-pre-wrap">
              <Typed text={m.text} animate={fresh && i === items.length - 1} onTick={scroll} />
              <div className="mt-2 flex flex-wrap gap-1">
                <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] text-slate-600">Scope: {m.data_scope || `${role} scope`}</span>
                <span className="rounded-full bg-teal-50 px-2 py-0.5 text-[10px] text-teal-700">Agent/Tools Used: {(m.tools_used || (m.source?.includes('|') ? [m.source.split('|').slice(1).join('|').trim()] : [])).join(', ') || 'TRAVIA'}</span>
                <span className="rounded-full bg-indigo-50 px-2 py-0.5 text-[10px] text-indigo-700">{m.mode || (m.source?.startsWith('Gemini Live') ? 'Gemini Live' : 'Rule-Based Fallback')}</span>
              </div>
              {m.proposed_action && (
                <button
                  onClick={() => submitAction(m, i)}
                  disabled={submitted[i]}
                  className="mt-2 rounded-lg bg-teal-700 px-3 py-1.5 text-xs font-semibold text-white disabled:opacity-60"
                >
                  {submitted[i] ? 'Submitted for approval' : 'Submit to Approval Queue'}
                </button>
              )}
            </div>
          </div>
        ))}
        {pending && <div className={mine}>{pending}</div>}
        {pending && <p className="text-xs text-teal-700 animate-pulse">{STEPS[step]}...</p>}
        <div ref={end} />
      </div>

      {error && <p className="text-xs text-rose-600">{error}</p>}
      <div className="flex flex-wrap gap-1">
        {chips.map((q) => (
          <button key={q} onClick={() => send(q)} disabled={!!pending} className="text-xs border border-teal-200 bg-white text-teal-700 rounded-full px-3 py-1">{q}</button>
        ))}
      </div>
      <div className="flex gap-2 bg-white border border-slate-300 rounded-full pl-4 pr-1 py-1">
        <input value={text} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && send()}
          maxLength={1000} placeholder="Ask TRAVIA anything..." className="flex-1 min-w-0 text-sm outline-none" />
        <button onClick={() => send()} disabled={!!pending} aria-label="Send" className="bg-teal-600 text-white rounded-full p-2 disabled:opacity-50"><Send className="w-4 h-4" /></button>
      </div>
    </div>
  );
};
