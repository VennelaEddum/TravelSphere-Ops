import React, { useState, useEffect } from 'react';
import { useAuth } from '../../context/AuthContext';
import {
  Megaphone,
  Plus,
  Search,
  Filter,
  TrendingUp,
  DollarSign,
  Users,
  Target,
  BarChart2,
  PieChart as PieIcon,
  CheckCircle2,
  Calendar,
  Eye,
  Edit,
  ArrowRight,
  Sparkles,
  Copy,
  Check,
  RefreshCw,
  Loader2
} from 'lucide-react';
import { PageHeader } from '../../components/common/PageHeader';
import { MetricCard } from '../../components/common/MetricCard';
import { Badge } from '../../components/common/Badge';
import { Button } from '../../components/common/Button';
import { Modal } from '../../components/common/Modal';
import { EmptyState } from '../../components/common/EmptyState';
import { INITIAL_CAMPAIGNS, CHANNEL_DISTRIBUTION, FUNNEL_DATA } from '../../mock/marketingData';
import { formatCurrency, formatNumber } from '../../utils/formatters';
import { marketingApi, customerMarketingAgentApi } from '../../api/customerMarketingApi';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  PieChart,
  Pie,
  Cell
} from 'recharts';

export const MarketingCampaigns = () => {
  const { user, selectedBranch } = useAuth();

  const [campaigns, setCampaigns] = useState([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');
  const [channelFilter, setChannelFilter] = useState('All');

  // Stats
  const [stats, setStats] = useState(null);
  const [channelData, setChannelData] = useState(CHANNEL_DISTRIBUTION);
  const [funnel, setFunnel] = useState(FUNNEL_DATA);

  // Modals
  const [isAddOpen, setIsAddOpen] = useState(false);
  const [isEditOpen, setIsEditOpen] = useState(false);
  const [selectedCampaign, setSelectedCampaign] = useState(null);

  // Form state
  const [formData, setFormData] = useState({
    name: '',
    channel: 'Meta Ads (Instagram & FB)',
    targetBranch: 'All Branches',
    budget: 50000,
    startDate: '01 Dec 2026',
    endDate: '25 Dec 2026'
  });

  // AI Copy Generation state
  const [aiGenerating, setAiGenerating] = useState(false);
  const [generatedCopy, setGeneratedCopy] = useState(null);
  const [copiedKey, setCopiedKey] = useState(null);

  // Normalizer helper
  const normalizeCampaign = (c) => ({
    id: c.campaign_id || c.id,
    name: c.title || c.name,
    channel: c.channel,
    targetBranch: c.target_audience || c.targetBranch || 'All Branches',
    budget: Number(c.budget || 0),
    spend: Number(c.spend || 0),
    leads: c.leads_count ?? c.leads ?? 0,
    conversions: c.conversions_count ?? c.conversions ?? 0,
    cpc: Number(c.cpc || 18.5),
    roi: c.roi || '320%',
    status: c.status || 'Active',
    startDate: c.start_date || c.startDate || '01 Nov 2026',
    endDate: c.end_date || c.endDate || '30 Nov 2026'
  });

  const loadData = async () => {
    setLoading(true);
    try {
      const res = await marketingApi.getCampaigns();
      if (res && res.campaigns) {
        setCampaigns(res.campaigns.map(normalizeCampaign));
      } else {
        setCampaigns(INITIAL_CAMPAIGNS.map(normalizeCampaign));
      }
    } catch (e) {
      setCampaigns(INITIAL_CAMPAIGNS.map(normalizeCampaign));
    }

    try {
      const statsRes = await marketingApi.getMarketingStats();
      if (statsRes) {
        setStats(statsRes.metrics);
        if (statsRes.channel_distribution) setChannelData(statsRes.channel_distribution);
        if (statsRes.funnel_data) setFunnel(statsRes.funnel_data);
      }
    } catch (e) {
      console.warn('Failed to load marketing stats:', e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [selectedBranch]);

  const filteredCampaigns = campaigns.filter((c) => {
    const matchesSearch =
      (c.name || '').toLowerCase().includes(searchQuery.toLowerCase()) ||
      (c.channel || '').toLowerCase().includes(searchQuery.toLowerCase()) ||
      (c.targetBranch || '').toLowerCase().includes(searchQuery.toLowerCase());
    const matchesChannel = channelFilter === 'All' || (c.channel || '').includes(channelFilter);
    return matchesSearch && matchesChannel;
  });

  const activeCount = campaigns.filter((c) => c.status === 'Active').length;
  const totalSpend = campaigns.reduce((acc, c) => acc + c.spend, 0);
  const totalLeads = campaigns.reduce((acc, c) => acc + c.leads, 0);
  const totalConversions = campaigns.reduce((acc, c) => acc + c.conversions, 0);
  const conversionRate = ((totalConversions / (totalLeads || 1)) * 100).toFixed(1);

  // Handlers
  const handleOpenAdd = () => {
    setFormData({
      name: '',
      channel: 'Meta Ads (Instagram & FB)',
      targetBranch: 'All Branches',
      budget: 60000,
      startDate: '01 Dec 2026',
      endDate: '25 Dec 2026'
    });
    setGeneratedCopy(null);
    setIsAddOpen(true);
  };

  const handleGenerateAiCopy = async () => {
    if (!formData.name) return;
    setAiGenerating(true);
    try {
      const copy = await customerMarketingAgentApi.generateCampaignCopy({
        destination: formData.name.replace(/campaign|offer|special|blitz/gi, '').trim() || 'Himachal Pradesh',
        targetAudience: formData.targetBranch === 'All Branches' ? 'TravelSphere Vacationers' : `${formData.targetBranch} Travelers`,
        season: 'Winter 2026',
        discountCode: 'WINTER15'
      });
      setGeneratedCopy(copy);
    } catch (e) {
      console.warn('AI Copy generation error:', e);
    } finally {
      setAiGenerating(false);
    }
  };

  const handleCopyText = (key, text) => {
    navigator.clipboard.writeText(text);
    setCopiedKey(key);
    setTimeout(() => setCopiedKey(null), 2000);
  };

  const handleSaveAdd = async (e) => {
    e.preventDefault();
    if (!formData.name) return;

    try {
      await marketingApi.createCampaign({
        title: formData.name,
        channel: formData.channel,
        targetAudience: formData.targetBranch,
        budget: Number(formData.budget),
        startDate: formData.startDate,
        endDate: formData.endDate
      });
      await loadData();
    } catch (err) {
      const newCamp = normalizeCampaign({
        campaign_id: Date.now(),
        title: formData.name,
        channel: formData.channel,
        target_audience: formData.targetBranch,
        budget: Number(formData.budget),
        spend: 0,
        leads_count: 0,
        conversions_count: 0,
        status: 'Active',
        start_date: formData.startDate,
        end_date: formData.endDate
      });
      setCampaigns([newCamp, ...campaigns]);
    }
    setIsAddOpen(false);
  };

  const handleOpenEdit = (c) => {
    setSelectedCampaign(c);
    setFormData({ ...c });
    setIsEditOpen(true);
  };

  const handleSaveEdit = async (e) => {
    e.preventDefault();
    try {
      await marketingApi.updateCampaign(selectedCampaign.id, {
        title: formData.name,
        budget: Number(formData.budget)
      });
      await loadData();
    } catch (err) {
      setCampaigns(
        campaigns.map((c) =>
          c.id === selectedCampaign.id
            ? { ...c, name: formData.name, budget: Number(formData.budget) }
            : c
        )
      );
    }
    setIsEditOpen(false);
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Marketing & Multi-Channel Lead Campaigns"
        subtitle="Manage promotional campaigns, monitor customer conversion funnels, and optimize cross-channel budget ROI."
        breadcrumbs={[
          { label: 'Overview', href: '/dashboard' },
          { label: 'Marketing & Campaigns' }
        ]}
        actions={
          <div className="flex items-center gap-2">
            <Button variant="secondary" size="md" icon={RefreshCw} onClick={loadData}>
              Sync Data
            </Button>
            <Button variant="primary" size="md" icon={Plus} onClick={handleOpenAdd}>
              Launch Campaign
            </Button>
          </div>
        }
      />

      {/* Top 4 KPI Cards */}
      <div data-tour="cm-marketing-kpis" className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricCard
          title="Active Lead Campaigns"
          value={formatNumber(activeCount)}
          subtext="Persistent SQLite campaign records"
          icon={Megaphone}
          variant="teal"
        />

        <MetricCard
          title="Total Advertising Spend"
          value={formatCurrency(totalSpend)}
          subtext={`Avg ROI: ${stats?.avg_roi || '359%'}`}
          icon={DollarSign}
          variant="indigo"
        />

        <MetricCard
          title="Total Leads Generated"
          value={formatNumber(totalLeads)}
          subtext="Captured enquiries"
          icon={Users}
          variant="navy"
        />

        <MetricCard
          title="Overall Conversion Rate"
          value={`${conversionRate}%`}
          subtext={`${formatNumber(totalConversions)} Bookings confirmed`}
          icon={Target}
          variant="emerald"
        />
      </div>

      {/* Analytics Charts Section */}
      <div data-tour="cm-marketing-analytics" className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Channel Distribution */}
        <div className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-sm">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2">
              <PieIcon className="w-4 h-4 text-teal-600" />
              <h3 className="text-sm font-bold text-slate-900">Channel Spend Breakdown</h3>
            </div>
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={channelData}
                  cx="50%"
                  cy="50%"
                  innerRadius={60}
                  outerRadius={85}
                  paddingAngle={4}
                  dataKey="spend"
                >
                  {channelData.map((entry, index) => (
                    <Cell key={`cell-${index}`} fill={entry.fill} />
                  ))}
                </Pie>
                <Tooltip formatter={(value) => formatCurrency(value)} />
                <Legend iconType="circle" />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Funnel Performance */}
        <div className="lg:col-span-2 bg-white rounded-2xl border border-slate-200/80 p-5 shadow-sm">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2">
              <BarChart2 className="w-4 h-4 text-blue-600" />
              <h3 className="text-sm font-bold text-slate-900">Customer Conversion Funnel</h3>
            </div>
            <span className="text-xs text-slate-400">Impressions to Bookings</span>
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={funnel} layout="vertical" margin={{ left: 20, right: 30 }}>
                <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                <XAxis type="number" tickFormatter={(v) => formatNumber(v)} />
                <YAxis dataKey="stage" type="category" width={110} tick={{ fontSize: 11 }} />
                <Tooltip formatter={(value) => formatNumber(value)} />
                <Bar dataKey="count" fill="#0d9488" radius={[0, 8, 8, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Campaigns Table Card */}
      <div data-tour="cm-marketing-table" className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
        {/* Toolbar */}
        <div className="p-4 sm:p-5 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="relative w-full sm:w-80">
            <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Search campaigns by name, channel, target branch..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full pl-9 pr-3.5 py-2 text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-xl focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </div>

          <div className="flex items-center gap-2">
            <Filter className="w-4 h-4 text-slate-400" />
            <select
              value={channelFilter}
              onChange={(e) => setChannelFilter(e.target.value)}
              className="text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-slate-700 focus:outline-none focus:ring-2 focus:ring-teal-500"
            >
              <option value="All">All Channels</option>
              <option value="Meta">Meta Ads</option>
              <option value="Google">Google Search</option>
              <option value="Email">Email Marketing</option>
              <option value="Influencer">Influencer</option>
              <option value="Offline">Offline Print</option>
            </select>
          </div>
        </div>

        {/* Table */}
        {loading ? (
          <div className="p-12 flex flex-col items-center justify-center text-slate-400 gap-2">
            <Loader2 className="w-6 h-6 animate-spin text-teal-600" />
            <span className="text-xs">Loading campaign ledger...</span>
          </div>
        ) : filteredCampaigns.length === 0 ? (
          <EmptyState
            title="No marketing campaigns found"
            description="Adjust your search filters or launch a new campaign."
            onReset={() => {
              setSearchQuery('');
              setChannelFilter('All');
            }}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-500 uppercase tracking-wider text-[10px] border-b border-slate-200">
                <tr>
                  <th className="py-3 px-4 font-semibold">Campaign</th>
                  <th className="py-3 px-4 font-semibold">Channel</th>
                  <th className="py-3 px-4 font-semibold">Target Outlet</th>
                  <th className="py-3 px-4 font-semibold">Budget / Spend</th>
                  <th className="py-3 px-4 font-semibold">Leads</th>
                  <th className="py-3 px-4 font-semibold">Conversions</th>
                  <th className="py-3 px-4 font-semibold">ROI</th>
                  <th className="py-3 px-4 font-semibold">Status</th>
                  <th className="py-3 px-4 font-semibold text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredCampaigns.map((c) => (
                  <tr key={c.id} className="hover:bg-slate-50/80 transition-colors">
                    <td className="py-3.5 px-4 font-bold text-slate-900 max-w-[220px]">
                      <span className="block truncate">{c.name}</span>
                      <span className="text-[10px] text-slate-400 font-normal">
                        {c.startDate} &rarr; {c.endDate}
                      </span>
                    </td>
                    <td className="py-3.5 px-4 text-slate-700 font-medium">{c.channel}</td>
                    <td className="py-3.5 px-4 text-slate-600 font-medium">{c.targetBranch}</td>
                    <td className="py-3.5 px-4">
                      <span className="font-bold text-slate-900 block">{formatCurrency(c.spend)}</span>
                      <span className="text-[10px] text-slate-400">Budget: {formatCurrency(c.budget)}</span>
                    </td>
                    <td className="py-3.5 px-4 text-slate-800 font-semibold">{formatNumber(c.leads)}</td>
                    <td className="py-3.5 px-4 text-slate-800 font-semibold">{formatNumber(c.conversions)}</td>
                    <td className="py-3.5 px-4">
                      <Badge variant="teal" size="sm">
                        {c.roi}
                      </Badge>
                    </td>
                    <td className="py-3.5 px-4">
                      <Badge variant={c.status === 'Active' ? 'success' : 'default'} size="sm">
                        {c.status}
                      </Badge>
                    </td>
                    <td className="py-3.5 px-4 text-right">
                      <button
                        onClick={() => handleOpenEdit(c)}
                        className="p-1.5 text-slate-500 hover:text-blue-600 hover:bg-slate-100 rounded-lg"
                        title="Edit Campaign"
                      >
                        <Edit className="w-4 h-4" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Add Campaign Modal with AI Copy Generator */}
      <Modal
        isOpen={isAddOpen}
        onClose={() => setIsAddOpen(false)}
        title="Create Marketing Campaign"
        subtitle="Set promotional channel, target outlet, budget, and leverage AI copy generation."
        footer={
          <>
            <Button variant="secondary" size="sm" onClick={() => setIsAddOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" onClick={handleSaveAdd}>
              Launch Campaign
            </Button>
          </>
        }
      >
        <form onSubmit={handleSaveAdd} className="space-y-4 text-xs sm:text-sm">
          <div>
            <div className="flex items-center justify-between mb-1">
              <label className="block text-xs font-semibold text-slate-700">Campaign Title / Theme *</label>
              <button
                type="button"
                onClick={handleGenerateAiCopy}
                disabled={!formData.name || aiGenerating}
                className="text-xs text-teal-700 hover:text-teal-900 font-bold flex items-center gap-1 disabled:opacity-50"
              >
                <Sparkles className="w-3.5 h-3.5 text-teal-600" />
                {aiGenerating ? 'Generating Copy...' : 'Generate Multi-Channel Copy with AI'}
              </button>
            </div>
            <input
              type="text"
              required
              value={formData.name}
              onChange={(e) => setFormData({ ...formData, name: e.target.value })}
              placeholder="e.g. Winter Wonderland Himachal Snow Campaign"
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </div>

          {/* AI Copy Preview Box */}
          {generatedCopy && (
            <div className="p-3.5 rounded-xl border border-teal-200 bg-teal-50/50 space-y-3">
              <div className="flex items-center justify-between">
                <span className="font-bold text-teal-900 text-xs flex items-center gap-1.5">
                  <Sparkles className="w-3.5 h-3.5 text-teal-600" />
                  AI Generated Multi-Channel Copy ({generatedCopy.destination})
                </span>
                <Badge variant="teal" size="sm">Code: {generatedCopy.discount_code}</Badge>
              </div>

              {/* Instagram Copy */}
              <div className="bg-white p-2.5 rounded-lg border border-teal-100 text-[11px] space-y-1">
                <div className="flex items-center justify-between text-slate-500 font-semibold">
                  <span>Meta / Instagram Caption</span>
                  <button
                    type="button"
                    onClick={() => handleCopyText('meta', generatedCopy.channels.meta_instagram.caption)}
                    className="text-teal-700 hover:underline flex items-center gap-0.5"
                  >
                    {copiedKey === 'meta' ? <Check className="w-3 h-3 text-emerald-600" /> : <Copy className="w-3 h-3" />}
                    {copiedKey === 'meta' ? 'Copied!' : 'Copy'}
                  </button>
                </div>
                <p className="text-slate-800 line-clamp-3">{generatedCopy.channels.meta_instagram.caption}</p>
              </div>

              {/* SMS Copy */}
              <div className="bg-white p-2.5 rounded-lg border border-teal-100 text-[11px] space-y-1">
                <div className="flex items-center justify-between text-slate-500 font-semibold">
                  <span>Direct SMS Promo</span>
                  <button
                    type="button"
                    onClick={() => handleCopyText('sms', generatedCopy.channels.sms.content)}
                    className="text-teal-700 hover:underline flex items-center gap-0.5"
                  >
                    {copiedKey === 'sms' ? <Check className="w-3 h-3 text-emerald-600" /> : <Copy className="w-3 h-3" />}
                    {copiedKey === 'sms' ? 'Copied!' : 'Copy'}
                  </button>
                </div>
                <p className="text-slate-800 font-mono text-[10px]">{generatedCopy.channels.sms.content}</p>
              </div>
            </div>
          )}

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Channel</label>
              <select
                value={formData.channel}
                onChange={(e) => setFormData({ ...formData, channel: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              >
                <option value="Meta Ads (Instagram & FB)">Meta Ads (Instagram & FB)</option>
                <option value="Google Search Ads">Google Search Ads</option>
                <option value="Influencer & YouTube Collab">Influencer & YouTube</option>
                <option value="Email Marketing (Loyalty)">Email Marketing</option>
                <option value="Offline Newspapers & Banners">Offline Print</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Target Branch</label>
              <select
                value={formData.targetBranch}
                onChange={(e) => setFormData({ ...formData, targetBranch: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              >
                <option value="All Branches">All Branches (Franchise-Wide)</option>
                <option value="Mumbai">Mumbai</option>
                <option value="Bengaluru">Bengaluru</option>
                <option value="Hyderabad">Hyderabad</option>
                <option value="Pune">Pune</option>
                <option value="Nagpur">Nagpur</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Budget (₹)</label>
              <input
                type="number"
                value={formData.budget}
                onChange={(e) => setFormData({ ...formData, budget: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Start Date</label>
              <input
                type="text"
                value={formData.startDate}
                onChange={(e) => setFormData({ ...formData, startDate: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">End Date</label>
              <input
                type="text"
                value={formData.endDate}
                onChange={(e) => setFormData({ ...formData, endDate: e.target.value })}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
          </div>
        </form>
      </Modal>

      {/* Edit Campaign Modal */}
      <Modal
        isOpen={isEditOpen}
        onClose={() => setIsEditOpen(false)}
        title={`Edit ${selectedCampaign?.name}`}
        subtitle="Modify budget or parameters."
        footer={
          <>
            <Button variant="secondary" size="sm" onClick={() => setIsEditOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" onClick={handleSaveEdit}>
              Update Campaign
            </Button>
          </>
        }
      >
        <form onSubmit={handleSaveEdit} className="space-y-4 text-xs sm:text-sm">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Campaign Title</label>
            <input
              type="text"
              value={formData.name}
              onChange={(e) => setFormData({ ...formData, name: e.target.value })}
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Budget (₹)</label>
            <input
              type="number"
              value={formData.budget}
              onChange={(e) => setFormData({ ...formData, budget: e.target.value })}
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
            />
          </div>
        </form>
      </Modal>
    </div>
  );
};
