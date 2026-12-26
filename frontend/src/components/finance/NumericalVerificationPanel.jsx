import React, { useEffect, useState } from 'react';
import { AlertCircle, CheckCircle2, Database, HelpCircle, LoaderCircle, ShieldCheck } from 'lucide-react';
import { getFinanceDatasetInfo, getFinanceErrorMessage, verifyFinanceClaims } from '../../api/financeApi';
import { toApiDateParam } from '../../utils/financeMetrics';
import { Button } from '../common/Button';

const STATUS_STYLES = {
  VERIFIED: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  MISMATCH: 'bg-rose-50 text-rose-700 border-rose-200',
  UNVERIFIABLE: 'bg-amber-50 text-amber-700 border-amber-200',
  NOT_APPLICABLE: 'bg-slate-50 text-slate-600 border-slate-200',
};

const formatNullable = (val) => (val === null || val === undefined ? 'Unavailable' : String(val));

export const NumericalVerificationPanel = ({ startDate: initialStart = '', endDate: initialEnd = '', branchId }) => {
  const [metric, setMetric] = useState('revenue');
  const [claimedValue, setClaimedValue] = useState('');
  const [startDate, setStartDate] = useState(initialStart);
  const [endDate, setEndDate] = useState(initialEnd);
  const [datasetInfo, setDatasetInfo] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [verification, setVerification] = useState(null);

  useEffect(() => {
    setStartDate(initialStart);
  }, [initialStart]);

  useEffect(() => {
    setEndDate(initialEnd);
  }, [initialEnd]);

  // Any scope change (branch, franchise via branchId, or period) invalidates a
  // previously entered claim and its verification result — they belong to the
  // old scope and must not be silently compared against new reference values.
  useEffect(() => {
    setClaimedValue('');
    setVerification(null);
    setError('');
  }, [branchId, startDate, endDate]);

  useEffect(() => {
    const controller = new AbortController();
    getFinanceDatasetInfo(
      {
        ...(branchId ? { branch_id: Number(branchId) } : {}),
        ...(toApiDateParam(startDate) ? { start_date: startDate } : {}),
        ...(toApiDateParam(endDate) ? { end_date: endDate } : {}),
      },
      { signal: controller.signal }
    )
      .then((info) => setDatasetInfo(info))
      .catch(() => setDatasetInfo(null));
    return () => controller.abort();
  }, [branchId, startDate, endDate]);

  const handleVerify = async (e) => {
    e.preventDefault();
    setError('');
    setVerification(null);

    const parsed = claimedValue.trim() === '' ? null : Number(claimedValue);
    if (parsed !== null && !Number.isFinite(parsed)) {
      setError('Enter a valid finite number for the claimed value.');
      return;
    }

    setLoading(true);
    try {
      const response = await verifyFinanceClaims({
        claims: { [metric]: parsed },
        ...(branchId ? { branch_id: Number(branchId) } : {}),
        ...(toApiDateParam(startDate) ? { start_date: startDate } : {}),
        ...(toApiDateParam(endDate) ? { end_date: endDate } : {}),
      });
      setVerification(response);
    } catch (requestError) {
      setError(getFinanceErrorMessage(requestError));
    } finally {
      setLoading(false);
    }
  };

  const hasNoMatchingPerf = datasetInfo && datasetInfo.matching_records?.performance_records === 0;

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5 space-y-4">
      <div>
        <h2 className="flex items-center gap-2 text-sm font-bold text-slate-900">
          <ShieldCheck className="h-4 w-4 text-teal-600" /> Independent Numerical Verification & Dataset Info
        </h2>
        <p className="mt-1 text-xs text-slate-500">
          Compare an AI-generated financial claim against independently calculated SQLite values for the selected period and branch scope.
        </p>
      </div>

      {datasetInfo && (
        <div className="rounded-xl border border-slate-100 bg-slate-50 p-3 text-[11px] text-slate-600 space-y-1">
          <p className="flex items-center gap-1.5 font-semibold text-slate-800">
            <Database className="h-3.5 w-3.5 text-teal-600" />
            Source: {datasetInfo.source_database} · Tables: {datasetInfo.source_tables.join(', ')}
          </p>
          <p>
            Available performance dates:{' '}
            <strong>{datasetInfo.available_date_range?.min_date || 'None'}</strong> to{' '}
            <strong>{datasetInfo.available_date_range?.max_date || 'None'}</strong> · Matching records:{' '}
            <strong>{datasetInfo.matching_records?.performance_records ?? 0}</strong> performance,{' '}
            <strong>{datasetInfo.matching_records?.expense_records ?? 0}</strong> expenses
            {datasetInfo.data_availability?.expenses === 'NO_RECORDED_EXPENSES' && (
              <span className="ml-1 text-amber-700">(no recorded expenses)</span>
            )}
          </p>
          {hasNoMatchingPerf && (
            <p className="font-medium text-amber-700">
              No performance records exist for the selected reporting period.
            </p>
          )}
        </div>
      )}

      <form onSubmit={handleVerify} className="flex flex-wrap items-end gap-3">
        <label className="text-xs font-medium text-slate-700">
          Start Date
          <input
            type="date"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
            className="mt-1 block rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs"
          />
        </label>

        <label className="text-xs font-medium text-slate-700">
          End Date
          <input
            type="date"
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
            className="mt-1 block rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs"
          />
        </label>

        <label className="text-xs font-medium text-slate-700">
          Metric
          <select
            value={metric}
            onChange={(e) => setMetric(e.target.value)}
            className="mt-1 block rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs"
          >
            <option value="revenue">Revenue</option>
            <option value="target">Target</option>
            <option value="expenses">Expenses</option>
            <option value="bookings">Bookings</option>
            <option value="cancellations">Cancellations</option>
            <option value="cancellation_rate">Cancellation Rate (%)</option>
            <option value="target_achievement">Target Achievement (%)</option>
            <option value="net_profit">Net After Recorded Expenses</option>
          </select>
        </label>

        <label className="text-xs font-medium text-slate-700">
          AI-Generated Value
          <input
            type="number"
            step="any"
            value={claimedValue}
            onChange={(e) => setClaimedValue(e.target.value)}
            placeholder="e.g. 7410000"
            className="mt-1 block rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs"
          />
        </label>

        <Button type="submit" disabled={loading}>
          {loading ? <LoaderCircle className="mr-2 h-4 w-4 animate-spin" /> : <CheckCircle2 className="mr-2 h-4 w-4" />}
          {loading ? 'Verifying…' : 'Verify Claim'}
        </Button>
      </form>

      {error && (
        <div role="alert" className="flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700">
          <AlertCircle className="h-4 w-4 shrink-0" /> {error}
        </div>
      )}

      {verification?.results?.length > 0 && (
        <div className="overflow-x-auto border-t border-slate-100 pt-4">
          <p className="mb-2 text-[11px] text-slate-500">
            Period: <span className="font-semibold text-slate-700">{verification.reporting_period}</span> · Scope:{' '}
            <span className="font-semibold text-slate-700">{branchId ? `Branch #${branchId}` : 'All permitted branches'}</span> · Source:{' '}
            {verification.source_of_truth}
          </p>
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-100 text-[11px] uppercase text-slate-500">
              <tr>
                <th className="py-2 pr-3">Metric</th>
                <th className="py-2 pr-3">Claimed</th>
                <th className="py-2 pr-3">Reference</th>
                <th className="py-2 pr-3">Abs Diff</th>
                <th className="py-2 pr-3">Rel Diff (%)</th>
                <th className="py-2">Status</th>
              </tr>
            </thead>
            <tbody>
              {verification.results.map((item) => (
                <tr key={item.metric_name} className="border-b border-slate-50">
                  <td className="py-2 pr-3 font-medium text-slate-800">{item.metric_name}</td>
                  <td className="py-2 pr-3">{formatNullable(item.generated_value)}</td>
                  <td className="py-2 pr-3">{formatNullable(item.reference_value)}</td>
                  <td className="py-2 pr-3">{formatNullable(item.absolute_difference)}</td>
                  <td className="py-2 pr-3">{formatNullable(item.relative_difference)}</td>
                  <td className="py-2">
                    <span className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-bold ${STATUS_STYLES[item.status] || STATUS_STYLES.UNVERIFIABLE}`}>
                      {item.status === 'UNVERIFIABLE' && <HelpCircle className="h-3 w-3" />}
                      {item.status}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
};
