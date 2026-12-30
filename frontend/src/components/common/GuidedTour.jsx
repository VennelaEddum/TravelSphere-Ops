import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import { Badge } from './Badge';
import { Button } from './Button';

const HIGHLIGHT_CLASSES = [
  'ring-4',
  'ring-teal-500/60',
  'ring-offset-2',
  'rounded-xl',
  'transition-all',
  'duration-300'
];

const TAB_LABELS = {
  directory: 'Staff Directory',
  tasks: 'Task Board & Assignments',
  attendance: 'Attendance & Shifts',
  productivity: 'Employee Productivity',
  personal: 'My Personal Tasks',
  staff_productivity: 'My Productivity',
  customers: 'Customer Directory & CRM',
  marketing: 'Marketing & Campaigns',
  offers: 'Offers & Discounts',
  feedback: 'Customer Feedback & Reviews',
  notifications: 'Notifications Center',
  packages: 'Tour Packages',
  bookings: 'Bookings Management',
  partners: 'Travel Partners',
  itineraries: 'Itineraries'
};

function findTourElement(targetId, fallbackTargetId) {
  const tryMatch = (id) => {
    if (!id) return null;
    const el =
      document.querySelector(`[data-tour-id="${id}"]`) ||
      document.querySelector(`[data-tour="${id}"]`);
    if (!el) return null;
    const rect = el.getBoundingClientRect();
    return rect.width > 0 && rect.height > 0 ? { el, id } : null;
  };
  return tryMatch(targetId) || tryMatch(fallbackTargetId);
}

export const GuidedTour = ({
  steps = [],
  role,
  userId,
  moduleKey,
  tabLabels = {},
  onNavigate,
  onStepChange,
  replayKey = 0,
  autoStart = true,
  prevLabel = 'Back',
  endLabel = 'Skip Tour',
  finishLabel = 'Finish',
  panelClassName = 'bottom-6 right-6'
}) => {
  const [isOpen, setIsOpen] = useState(false);
  const [stepIndex, setStepIndex] = useState(0);
  const [targetMissing, setTargetMissing] = useState(false);
  const highlightRef = useRef(null);
  const onNavigateRef = useRef(onNavigate);
  onNavigateRef.current = onNavigate;
  const onStepChangeRef = useRef(onStepChange);
  onStepChangeRef.current = onStepChange;

  const storageKey = userId == null ? '' : `travelsphere_tour_seen_${moduleKey}_${userId}`;
  const visibleSteps = useMemo(
    () => steps.filter((step) => !step.roles || step.roles.includes(role)),
    [role, steps]
  );
  const activeStep = visibleSteps[stepIndex];

  const removeHighlight = useCallback(() => {
    if (!highlightRef.current) return;
    const { element, addedClasses } = highlightRef.current;
    element.classList.remove(...addedClasses);
    highlightRef.current = null;
  }, []);

  const close = useCallback((markSeen = true) => {
    if (markSeen) {
      try {
        if (storageKey) localStorage.setItem(storageKey, 'true');
      } catch {
        // The tour remains usable when browser storage is disabled.
      }
    }
    setIsOpen(false);
    setTargetMissing(false);
    removeHighlight();
    onStepChangeRef.current?.(null, false);
  }, [removeHighlight, storageKey]);

  const start = useCallback(() => {
    setStepIndex(0);
    setIsOpen(true);
  }, []);

  useEffect(() => {
    if (!autoStart || !storageKey || !visibleSteps.length) return;
    try {
      if (localStorage.getItem(storageKey) === 'true') return;
    } catch {
      // Start the tour when storage is unavailable.
    }
    start();
  }, [autoStart, start, storageKey, visibleSteps.length]);

  useEffect(() => {
    if (replayKey > 0) start();
  }, [replayKey, start]);

  useEffect(() => {
    if (visibleSteps.length > 0 && stepIndex >= visibleSteps.length) {
      setStepIndex(0);
    }
  }, [visibleSteps.length, stepIndex]);

  useEffect(() => {
    if (!isOpen || !activeStep) {
      removeHighlight();
      setTargetMissing(false);
      return undefined;
    }
    if (activeStep.tab && activeStep.tab !== 'current') {
      onNavigateRef.current?.(activeStep.tab);
    }
    onStepChangeRef.current?.(activeStep, true);
    removeHighlight();
    setTargetMissing(false);

    let cancelled = false;
    let attempts = 0;
    const maxAttempts = 12;

    const tryHighlight = () => {
      if (cancelled) return true;
      attempts += 1;
      const match = findTourElement(activeStep.targetId, activeStep.fallbackTargetId);
      if (!match) {
        if (attempts >= maxAttempts) {
          setTargetMissing(true);
          return true;
        }
        return false;
      }

      const { el: target, id: matchedId } = match;
      setTargetMissing(false);
      if (matchedId.startsWith('tour-tab-') || matchedId.startsWith('cm-tab-')) {
        window.scrollTo({ top: 0, behavior: 'smooth' });
      } else {
        target.scrollIntoView({ behavior: 'smooth', block: 'center', inline: 'nearest' });
      }
      const addedClasses = HIGHLIGHT_CLASSES.filter((name) => !target.classList.contains(name));
      target.classList.add(...HIGHLIGHT_CLASSES);
      highlightRef.current = { element: target, addedClasses };
      return true;
    };

    const intervalId = window.setInterval(() => {
      if (tryHighlight()) {
        window.clearInterval(intervalId);
      }
    }, 140);

    return () => {
      cancelled = true;
      window.clearInterval(intervalId);
      removeHighlight();
    };
  }, [activeStep, isOpen, removeHighlight, stepIndex]);

  useEffect(() => {
    if (!isOpen) return undefined;
    const handleKeyDown = (event) => {
      if (event.key === 'Escape') close();
      if (event.key === 'ArrowLeft') setStepIndex((index) => Math.max(0, index - 1));
      if (event.key === 'ArrowRight') {
        setStepIndex((index) => Math.min(visibleSteps.length - 1, index + 1));
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [close, isOpen, visibleSteps.length]);

  if (!isOpen || !activeStep) return null;

  const resolvedTabLabel =
    activeStep.tabLabel ||
    tabLabels[activeStep.tab] ||
    TAB_LABELS[activeStep.tab] ||
    'Module Navigation';

  return (
    <aside
      role="dialog"
      aria-modal="false"
      aria-labelledby="guided-tour-title"
      data-tour-id="guided-tour-panel"
      className={`fixed ${panelClassName} z-[70] w-96 max-w-[calc(100vw-2rem)] overflow-hidden rounded-2xl border border-teal-300 border-l-4 border-l-teal-600 bg-white shadow-2xl`}
    >
      <div className="h-1.5 bg-teal-100">
        <div
          className="h-full bg-teal-600 transition-all duration-300"
          style={{ width: `${((stepIndex + 1) / visibleSteps.length) * 100}%` }}
        />
      </div>
      <div className="space-y-4 p-5">
        <div className="flex items-center justify-between gap-3">
          <span className="text-xs font-semibold text-slate-500" data-tour-id="guided-tour-progress">
            Step {stepIndex + 1} of {visibleSteps.length}
          </span>
          <Badge variant="primary" size="sm">{role || 'Authorized access'}</Badge>
        </div>
        <Badge variant="default" size="sm">
          Tab: {resolvedTabLabel}
        </Badge>
        <div>
          <h2 id="guided-tour-title" className="text-base font-bold text-slate-900">{activeStep.title}</h2>
          <p className="mt-1.5 text-sm leading-relaxed text-slate-600">{activeStep.description}</p>
          {targetMissing && (
            <p className="mt-2 text-xs text-amber-700">This tour target is not currently visible; continue to the next step.</p>
          )}
        </div>
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-4">
          <Button type="button" variant="ghost" size="sm" onClick={() => close()}>
            {endLabel}
          </Button>
          <div className="flex items-center gap-2">
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={stepIndex === 0}
              onClick={() => setStepIndex((index) => Math.max(0, index - 1))}
            >
              <ChevronLeft className="mr-1 h-4 w-4" />{prevLabel}
            </Button>
            {stepIndex === visibleSteps.length - 1 ? (
              <Button type="button" size="sm" onClick={() => close()}>{finishLabel}</Button>
            ) : (
              <Button
                type="button"
                size="sm"
                onClick={() => setStepIndex((index) => Math.min(visibleSteps.length - 1, index + 1))}
              >
                Next<ChevronRight className="ml-1 h-4 w-4" />
              </Button>
            )}
          </div>
        </div>
      </div>
    </aside>
  );
};
