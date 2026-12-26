/**
 * Local conversational intent detection for the TravelSphere AI Assistant.
 * Returns a canned reply for greetings, thanks, and help requests so they do
 * not consume a backend call. Returns null for everything else (finance and
 * operational questions are answered by the authorized backend).
 */
export const getLocalAssistantReply = (text, role = 'Staff', user = null) => {
  const query = (text || '').trim().toLowerCase();
  if (!query) return null;

  if (/^(hi+|hello+|hey+|namaste|good\s+(morning|afternoon|evening)|hola)\b/.test(query) && query.length < 60) {
    const firstName = user?.name?.split(' ')[0];
    return `Hello ${firstName || 'there'}! I am the **TravelSphere AI Operations Assistant**, scoped to your **${role}** role.\n\nAsk me about revenue, targets, expenses, cancellations, bookings, or your tasks — I answer only from data your role is authorized to see.`;
  }

  if (/\b(thanks|thank you|thx|dhanyavaad|shukriya)\b/.test(query) && query.length < 80) {
    return 'You are welcome! Let me know if you need anything else — finance summaries, branch comparisons, or task overviews.';
  }

  if (/^(help|what can you do|how do i use|commands?|what do you do)\b/.test(query) || /\bneed help\b/.test(query)) {
    return `I can help with questions such as:\n\n• "Summarize this month's revenue and target achievement"\n• "Which branches are below target?"\n• "What are my assigned tasks?"\n• "Show cancellation trends for my branch"\n\nFinancial answers use live database records within your **${role}** scope, formatted in INR. I never invent figures — if no records match, I will say so.`;
  }

  return null;
};

/**
 * Resolve the scope label shown in the AI Assistant header.
 * The backend's per-response `data_scope` is authoritative — it reflects the
 * ACTUAL resolved query scope (which may differ from the header selector when
 * the question itself names a branch). Falls back to the selected branch,
 * then the user's home branch / network.
 */
export const resolveAssistantScopeLabel = ({ dataScope, selectedBranch, branchName } = {}) => {
  if (dataScope && typeof dataScope === 'string' && dataScope.trim()) {
    return dataScope.trim();
  }
  if (selectedBranch && selectedBranch !== 'All Branches') {
    return selectedBranch;
  }
  return branchName || 'All Branches';
};
