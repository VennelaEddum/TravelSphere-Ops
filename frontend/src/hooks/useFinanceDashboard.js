import { useCallback, useEffect, useState } from 'react';
import {
  getAllFinanceExpenses,
  getFinanceBranches,
  getFinanceErrorMessage,
  getFinanceSummary,
  getFinanceTrends,
} from '../api/financeApi.js';

const emptyData = { summary: null, branches: [], trends: [], trendChangePercent: null, expenses: [], allExpenses: [] };

export const useFinanceDashboard = (
  { branchId = '', franchiseId = '', startDate = '', endDate = '', category = '' } = {},
  { includeExpenses = false } = {},
) => {
  const [data, setData] = useState(emptyData);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [requestVersion, setRequestVersion] = useState(0);

  const refresh = useCallback(() => setRequestVersion((version) => version + 1), []);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    const filters = {
      ...(branchId ? { branch_id: Number(branchId) } : {}),
      ...(franchiseId ? { franchise_id: Number(franchiseId) } : {}),
      ...(startDate ? { start_date: startDate } : {}),
      ...(endDate ? { end_date: endDate } : {}),
      ...(category ? { category } : {}),
    };
    const expenseFilters = {
      ...(branchId ? { branch_id: Number(branchId) } : {}),
      ...(franchiseId ? { franchise_id: Number(franchiseId) } : {}),
      ...(startDate ? { start_date: startDate } : {}),
      ...(endDate ? { end_date: endDate } : {}),
    };
    const branchFilters = {
      ...(startDate ? { start_date: startDate } : {}),
      ...(endDate ? { end_date: endDate } : {}),
      ...(category ? { category } : {}),
    };

    setLoading(true);
    setError('');
    setData(emptyData);

    const load = async () => {
      try {
        const [summaryResponse, branchesResponse, trendsResponse, allExpenses] = await Promise.all([
          getFinanceSummary(filters, { signal: controller.signal }),
          getFinanceBranches(branchFilters, { signal: controller.signal }),
          getFinanceTrends(filters, { signal: controller.signal }),
          includeExpenses ? getAllFinanceExpenses(expenseFilters, controller.signal) : Promise.resolve([]),
        ]);
        const selectedExpenses = includeExpenses && category
          ? await getAllFinanceExpenses({ ...expenseFilters, category }, controller.signal)
          : allExpenses;

        if (active) {
          setData({
            summary: summaryResponse.summary,
            branches: branchesResponse.branches || [],
            trends: trendsResponse.trends || [],
            trendChangePercent: trendsResponse.revenue_change_percent ?? null,
            expenses: selectedExpenses,
            allExpenses,
          });
        }
      } catch (requestError) {
        if (active && !controller.signal.aborted) {
          setData(emptyData);
          setError(getFinanceErrorMessage(requestError));
        }
      } finally {
        if (active) setLoading(false);
      }
    };

    load();
    return () => {
      active = false;
      controller.abort();
    };
  }, [branchId, franchiseId, startDate, endDate, category, includeExpenses, requestVersion]);

  return { ...data, loading, error, refresh };
};
