import React, { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { BarChart3, Coins, FileText, Sparkles, FlaskConical, Play } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { ROLES } from '../../utils/rolePermissions';
import { Button } from '../../components/common/Button';
import { GuidedTour } from '../../components/common/GuidedTour';
import { BranchPerformance } from '../performance/BranchPerformance';
import { FinanceRevenue } from '../finance/FinanceRevenue';
import { ReportsAnalytics } from '../reports/ReportsAnalytics';
import { FinanceRecommendations } from '../finance/FinanceRecommendations';
import { ScenarioSimulator } from '../../components/finance/ScenarioSimulator';
import { getFinanceTourSteps } from '../../utils/financeTour';

export const FinanceBranchPerformance = () => {
  const { user, role } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const [tourReplayKey, setTourReplayKey] = useState(0);
  const currentTab = searchParams.get('tab') || 'performance';
  const canViewReports = role === ROLES.SUPER_ADMIN || role === ROLES.FRANCHISE_OWNER;
  const validTab = ['finance', 'recommendations', 'simulator'].includes(currentTab) || (currentTab === 'reports' && canViewReports)
    ? currentTab
    : 'performance';
  const [activeTab, setActiveTab] = useState(validTab);
  const tourSteps = getFinanceTourSteps(role);
  const roleLabel = role || 'Finance access';

  useEffect(() => {
    setActiveTab(validTab);
  }, [validTab]);

  const handleTabChange = useCallback((tab) => {
    setActiveTab(tab);
    setSearchParams({ tab });
  }, [setSearchParams]);

  const startTour = () => setTourReplayKey((key) => key + 1);

  return (
    <div className="space-y-6">
      {/* Internal Navigation Header */}
      <div data-tour-id="tour-tabs" className="flex items-center border-b border-slate-200 gap-2">
        <button
          data-tour-id="tour-tab-performance"
          onClick={() => handleTabChange('performance')}
          className={`pb-3 px-4 font-semibold text-sm flex items-center gap-2 border-b-2 transition-colors ${
            activeTab === 'performance'
              ? 'border-teal-600 text-teal-700'
              : 'border-transparent text-slate-500 hover:text-slate-800'
          }`}
        >
          <BarChart3 className="w-4 h-4" />
          <span>Branch Performance</span>
        </button>

        <button
          data-tour-id="tour-tab-finance"
          onClick={() => handleTabChange('finance')}
          className={`pb-3 px-4 font-semibold text-sm flex items-center gap-2 border-b-2 transition-colors ${
            activeTab === 'finance'
              ? 'border-teal-600 text-teal-700'
              : 'border-transparent text-slate-500 hover:text-slate-800'
          }`}
        >
          <Coins className="w-4 h-4" />
          <span>Finance & Revenue</span>
        </button>

        <button
          data-tour-id="tour-tab-recommendations"
          onClick={() => handleTabChange('recommendations')}
          className={`pb-3 px-4 font-semibold text-sm flex items-center gap-2 border-b-2 transition-colors ${
            activeTab === 'recommendations'
              ? 'border-teal-600 text-teal-700'
              : 'border-transparent text-slate-500 hover:text-slate-800'
          }`}
        >
          <Sparkles className="w-4 h-4" />
          <span>Recommendations</span>
        </button>

        <button
          data-tour-id="tour-tab-simulator"
          onClick={() => handleTabChange('simulator')}
          className={`pb-3 px-4 font-semibold text-sm flex items-center gap-2 border-b-2 transition-colors ${
            activeTab === 'simulator'
              ? 'border-teal-600 text-teal-700'
              : 'border-transparent text-slate-500 hover:text-slate-800'
          }`}
        >
          <FlaskConical className="w-4 h-4" />
          <span>What-If Simulator</span>
        </button>

        {canViewReports && (
          <button
            data-tour-id="tour-tab-reports"
            onClick={() => handleTabChange('reports')}
            className={`pb-3 px-4 font-semibold text-sm flex items-center gap-2 border-b-2 transition-colors ${
              activeTab === 'reports'
                ? 'border-teal-600 text-teal-700'
                : 'border-transparent text-slate-500 hover:text-slate-800'
            }`}
          >
            <FileText className="w-4 h-4" />
            <span>Reports & Analytics</span>
          </button>
        )}

        <div className="ml-auto flex items-center pb-1">
          <Button type="button" variant="secondary" size="sm" onClick={startTour} data-tour-id="tour-start-button">
            <Play className="mr-1.5 h-4 w-4" />
            Start Tour
          </Button>
        </div>
      </div>

      {/* Render Consolidated View */}
      {activeTab === 'performance' && <BranchPerformance />}
      {activeTab === 'finance' && <FinanceRevenue />}
      {activeTab === 'recommendations' && <FinanceRecommendations />}
      {activeTab === 'simulator' && <ScenarioSimulator />}
      {activeTab === 'reports' && <ReportsAnalytics />}

      <GuidedTour
        steps={tourSteps}
        role={roleLabel}
        userId={user?.id ?? user?.userId}
        moduleKey="finance-performance"
        onNavigate={handleTabChange}
        replayKey={tourReplayKey}
      />
    </div>
  );
};
