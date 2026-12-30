import React, { useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { ROLES } from '../../utils/rolePermissions';
import { printPdfReport } from '../../utils/pdfReport';
import { SuperAdminDashboard } from './SuperAdminDashboard';
import { FranchiseOwnerDashboard } from './FranchiseOwnerDashboard';
import { FranchiseManagerDashboard } from './FranchiseManagerDashboard';
import { StaffDashboard } from './StaffDashboard';

export const Dashboard = () => {
  const { user } = useAuth();
  const navigate = useNavigate();
  const dashboardContentRef = useRef(null);

  const handlePrintReport = () => {
    const content = dashboardContentRef.current;
    if (!content) return;

    const summaryContent = content.cloneNode(true);
    summaryContent.querySelectorAll('table').forEach((table) => table.remove());
    const summary = summaryContent.innerText.trim();

    const tables = Array.from(content.querySelectorAll('table'))
      .filter((table) => table.getClientRects().length > 0)
      .map((table) => {
        const rows = Array.from(table.querySelectorAll('tr'))
          .map((row) =>
            Array.from(row.querySelectorAll('th, td')).map((cell) =>
              cell.innerText.trim()
            )
          )
          .filter((row) => row.some(Boolean));
        const headers = rows[0] || [];
        const data = rows.slice(1);
        const columnCount = Math.max(
          headers.length,
          ...data.map((row) => row.length),
          1
        );
        const columnWidths = Array.from({ length: columnCount }, (_, index) =>
          Math.max(
            1,
            ...[headers, ...data].map((row) => (row[index] || '').length)
          )
        );
        const totalWidth = columnWidths.reduce((sum, width) => sum + width, 0);

        return {
          headers,
          rows: data,
          columnWidths: columnWidths.map((width) => width / totalWidth),
        };
      });

    printPdfReport({
      title: 'Dashboard Report',
      orientation: 'landscape',
      summary,
      metrics: summary,
      tables,
    });
  };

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
          <button
            type="button"
            onClick={handlePrintReport}
            className="rounded-md border border-gray-300 px-3 py-1.5 text-xs font-medium text-gray-700 hover:bg-gray-50"
          >
            Print / Save PDF
          </button>
        </div>
      </header>
      <div ref={dashboardContentRef}>{dashboard}</div>
    </section>
  );
};
