import React, { useEffect, useState, useCallback, useRef } from 'react';
import { createPortal } from 'react-dom';
import {
  Compass,
  ChevronLeft,
  ChevronRight,
  RotateCcw,
  CheckCircle2,
  X
} from 'lucide-react';

/**
 * Finds the primary or fallback element if mounted and visible.
 */
function findVisibleElement(selector, fallbackSelector) {
  if (selector) {
    const primary = document.querySelector(selector);
    if (primary) {
      const rect = primary.getBoundingClientRect();
      if (rect.width > 0 && rect.height > 0) return primary;
    }
  }
  if (fallbackSelector) {
    const fallback = document.querySelector(fallbackSelector);
    if (fallback) {
      const rect = fallback.getBoundingClientRect();
      if (rect.width > 0 && rect.height > 0) return fallback;
    }
  }
  return null;
}

/**
 * Waits asynchronously for React tab/drawer transitions to render the target element.
 */
function waitForTargetElement(selector, fallbackSelector, timeoutMs = 1800) {
  return new Promise((resolve) => {
    if (!selector && !fallbackSelector) {
      resolve(null);
      return;
    }

    const start = Date.now();
    const check = () => {
      const el = findVisibleElement(selector, fallbackSelector);
      if (el) {
        resolve(el);
        return;
      }
      if (Date.now() - start >= timeoutMs) {
        resolve(null);
        return;
      }
      window.setTimeout(check, 50);
    };

    window.setTimeout(check, 60);
  });
}

/**
 * Scrolls the highlighted target element cleanly into view while avoiding
 * overlap behind the fixed bottom-right tour panel whenever scrollable space allows.
 */
function scrollElementClearOfFixedPanel(el) {
  if (!el) return;
  el.scrollIntoView({ behavior: 'smooth', block: 'center', inline: 'nearest' });

  window.setTimeout(() => {
    const rect = el.getBoundingClientRect();
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const panelWidth = vw >= 640 ? 400 : vw - 32;
    const panelHeight = 290;
    const panelTop = vh - (vw >= 640 ? 24 : 16) - panelHeight;
    const panelLeft = vw - (vw >= 640 ? 24 : 16) - panelWidth;

    const overlapsVertically = rect.bottom > panelTop && rect.top < vh;
    const overlapsHorizontally = rect.right > panelLeft && rect.left < vw;

    if (overlapsVertically && overlapsHorizontally && rect.height < panelTop - 32) {
      const delta = rect.bottom - (panelTop - 20);
      if (delta > 0) {
        window.scrollBy({ top: delta, behavior: 'smooth' });
      }
    }
  }, 240);
}

/**
 * Permanently fixed bottom-right floating "Take a Tour" trigger button.
 * Rendered via React Portal directly under document.body so parent transforms
 * or scrolling containers never affect its viewport coordinates.
 */
export const FloatingTakeTourButton = ({ onClick, isTourOpen }) => {
  if (typeof document === 'undefined' || isTourOpen) return null;

  return createPortal(
    <button
      type="button"
      onClick={onClick}
      data-tour="cm-take-tour-btn"
      aria-label="Take a Tour"
      style={{ position: 'fixed' }}
      className="bottom-4 right-4 sm:bottom-6 sm:right-6 z-40 inline-flex items-center gap-2.5 px-4 py-2.5 rounded-2xl bg-[#142B4A] hover:bg-[#1b3a63] text-white text-xs sm:text-sm font-bold shadow-lg shadow-[#142B4A]/20 border border-[#0F9D9A]/40 hover:border-[#0F9D9A] hover:-translate-y-0.5 hover:shadow-xl transition-all duration-200 cursor-pointer select-none"
    >
      <span className="w-6 h-6 rounded-xl bg-[#0F9D9A]/20 text-[#38d3cf] flex items-center justify-center">
        <Compass className="w-4 h-4" />
      </span>
      <span>Take a Tour</span>
    </button>,
    document.body
  );
};

const TOUR_TABS = [
  { key: 'customers', label: '1. CRM' },
  { key: 'marketing', label: '2. Marketing' },
  { key: 'offers', label: '3. Offers' },
  { key: 'feedback', label: '4. Feedback' }
];

/**
 * Fixed-Position Guided Tour Panel + Independent Feature Highlighting
 * exclusively for Customer Engagement & Marketing (Module 5).
 * Both the highlight spotlight and the fixed bottom-right panel render via
 * React Portal directly under document.body.
 */
export const CustomerMarketingTour = ({
  isOpen,
  steps,
  initialStepIndex = 0,
  onPrepareStep,
  onFinish,
  onSkip,
  onRestart
}) => {
  const [stepIndex, setStepIndex] = useState(initialStepIndex);
  const [targetRect, setTargetRect] = useState(null);
  const [isTransitioning, setIsTransitioning] = useState(false);

  const cancelledRef = useRef(false);
  const transitioningRef = useRef(false);
  const activeStepSeqRef = useRef(0);
  const onPrepareStepRef = useRef(onPrepareStep);
  onPrepareStepRef.current = onPrepareStep;

  const totalSteps = steps?.length || 0;
  const currentStep = steps?.[stepIndex] || null;
  const isFirst = stepIndex === 0;
  const isLast = stepIndex === totalSteps - 1;

  const measureCurrentTarget = useCallback((stepMeta) => {
    if (!stepMeta || (!stepMeta.selector && !stepMeta.fallbackSelector)) {
      setTargetRect(null);
      return null;
    }
    const el = findVisibleElement(stepMeta.selector, stepMeta.fallbackSelector);
    if (!el) {
      setTargetRect(null);
      return null;
    }
    const r = el.getBoundingClientRect();
    setTargetRect({
      top: r.top,
      left: r.left,
      width: r.width,
      height: r.height,
      bottom: r.bottom,
      right: r.right
    });
    return el;
  }, []);

  const activateStep = useCallback(
    async (targetIdx) => {
      if (!steps || targetIdx < 0 || targetIdx >= steps.length) return;
      if (transitioningRef.current) return;

      const seq = ++activeStepSeqRef.current;
      transitioningRef.current = true;
      setIsTransitioning(true);

      try {
        const meta = steps[targetIdx];
        onPrepareStepRef.current?.(meta);
        setStepIndex(targetIdx);

        if (!meta.selector && !meta.fallbackSelector) {
          setTargetRect(null);
          return;
        }

        const el = await waitForTargetElement(
          meta.selector,
          meta.fallbackSelector,
          1800
        );
        if (cancelledRef.current || activeStepSeqRef.current !== seq) return;

        if (el) {
          scrollElementClearOfFixedPanel(el);
          measureCurrentTarget(meta);
          window.setTimeout(() => {
            if (!cancelledRef.current && activeStepSeqRef.current === seq) {
              measureCurrentTarget(meta);
            }
          }, 350);
          window.setTimeout(() => {
            if (!cancelledRef.current && activeStepSeqRef.current === seq) {
              measureCurrentTarget(meta);
            }
          }, 650);
        } else {
          setTargetRect(null);
        }
      } finally {
        transitioningRef.current = false;
        if (!cancelledRef.current && activeStepSeqRef.current === seq) {
          setIsTransitioning(false);
        }
      }
    },
    [steps, measureCurrentTarget]
  );

  // Initialize ONLY when tour opens/closes (never re-trigger on URL/tab changes!)
  useEffect(() => {
    cancelledRef.current = false;
    if (!isOpen || !steps || steps.length === 0) {
      setTargetRect(null);
      setStepIndex(0);
      transitioningRef.current = false;
      setIsTransitioning(false);
      return undefined;
    }

    const safeStart =
      initialStepIndex >= 0 && initialStepIndex < steps.length
        ? initialStepIndex
        : 0;
    activateStep(safeStart);

    return () => {
      cancelledRef.current = true;
      transitioningRef.current = false;
    };
  }, [isOpen]);

  // Track window scroll and resize for the independent highlight cutout only
  // (never moves the fixed tour panel!)
  useEffect(() => {
    if (!isOpen || !currentStep) return undefined;

    const handleReposition = () => {
      measureCurrentTarget(currentStep);
    };

    const handleKeyDown = (e) => {
      if (e.key === 'Escape') {
        onSkip();
      } else if (e.key === 'ArrowRight' && stepIndex < totalSteps - 1) {
        e.preventDefault();
        activateStep(stepIndex + 1);
      } else if (e.key === 'ArrowLeft' && stepIndex > 0) {
        e.preventDefault();
        activateStep(stepIndex - 1);
      }
    };

    window.addEventListener('resize', handleReposition);
    window.addEventListener('scroll', handleReposition, true);
    window.addEventListener('keydown', handleKeyDown);

    return () => {
      window.removeEventListener('resize', handleReposition);
      window.removeEventListener('scroll', handleReposition, true);
      window.removeEventListener('keydown', handleKeyDown);
    };
  }, [isOpen, currentStep, stepIndex, totalSteps, measureCurrentTarget, activateStep, onSkip]);

  if (typeof document === 'undefined' || !isOpen || !currentStep) return null;

  const pad = 6;
  const vw = typeof window !== 'undefined' ? window.innerWidth : 1280;
  const vh = typeof window !== 'undefined' ? window.innerHeight : 800;

  return createPortal(
    <>
      {/* Independent Feature Highlight Overlay (never affects tour panel position) */}
      <div
        className="fixed inset-0 z-[70] pointer-events-none"
        data-tour="cm-tour-overlay"
      >
        {!targetRect && (
          <div className="fixed inset-0 bg-[#142B4A]/45 transition-opacity duration-200 pointer-events-auto" />
        )}

        {targetRect && (
          <>
            <div className="fixed inset-0 bg-transparent pointer-events-auto" />
            <div
              data-tour="cm-tour-highlight"
              className="fixed rounded-2xl border-2 border-[#0F9D9A] transition-all duration-300 ease-out pointer-events-none"
              style={{
                top: `${Math.max(4, targetRect.top - pad)}px`,
                left: `${Math.max(4, targetRect.left - pad)}px`,
                width: `${Math.min(vw - 8, targetRect.width + pad * 2)}px`,
                height: `${Math.min(vh - 8, targetRect.height + pad * 2)}px`,
                boxShadow:
                  '0 0 0 9999px rgba(20, 43, 74, 0.45), 0 0 0 4px rgba(15, 157, 154, 0.28)'
              }}
            />
          </>
        )}
      </div>

      {/* Permanently Fixed Bottom-Right Tour Information & Controls Panel */}
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Customer Engagement & Marketing Tour"
        data-tour="cm-tour-tooltip"
        style={{ position: 'fixed' }}
        className="bottom-4 right-4 sm:bottom-6 sm:right-6 z-[80] w-[calc(100vw-32px)] sm:w-[400px] bg-white rounded-2xl border border-[#E2E8F0] shadow-2xl shadow-[#142B4A]/20 p-4 sm:p-5 text-left flex flex-col justify-between"
      >
        {/* Fixed Header Row: Step Progress, Tab Label & Close */}
        <div>
          <div className="flex items-start justify-between gap-2 pb-3 border-b border-slate-100">
            <div className="flex items-center gap-2.5 min-w-0">
              <span className="w-8 h-8 rounded-xl bg-[#EAF4FA] text-[#0F9D9A] flex items-center justify-center border border-[#0F9D9A]/25 shrink-0">
                <Compass className="w-4 h-4" />
              </span>
              <div className="min-w-0">
                <span
                  data-tour="cm-tour-tab-badge"
                  className="inline-block text-[10px] font-bold uppercase tracking-wider text-[#0F9D9A] truncate max-w-full"
                >
                  {currentStep.tabLabel || 'Module 5 Guided Tour'}
                </span>
                <div
                  data-tour="cm-tour-progress"
                  className="text-xs font-bold text-[#142B4A]"
                >
                  Step {stepIndex + 1} of {totalSteps}
                </div>
              </div>
            </div>

            <button
              type="button"
              onClick={onSkip}
              data-tour="cm-tour-close"
              aria-label="Close Tour"
              title="Skip Tour"
              className="p-1.5 rounded-lg text-slate-400 hover:text-[#142B4A] hover:bg-slate-100 transition-colors cursor-pointer shrink-0"
            >
              <X className="w-4 h-4" />
            </button>
          </div>

          {/* Step Progress Bar */}
          <div className="w-full h-1.5 bg-slate-100 rounded-full overflow-hidden mt-3">
            <div
              className="h-full bg-[#0F9D9A] rounded-full transition-all duration-300"
              style={{ width: `${((stepIndex + 1) / Math.max(1, totalSteps)) * 100}%` }}
            />
          </div>

          {/* 4-Tab Quick Jump Pills inside Fixed Tour Panel */}
          <div className="grid grid-cols-4 gap-1.5 mt-2.5" data-tour="cm-tour-tab-pills">
            {TOUR_TABS.map((t) => {
              const targetIdx = steps.findIndex((s) => s.tab === t.key && s.selector);
              const isTabActive = currentStep.tab === t.key && currentStep.selector;
              return (
                <button
                  key={t.key}
                  type="button"
                  disabled={targetIdx < 0 || isTransitioning}
                  onClick={() => targetIdx >= 0 && activateStep(targetIdx)}
                  data-tour={`cm-tour-jump-${t.key}`}
                  className={`px-1.5 py-1 rounded-lg text-[10px] font-bold truncate transition-colors cursor-pointer disabled:opacity-50 ${
                    isTabActive
                      ? 'bg-[#0F9D9A] text-white shadow-2xs'
                      : 'bg-[#F5F7FA] text-[#64748B] hover:bg-[#EAF4FA] hover:text-[#142B4A]'
                  }`}
                >
                  {t.label}
                </button>
              );
            })}
          </div>

          {/* Fixed-Height Content Area so Controls Stay Anchored in Exact Coordinates */}
          <div className="mt-3 h-[112px] overflow-y-auto pr-1">
            <h3
              data-tour="cm-tour-title"
              className="text-sm sm:text-base font-bold text-[#142B4A] leading-snug"
            >
              {currentStep.title}
            </h3>
            <p
              data-tour="cm-tour-description"
              className="mt-1.5 text-xs sm:text-[13px] text-[#64748B] leading-relaxed"
            >
              {currentStep.description}
            </p>
          </div>
        </div>

        {/* Fixed Navigation & Utility Controls Footer */}
        <div className="pt-3 mt-3 border-t border-slate-100 space-y-2.5">
          <div className="flex items-center justify-between gap-2">
            <button
              type="button"
              onClick={onSkip}
              data-tour="cm-tour-skip"
              className="px-2.5 py-1.5 rounded-lg text-xs font-semibold text-slate-500 hover:text-[#142B4A] hover:bg-slate-100 transition-colors cursor-pointer"
            >
              Skip Tour
            </button>

            <button
              type="button"
              onClick={onRestart}
              data-tour="cm-tour-restart"
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-semibold text-slate-500 hover:text-[#142B4A] hover:bg-slate-100 transition-colors cursor-pointer"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              <span>Restart Tour</span>
            </button>
          </div>

          <div className="flex items-center justify-between gap-2">
            <button
              type="button"
              onClick={() => activateStep(stepIndex - 1)}
              disabled={isFirst || isTransitioning}
              data-tour="cm-tour-prev"
              className="flex-1 inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-xl text-xs font-bold border border-[#E2E8F0] bg-[#F5F7FA] text-[#142B4A] hover:bg-[#EAF4FA] disabled:opacity-45 disabled:cursor-not-allowed transition-colors cursor-pointer"
            >
              <ChevronLeft className="w-4 h-4" />
              <span>Previous</span>
            </button>

            {isLast ? (
              <button
                type="button"
                onClick={onFinish}
                disabled={isTransitioning}
                data-tour="cm-tour-finish"
                className="flex-1 inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-xl text-xs font-bold bg-[#0F9D9A] hover:bg-[#0c8481] text-white shadow-sm transition-colors cursor-pointer disabled:opacity-60"
              >
                <CheckCircle2 className="w-4 h-4" />
                <span>Finish Tour</span>
              </button>
            ) : (
              <button
                type="button"
                onClick={() => activateStep(stepIndex + 1)}
                disabled={isTransitioning}
                data-tour="cm-tour-next"
                className="flex-1 inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-xl text-xs font-bold bg-[#0F9D9A] hover:bg-[#0c8481] text-white shadow-sm transition-colors cursor-pointer disabled:opacity-60"
              >
                <span>{isTransitioning ? 'Loading...' : 'Next'}</span>
                <ChevronRight className="w-4 h-4" />
              </button>
            )}
          </div>
        </div>
      </div>
    </>,
    document.body
  );
};
