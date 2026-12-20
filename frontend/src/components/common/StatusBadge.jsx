import React from 'react';
import { Badge } from './Badge';

export const StatusBadge = ({ status, type = 'status', className = '' }) => {
  if (!status) return null;

  const normalized = String(status).trim();
  const lower = normalized.toLowerCase();

  // Booking / General Status
  if (['confirmed', 'active', 'completed', 'approved', 'success'].includes(lower)) {
    return <Badge variant="success" dot size="sm" className={className}>{normalized}</Badge>;
  }

  if (['pending', 'in progress', 'under review', 'warm'].includes(lower)) {
    return <Badge variant="warning" dot size="sm" className={className}>{normalized}</Badge>;
  }

  if (['cancelled', 'rejected', 'blocked', 'inactive', 'failed', 'cold', 'critical'].includes(lower)) {
    return <Badge variant="danger" dot size="sm" className={className}>{normalized}</Badge>;
  }

  if (['high', 'hot'].includes(lower)) {
    return <Badge variant="danger" size="sm" className={className}>{normalized}</Badge>;
  }

  if (['medium'].includes(lower)) {
    return <Badge variant="warning" size="sm" className={className}>{normalized}</Badge>;
  }

  if (['low', 'info'].includes(lower)) {
    return <Badge variant="info" size="sm" className={className}>{normalized}</Badge>;
  }

  // Customer Tiers
  if (lower === 'platinum') {
    return <Badge variant="navy" size="sm" className={`bg-[#142B4A] text-white border-none ${className}`}>👑 Platinum</Badge>;
  }
  if (lower === 'gold') {
    return <Badge variant="warning" size="sm" className={`bg-amber-100 text-amber-900 border-amber-300 font-bold ${className}`}>⭐ Gold</Badge>;
  }
  if (lower === 'silver') {
    return <Badge variant="default" size="sm" className={`bg-slate-100 text-slate-700 border-slate-300 ${className}`}>🥈 Silver</Badge>;
  }
  if (lower === 'bronze') {
    return <Badge variant="default" size="sm" className={`bg-orange-50 text-orange-800 border-orange-200 ${className}`}>🥉 Bronze</Badge>;
  }

  return <Badge variant="default" size="sm" className={className}>{normalized}</Badge>;
};
