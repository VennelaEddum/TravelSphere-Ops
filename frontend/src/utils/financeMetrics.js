const CATEGORY_COLORS = ['#0d9488', '#3b82f6', '#8b5cf6', '#f59e0b', '#10b981', '#f43f5e', '#64748b'];

export const aggregateExpenseCategories = (expenses = []) => {
  const totals = new Map();
  expenses.forEach((expense) => {
    const category = expense.category || 'Uncategorized';
    totals.set(category, (totals.get(category) || 0) + Number(expense.amount || 0));
  });
  return [...totals.entries()]
    .map(([name, amount], index) => ({ name, amount, fill: CATEGORY_COLORS[index % CATEGORY_COLORS.length] }))
    .sort((left, right) => right.amount - left.amount);
};

export const getTargetAchievement = (revenue, target) => {
  const numericTarget = Number(target || 0);
  return numericTarget > 0 ? (Number(revenue || 0) / numericTarget) * 100 : null;
};

export const getReportDateRange = (preset, today = new Date()) => {
  const end = new Date(today.getFullYear(), today.getMonth(), today.getDate());
  const start = new Date(end);
  if (preset === 'Last 7 Days') start.setDate(start.getDate() - 6);
  else if (preset === 'Last 30 Days') start.setDate(start.getDate() - 29);
  else if (preset === 'Current Quarter') start.setMonth(Math.floor(start.getMonth() / 3) * 3, 1);
  else if (preset === 'Year to Date') start.setMonth(0, 1);
  else start.setDate(1);

  const toDateInput = (value) => {
    const local = new Date(value.getTime() - value.getTimezoneOffset() * 60000);
    return local.toISOString().slice(0, 10);
  };
  return { startDate: toDateInput(start), endDate: toDateInput(end) };
};
