/**
 * Smart workload helpers for the Assign Task workflow.
 * Workload is computed only from real task records returned by the scoped API —
 * completed tasks never count toward open workload.
 */

export const isTaskOpen = (task) => task?.status !== 'Completed';

/**
 * Strict cap on simultaneously open tasks per assignee.
 * Mirrors MAX_OPEN_TASKS_PER_ASSIGNEE in backend/routes_data.py — the backend
 * is authoritative; this constant only drives UI validation/display.
 */
export const MAX_OPEN_TASKS_PER_ASSIGNEE = 4;

export const hasReachedOpenTaskLimit = (openCount) =>
  Number.isFinite(openCount) && openCount >= MAX_OPEN_TASKS_PER_ASSIGNEE;

/** Count open (non-completed) tasks assigned to a user within the given task list. */
export const countOpenTasksForUser = (tasks = [], userId) =>
  tasks.filter((task) => task.assigned_to === userId && isTaskOpen(task)).length;

/** Map an open-task count to a workload band. */
export const getWorkloadLevel = (openCount) => {
  if (openCount >= 6) return 'HIGH';
  if (openCount >= 3) return 'MODERATE';
  return 'LOW';
};

export const WORKLOAD_LEVEL_STYLES = {
  LOW: 'bg-emerald-100 text-emerald-700',
  MODERATE: 'bg-amber-100 text-amber-700',
  HIGH: 'bg-rose-100 text-rose-700',
};
