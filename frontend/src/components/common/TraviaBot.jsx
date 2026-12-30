import React, { useRef, useState } from 'react';

const CSS = `
@keyframes tvFloat{0%,100%{transform:translateY(0)}50%{transform:translateY(-10px)}}
@keyframes tvBlink{0%,92%,100%{transform:scaleY(1)}96%{transform:scaleY(.1)}}
@keyframes tvWave{0%,70%,100%{transform:rotate(0)}78%,90%{transform:rotate(-35deg)}84%{transform:rotate(-10deg)}}
.tv-bot{animation:tvFloat 3s ease-in-out infinite}
.tv-eye{transform-box:fill-box;transform-origin:center;animation:tvBlink 4s infinite}
.tv-arm{transform-origin:66px 58px;animation:tvWave 5s ease-in-out infinite}
@media (prefers-reduced-motion:reduce){.tv-bot,.tv-eye,.tv-arm{animation:none}}
`;

export const TraviaBot = ({ open, onClick }) => {
  const [position, setPosition] = useState(null);
  const drag = useRef(null);

  const handlePointerDown = (event) => {
    if (event.button !== 0) return;
    const rect = event.currentTarget.getBoundingClientRect();
    drag.current = {
      pointerId: event.pointerId,
      startX: event.clientX,
      startY: event.clientY,
      left: rect.left,
      top: rect.top,
      moved: false
    };
    event.currentTarget.setPointerCapture(event.pointerId);
  };

  const handlePointerMove = (event) => {
    const active = drag.current;
    if (!active || active.pointerId !== event.pointerId) return;
    const dx = event.clientX - active.startX;
    const dy = event.clientY - active.startY;
    if (!active.moved && Math.hypot(dx, dy) <= 5) return;
    active.moved = true;
    const rect = event.currentTarget.getBoundingClientRect();
    setPosition({
      left: Math.max(0, Math.min(Math.max(0, window.innerWidth - rect.width), active.left + dx)),
      top: Math.max(0, Math.min(Math.max(0, window.innerHeight - rect.height), active.top + dy))
    });
  };

  const handlePointerUp = (event) => {
    const active = drag.current;
    if (!active || active.pointerId !== event.pointerId) return;
    drag.current = null;
    if (!active.moved) onClick();
  };

  const handleKeyDown = (event) => {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      onClick();
    }
  };

  return (
  <button
    type="button"
    onPointerDown={handlePointerDown}
    onPointerMove={handlePointerMove}
    onPointerUp={handlePointerUp}
    onPointerCancel={() => { drag.current = null; }}
    onKeyDown={handleKeyDown}
    aria-label={open ? 'Close TRAVIA' : 'Ask TRAVIA'}
    style={position || undefined}
    className={`fixed z-50 flex items-end gap-1 group touch-none select-none ${position ? '' : 'bottom-3 right-3'}`}
  >
    <style>{CSS}</style>
    <span className="mb-10 bg-white border border-teal-200 text-teal-800 text-xs font-bold rounded-2xl rounded-br-none px-3 py-2 shadow-md">
      {open ? 'Close' : 'Ask TRAVIA'}
    </span>
    <span className="tv-bot block transition-transform group-hover:scale-110">
      <svg width="72" height="80" viewBox="0 0 80 90" aria-hidden="true">
        <line x1="40" y1="14" x2="40" y2="5" stroke="#0f766e" strokeWidth="3" />
        <circle cx="40" cy="5" r="4" fill="#f59e0b" />
        <rect x="12" y="13" width="56" height="40" rx="18" fill="#0d9488" />
        <rect x="18" y="20" width="44" height="26" rx="12" fill="#0f172a" />
        <ellipse className="tv-eye" cx="31" cy="31" rx="4" ry="5" fill="#5eead4" />
        <ellipse className="tv-eye" cx="49" cy="31" rx="4" ry="5" fill="#5eead4" />
        <path d="M34 39 Q40 43 46 39" stroke="#5eead4" strokeWidth="2" fill="none" strokeLinecap="round" />
        <rect x="23" y="55" width="34" height="27" rx="12" fill="#14b8a6" />
        <circle cx="40" cy="68" r="5" fill="#ccfbf1" />
        <rect x="11" y="57" width="10" height="19" rx="5" fill="#0f766e" />
        <rect className="tv-arm" x="59" y="56" width="10" height="19" rx="5" fill="#0f766e" />
      </svg>
    </span>
  </button>
  );
};
