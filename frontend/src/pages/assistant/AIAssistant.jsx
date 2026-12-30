import React, { useState, useRef, useEffect } from 'react';
import {
  Bot,
  Send,
  User,
  Sparkles,
  RotateCcw,
  AlertCircle,
  HelpCircle,
  Clock,
  ShieldCheck,
  Building,
  CheckCircle2,
  ChevronRight
} from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { ROLES } from '../../utils/rolePermissions';
import { sendAssistantChat } from '../../api/authApi';
import api from '../../api/client';
import { resolveAssistantScopeLabel } from '../../utils/assistantIntents';

const renderInline = (value, prefix) => {
  const nodes = [];
  const re = /(`[^`]+`|\*\*[^*]+\*\*|__[^_]+__|\*[^*]+\*|_[^_]+_)/g;
  let last = 0, match, n = 0;
  while ((match = re.exec(value))) {
    if (match.index > last) nodes.push(value.slice(last, match.index));
    const token = match[0];
    const tag = token.startsWith('`') ? 'code' : (token.startsWith('**') || token.startsWith('__')) ? 'strong' : 'em';
    nodes.push(React.createElement(tag, { key: `${prefix}-${n++}`, className: tag === 'code' ? 'rounded bg-slate-100 px-1 font-mono' : undefined }, token.slice(tag === 'code' ? 1 : tag === 'strong' ? 2 : 1, -(tag === 'code' ? 1 : tag === 'strong' ? 2 : 1))));
    last = re.lastIndex;
  }
  if (last < value.length) nodes.push(value.slice(last));
  return nodes;
};

const AssistantMarkdown = ({ text }) => {
  if (typeof text !== 'string' || !text.trim()) return <p className="text-slate-500">No response was provided.</p>;
  const lines = text.replace(/\r/g, '').split('\n');
  const blocks = []; let para = []; let items = []; let listTag = null; let code = null;
  const flushPara = () => { if (para.length) blocks.push(<p key={`p${blocks.length}`} className="mb-2 break-words">{renderInline(para.join(' '), `p${blocks.length}`)}</p>); para = []; };
  const flushList = () => { if (items.length) { const T = listTag; blocks.push(<T key={`l${blocks.length}`} className={`${T === 'ol' ? 'list-decimal' : 'list-disc'} mb-2 pl-5`}>{items.map((x, i) => <li key={i}>{renderInline(x, `l${blocks.length}-${i}`)}</li>)}</T>); items = []; listTag = null; } };
  lines.forEach(line => {
    if (line.startsWith('```')) { flushPara(); flushList(); if (code === null) code = []; else { blocks.push(<pre key={`c${blocks.length}`} className="mb-2 max-w-full overflow-x-auto rounded bg-slate-100 p-2 text-[11px]"><code>{code.join('\n')}</code></pre>); code = null; } return; }
    if (code !== null) { code.push(line); return; }
    const h = line.match(/^\s{0,3}(#{1,6})\s+(.+)/), u = line.match(/^\s*[-*+]\s+(.+)/), o = line.match(/^\s*\d+[.)]\s+(.+)/);
    if (!line.trim()) { flushPara(); flushList(); }
    else if (h) { flushPara(); flushList(); const T = `h${h[1].length}`; blocks.push(<T key={`h${blocks.length}`} className="mb-2 mt-3 break-words font-bold">{renderInline(h[2], `h${blocks.length}`)}</T>); }
    else if (u || o) { flushPara(); const next = o ? 'ol' : 'ul'; if (listTag && next !== listTag) flushList(); listTag = next; items.push((u || o)[1]); }
    else { flushList(); para.push(line.trim()); }
  });
  flushPara(); flushList();
  if (code !== null) blocks.push(<pre key="unclosed-code" className="max-w-full overflow-x-auto rounded bg-slate-100 p-2"><code>{code.join('\n')}</code></pre>);
  return <div className="max-w-prose break-words leading-relaxed [overflow-wrap:anywhere]">{blocks}</div>;
};

const formatChatTimestamp = (value) => {
  if (!value) return '';
  const normalized = value.includes('T') ? value : `${value.replace(' ', 'T')}Z`;
  const parsed = new Date(normalized);
  return Number.isNaN(parsed.getTime())
    ? value
    : parsed.toLocaleString([], { dateStyle: 'short', timeStyle: 'short' });
};

export const AIAssistant = () => {
  const { user, role, selectedBranch } = useAuth();
  const createWelcomeMessage = (id = 'welcome') => ({
    id,
    sender: 'assistant',
    text: `Hello ${user?.name || 'there'}! I am your **TRAVIA AI Operations Assistant**.\n\nI am scoped to your **${role || 'Staff'}** role and live SQLite operational records. How can I assist you with your operations today?`,
    timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  });
  const [messages, setMessages] = useState(() => [createWelcomeMessage()]);

  const [inputQuery, setInputQuery] = useState('');
  const [historyQuery, setHistoryQuery] = useState('');
  const [historyDate, setHistoryDate] = useState('');
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState('');
  const [loading, setLoading] = useState(false);
  const [approvalStatus, setApprovalStatus] = useState({});
  const [approvalErrors, setApprovalErrors] = useState({});
  // Effective scope reported by the backend for the most recent response.
  const [lastDataScope, setLastDataScope] = useState(null);
  const messagesEndRef = useRef(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages, loading]);

  useEffect(() => {
    let active = true;
    const timeout = window.setTimeout(async () => {
      setHistoryLoading(true);
      try {
        const { data } = await api.get('/nexus/history', {
          params: {
            date: historyDate || undefined,
            q: historyQuery.trim() || undefined
          }
        });
        if (!active) return;
        if (!Array.isArray(data)) throw new Error('Unexpected chat history response.');
        const storedMessages = data.map((message, index) => ({
          id: message.id ?? `${message.created_at}-${index}`,
          sender: message.sender,
          text: message.text,
          dataScope: message.source || null,
          timestamp: formatChatTimestamp(message.created_at)
        }));
        setMessages(
          storedMessages.length
            ? storedMessages
            : historyDate || historyQuery.trim()
              ? []
              : [createWelcomeMessage()]
        );
        setHistoryError('');
      } catch {
        if (active) setHistoryError('Could not load saved chat history.');
      } finally {
        if (active) setHistoryLoading(false);
      }
    }, historyQuery ? 250 : 0);

    return () => {
      active = false;
      window.clearTimeout(timeout);
    };
  }, [historyDate, historyQuery, role, user?.name]);

  // Role-specific sample prompts
  const getRoleSuggestions = () => {
    switch (role) {
      case ROLES.SUPER_ADMIN:
        return [
          'Summarize network financial performance and target achievement',
          'Compare branch revenue, expenses, and cancellations this month',
          'Summarize network-wide revenue and identify top performing franchises',
          'Audit overdue high-priority tasks and branch health across all regions',
          'Show me pending registration approvals and user counts by role',
          'Provide a system health overview and SQLite database status'
        ];
      case ROLES.FRANCHISE_OWNER:
        return [
          'Which branches in my franchise are below their revenue targets?',
          'Compare revenue, expenses, and cancellations across my branches',
          `How is my franchise (${user?.franchiseName || 'West Coast Tourism Holdings'}) performing this quarter?`,
          'Show revenue and booking breakdown across my branches',
          'Show open operational tasks across my branches',
          'Audit overdue high-priority tasks and branch health across my branches'
        ];
      case ROLES.BRANCH_MANAGER:
      case ROLES.FRANCHISE_MANAGER:
        return [
          'Summarize this month’s revenue, expenses, and cancellation rate for my branch',
          'Why is my branch below its revenue target?',
          `Show bookings and cancellation status for ${user?.branchName || 'Mumbai'} branch`,
          'Show open operational tasks and due dates for my branch',
          'Check audit status and operational health for my branch',
          'Review branch compliance and operational health'
        ];
      case ROLES.STAFF:
        return [
          'Show my assigned open tasks',
          'Check customer booking details for reference BK-2026-001',
          'Show my assigned open tasks and due dates',
          'Show my assigned bookings'
        ];
      default:
        return [
          'Show my assigned open tasks',
          'Show my assigned bookings',
          'Show active tour packages'
        ];
    }
  };

  const handleSend = async (queryText) => {
    const textToSend = queryText || inputQuery;
    if (!textToSend.trim() || loading) return;

    const userMsg = {
      id: Date.now().toString(),
      sender: 'user',
      text: textToSend,
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
    };

    setMessages((prev) => [...prev, userMsg]);
    setInputQuery('');

    setLoading(true);

    try {
      const res = await sendAssistantChat(textToSend, { branch: selectedBranch });
      const reply = res?.reply || res?.message || 'I have analyzed your request based on current SQLite records.';
      const responseScope = res?.data_scope || null;
      setLastDataScope(responseScope);

      const assistantMsg = {
        id: (Date.now() + 1).toString(),
        sender: 'assistant',
        text: reply,
        agentSource: res?.agent_source,
        dataScope: responseScope,
        toolsUsed: res?.tools_used || [],
        mode: res?.mode || 'Rule-Based Fallback',
        proposedAction: res?.proposed_action || null,
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
      };
      setMessages((prev) => [...prev, assistantMsg]);
    } catch (err) {
      const errMsg = {
        id: (Date.now() + 1).toString(),
        sender: 'assistant',
        text: 'Sorry, I encountered an issue retrieving live data. Please try again or check backend connectivity.',
        dataScope: resolveAssistantScopeLabel({ dataScope: lastDataScope, selectedBranch, branchName: user?.branchName }),
        toolsUsed: ['Assistant'],
        mode: 'Rule-Based Fallback',
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
      };
      setMessages((prev) => [...prev, errMsg]);
    } finally {
      setLoading(false);
    }
  };

  const submitProposedAction = async (message) => {
    try {
      await api.post('/nexus/approvals', message.proposedAction);
      setApprovalStatus((current) => ({ ...current, [message.id]: true }));
      setApprovalErrors((current) => ({ ...current, [message.id]: '' }));
    } catch {
      setApprovalErrors((current) => ({ ...current, [message.id]: 'Could not submit this action for approval.' }));
    }
  };

  const handleClear = () => {
    setLastDataScope(null);
    setMessages([
      {
        id: 'welcome-reset',
        sender: 'assistant',
        text: `Conversation cleared. I am ready to assist you with **${role || 'operational'}** tasks.`,
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
      }
    ]);
  };

  return (
    <div className="space-y-4 max-w-5xl mx-auto">
      {/* Demonstration AI Disclaimer Banner */}
      <div className="bg-amber-50 border border-amber-200 rounded-xl p-3.5 flex items-start sm:items-center justify-between gap-3 text-amber-900 shadow-xs">
        <div className="flex items-start sm:items-center gap-2.5">
          <Sparkles className="w-5 h-5 text-amber-600 shrink-0 mt-0.5 sm:mt-0" />
          <div className="text-xs">
            <span className="font-bold">Demonstration AI Assistant:</span> Scoped strictly to authenticated role permissions ({role}), franchise hierarchy ({user?.franchiseName || 'Global'}), and live SQLite operational records.
          </div>
        </div>
        <button
          onClick={handleClear}
          className="text-xs font-semibold text-amber-800 hover:text-amber-950 flex items-center gap-1 shrink-0 px-2.5 py-1 rounded-md hover:bg-amber-100 transition-colors"
          title="Clear conversation"
        >
          <RotateCcw className="w-3.5 h-3.5" />
          <span>Clear Chat</span>
        </button>
      </div>

      {/* Main Chat Interface */}
      <div className="bg-white rounded-2xl border border-slate-200/90 shadow-sm flex flex-col h-[650px] overflow-hidden">
        {/* Header */}
        <div className="px-5 py-4 border-b border-slate-200 bg-slate-50/70 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-[#0F9D9A] text-white flex items-center justify-center shadow-xs">
              <Bot className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-sm font-bold text-[#142B4A] flex items-center gap-2">
                TRAVIA
                <span className="w-2 h-2 rounded-full bg-emerald-500"></span>
              </h2>
              <p className="text-[11px] text-slate-500">
                Active Role: <span className="font-semibold text-teal-700">{role}</span> &bull; Scope: <span className="font-semibold text-slate-700">{resolveAssistantScopeLabel({ dataScope: lastDataScope, selectedBranch, branchName: user?.branchName })}</span>
              </p>
            </div>
          </div>

          <div className="text-[11px] text-slate-600 bg-slate-100 px-3 py-1 rounded-full font-semibold border border-slate-200">
            Agentic AI Intelligence
          </div>
        </div>

        {/* Saved history filters */}
        <div className="px-4 py-2 border-b border-slate-200 bg-white flex flex-wrap items-center gap-2">
          <input
            type="search"
            value={historyQuery}
            onChange={(e) => setHistoryQuery(e.target.value)}
            placeholder="Search chat history..."
            aria-label="Search chat history"
            className="min-w-[12rem] flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-[#0F9D9A]"
          />
          <input
            type="date"
            value={historyDate}
            onChange={(e) => setHistoryDate(e.target.value)}
            aria-label="Filter chat history by date"
            className="rounded-lg border border-slate-300 px-2 py-1.5 text-xs text-slate-700 focus:outline-none focus:ring-2 focus:ring-[#0F9D9A]"
          />
          <button
            type="button"
            onClick={() => {
              setHistoryQuery('');
              setHistoryDate('');
            }}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-semibold text-slate-600 hover:bg-slate-50"
          >
            Clear
          </button>
        </div>

        {/* Message List */}
        <div className="flex-1 overflow-y-auto p-5 space-y-4 bg-[#F5F7FA]">
          {historyError && (
            <p role="alert" className="text-center text-xs text-rose-600">{historyError}</p>
          )}
          {historyLoading && (
            <p className="text-center text-xs text-slate-400">Loading saved history...</p>
          )}
          {!historyLoading && !historyError && messages.length === 0 && (
            <p className="text-center text-xs text-slate-400">No matching saved messages.</p>
          )}
          {messages.map((m) => (
            <div
              key={m.id}
              className={`flex items-start gap-3 ${m.sender === 'user' ? 'flex-row-reverse' : ''}`}
            >
              <div
                className={`w-8 h-8 rounded-full flex items-center justify-center shrink-0 text-xs font-bold ${
                  m.sender === 'user'
                    ? 'bg-[#142B4A] text-white'
                    : 'bg-[#0F9D9A] text-white shadow-xs'
                }`}
              >
                {m.sender === 'user' ? (
                  <User className="w-4 h-4" />
                ) : (
                  <Bot className="w-4 h-4" />
                )}
              </div>

              <div
                className={`max-w-[78%] rounded-2xl px-4 py-3 text-xs leading-relaxed shadow-xs ${
                  m.sender === 'user'
                    ? 'bg-[#142B4A] text-white rounded-tr-none'
                    : 'bg-white border border-slate-200 text-slate-800 rounded-tl-none space-y-1.5'
                }`}
              >
                {m.sender === 'assistant' && (
                  <div className="flex flex-wrap gap-1">
                    <span className="inline-flex rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-bold tracking-wide text-slate-600">
                      Scope: {m.dataScope || resolveAssistantScopeLabel({ dataScope: lastDataScope, selectedBranch, branchName: user?.branchName })}
                    </span>
                    <span className="inline-flex rounded-full bg-teal-50 px-2 py-0.5 text-[10px] font-bold tracking-wide text-teal-700">
                      Agent/Tools Used: {(m.toolsUsed || (m.agentSource ? [m.agentSource] : [])).join(', ') || 'TRAVIA'}
                    </span>
                    <span className="inline-flex rounded-full bg-indigo-50 px-2 py-0.5 text-[10px] font-bold tracking-wide text-indigo-700">
                      {m.mode || 'Rule-Based Fallback'}
                    </span>
                  </div>
                )}
                <AssistantMarkdown text={m.text} />
                {m.proposedAction && (
                  <div>
                    <button
                      onClick={() => submitProposedAction(m)}
                      disabled={approvalStatus[m.id]}
                      className="mt-2 rounded-lg bg-teal-700 px-3 py-1.5 text-xs font-semibold text-white disabled:opacity-60"
                    >
                      {approvalStatus[m.id] ? 'Submitted for approval' : 'Submit to Approval Queue'}
                    </button>
                    {approvalErrors[m.id] && <p className="mt-1 text-[10px] text-rose-600">{approvalErrors[m.id]}</p>}
                  </div>
                )}
                <div
                  className={`text-[10px] text-right mt-1 font-medium ${
                    m.sender === 'user' ? 'text-slate-300' : 'text-slate-400'
                  }`}
                >
                  {m.timestamp}
                </div>
              </div>
            </div>
          ))}

          {loading && (
            <div className="flex items-start gap-3">
              <div className="w-8 h-8 rounded-full bg-[#0F9D9A] text-white flex items-center justify-center shrink-0 text-xs shadow-xs">
                <Bot className="w-4 h-4" />
              </div>
              <div className="bg-white border border-slate-200 text-slate-500 rounded-2xl rounded-tl-none px-4 py-3 text-xs flex items-center gap-1.5 shadow-xs">
                <span className="w-1.5 h-1.5 rounded-full bg-[#0F9D9A] animate-bounce"></span>
                <span className="w-1.5 h-1.5 rounded-full bg-[#0F9D9A] animate-bounce [animation-delay:0.2s]"></span>
                <span className="w-1.5 h-1.5 rounded-full bg-[#0F9D9A] animate-bounce [animation-delay:0.4s]"></span>
                <span className="ml-2 text-[11px] font-medium text-slate-400">Analyzing operational records...</span>
              </div>
            </div>
          )}
          <div ref={messagesEndRef} />
        </div>

        {/* Suggested Prompts Pills */}
        <div className="px-5 py-2.5 bg-white border-t border-slate-100 flex items-center gap-2 overflow-x-auto">
          <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider shrink-0 flex items-center gap-1">
            <Sparkles className="w-3 h-3 text-[#0F9D9A]" />
            Quick Prompts:
          </span>
          {getRoleSuggestions().map((prompt, idx) => (
            <button
              key={idx}
              onClick={() => handleSend(prompt)}
              className="text-[11px] text-slate-600 bg-slate-50 hover:bg-[#EAF4FA] hover:text-[#0F9D9A] border border-slate-200 hover:border-[#0F9D9A]/50 px-3 py-1 rounded-full whitespace-nowrap transition-colors flex items-center gap-1 shrink-0 cursor-pointer"
            >
              <span>{prompt}</span>
              <ChevronRight className="w-3 h-3 opacity-60" />
            </button>
          ))}
        </div>

        {/* Input Bar */}
        <div className="p-4 bg-white border-t border-slate-200">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleSend();
            }}
            className="flex items-center gap-2"
          >
            <input
              type="text"
              value={inputQuery}
              onChange={(e) => setInputQuery(e.target.value)}
              placeholder={`Ask TRAVIA as ${role}...`}
              className="flex-1 text-xs border border-slate-300 rounded-xl px-4 py-2.5 bg-[#F5F7FA] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#0F9D9A] text-slate-800 transition-all"
            />
            <button
              type="submit"
              disabled={loading || !inputQuery.trim()}
              className="px-5 py-2.5 bg-[#0F9D9A] hover:bg-[#0C8481] disabled:bg-slate-300 text-white rounded-xl text-xs font-bold transition-colors flex items-center gap-1.5 shadow-sm cursor-pointer"
            >
              <Send className="w-3.5 h-3.5" />
              <span>Send</span>
            </button>
          </form>
        </div>
      </div>
    </div>
  );
};
