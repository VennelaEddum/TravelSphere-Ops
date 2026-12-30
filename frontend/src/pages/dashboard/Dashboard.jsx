import React from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { ROLES } from '../../utils/rolePermissions';
import { SuperAdminDashboard } from './SuperAdminDashboard';
import { FranchiseOwnerDashboard } from './FranchiseOwnerDashboard';
import { FranchiseManagerDashboard } from './FranchiseManagerDashboard';
import { StaffDashboard } from './StaffDashboard';

export const Dashboard = () => {
  const { user } = useAuth();
  const navigate = useNavigate();

  let dashboard;
  switch (user?.role) {
    case ROLES.SUPER_ADMIN:
      dashboard = <SuperAdminDashboard />;
      break;
    case ROLES.FRANCHISE_OWNER:
      dashboard = <FranchiseOwnerDashboard />;
      break;
    case ROLES.BRANCH_MANAGER:
    case 'Branch Manager':
    case 'Franchise Manager':
      dashboard = <FranchiseManagerDashboard />;
      break;
    case ROLES.STAFF:
    case 'Staff':
      dashboard = <StaffDashboard />;
      break;
    default:
      dashboard = <SuperAdminDashboard />;
  }

  return (
    <section>
      <header className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-xl font-semibold">Dashboard</h1>
        <div className="flex flex-wrap items-center gap-2">
          {user?.role === ROLES.SUPER_ADMIN && (
            <button
              type="button"
              onClick={() =>
                navigate('/franchise-intelligence?tab=security')
              }
              className="rounded-full bg-green-100 px-3 py-1 text-xs font-medium text-green-800 hover:bg-green-200"
            >
              Security Verified · View AI &amp; Platform Checks
            </button>
          )}
        </div>
      </header>
      <div>{dashboard}</div>
    </section>
  );
};
