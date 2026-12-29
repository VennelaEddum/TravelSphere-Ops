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
  packages: 'Tour Packages',
  bookings: 'Bookings Management',
  partners: 'Travel Partners',
  itineraries: 'Itineraries'
};

export const GuidedTour = ({
  steps = [],
  role,
  userId,
  moduleKey,
  onNavigate,
  replayKey = 0
}) => {
  const [isOpen, setIsOpen] = useState(false);
  const [stepIndex, setStepIndex] = useState(0);
  const highlightRef = useRef(null);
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
    removeHighlight();
  }, [removeHighlight, storageKey]);

  const start = useCallback(() => {
    setStepIndex(0);
    setIsOpen(true);
  }, []);

  useEffect(() => {
    if (!storageKey || !visibleSteps.length) return;
    try {
      if (localStorage.getItem(storageKey) === 'true') return;
    } catch {
      // Start the tour when storage is unavailable.
    }
    start();
  }, [start, storageKey, visibleSteps.length]);

  useEffect(() => {
    if (replayKey > 0) start();
  }, [replayKey, start]);

  useEffect(() => {
    if (!isOpen || !activeStep) {
      removeHighlight();
      return undefined;
    }
    if (activeStep.tab && activeStep.tab !== 'current') onNavigate?.(activeStep.tab);
    removeHighlight();
    // Retry for a short window so lazily-mounted tab content has time to render
    // before we give up highlighting the target.
    let attempts = 0;
    const maxAttempts = 12;
    const intervalId = window.setInterval(() => {
      attempts += 1;
      const targetId = document.querySelector(`[data-tour-id="${activeStep.targetId}"]`)
        ? activeStep.targetId
        : activeStep.fallbackTargetId;
      const target = targetId ? document.querySelector(`[data-tour-id="${targetId}"]`) : null;
      if (!target) {
        if (attempts >= maxAttempts) window.clearInterval(intervalId);
        return;
      }
      window.clearInterval(intervalId);
      if (targetId.startsWith('tour-tab-')) window.scrollTo({ top: 0, behavior: 'smooth' });
      else target.scrollIntoView({ behavior: 'smooth', block: 'center' });
      const addedClasses = HIGHLIGHT_CLASSES.filter((name) => !target.classList.contains(name));
      target.classList.add(...HIGHLIGHT_CLASSES);
      highlightRef.current = { element: target, addedClasses };
    }, 140);
    return () => {
      window.clearInterval(intervalId);
      removeHighlight();
    };
  }, [activeStep, isOpen, onNavigate, removeHighlight, stepIndex]);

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

  return (
    <aside
      role="dialog"
      aria-modal="false"
      aria-labelledby="guided-tour-title"
      className="fixed bottom-6 right-6 z-50 w-96 max-w-[calc(100vw-2rem)] overflow-hidden rounded-2xl border border-teal-300 border-l-4 border-l-teal-600 bg-white shadow-2xl"
    >
      <div className="h-1.5 bg-teal-100">
        <div
          className="h-full bg-teal-600 transition-all duration-300"
          style={{ width: `${((stepIndex + 1) / visibleSteps.length) * 100}%` }}
        />
      </div>
      <div className="space-y-4 p-5">
        <div className="flex items-center justify-between gap-3">
          <span className="text-xs font-semibold text-slate-500">
            Step {stepIndex + 1} of {visibleSteps.length}
          </span>
          <Badge variant="primary" size="sm">{role || 'Workforce access'}</Badge>
        </div>
        <Badge variant="default" size="sm">
          Tab: {TAB_LABELS[activeStep.tab] || 'Workforce Navigation'}
        </Badge>
        <div>
          <h2 id="guided-tour-title" className="text-base font-bold text-slate-900">{activeStep.title}</h2>
          <p className="mt-1.5 text-sm leading-relaxed text-slate-600">{activeStep.description}</p>
          {!document.querySelector(`[data-tour-id="${activeStep.targetId}"]`)
            && !document.querySelector(`[data-tour-id="${activeStep.fallbackTargetId}"]`) && (
              <p className="mt-2 text-xs text-amber-700">This tour target is not currently visible; continue to the next step.</p>
          )}
        </div>
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-4">
          <Button type="button" variant="ghost" size="sm" onClick={() => close()}>
            Skip Tour
          </Button>
          <div className="flex items-center gap-2">
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={stepIndex === 0}
              onClick={() => setStepIndex((index) => Math.max(0, index - 1))}
            >
              <ChevronLeft className="mr-1 h-4 w-4" />Back
            </Button>
            {stepIndex === visibleSteps.length - 1 ? (
              <Button type="button" size="sm" onClick={() => close()}>Finish</Button>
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
