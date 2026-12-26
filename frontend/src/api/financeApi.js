import api from './client.js';

const unwrap = (request) => request.then((response) => response.data);

export const getFinanceSummary = (filters = {}, config = {}) =>
  unwrap(api.get('/finance/summary', { ...config, params: filters }));

export const getFinanceBranches = (filters = {}, config = {}) =>
  unwrap(api.get('/finance/branches', { ...config, params: filters }));

export const getFinanceTrends = (filters = {}, config = {}) =>
  unwrap(api.get('/finance/trends', { ...config, params: filters }));

export const getFinanceExpenses = (filters = {}, config = {}) =>
  unwrap(api.get('/finance/expenses', { ...config, params: filters }));

export const analyzeFinance = (payload, config = {}) =>
  unwrap(api.post('/finance/agent/analyze', payload, config));

export const getFinanceRecommendations = (filters = {}, config = {}) =>
  unwrap(api.get('/finance/recommendations', { ...config, params: filters }));

export const generateFinanceRecommendations = (filters = {}, config = {}) =>
  unwrap(api.post('/finance/recommendations/generate', null, { ...config, params: filters }));

export const reviewFinanceRecommendation = (recommendationId, payload, config = {}) =>
  unwrap(api.post(`/finance/recommendations/${recommendationId}/review`, payload, config));

export const completeFinanceRecommendation = (recommendationId, config = {}) =>
  unwrap(api.post(`/finance/recommendations/${recommendationId}/complete`, null, config));

export const getFinanceRecommendationActivity = (recommendationId, config = {}) =>
  unwrap(api.get(`/finance/recommendations/${recommendationId}/activity`, config));

export const getFinanceDatasetInfo = (filters = {}, config = {}) =>
  unwrap(api.get('/finance/dataset-info', { ...config, params: filters }));

export const verifyFinanceClaims = (payload, config = {}) =>
  unwrap(api.post('/finance/verify-claims', payload, config));

export const getFinanceRecommendationOutcome = (recommendationId, config = {}) =>
  unwrap(api.get(`/finance/recommendations/${recommendationId}/outcome`, config));

export const submitFinanceRecommendationFeedback = (recommendationId, payload, config = {}) =>
  unwrap(api.post(`/finance/recommendations/${recommendationId}/feedback`, payload, config));

export const getAllFinanceExpenses = async (filters = {}, signal) => {
  const pageSize = 100;
  const maxPages = 100;
  const expenses = [];

  for (let page = 0; page < maxPages; page += 1) {
    const response = await getFinanceExpenses(
      { ...filters, limit: pageSize, offset: page * pageSize },
      { signal },
    );
    const rows = response.expenses || [];
    expenses.push(...rows);
    if (rows.length < pageSize) return expenses;
  }

  throw new Error('Too many expense records to summarize at once. Narrow the date range and retry.');
};

export const getFinanceErrorMessage = (error) => {
  const detail = error?.response?.data?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail.map((item) => item?.msg).filter(Boolean).join(' ') || 'The finance request was invalid.';
  }
  // A 5xx with a non-JSON body (e.g. the Vite dev proxy's HTML/empty error page)
  // means the request never reached FastAPI — the backend is down or unreachable.
  if (error?.response && error.response.status >= 500) {
    const body = error.response.data;
    const isJson = body && typeof body === 'object';
    if (!isJson) {
      return 'Backend service unavailable — the API server may not be running. Start it with: python backend/server.py';
    }
  }
  return error?.message || 'Unable to load finance data.';
};
