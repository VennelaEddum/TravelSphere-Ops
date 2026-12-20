import React from 'react';

export const Card = ({
  children,
  className = '',
  title,
  subtitle,
  action,
  headerClassName = '',
  bodyClassName = '',
  footer,
  footerClassName = '',
  noPadding = false,
  ...props
}) => {
  return (
    <div
      className={`bg-white rounded-2xl border border-[#E2E8F0] shadow-card hover:shadow-card-hover transition-all duration-200 overflow-hidden ${className}`}
      {...props}
    >
      {(title || action) && (
        <div className={`px-5 py-4 border-b border-[#E2E8F0]/80 flex items-center justify-between gap-4 ${headerClassName}`}>
          <div>
            {title && (
              <h3 className="text-base font-bold text-[#142B4A] tracking-tight">
                {title}
              </h3>
            )}
            {subtitle && (
              <p className="text-xs text-[#64748B] mt-0.5 leading-relaxed">
                {subtitle}
              </p>
            )}
          </div>
          {action && <div className="shrink-0">{action}</div>}
        </div>
      )}

      <div className={`${noPadding ? '' : 'p-5 sm:p-6'} ${bodyClassName}`}>
        {children}
      </div>

      {footer && (
        <div className={`px-5 py-3 bg-slate-50/70 border-t border-[#E2E8F0]/80 flex items-center justify-between ${footerClassName}`}>
          {footer}
        </div>
      )}
    </div>
  );
};
