import React from 'react';
import { Loader2 } from 'lucide-react';

export const Button = ({
  children,
  variant = 'primary',
  size = 'md',
  loading = false,
  disabled = false,
  icon: Icon,
  className = '',
  type = 'button',
  onClick,
  ...props
}) => {
  const baseStyles = 'inline-flex items-center justify-center font-semibold rounded-xl transition-all duration-150 focus:outline-none focus:ring-2 focus:ring-offset-2 disabled:opacity-50 disabled:cursor-not-allowed shadow-xs active:scale-[0.98] select-none';

  const variants = {
    primary: 'bg-[#0F9D9A] hover:bg-[#0C8481] text-white focus:ring-[#0F9D9A]/50 shadow-sm shadow-[#0F9D9A]/20',
    navy: 'bg-[#142B4A] hover:bg-[#0C1B30] text-white focus:ring-[#142B4A]/50 shadow-sm shadow-[#142B4A]/20',
    secondary: 'bg-white hover:bg-slate-50 text-[#142B4A] border border-[#E2E8F0] focus:ring-slate-300 shadow-xs',
    outline: 'border border-[#0F9D9A] text-[#0F9D9A] hover:bg-[#EAF4FA] focus:ring-[#0F9D9A]/30',
    danger: 'bg-[#DC2626] hover:bg-[#B91C1C] text-white focus:ring-[#DC2626]/50 shadow-xs',
    ghost: 'hover:bg-slate-100 text-[#64748B] hover:text-[#142B4A] shadow-none'
  };

  const sizes = {
    sm: 'text-xs px-3 py-1.5 gap-1.5',
    md: 'text-sm px-4 py-2.5 gap-2',
    lg: 'text-base px-5 py-3 gap-2.5'
  };

  return (
    <button
      type={type}
      disabled={disabled || loading}
      onClick={onClick}
      className={`${baseStyles} ${variants[variant] || variants.primary} ${sizes[size] || sizes.md} ${className}`}
      {...props}
    >
      {loading ? (
        <Loader2 className="w-4 h-4 animate-spin shrink-0" />
      ) : Icon ? (
        <Icon className="w-4 h-4 shrink-0" />
      ) : null}
      {children}
    </button>
  );
};
