/**
 * Smart Task Priority filters — pure, node-testable helpers.
 *
 * Buckets are computed against the user's LOCAL calendar date (never UTC),
 * so a task due "today" is due today regardless of timezone offsets.
 * Tasks without a parseable due_date are never classified.
 * Completed tasks never appear in any priority bucket.
 */

export const TASK_PRIORITY_FILTERS = {
  ALL: 'ALL',
  OVERDUE: 'OVERDUE',
  DUE_TODAY: 'DUE_TODAY',
  UPCOMING: 'UPCOMING',
};

export const TASK_PRIORITY_LABELS = {
  ALL: 'All Tasks',
  OVERDUE: 'Overdue',
  DUE_TODAY: 'Due Today',
  UPCOMING: 'Upcoming',
};

/**
 * Local calendar "today" at midnight — safe for date-only comparisons.
 * Only a valid Date is honoured; anything else (undefined, null, a number
 * such as an Array.filter index, a string, an Invalid Date) falls back to
 * the current local date instead of throwing.
 */
export const getLocalToday = (now = new Date()) => {
  const base = now instanceof Date && !Number.isNaN(now.getTime()) ? now : new Date();
  return new Date(base.getFullYear(), base.getMonth(), base.getDate());
};

/**
 * Parse a due_date into a LOCAL calendar date (midnight).
 * Handles 'YYYY-MM-DD' (constructed as local, avoiding UTC-midnight shifts)
 * and full ISO timestamps (date portion taken in local time).
 * Returns null when missing or unparseable.
 */
export const parseTaskDueDate = (dueDate) => {
  if (!dueDate) return null;
  if (typeof dueDate === 'string') {
    const dateOnly = dueDate.match(/^(\d{4})-(\d{2})-(\d{2})/);
    if (dateOnly) {
      const d = new Date(Number(dateOnly[1]), Number(dateOnly[2]) - 1, Number(dateOnly[3]));
      return Number.isNaN(d.getTime()) ? null : d;
    }
  }
  const d = new Date(dueDate);
  if (Number.isNaN(d.getTime())) return null;
  return new Date(d.getFullYear(), d.getMonth(), d.getDate());
};

const isOpenTask = (task) => task?.status !== 'Completed';

const compareToToday = (task, today) => {
  const due = parseTaskDueDate(task?.due_date);
  if (!due || !isOpenTask(task)) return null;
  const t = getLocalToday(today);
  if (due.getTime() < t.getTime()) return TASK_PRIORITY_FILTERS.OVERDUE;
  if (due.getTime() === t.getTime()) return TASK_PRIORITY_FILTERS.DUE_TODAY;
  return TASK_PRIORITY_FILTERS.UPCOMING;
};

export const getTaskPriorityBucket = (task, today = new Date()) =>
  compareToToday(task, today);

export const isTaskOverdue = (task, today = new Date()) =>
  getTaskPriorityBucket(task, today) === TASK_PRIORITY_FILTERS.OVERDUE;

export const isTaskDueToday = (task, today = new Date()) =>
  getTaskPriorityBucket(task, today) === TASK_PRIORITY_FILTERS.DUE_TODAY;

export const isTaskUpcoming = (task, today = new Date()) =>
  getTaskPriorityBucket(task, today) === TASK_PRIORITY_FILTERS.UPCOMING;

/** Live counts per bucket over the provided (already scope-filtered) task list. */
export const countTasksByPriority = (tasks = [], today = new Date()) => {
  const counts = { OVERDUE: 0, DUE_TODAY: 0, UPCOMING: 0 };
  tasks.forEach((task) => {
    const bucket = getTaskPriorityBucket(task, today);
    if (bucket) counts[bucket] += 1;
  });
  return counts;
};

/**
 * Apply status + priority filters to a task list.
 * 'ALL' on either axis leaves that axis unfiltered; the two compose (AND).
 */
export const applyTaskFilters = (tasks = [], { status = 'ALL', priority = 'ALL' } = {}, today = new Date()) => {
  return tasks.filter((task) => {
    if (status !== 'ALL' && task.status !== status) return false;
    if (priority !== 'ALL' && getTaskPriorityBucket(task, today) !== priority) return false;
    return true;
  });
};
