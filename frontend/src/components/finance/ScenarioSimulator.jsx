import React, { useMemo, useState } from 'react';
import { useAuth } from '../../context/AuthContext';
import { ROLES } from '../../utils/rolePermissions';
import { FlaskConical, RotateCcw } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { useFinanceDashboard } from '../../hooks/useFinanceDashboard';
import { formatCurrency, formatPercent, formatDate } from '../../utils/formatters';
import { buildSimulatorChartData, describeFinanceScope, simulateFinancialScenario } from '../../utils/financeMetrics';
import { Button } from '../common/Button';
import { FinanceFilters, FinanceRequestState, getCurrentMonthRange } from './FinanceFilters';

const chartTooltipStyle = {
  backgroundColor: '#0f172a',
  color: '#fff',
  borderRadius: '8px',
  fontSize: '12px',
};

const formatMetric = (value) => (value === null || value === undefined ? '—' : formatCurrency(value));
const formatPercentOrDash = (value) => (value === null || value === undefined ? '—' : formatPercent(value));

/** Tooltip that never reports a missing value as ₹0. */
const ScenarioChartTooltip = ({ active, payload }) => {
  if (!active || !payload || payload.length === 0) return null;
  const row = payload[0].payload || {};
  const entries = [
    { name: 'Actual (recorded)', value: row.actual, missing: 'Unavailable' },
    { name: 'Simulated (hypothetical)', value: row.simulated, missing: 'Not entered' },
  ];
  return (
    <div style={chartTooltipStyle} className="px-3 py-2">
      <p className="font-semibold mb-1">{row.metric}</p>
      {entries.map((entry) => (
        <p key={entry.name} className="font-medium">
          {entry.name}: {entry.value === null || entry.value === undefined ? entry.missing : formatCurrency(entry.value)}
        </p>
      ))}
    </div>
  );
};

/**
 * Financial What-If Simulator.
 * All inputs are hypothetical: nothing is written to finance records and every
 * result is labeled as a simulation, never an actual or guaranteed figure.
 */
export const ScenarioSimulator = () => {
  const { user, role } = useAuth();
  const initialRange = useMemo(getCurrentMonthRange, []);
  const [startDate, setStartDate] = useState(initialRange.startDate);
  const [endDate, setEndDate] = useState(initialRange.endDate);
  const [branchId, setBranchId] = useState(
    role === ROLES.BRANCH_MANAGER && user?.branchId ? String(user.branchId) : '',
  );
  const [franchiseId, setFranchiseId] = useState('');
  const { summary, branches, loading, error, refresh } = useFinanceDashboard({ branchId, franchiseId, startDate, endDate });
  const [revenue, setRevenue] = useState('');
  const [target, setTarget] = useState('');
  const [expenses, setExpenses] = useState('');

  const scopeLabel = describeFinanceScope({ startDate, endDate, branchId, franchiseId, branches });

  const simulated = useMemo(
    () => simulateFinancialScenario({ revenue, target, expenses }),
    [revenue, target, expenses],
  );

  const hasScenario = revenue !== '' || target !== '' || expenses !== '';

  const actualNet = summary?.net_after_expenses ?? null;
  const actualNetUnverifiable = summary?.expense_evidence_status === 'UNVERIFIABLE'
    || summary?.expense_evidence_status === 'NO_RECORDED_EXPENSES';

  const comparisonRows = [
    {
      metric: 'Revenue',
      actual: summary?.revenue ?? null,
      simulated: simulated.revenue,
      format: formatMetric,
    },
    {
      metric: 'Target',
      actual: summary?.target ?? null,
      simulated: simulated.target,
      format: formatMetric,
    },
    {
      metric: 'Target achievement',
      actual: summary?.target_achievement_percent ?? null,
      simulated: simulated.targetAchievementPercent,
      format: formatPercentOrDash,
    },
    {
      metric: 'Target gap / surplus',
      actual: summary?.remaining_target_gap ?? null,
      simulated: simulated.targetGap,
      format: formatMetric,
    },
    {
      metric: 'Net after expenses',
      actual: actualNetUnverifiable ? null : actualNet,
      simulated: simulated.netAfterExpenses,
      format: formatMetric,
      actualNote: actualNetUnverifiable ? 'UNVERIFIABLE' : null,
    },
  ];

  const chartData = buildSimulatorChartData({
    summary,
    simulated,
    actualNet,
    expensesUnverifiable: actualNetUnverifiable,
  });

  const resetScenario = () => {
    setRevenue('');
    setTarget('');
    setExpenses('');
  };

  const inputClass =
    'w-full px-3 py-2 bg-white border border-slate-200 rounded-xl text-sm text-slate-800 focus:outline-none focus:ring-2 focus:ring-teal-500';

  return (
    <div className="space-y-5">
      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-5">
        <div className="flex items-start justify-between gap-3 flex-wrap">
          <div>
            <h3 className="text-base font-bold text-slate-900 flex items-center gap-2">
              <FlaskConical className="w-5 h-5 text-teal-600" />
              Financial What-If Simulator
            </h3>
            <p className="text-xs text-slate-500 mt-1">
              Enter hypothetical figures to explore scenarios. Results are simulations only — they are
              not actual financial results, are never saved to the database, and are not guaranteed forecasts.
            </p>
          </div>
          <Button variant="secondary" size="sm" icon={RotateCcw} onClick={resetScenario} disabled={!hasScenario}>
            Reset scenario
          </Button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mt-5">
          <label className="text-xs font-semibold text-slate-600">
            Hypothetical revenue (₹)
            <input
              type="number"
              min="0"
              inputMode="decimal"
              placeholder="e.g. 500000"
              value={revenue}
              onChange={(e) => setRevenue(e.target.value)}
              className={`mt-1 ${inputClass}`}
            />
          </label>
          <label className="text-xs font-semibold text-slate-600">
            Hypothetical target (₹)
            <input
              type="number"
              min="0"
              inputMode="decimal"
              placeholder="e.g. 600000"
              value={target}
              onChange={(e) => setTarget(e.target.value)}
              className={`mt-1 ${inputClass}`}
            />
          </label>
          <label className="text-xs font-semibold text-slate-600">
            Hypothetical expenses (₹)
            <input
              type="number"
              min="0"
              inputMode="decimal"
              placeholder="Leave blank if unknown"
              value={expenses}
              onChange={(e) => setExpenses(e.target.value)}
              className={`mt-1 ${inputClass}`}
            />
          </label>
        </div>
        {expenses === '' && (
          <p className="text-[11px] text-amber-600 mt-2">
            Expenses not entered — simulated net after expenses will show “—” rather than assuming zero-cost profit.
          </p>
        )}
      </div>

      <FinanceFilters
        role={role}
        branches={branches}
        branchId={branchId}
        franchiseId={franchiseId}
        onFranchiseChange={(value) => { setFranchiseId(value); setBranchId(''); }}
        onBranchChange={setBranchId}
        startDate={startDate}
        endDate={endDate}
        onStartDateChange={setStartDate}
        onEndDateChange={setEndDate}
        onRefresh={refresh}
        loading={loading}
      />

      {loading ? (
        <FinanceRequestState loading />
      ) : error ? (
        <FinanceRequestState error={error} onRetry={refresh} />
      ) : (
        <>
          <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
            <div className="px-5 py-4 border-b border-slate-100">
              <h4 className="text-sm font-bold text-slate-900">Actual vs Simulated Comparison</h4>
              <p className="text-[11px] text-slate-500 mt-0.5">
                Actual scope: <span className="font-semibold text-slate-700">{scopeLabel}</span>
                {startDate && endDate && <> ({formatDate(startDate)} – {formatDate(endDate)})</>}
              </p>
              <p className="text-[11px] text-slate-500 mt-0.5">
                “Actual” reflects recorded figures for the selected period and scope above;
                “Simulated” reflects only the hypothetical inputs and is unaffected by these filters.
              </p>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-slate-500 uppercase tracking-wider text-[10px] border-b border-slate-200">
                  <tr>
                    <th className="py-3 px-4 font-semibold">Metric</th>
                    <th className="py-3 px-4 font-semibold">Actual (recorded)</th>
                    <th className="py-3 px-4 font-semibold">Simulated (hypothetical)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {comparisonRows.map((row) => (
                    <tr key={row.metric} className="hover:bg-slate-50/60">
                      <td className="py-3 px-4 font-semibold text-slate-800">{row.metric}</td>
                      <td className="py-3 px-4 text-slate-700">
                        {row.actualNote ? (
                          <span className="font-semibold text-amber-600">{row.actualNote}</span>
                        ) : (
                          row.format(row.actual)
                        )}
                      </td>
                      <td className="py-3 px-4">
                        <span className="font-semibold text-teal-700">{row.format(row.simulated)}</span>
                        {row.metric === 'Target gap / surplus' && row.simulated !== null && row.simulated < 0 && (
                          <span className="ml-2 text-[10px] font-bold uppercase text-emerald-600">surplus</span>
                        )}
                        {row.metric === 'Target gap / surplus' && row.simulated !== null && row.simulated > 0 && (
                          <span className="ml-2 text-[10px] font-bold uppercase text-amber-600">gap</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-5">
            <h4 className="text-sm font-bold text-slate-900 mb-1">Scenario vs Actual Overview</h4>
            <p className="text-[11px] text-slate-500 mb-4">
              Grouped comparison of recorded totals and your hypothetical inputs (INR).
            </p>
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData} margin={{ top: 8, right: 16, left: 8, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="metric" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => `₹${v >= 100000 ? `${(v / 100000).toFixed(1)}L` : v}`} />
                  <Tooltip
                    content={<ScenarioChartTooltip />}
                    cursor={{ fill: 'rgba(148, 163, 184, 0.12)' }}
                  />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="actual" name="Actual (recorded)" fill="#0d9488" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="simulated" name="Simulated (hypothetical)" fill="#f59e0b" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </>
      )}
    </div>
  );
};
