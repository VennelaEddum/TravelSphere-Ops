import React, { useState } from 'react';
import { AlertCircle, LoaderCircle, Sparkles } from 'lucide-react';
import { analyzeFinance, getFinanceErrorMessage } from '../../api/financeApi';
import { toApiDateParam } from '../../utils/financeMetrics';
import { Button } from '../common/Button';

const priorityStyles = {
  HIGH: 'bg-rose-50 text-rose-700 border-rose-200',
  MEDIUM: 'bg-amber-50 text-amber-700 border-amber-200',
  LOW: 'bg-emerald-50 text-emerald-700 border-emerald-200',
};

const renderInline = (text, keyPrefix) => {
  const parts = [];
  const pattern = /(\*\*(.+?)\*\*|__(.+?)__|\*(.+?)\*|_(.+?)_)/g;
  let cursor = 0;
  let match;
  let index = 0;
  while ((match = pattern.exec(text)) !== null) {
    if (match.index > cursor) parts.push(text.slice(cursor, match.index));
    const bold = match[2] ?? match[3];
    parts.push(bold !== undefined
      ? <strong key={`${keyPrefix}-${index++}`}>{bold}</strong>
      : <em key={`${keyPrefix}-${index++}`}>{match[4] ?? match[5]}</em>);
    cursor = pattern.lastIndex;
  }
  if (cursor < text.length) parts.push(text.slice(cursor));
  return parts;
};

const FinanceMarkdown = ({ source }) => {
  if (typeof source !== 'string' || !source.trim()) return <p className="text-slate-500">No analysis text is available.</p>;
  const lines = source.replace(/\r\n?/g, '\n').split('\n');
  const blocks = [];
  let paragraph = [];
  let list = [];
  let listType = null;
  const flushParagraph = () => {
    if (paragraph.length) blocks.push(<p key={`p-${blocks.length}`} className="mb-2">{renderInline(paragraph.join(' '), `p-${blocks.length}`)}</p>);
    paragraph = [];
  };
  const flushList = () => {
    if (!list.length) return;
    const Tag = listType === 'ol' ? 'ol' : 'ul';
    blocks.push(<Tag key={`list-${blocks.length}`} className={`${listType === 'ol' ? 'list-decimal' : 'list-disc'} mb-2 space-y-1 pl-5`}>{list.map((item, i) => <li key={i}>{renderInline(item, `li-${blocks.length}-${i}`)}</li>)}</Tag>);
    list = []; listType = null;
  };
  lines.forEach((line) => {
    const heading = line.match(/^\s{0,3}(#{1,6})\s+(.+)$/);
    const unordered = line.match(/^\s*[-*+]\s+(.+)$/);
    const ordered = line.match(/^\s*\d+[.)]\s+(.+)$/);
    if (!line.trim()) { flushParagraph(); flushList(); return; }
    if (heading) {
      flushParagraph(); flushList();
      const Tag = `h${Math.min(heading[1].length, 6)}`;
      blocks.push(<Tag key={`h-${blocks.length}`} className="mb-2 mt-3 font-bold text-slate-900">{renderInline(heading[2], `h-${blocks.length}`)}</Tag>);
    } else if (unordered || ordered) {
      flushParagraph();
      const nextType = ordered ? 'ol' : 'ul';
      if (listType && listType !== nextType) flushList();
      listType = nextType; list.push((unordered || ordered)[1]);
    } else { flushList(); paragraph.push(line.trim()); }
  });
  flushParagraph(); flushList();
  return <div className="text-xs leading-relaxed text-slate-700">{blocks}</div>;
};

export const FinanceAgentPanel = ({ startDate, endDate, branchId }) => {
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const runAnalysis = async () => {
    setLoading(true);
    setError('');
    try {
      const response = await analyzeFinance({
        question: 'Analyze revenue target achievement, cancellations, and recorded expenses. Identify performance risks and practical actions.',
        ...(branchId ? { branch_id: Number(branchId) } : {}),
        ...(toApiDateParam(startDate) ? { start_date: startDate } : {}),
        ...(toApiDateParam(endDate) ? { end_date: endDate } : {}),
      });
      setResult(response);
    } catch (requestError) {
      setError(getFinanceErrorMessage(requestError));
    } finally {
      setLoading(false);
    }
  };

  return (
    <section className="rounded-2xl border border-teal-100 bg-white p-4 shadow-sm sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-sm font-bold text-slate-900">
            <Sparkles className="h-4 w-4 text-teal-600" /> Finance Agent
          </h2>
          <p className="mt-1 text-xs text-slate-500">Analyze calculated data for the selected branch and date range.</p>
        </div>
        <Button type="button" onClick={runAnalysis} disabled={loading}>
          {loading ? <LoaderCircle className="mr-2 h-4 w-4 animate-spin" /> : <Sparkles className="mr-2 h-4 w-4" />}
          {loading ? 'Analyzing…' : 'Analyze finance'}
        </Button>
      </div>

      {error && (
        <div role="alert" className="mt-4 flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700">
          <AlertCircle className="h-4 w-4 shrink-0" /> {error}
        </div>
      )}

      {result && (
        <div className="mt-4 border-t border-slate-100 pt-4">
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <span className="rounded-full border border-teal-200 bg-teal-50 px-2 py-1 text-[10px] font-bold tracking-wide text-teal-700">
              {result.agent_source}
            </span>
            <span className={`rounded-full border px-2 py-1 text-[10px] font-bold ${priorityStyles[result.priority] || priorityStyles.LOW}`}>
              {result.priority} PRIORITY
            </span>
            <span className="text-[10px] text-slate-500">Scope: {result.data_scope}</span>
          </div>
          <FinanceMarkdown source={result.reply} />
        </div>
      )}
    </section>
  );
};
