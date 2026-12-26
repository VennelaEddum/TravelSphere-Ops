/**
 * Display mapping for backend `performance_status` values.
 * Backend bands (routes_finance.py):
 *   NO_TARGET       - no target recorded
 *   TARGET_ACHIEVED - achievement >= 100%
 *   WATCH           - 90% <= achievement < 100%
 *   AT_RISK         - 80% <= achievement < 90%
 *   BELOW_TARGET    - achievement < 80%
 */
export const PERFORMANCE_STATUS_DISPLAY = {
  NO_TARGET: { label: 'No target', variant: 'default' },
  TARGET_ACHIEVED: { label: 'Target achieved', variant: 'success' },
  WATCH: { label: 'On track', variant: 'info' },
  AT_RISK: { label: 'Watch', variant: 'warning' },
  BELOW_TARGET: { label: 'At risk', variant: 'danger' },
};

export const getPerformanceStatusDisplay = (status) =>
  PERFORMANCE_STATUS_DISPLAY[status] || { label: 'No target', variant: 'default' };
