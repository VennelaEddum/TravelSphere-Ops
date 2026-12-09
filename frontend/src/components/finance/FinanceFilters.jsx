import React from 'react';
import { CalendarDays, RotateCw } from 'lucide-react';
import { Button } from '../common/Button';
import { ROLES } from '../../utils/rolePermissions';

export const getCurrentMonthRange = () => {
  const today = new Date();
  const toDateInput = (value) => {
    const local = new Date(value.getTime() - value.getTimezoneOffset() * 60000);
    return local.toISOString().slice(0, 10);
  };
  return {
    startDate: toDateInput(new Date(today.getFullYear(), today.getMonth(), 1)),
    endDate: toDateInput(today),
  };
};

export const FinanceFilters = ({
  role,
  branches,
  branchId,
  franchiseId = '',
  onFranchiseChange,
  onBranchChange,
  startDate,
  endDate,
  onStartDateChange,
  onEndDateChange,
  category,
  onCategoryChange,
  categories = [],
  onRefresh,
  loading,
}) => (
  <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-4 flex flex-col xl:flex-row xl:items-end gap-3">
    <label className="flex-1 min-w-[150px] text-xs font-semibold text-slate-600">
      From
      <span className="relative block mt-1">
        <CalendarDays className="absolute left-3 top-2.5 w-4 h-4 text-slate-400 pointer-events-none" />
        <input
          aria-label="Start date"
          type="date"
          value={startDate}
          max={endDate || undefined}
          onChange={(event) => onStartDateChange(event.target.value)}
          className="w-full rounded-lg border border-slate-200 bg-slate-50 py-2 pl-9 pr-2 text-sm text-slate-800 focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-100"
        />
      </span>
    </label>
    <label className="flex-1 min-w-[150px] text-xs font-semibold text-slate-600">
      To
      <input
        aria-label="End date"
        type="date"
        value={endDate}
        min={startDate || undefined}
        onChange={(event) => onEndDateChange(event.target.value)}
        className="mt-1 w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-800 focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-100"
      />
    </label>
    {role === ROLES.SUPER_ADMIN && onFranchiseChange && (
      <label className="flex-1 min-w-[180px] text-xs font-semibold text-slate-600">
        Franchise
        <select
          aria-label="Franchise filter"
          value={franchiseId}
          onChange={(event) => onFranchiseChange(event.target.value)}
          className="mt-1 w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-800 focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-100"
        >
          <option value="">All franchises</option>
          {[...new Map(branches.map((branch) => [String(branch.franchise_id), branch.franchise_name])).entries()]
            .filter(([id, name]) => id && id !== 'null' && name)
            .map(([id, name]) => <option key={id} value={id}>{name}</option>)}
        </select>
      </label>
    )}
    <label className="flex-1 min-w-[180px] text-xs font-semibold text-slate-600">
      Branch
      <select
        aria-label="Branch filter"
        value={branchId}
        onChange={(event) => onBranchChange(event.target.value)}
        disabled={role === ROLES.BRANCH_MANAGER}
        className="mt-1 w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-800 focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-100 disabled:cursor-not-allowed disabled:opacity-70"
      >
        {role !== ROLES.BRANCH_MANAGER && <option value="">All permitted branches</option>}
        {branches
          .filter((branch) => !franchiseId || String(branch.franchise_id) === String(franchiseId))
          .map((branch) => (
          <option key={branch.branch_id} value={String(branch.branch_id)}>{branch.branch_name}</option>
          ))}
      </select>
    </label>
    {onCategoryChange && (
      <label className="flex-1 min-w-[170px] text-xs font-semibold text-slate-600">
        Expense category
        <select
          aria-label="Expense category filter"
          value={category}
          onChange={(event) => onCategoryChange(event.target.value)}
          className="mt-1 w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-800 focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-100"
        >
          <option value="">All categories</option>
          {categories.map((name) => <option key={name} value={name}>{name}</option>)}
        </select>
      </label>
    )}
    <Button variant="secondary" icon={RotateCw} onClick={onRefresh} loading={loading} className="w-full xl:w-auto">
      Refresh data
    </Button>
  </div>
);

export const FinanceRequestState = ({ loading, error, onRetry }) => {
  if (loading) {
    return <div role="status" className="rounded-xl border border-teal-100 bg-teal-50 px-4 py-3 text-sm text-teal-800">Loading finance data…</div>;
  }
  if (error) {
    return (
      <div role="alert" className="flex flex-col gap-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800 sm:flex-row sm:items-center sm:justify-between">
        <span>{error}</span>
        <Button variant="secondary" size="sm" onClick={onRetry}>Try again</Button>
      </div>
    );
  }
  return null;
};
