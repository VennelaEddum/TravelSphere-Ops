import api from './client';

const getErrorMessage = (error, fallback) => {
  const detail = error?.response?.data?.detail;
  if (typeof detail === 'string' && detail.trim()) return detail;
  if (Array.isArray(detail) && detail.length) {
    return detail.map((item) => item?.msg || String(item)).join(' ');
  }
  return error?.message || fallback;
};

/**
 * Persist a recurring report schedule. Storage only — no email is sent.
 */
export const createReportSchedule = async ({ email, frequency, format, reportScope }) => {
  try {
    const response = await api.post('/reports/schedules', {
      email,
      frequency,
      format,
      report_scope: reportScope || null,
    });
    return response.data;
  } catch (error) {
    throw new Error(getErrorMessage(error, 'Unable to save the report schedule.'));
  }
};

/**
 * List report schedules visible to the caller (own schedules; Super Admin sees all).
 */
export const getReportSchedules = async () => {
  try {
    const response = await api.get('/reports/schedules');
    return response.data;
  } catch (error) {
    throw new Error(getErrorMessage(error, 'Unable to load report schedules.'));
  }
};
