import React, { useState, useEffect } from 'react';
import { useAuth } from '../../context/AuthContext';
import { ROLES } from '../../utils/rolePermissions';
import {
  MessageSquareQuote,
  Star,
  Search,
  Filter,
  CheckCircle2,
  AlertTriangle,
  Reply,
  ThumbsUp,
  ThumbsDown,
  Building2,
  Smile,
  Meh,
  Frown,
  RefreshCw,
  Loader2
} from 'lucide-react';
import { PageHeader } from '../../components/common/PageHeader';
import { MetricCard } from '../../components/common/MetricCard';
import { Badge } from '../../components/common/Badge';
import { Button } from '../../components/common/Button';
import { Modal } from '../../components/common/Modal';
import { EmptyState } from '../../components/common/EmptyState';
import {
  FEEDBACK_SUMMARY,
  RATING_DISTRIBUTION,
  BRANCH_SATISFACTION,
  INITIAL_REVIEWS
} from '../../mock/feedbackData';
import { formatNumber } from '../../utils/formatters';
import { feedbackApi } from '../../api/customerMarketingApi';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend
} from 'recharts';

export const CustomerFeedback = () => {
  const { user, role, selectedBranch } = useAuth();

  const userBranch = (role === ROLES.FRANCHISE_OWNER || role === ROLES.BRANCH_MANAGER)
    ? (user?.branchName || 'Mumbai')
    : selectedBranch;

  const [reviews, setReviews] = useState([]);
  const [summary, setSummary] = useState(FEEDBACK_SUMMARY);
  const [branchSat, setBranchSat] = useState(BRANCH_SATISFACTION);
  const [ratingDist, setRatingDist] = useState(RATING_DISTRIBUTION);
  const [loading, setLoading] = useState(true);

  const [searchQuery, setSearchQuery] = useState('');
  const [sentimentFilter, setSentimentFilter] = useState('All');

  // Response modal state
  const [isReplyOpen, setIsReplyOpen] = useState(false);
  const [selectedReview, setSelectedReview] = useState(null);
  const [replyText, setReplyText] = useState('');

  const normalizeReview = (r) => ({
    id: r.feedback_id || r.id,
    customerName: r.customer_name || r.customerName,
    branch: r.branch_name || r.branch || 'Mumbai',
    tourPackage: r.tour_package || r.tourPackage,
    rating: Number(r.rating || 5),
    date: r.created_at ? r.created_at.slice(0, 10) : (r.date || 'Recently'),
    comment: r.comment || '',
    sentiment: r.sentiment || 'Positive',
    responseStatus: r.response_status || r.responseStatus || 'Pending Action',
    officialResponse: r.official_response ?? r.officialResponse ?? null
  });

  const loadData = async () => {
    setLoading(true);
    try {
      const res = await feedbackApi.getFeedback();
      if (res && res.reviews) {
        setReviews(res.reviews.map(normalizeReview));
      } else {
        setReviews(INITIAL_REVIEWS.map(normalizeReview));
      }
    } catch (e) {
      setReviews(INITIAL_REVIEWS.map(normalizeReview));
    }

    try {
      const sumRes = await feedbackApi.getFeedbackSummary();
      if (sumRes) {
        if (sumRes.summary) setSummary(sumRes.summary);
        if (sumRes.branchSatisfaction) setBranchSat(sumRes.branchSatisfaction);
        if (sumRes.ratingDistribution) setRatingDist(sumRes.ratingDistribution);
      }
    } catch (e) {
      console.warn('Failed to load feedback summary:', e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [userBranch]);

  // Branch filtering
  const branchScopedReviews = (userBranch === 'All Branches' || role === ROLES.SUPER_ADMIN)
    ? reviews
    : reviews.filter((r) => r.branch === userBranch);

  const filteredReviews = branchScopedReviews.filter((r) => {
    const matchesSearch =
      (r.customerName || '').toLowerCase().includes(searchQuery.toLowerCase()) ||
      (r.tourPackage || '').toLowerCase().includes(searchQuery.toLowerCase()) ||
      (r.comment || '').toLowerCase().includes(searchQuery.toLowerCase());
    const matchesSentiment = sentimentFilter === 'All' || r.sentiment === sentimentFilter;
    return matchesSearch && matchesSentiment;
  });

  const handleOpenReply = (r) => {
    setSelectedReview(r);
    setReplyText(r.officialResponse || '');
    setIsReplyOpen(true);
  };

  const handleSaveReply = async (e) => {
    e.preventDefault();
    if (!replyText.trim() || !selectedReview) return;

    try {
      await feedbackApi.respondFeedback(selectedReview.id, replyText);
      await loadData();
    } catch (err) {
      setReviews(
        reviews.map((r) =>
          r.id === selectedReview.id
            ? { ...r, officialResponse: replyText, responseStatus: 'Responded' }
            : r
        )
      );
    }
    setIsReplyOpen(false);
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Customer Feedback & NPS Analytics"
        subtitle="Analyze post-tour traveler reviews, satisfaction metrics, Net Promoter Score (NPS), and resolve customer grievance tickets."
        breadcrumbs={[
          { label: 'Overview', href: '/dashboard' },
          { label: 'Customer Feedback' }
        ]}
        badge={
          userBranch !== 'All Branches' && (
            <Badge variant="primary" size="sm">
              Scope: {userBranch}
            </Badge>
          )
        }
        actions={
          <Button variant="secondary" size="md" icon={RefreshCw} onClick={loadData}>
            Sync Reviews
          </Button>
        }
      />

      {/* Top 5 KPI Cards */}
      <div data-tour="cm-feedback-kpis" className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        <MetricCard
          title="Average Customer Rating"
          value={`${summary?.averageRating || 4.7} / 5.0`}
          subtext={`Based on ${summary?.totalReviews || 342} reviews`}
          icon={Star}
          variant="amber"
          trend="Top Tier"
          trendType="up"
        />

        <MetricCard
          title="Net Promoter Score"
          value={`+${summary?.npsScore || 78}`}
          subtext="World-class (>+70)"
          icon={Smile}
          variant="emerald"
          trend="+4 points MoM"
          trendType="up"
        />

        <MetricCard
          title="Positive Sentiment"
          value={summary?.positivePercentage || '91.2%'}
          subtext="Promoters & Enthusiasts"
          icon={ThumbsUp}
          variant="teal"
        />

        <MetricCard
          title="Active Detractors"
          value={summary?.detractors?.toString() || '12'}
          subtext="Requires follow-up"
          icon={ThumbsDown}
          variant="rose"
        />

        <MetricCard
          title="Branch Satisfaction"
          value="98.2%"
          subtext="Service delivery index"
          icon={Building2}
          variant="indigo"
        />
      </div>

      {/* Chart Section */}
      <div data-tour="cm-feedback-analytics" className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Rating Breakdown */}
        <div className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-sm">
          <h3 className="text-sm font-bold text-slate-900 mb-4">Rating Star Breakdown</h3>
          <div className="space-y-3">
            {ratingDist.map((item) => (
              <div key={item.rating} className="flex items-center gap-3 text-xs">
                <span className="w-16 text-slate-600 font-medium">{item.rating}</span>
                <div className="flex-1 bg-slate-100 rounded-full h-2.5 overflow-hidden">
                  <div
                    className="h-full rounded-full"
                    style={{ width: `${item.percentage}%`, backgroundColor: item.fill }}
                  />
                </div>
                <span className="w-12 text-right font-bold text-slate-800">{item.count}</span>
              </div>
            ))}
          </div>
        </div>

        {/* Branch Satisfaction Index */}
        <div className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-sm">
          <h3 className="text-sm font-bold text-slate-900 mb-4">Branch Satisfaction Comparison</h3>
          <div className="h-48">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={branchSat}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="branch" tick={{ fontSize: 11 }} />
                <YAxis domain={[3.5, 5.0]} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="rating" fill="#0d9488" radius={[6, 6, 0, 0]} name="Avg Rating" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Reviews Table Card */}
      <div data-tour="cm-feedback-reviews" className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
        {/* Toolbar */}
        <div className="p-4 sm:p-5 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="relative w-full sm:w-80">
            <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Search by customer name, tour package, or comment..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full pl-9 pr-3.5 py-2 text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-xl focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </div>

          <div className="flex items-center gap-2">
            <Filter className="w-4 h-4 text-slate-400" />
            <select
              value={sentimentFilter}
              onChange={(e) => setSentimentFilter(e.target.value)}
              className="text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-slate-700 focus:outline-none focus:ring-2 focus:ring-teal-500"
            >
              <option value="All">All Sentiments</option>
              <option value="Positive">Positive Reviews</option>
              <option value="Neutral">Neutral Reviews</option>
              <option value="Negative">Negative / Grievance</option>
            </select>
          </div>
        </div>

        {/* List */}
        {loading ? (
          <div className="p-12 flex flex-col items-center justify-center text-slate-400 gap-2">
            <Loader2 className="w-6 h-6 animate-spin text-teal-600" />
            <span className="text-xs">Loading customer reviews...</span>
          </div>
        ) : filteredReviews.length === 0 ? (
          <EmptyState
            title="No feedback records found"
            description="Adjust your search filters or sentiment selection."
            onReset={() => {
              setSearchQuery('');
              setSentimentFilter('All');
            }}
          />
        ) : (
          <div className="divide-y divide-slate-100">
            {filteredReviews.map((r) => (
              <div key={r.id} className="p-4 sm:p-5 hover:bg-slate-50/80 transition-colors space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="font-bold text-slate-900 text-xs sm:text-sm">{r.customerName}</span>
                    <span className="text-[10px] text-slate-400">&bull; {r.date}</span>
                    <Badge variant="primary" size="sm">
                      {r.branch}
                    </Badge>
                  </div>

                  <div className="flex items-center gap-2">
                    <div className="flex text-amber-400">
                      {[...Array(5)].map((_, i) => (
                        <Star
                          key={i}
                          className={`w-3.5 h-3.5 ${
                            i < r.rating ? 'fill-amber-400 text-amber-400' : 'text-slate-200'
                          }`}
                        />
                      ))}
                    </div>
                    <Badge
                      variant={r.sentiment === 'Positive' ? 'success' : r.sentiment === 'Negative' ? 'rose' : 'warning'}
                      size="sm"
                    >
                      {r.sentiment}
                    </Badge>
                    <Badge
                      variant={r.responseStatus === 'Responded' ? 'default' : 'rose'}
                      size="sm"
                    >
                      {r.responseStatus}
                    </Badge>
                  </div>
                </div>

                <div className="text-xs font-semibold text-teal-700">{r.tourPackage}</div>

                <p className="text-xs text-slate-700 leading-relaxed bg-slate-50 p-3 rounded-xl border border-slate-100">
                  "{r.comment}"
                </p>

                {r.officialResponse ? (
                  <div className="text-xs text-slate-600 bg-teal-50/50 p-3 rounded-xl border border-teal-100 ml-4 space-y-1">
                    <span className="font-bold text-teal-900 block text-[11px]">Official Branch Response:</span>
                    <span>{r.officialResponse}</span>
                  </div>
                ) : (
                  <div className="flex justify-end pt-1">
                    <Button
                      variant="secondary"
                      size="sm"
                      icon={Reply}
                      onClick={() => handleOpenReply(r)}
                    >
                      Post Official Response
                    </Button>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Reply Modal */}
      <Modal
        isOpen={isReplyOpen}
        onClose={() => setIsReplyOpen(false)}
        title={`Respond to ${selectedReview?.customerName}`}
        subtitle={`Tour: ${selectedReview?.tourPackage}`}
        footer={
          <>
            <Button variant="secondary" size="sm" onClick={() => setIsReplyOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" onClick={handleSaveReply}>
              Post Response
            </Button>
          </>
        }
      >
        <form onSubmit={handleSaveReply} className="space-y-4 text-xs sm:text-sm">
          <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
            <span className="text-xs font-semibold text-slate-500 block mb-1">Customer Review:</span>
            <p className="text-slate-800 italic">"{selectedReview?.comment}"</p>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Official Response *</label>
            <textarea
              required
              rows={4}
              value={replyText}
              onChange={(e) => setReplyText(e.target.value)}
              placeholder="e.g. Thank you for your feedback! We are taking immediate steps to resolve..."
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </div>
        </form>
      </Modal>
    </div>
  );
};
