import React, { useCallback, useEffect, useState } from 'react';
import { Activity, Check, Clock3, RotateCw, Sparkles, X } from 'lucide-react';
import { Badge } from '../../components/common/Badge';
import { Button } from '../../components/common/Button';
import { EmptyState } from '../../components/common/EmptyState';
import { Modal } from '../../components/common/Modal';
import { PageHeader } from '../../components/common/PageHeader';
import { formatCurrency, formatDate, formatRecordedExpenses } from '../../utils/formatters';
import { useAuth } from '../../context/AuthContext';
import { ROLES } from '../../utils/rolePermissions';
import { NumericalVerificationPanel } from '../../components/finance/NumericalVerificationPanel';
import {
  completeFinanceRecommendation,
  generateFinanceRecommendations,
  getFinanceErrorMessage,
  getFinanceRecommendationActivity,
  getFinanceRecommendationOutcome,
  getFinanceRecommendations,
  getFinanceBranches,
  reviewFinanceRecommendation,
  submitFinanceRecommendationFeedback,
} from '../../api/financeApi';

const priorityVariant = (priority) => priority === 'HIGH' ? 'danger' : priority === 'MEDIUM' ? 'warning' : 'default';

export const FinanceRecommendations = () => {
  const { role } = useAuth();
  const canSubmitFeedback = [ROLES.SUPER_ADMIN, ROLES.FRANCHISE_OWNER, ROLES.BRANCH_MANAGER].includes(role);
  const [recommendations, setRecommendations] = useState([]);
  const [branches, setBranches] = useState([]);
  const [branchId, setBranchId] = useState('');
  const [status, setStatus] = useState('PENDING');
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [actionId, setActionId] = useState(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [refreshVersion, setRefreshVersion] = useState(0);
  const [rejecting, setRejecting] = useState(null);
  const [rejectionNotes, setRejectionNotes] = useState('');
  const [activity, setActivity] = useState({});
  const [expandedActivity, setExpandedActivity] = useState(null);
  const [outcomes, setOutcomes] = useState({});
  const [expandedOutcome, setExpandedOutcome] = useState(null);
  const [feedbackNotes, setFeedbackNotes] = useState('');
  const [feedbackEvidence, setFeedbackEvidence] = useState('');
  const [submittingFeedback, setSubmittingFeedback] = useState(false);

  const refresh = () => setRefreshVersion((version) => version + 1);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    setLoading(true);
    setError('');
    setRecommendations([]);
    Promise.all([
      getFinanceRecommendations({ ...(branchId ? { branch_id: Number(branchId) } : {}), ...(status ? { status } : {}) }, { signal: controller.signal }),
      getFinanceBranches({}, { signal: controller.signal }),
    ]).then(([recommendationResponse, branchResponse]) => {
      if (!active) return;
      setRecommendations(recommendationResponse.recommendations || []);
      setBranches(branchResponse.branches || []);
    }).catch((requestError) => {
      if (active && !controller.signal.aborted) setError(getFinanceErrorMessage(requestError));
    }).finally(() => {
      if (active) setLoading(false);
    });
    return () => { active = false; controller.abort(); };
  }, [branchId, status, refreshVersion]);

  const handleGenerate = async () => {
    setGenerating(true);
    setError('');
    setNotice('');
    try {
      const result = await generateFinanceRecommendations();
      setNotice(result.count
        ? `Generated ${result.count} new recommendation${result.count === 1 ? '' : 's'}.`
        : 'No new recommendations generated — either no branches met the risk thresholds or matching items are already on record.');
      refresh();
    } catch (requestError) {
      setError(getFinanceErrorMessage(requestError));
    } finally {
      setGenerating(false);
    }
  };

  const handleReview = async (recommendationId, nextStatus, notes = '') => {
    setActionId(recommendationId);
    setError('');
    try {
      await reviewFinanceRecommendation(recommendationId, { status: nextStatus, notes });
      setRejecting(null);
      setRejectionNotes('');
      setNotice(nextStatus === 'APPROVED' ? 'Recommendation approved. A branch task was created when an active branch manager was available.' : 'Recommendation rejected and the reason was recorded.');
      refresh();
    } catch (requestError) {
      setError(getFinanceErrorMessage(requestError));
    } finally {
      setActionId(null);
    }
  };

  const handleComplete = async (recommendationId) => {
    setActionId(recommendationId);
    setError('');
    try {
      await completeFinanceRecommendation(recommendationId);
      setNotice('Recommendation marked complete.');
      refresh();
    } catch (requestError) {
      setError(getFinanceErrorMessage(requestError));
    } finally {
      setActionId(null);
    }
  };

  const toggleActivity = useCallback(async (recommendationId) => {
    if (expandedActivity === recommendationId) {
      setExpandedActivity(null);
      return;
    }
    setExpandedActivity(recommendationId);
    if (activity[recommendationId]) return;
    try {
      const response = await getFinanceRecommendationActivity(recommendationId);
      setActivity((current) => ({ ...current, [recommendationId]: response.activities || [] }));
    } catch (requestError) {
      setError(getFinanceErrorMessage(requestError));
    }
  }, [activity, expandedActivity]);

  const loadOutcome = useCallback(async (recommendationId) => {
    const response = await getFinanceRecommendationOutcome(recommendationId);
    setOutcomes((current) => ({ ...current, [recommendationId]: response }));
  }, []);

  const toggleOutcome = useCallback(async (recommendationId) => {
    if (expandedOutcome === recommendationId) {
      setExpandedOutcome(null);
      return;
    }
    setExpandedOutcome(recommendationId);
    setError('');
    try {
      await loadOutcome(recommendationId);
    } catch (requestError) {
      setError(getFinanceErrorMessage(requestError));
    }
  }, [expandedOutcome, loadOutcome]);

  const handleFeedbackSubmit = async (recommendationId, e) => {
    e.preventDefault();
    if (!feedbackNotes.trim()) return;
    setSubmittingFeedback(true);
    setError('');
    setNotice('');
    try {
      await submitFinanceRecommendationFeedback(recommendationId, {
        outcome_notes: feedbackNotes.trim(),
        evidence_summary: feedbackEvidence.trim() || null,
      });
      setFeedbackNotes('');
      setFeedbackEvidence('');
      setNotice('Recommendation feedback recorded.');
      await loadOutcome(recommendationId);
    } catch (requestError) {
      setError(getFinanceErrorMessage(requestError));
    } finally {
      setSubmittingFeedback(false);
    }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="Finance Recommendations"
        subtitle="Rule-based actions grounded in recorded revenue, targets, expenses, and cancellations. Review each action before it proceeds."
        breadcrumbs={[{ label: 'Overview', href: '/dashboard' }, { label: 'Finance Agent' }, { label: 'Recommendations' }]}
        actions={<Button icon={Sparkles} loading={generating} onClick={handleGenerate} data-tour-id="tour-generate-button">Generate recommendations</Button>}
      />

      <div data-tour-id="tour-verify-claims">
        <NumericalVerificationPanel branchId={branchId || undefined} />
      </div>

      <div data-tour-id="tour-rec-filters" className="flex flex-col gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:flex-row sm:items-end">
        <label className="flex-1 text-xs font-semibold text-slate-600">
          Branch
          <select aria-label="Recommendation branch filter" value={branchId} onChange={(event) => setBranchId(event.target.value)} className="mt-1 w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-800">
            <option value="">All permitted branches</option>
            {branches.map((branch) => <option key={branch.branch_id} value={branch.branch_id}>{branch.branch_name}</option>)}
          </select>
        </label>
        <label className="flex-1 text-xs font-semibold text-slate-600">
          Status
          <select aria-label="Recommendation status filter" value={status} onChange={(event) => setStatus(event.target.value)} className="mt-1 w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-800">
            <option value="">All statuses</option>
            <option value="PENDING">Pending</option><option value="APPROVED">Approved</option>
            <option value="REJECTED">Rejected</option><option value="COMPLETED">Completed</option>
          </select>
        </label>
        <Button variant="secondary" icon={RotateCw} onClick={refresh} loading={loading}>Refresh</Button>
      </div>

      {loading && <div role="status" className="rounded-xl border border-teal-100 bg-teal-50 px-4 py-3 text-sm text-teal-800">Loading recommendations…</div>}
      {error && <div role="alert" className="flex items-center justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"><span>{error}</span><Button size="sm" variant="secondary" onClick={refresh}>Try again</Button></div>}
      {notice && <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{notice}</div>}

      {!loading && !error && !recommendations.length ? (
        <EmptyState title="No recommendations found" description="No recommendations match the current filters — either none have been generated yet, no branches met the risk thresholds, or matching items are already on record. Try a different status or branch, or generate recommendations." />
      ) : !loading && !error && (
        <div data-tour-id="tour-rec-list" className="space-y-3">
          {recommendations.map((recommendation) => (
            <article key={recommendation.recommendation_id} className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5">
              <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
                <div className="min-w-0 flex-1">
                  <div className="mb-2 flex flex-wrap items-center gap-2">
                    <h2 className="text-sm font-bold text-slate-900">{recommendation.title}</h2>
                    <Badge variant={priorityVariant(recommendation.priority)} size="sm">{recommendation.priority}</Badge>
                    <Badge variant={recommendation.status === 'APPROVED' ? 'success' : recommendation.status === 'REJECTED' ? 'danger' : recommendation.status === 'COMPLETED' ? 'primary' : 'default'} size="sm">{recommendation.status}</Badge>
                  </div>
                  <p className="mb-1 text-xs font-medium text-teal-700">{recommendation.branch_name || 'Organization-wide'} · {recommendation.recommendation_type.replaceAll('_', ' ')}</p>
                  <p className="text-sm leading-relaxed text-slate-600">{recommendation.description}</p>
                  <p className="mt-2 text-xs text-slate-600">
                    <strong>Estimated impact:</strong>{' '}
                    {recommendation.estimated_impact == null
                      ? 'Not estimated from available data'
                      : `${formatCurrency(recommendation.estimated_impact)} potential target gap (not a forecast)`}
                  </p>
                  <p className="mt-3 rounded-xl bg-slate-50 p-3 text-sm text-slate-700"><strong>Suggested action:</strong> {recommendation.suggested_action}</p>
                  {recommendation.review_notes && <p className="mt-2 text-xs text-slate-500"><strong>Review note:</strong> {recommendation.review_notes}</p>}
                  <div className="mt-3 flex flex-wrap items-center gap-4 text-[11px] text-slate-500">
                    <span className="inline-flex items-center gap-1"><Clock3 className="h-3.5 w-3.5" />Created {formatDate(recommendation.created_at)}</span>
                    {recommendation.reviewed_at && <span>Reviewed {formatDate(recommendation.reviewed_at)} · reviewer {recommendation.reviewed_by}</span>}
                  </div>
                </div>
                <div className="flex flex-wrap gap-2 lg:justify-end">
                  {recommendation.status === 'PENDING' && <>
                    <Button size="sm" icon={Check} loading={actionId === recommendation.recommendation_id} onClick={() => handleReview(recommendation.recommendation_id, 'APPROVED')}>Approve</Button>
                    <Button size="sm" variant="danger" icon={X} disabled={Boolean(actionId)} onClick={() => setRejecting(recommendation)}>Reject</Button>
                  </>}
                  {recommendation.status === 'APPROVED' && <Button size="sm" icon={Check} loading={actionId === recommendation.recommendation_id} onClick={() => handleComplete(recommendation.recommendation_id)}>Mark complete</Button>}
                  <Button size="sm" variant="secondary" onClick={() => toggleOutcome(recommendation.recommendation_id)}>Outcome</Button>
                  <Button size="sm" variant="secondary" icon={Activity} onClick={() => toggleActivity(recommendation.recommendation_id)}>Activity</Button>
                </div>
              </div>
              {expandedOutcome === recommendation.recommendation_id && (() => {
                const outcome = outcomes[recommendation.recommendation_id];
                const hasFeedback = outcome?.activity_log?.some((item) => item.action === 'FEEDBACK_RECORDED');
                const canRecordHere = canSubmitFeedback && !hasFeedback && ['APPROVED', 'COMPLETED'].includes(recommendation.status);
                return (
                  <div className="mt-4 rounded-xl border border-teal-100 bg-teal-50/40 p-3 space-y-3">
                    <h3 className="text-xs font-bold uppercase tracking-wide text-teal-800">Recommendation Outcome</h3>
                    {!outcome ? (
                      <p className="text-xs text-slate-500">Loading outcome…</p>
                    ) : (
                      <>
                        <p className="text-xs text-slate-700">
                          <strong>Linked task:</strong>{' '}
                          {outcome.linked_task
                            ? `${outcome.linked_task.title} (${outcome.linked_task.status})`
                            : 'No linked task recorded.'}
                        </p>
                        <div className="grid grid-cols-2 gap-2 text-xs sm:grid-cols-5">
                          <div className="rounded-lg bg-white p-2 border border-slate-100"><strong>Revenue</strong><br />{formatCurrency(outcome.observed_metrics?.revenue)}</div>
                          <div className="rounded-lg bg-white p-2 border border-slate-100"><strong>Target</strong><br />{formatCurrency(outcome.observed_metrics?.target)}</div>
                          <div className="rounded-lg bg-white p-2 border border-slate-100"><strong>Expenses</strong><br />{formatRecordedExpenses(outcome.observed_metrics?.expenses, outcome.observed_metrics?.expense_evidence_status)}</div>
                          <div className="rounded-lg bg-white p-2 border border-slate-100"><strong>Bookings</strong><br />{outcome.observed_metrics?.bookings}</div>
                          <div className="rounded-lg bg-white p-2 border border-slate-100"><strong>Cancellations</strong><br />{outcome.observed_metrics?.cancellations}</div>
                        </div>
                        <p className="text-[11px] italic text-slate-600">{outcome.causation_notice}</p>
                        {hasFeedback && <p className="text-xs font-medium text-emerald-700">Completion feedback has already been recorded for this recommendation.</p>}
                        {canRecordHere && (
                          <form onSubmit={(e) => handleFeedbackSubmit(recommendation.recommendation_id, e)} className="space-y-2 border-t border-teal-100 pt-2">
                            <textarea
                              value={feedbackNotes}
                              onChange={(e) => setFeedbackNotes(e.target.value)}
                              placeholder="Outcome notes (required)"
                              rows={2}
                              maxLength={2000}
                              className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs"
                            />
                            <input
                              type="text"
                              value={feedbackEvidence}
                              onChange={(e) => setFeedbackEvidence(e.target.value)}
                              placeholder="Evidence summary (optional)"
                              maxLength={2000}
                              className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs"
                            />
                            <Button size="sm" type="submit" loading={submittingFeedback} disabled={!feedbackNotes.trim() || submittingFeedback}>
                              Submit Feedback
                            </Button>
                          </form>
                        )}
                      </>
                    )}
                  </div>
                );
              })()}
              {expandedActivity === recommendation.recommendation_id && (
                <div className="mt-4 rounded-xl border border-slate-100 bg-slate-50 p-3">
                  <h3 className="mb-2 text-xs font-bold uppercase tracking-wide text-slate-500">Action history</h3>
                  {activity[recommendation.recommendation_id]?.length ? (
                    <ul className="space-y-2">
                      {activity[recommendation.recommendation_id].map((item) => (
                        <li key={item.activity_id} className="text-xs text-slate-600"><strong>{item.action}</strong> · user {item.user_id ?? 'system'} · {item.created_at}{item.details ? ` · ${item.details}` : ''}</li>
                      ))}
                    </ul>
                  ) : <p className="text-xs text-slate-500">No activity is recorded.</p>}
                </div>
              )}
            </article>
          ))}
        </div>
      )}

      <Modal
        isOpen={Boolean(rejecting)}
        onClose={() => { setRejecting(null); setRejectionNotes(''); }}
        title="Reject recommendation"
        subtitle="A reason is required and will be stored in the activity history."
        footer={<><Button variant="secondary" onClick={() => setRejecting(null)}>Cancel</Button><Button variant="danger" disabled={!rejectionNotes.trim()} loading={actionId === rejecting?.recommendation_id} onClick={() => handleReview(rejecting.recommendation_id, 'REJECTED', rejectionNotes)}>Confirm rejection</Button></>}
      >
        <label className="block text-sm font-medium text-slate-700">Rejection reason<textarea value={rejectionNotes} onChange={(event) => setRejectionNotes(event.target.value)} maxLength={2000} rows={4} className="mt-2 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-100" /></label>
      </Modal>
    </div>
  );
};
