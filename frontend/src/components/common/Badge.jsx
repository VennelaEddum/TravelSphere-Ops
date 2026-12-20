import React from 'react';

export const Badge = ({
  children,
  variant = 'default',
  size = 'md',
  className = '',
  dot = false,
}) => {
  const variants = {
    default: 'bg-slate-100 text-[#64748B] border-[#E2E8F0]',
    primary: 'bg-[#EAF4FA] text-[#0F9D9A] border-[#CCFBF1]',
    navy: 'bg-[#142B4A]/10 text-[#142B4A] border-[#142B4A]/20',
    success: 'bg-emerald-50 text-[#16A34A] border-emerald-200',
    warning: 'bg-amber-50 text-[#F59E0B] border-amber-200',
    danger: 'bg-rose-50 text-[#DC2626] border-rose-200',
    info: 'bg-sky-50 text-[#2563EB] border-sky-200',
    teal: 'bg-[#0F9D9A]/10 text-[#0F9D9A] border-[#0F9D9A]/20'
  };

  const dotColors = {
    default: 'bg-slate-400',
    primary: 'bg-[#0F9D9A]',
    navy: 'bg-[#142B4A]',
    success: 'bg-[#16A34A]',
    warning: 'bg-[#F59E0B]',
    danger: 'bg-[#DC2626]',
    info: 'bg-[#2563EB]',
    teal: 'bg-[#0F9D9A]'
  };

  const sizes = {
    sm: 'text-[10px] px-2 py-0.5 font-semibold',
    md: 'text-xs px-2.5 py-1 font-semibold',
    lg: 'text-sm px-3 py-1.5 font-semibold',
  };

  return (
    <span
      className={`inline-flex items-center rounded-full border ${variants[variant] || variants.default} ${sizes[size] || sizes.md} ${className}`}
    >
      {dot && (
        <span className={`w-1.5 h-1.5 rounded-full mr-1.5 shrink-0 ${dotColors[variant] || dotColors.default}`} />
      )}
      {children}
    </span>
  );
};
