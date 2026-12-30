import React, { useCallback, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { GuidedTour } from '../../components/common/GuidedTour';
import { NexusPanel } from './NexusPanel';
import { AuditCompliance } from '../audit/AuditCompliance';
import { useAuth } from '../../context/AuthContext';
import { ROLES } from '../../utils/rolePermissions';

const STAFF_ROLE = Object.entries(ROLES).find(([key]) => key.toLowerCase().includes('staff'))?.[1] || 'Staff';

const SUPER_ADMIN_TOUR_STEPS = [
  { tab: 'insights', targetId: 'tour-tab-insights', title: 'NEXUS Command Center', description: 'Monitor branch health, findings, and specialist agents.' },
  { tab: 'insights', targetId: 'nexus-submit-approval', title: 'Submit for Approval', description: 'Send an agent finding to the human approval queue.' },
  { tab: 'queue', targetId: 'tour-tab-queue', title: 'AI Approval Queue', description: 'Review, approve, or reject proposed actions.' },
  { tab: 'audit', targetId: 'tour-tab-audit', title: 'Audit & SOP', description: 'Inspect compliance records and operating procedures.' },
  { tab: 'logs', targetId: 'tour-tab-logs', title: 'Agent Logs', description: 'Review agent actions and access decisions.' },
  { tab: 'security', targetId: 'tour-tab-security', title: 'AI Security', description: 'Review the latest security evaluation results.' }
];

const OWNER_TOUR_STEPS = [
  { tab: 'insights', targetId: 'tour-tab-insights', title: 'NEXUS Command Center', description: 'Review health scores and findings across your franchise.' },
  { tab: 'insights', targetId: 'nexus-submit-approval', title: 'Submit for Approval', description: 'Route an agent finding to the human approval queue.' },
  { tab: 'queue', targetId: 'tour-tab-queue', title: 'AI Approval Queue', description: 'Track proposed actions and their decisions.' },
  { tab: 'audit', targetId: 'tour-tab-audit', title: 'Audit & SOP', description: 'Review compliance status and edit your SOP details.' },
  { tab: 'logs', targetId: 'tour-tab-logs', title: 'Agent Logs', description: 'See the activity recorded by NEXUS agents.' }
];

const MANAGER_TOUR_STEPS = [
  { tab: 'insights', targetId: 'tour-tab-insights', title: 'NEXUS Command Center', description: 'Check branch health and review agent findings.' },
  { tab: 'insights', targetId: 'nexus-submit-approval', title: 'Submit for Approval', description: 'Route an agent finding for human review.' },
  { tab: 'queue', targetId: 'tour-tab-queue', title: 'AI Approval Queue', description: 'Follow the status of proposed actions.' },
  { tab: 'audit', targetId: 'tour-tab-audit', title: 'Audit & SOP', description: 'Inspect branch compliance records and SOPs.' },
  { tab: 'logs', targetId: 'tour-tab-logs', title: 'Agent Logs', description: 'Review recorded agent actions.' }
];

const STAFF_TOUR_STEPS = [
  { tab: 'insights', targetId: 'tour-tab-insights', title: 'NEXUS Command Center', description: 'View branch health and current agent findings.' },
  { tab: 'logs', targetId: 'tour-tab-logs', title: 'Agent Logs', description: 'Review NEXUS activity and decisions.' }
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

  const tabs = [
    ['insights', 'NEXUS Command Center'],
    ['queue', 'AI Approval Queue'],
    ['audit', 'Audit & SOP'],
    ['logs', 'Agent Logs'],
    ...(isSuperAdmin ? [['security', 'AI Security']] : [])
  ];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-3">
        <div className="flex min-w-0 flex-1 gap-2 overflow-x-auto border-b border-slate-200">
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
          className="shrink-0 rounded-lg border border-teal-200 px-3 py-2 text-xs font-semibold text-teal-700 hover:bg-teal-50"
        >
          Start Tour
        </button>
      </div>

      {['insights', 'queue', 'logs', 'security'].includes(activeTab) && (
        <NexusPanel key={activeTab} view={activeTab} />
      )}
      {activeTab === 'audit' && <AuditCompliance />}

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
