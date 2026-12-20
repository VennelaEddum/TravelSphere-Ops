import React from 'react';
import { TrendingUp, TrendingDown, Minus } from 'lucide-react';

export const MetricCard = ({
  title,
  value,
  subtext,
  icon: Icon,
  trend,
  trendType = 'up', // 'up' | 'down' | 'neutral'
  variant = 'teal', // 'teal' | 'navy' | 'amber' | 'rose' | 'emerald'
  loading = false,
  className = '',
}) => {
  const iconColors = {
    teal: 'bg-[#EAF4FA] text-[#0F9D9A] border-[#CCFBF1]',
    navy: 'bg-[#142B4A]/10 text-[#142B4A] border-[#142B4A]/20',
    amber: 'bg-amber-50 text-[#F59E0B] border-amber-200',
    rose: 'bg-rose-50 text-[#DC2626] border-rose-200',
    emerald: 'bg-emerald-50 text-[#16A34A] border-emerald-200',
    indigo: 'bg-indigo-50 text-[#2563EB] border-indigo-200',
  };

  if (loading) {
    return (
      <div className={`bg-white rounded-2xl p-5 border border-[#E2E8F0] shadow-card animate-pulse ${className}`}>
        <div className="flex justify-between items-start mb-4">
          <div className="h-4 bg-slate-200 rounded w-24"></div>
          <div className="w-10 h-10 bg-slate-200 rounded-xl"></div>
        </div>
        <div className="h-7 bg-slate-300 rounded w-32 mb-2"></div>
        <div className="h-3 bg-slate-200 rounded w-40"></div>
      </div>
    );
  }

  return (
    <div className={`bg-white rounded-2xl p-5 border border-[#E2E8F0] shadow-card hover:shadow-card-hover transition-all duration-200 relative overflow-hidden group ${className}`}>
      <div className="flex items-start justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-[#64748B] mb-1.5">
            {title}
          </p>
          <h3 className="text-2xl sm:text-3xl font-extrabold text-[#142B4A] tracking-tight">
            {value}
          </h3>
        </div>
        {Icon && (
          <div className={`p-2.5 rounded-xl border ${iconColors[variant] || iconColors.teal} transition-transform duration-200 group-hover:scale-105`}>
            <Icon className="w-5 h-5" />
          </div>
        )}
      </div>

      {(trend || subtext) && (
        <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-xs">
          {trend && (
            <span className={`inline-flex items-center font-semibold gap-1 px-2 py-0.5 rounded-full ${
              trendType === 'up'
                ? 'bg-emerald-50 text-[#16A34A]'
                : trendType === 'down'
                ? 'bg-rose-50 text-[#DC2626]'
                : 'bg-slate-100 text-[#64748B]'
            }`}>
              {trendType === 'up' ? (
                <TrendingUp className="w-3.5 h-3.5" />
              ) : trendType === 'down' ? (
                <TrendingDown className="w-3.5 h-3.5" />
              ) : (
                <Minus className="w-3.5 h-3.5" />
              )}
              {trend}
            </span>
          )}
          {subtext && (
            <span className="text-[#64748B] truncate ml-auto">{subtext}</span>
          )}
        </div>
      )}
    </div>
  );
};
