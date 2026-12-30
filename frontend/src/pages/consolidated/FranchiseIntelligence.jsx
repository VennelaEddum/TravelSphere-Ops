import React, { useCallback, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Play } from 'lucide-react';
import { GuidedTour } from '../../components/common/GuidedTour';
import { NexusPanel } from './NexusPanel';
import { AuditCompliance } from '../audit/AuditCompliance';
import { useAuth } from '../../context/AuthContext';
import { ROLES } from '../../utils/rolePermissions';

const STAFF_ROLE = Object.entries(ROLES).find(([key]) => key.toLowerCase().includes('staff'))?.[1] || 'Staff';

const SUPER_ADMIN_TOUR_STEPS = [
  { tab: 'insights', targetId: 'nexus-tab-bar', title: 'NEXUS Command Center', description: 'Navigate the command center tabs: NEXUS insights, approvals, audit/SOP, logs, and security.' },
  { tab: 'insights', targetId: 'nexus-kpi-agent-status', title: 'Health & Specialist Summary', description: 'Review branch KPIs and the monitoring status of all five specialist agents.' },
  { tab: 'insights', targetId: 'nexus-insights-filters', title: 'Search & Finding Filters', description: 'Search branches and filter findings by branch, agent, and severity.' },
  { tab: 'insights', targetId: 'nexus-branch-health', title: 'Health Score Reasoning', description: 'Read the health bar and open the Eye control for plain-English point deductions.' },
  { tab: 'insights', targetId: 'nexus-submit-approval', title: 'Submit for Approval', description: 'Send an agent finding to the human approval queue.' },
  { tab: 'queue', targetId: 'nexus-approval-controls', title: 'AI Approval Queue', description: 'Use search and status/branch filters, then approve or reject proposed actions.' },
  { tab: 'audit', targetId: 'nexus-audit-sop', title: 'Audit & SOP', description: 'Review branch inspection logs or SOP checklists and inspect, edit, or verify records.' },
  { tab: 'logs', targetId: 'nexus-log-filters', title: 'Agent Logs', description: 'Filter the audit trail by role, branch, agent, and decision.' },
  { tab: 'security', targetId: 'nexus-security-kpi', title: 'AI & Platform Security', description: 'Review live AI and RBAC KPIs, category results, and re-run the security evaluation.' }
];

const OWNER_TOUR_STEPS = [
  { tab: 'insights', targetId: 'nexus-tab-bar', title: 'NEXUS Command Center', description: 'Navigate the command center and its franchise-safe tabs.' },
  { tab: 'insights', targetId: 'nexus-kpi-agent-status', title: 'Health & Specialist Summary', description: 'Review franchise KPI totals and specialist monitoring.' },
  { tab: 'insights', targetId: 'nexus-insights-filters', title: 'Search & Finding Filters', description: 'Search and filter branch findings by branch, agent, and severity.' },
  { tab: 'insights', targetId: 'nexus-branch-health', title: 'Health Score Reasoning', description: 'Open the Eye control to see the plain-English health score deductions.' },
  { tab: 'insights', targetId: 'nexus-submit-approval', title: 'Submit for Approval', description: 'Route an agent finding to the human approval queue.' },
  { tab: 'queue', targetId: 'nexus-approval-controls', title: 'AI Approval Queue', description: 'Search and filter requests, then approve or reject actions.' },
  { tab: 'audit', targetId: 'nexus-audit-sop', title: 'Audit & SOP', description: 'Review inspection logs and SOP checklists for your franchise.' },
  { tab: 'logs', targetId: 'nexus-log-filters', title: 'Agent Logs', description: 'Filter franchise activity by role, branch, agent, and decision.' }
];

const MANAGER_TOUR_STEPS = [
  { tab: 'insights', targetId: 'nexus-tab-bar', title: 'NEXUS Command Center', description: 'Navigate your assigned branch scope and its tabs.' },
  { tab: 'insights', targetId: 'nexus-kpi-agent-status', title: 'Health & Specialist Summary', description: 'Review branch health KPIs and specialist agent status.' },
  { tab: 'insights', targetId: 'nexus-insights-filters', title: 'Search & Finding Filters', description: 'Search and filter the findings for your branch.' },
  { tab: 'insights', targetId: 'nexus-branch-health', title: 'Health Score Reasoning', description: 'Use the Eye control to understand health score deductions.' },
  { tab: 'insights', targetId: 'nexus-submit-approval', title: 'Submit for Approval', description: 'Route an agent finding for human review.' },
  { tab: 'queue', targetId: 'nexus-approval-controls', title: 'AI Approval Queue', description: 'Follow filters and approve or reject branch requests.' },
  { tab: 'audit', targetId: 'nexus-audit-sop', title: 'Audit & SOP', description: 'Inspect branch compliance and SOP records.' },
  { tab: 'logs', targetId: 'nexus-log-filters', title: 'Agent Logs', description: 'Filter the audit trail for your assigned branch.' }
];

const STAFF_TOUR_STEPS = [
  { tab: 'insights', targetId: 'nexus-tab-bar', title: 'NEXUS Command Center', description: 'Navigate the tabs available to Staff.' },
  { tab: 'insights', targetId: 'nexus-kpi-agent-status', title: 'Branch Health Summary', description: 'View operational health KPIs and specialist status.' },
  { tab: 'insights', targetId: 'nexus-insights-filters', title: 'Finding Filters', description: 'Search and filter findings for your assigned scope.' },
  { tab: 'insights', targetId: 'nexus-branch-health', title: 'Health Score Reasoning', description: 'Review the branch health score and available reasoning.' },
  { tab: 'logs', targetId: 'nexus-log-filters', title: 'Agent Logs', description: 'Review your visible activity with the audit-log filters.' }
];

const TOUR_STEPS_BY_ROLE = {
  [ROLES.SUPER_ADMIN]: SUPER_ADMIN_TOUR_STEPS,
  [ROLES.FRANCHISE_OWNER]: OWNER_TOUR_STEPS,
  [ROLES.BRANCH_MANAGER]: MANAGER_TOUR_STEPS,
  [ROLES.FRANCHISE_MANAGER]: MANAGER_TOUR_STEPS,
  [STAFF_ROLE]: STAFF_TOUR_STEPS
};

export const FranchiseIntelligence = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const { user, role } = useAuth();
  const isSuperAdmin = role === ROLES.SUPER_ADMIN;
  const activeTab = searchParams.get('tab') || 'insights';
  const [tourReplayKey, setTourReplayKey] = useState(0);

  const handleTabChange = useCallback((tab) => {
    setSearchParams({ tab });
  }, [setSearchParams]);

  const roleKey = Object.keys(TOUR_STEPS_BY_ROLE).find((key) => String(key).toLowerCase() === String(role).toLowerCase());
  const fallbackTourSteps = String(role).toLowerCase().includes('staff') ? STAFF_TOUR_STEPS : MANAGER_TOUR_STEPS;
  const tourSteps = TOUR_STEPS_BY_ROLE[roleKey] || fallbackTourSteps;
  const isStaff = String(role).toLowerCase().includes('staff');

  const tabs = [
    ['insights', 'NEXUS Command Center'],
    ...(!isStaff ? [
      ['queue', 'AI Approval Queue'],
      ['audit', 'Audit & SOP']
    ] : []),
    ['logs', 'Agent Logs'],
    ...(isSuperAdmin ? [['security', 'AI Security']] : [])
  ];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-3">
        <div data-tour-id="nexus-tab-bar" className="flex min-w-0 flex-1 gap-2 overflow-x-auto border-b border-slate-200">
          {tabs.map(([id, label]) => (
            <button
              key={id}
              data-tour-id={`tour-tab-${id}`}
              onClick={() => handleTabChange(id)}
              className={`whitespace-nowrap border-b-2 px-4 pb-3 text-sm font-semibold ${
                activeTab === id
                  ? 'border-teal-600 text-teal-700'
                  : 'border-transparent text-slate-500'
              }`}
            >
              {label}
            </button>
          ))}
        </div>
        <button
          type="button"
          onClick={() => setTourReplayKey((key) => key + 1)}
          className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-teal-200 px-3 py-2 text-xs font-semibold text-teal-700 hover:bg-teal-50"
        >
          <Play className="h-3.5 w-3.5" />
          Start Tour
        </button>
      </div>

      {['insights', ...(!isStaff ? ['queue'] : []), 'logs', ...(isSuperAdmin ? ['security'] : [])].includes(activeTab) && (
        <NexusPanel key={activeTab} view={activeTab} />
      )}
      {activeTab === 'audit' && !isStaff && (
        <div data-tour-id="nexus-audit-sop">
          <AuditCompliance />
        </div>
      )}

      <GuidedTour
        steps={tourSteps}
        role={role}
        userId={user?.id ?? user?.user_id}
        moduleKey="franchise-intelligence"
        tabLabels={{
          insights: 'NEXUS Command Center',
          queue: 'AI Approval Queue',
          audit: 'Audit & SOP',
          logs: 'Agent Logs',
          security: 'AI Security'
        }}
        onNavigate={handleTabChange}
        replayKey={tourReplayKey}
      />
    </div>
  );
};
