import React, { useState } from 'react';
import { AlertCircle, LoaderCircle, Sparkles } from 'lucide-react';
import { analyzeFinance, getFinanceErrorMessage } from '../../api/financeApi';
import { Button } from '../common/Button';

const priorityStyles = {
  HIGH: 'bg-rose-50 text-rose-700 border-rose-200',
  MEDIUM: 'bg-amber-50 text-amber-700 border-amber-200',
  LOW: 'bg-emerald-50 text-emerald-700 border-emerald-200',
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
        ...(startDate ? { start_date: startDate } : {}),
        ...(endDate ? { end_date: endDate } : {}),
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
          <div className="whitespace-pre-wrap text-xs leading-relaxed text-slate-700">{result.reply}</div>
        </div>
      )}
    </section>
  );
};
