/**
 * Consistent ISO / SQLite / relative timestamp parsing & filtering helpers
 * for Alerts & Workflow Notifications.
 */

const NAIVE_DATETIME_RE =
  /^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}):(\d{2})(?::(\d{2})(?:\.(\d+))?)?)?$/;
const HAS_TZ_RE = /(Z|[+-]\d{2}:?\d{2})$/i;

/**
 * Parses a notification timestamp into a valid Date object:
 * - Explicit ISO timestamps with timezone (e.g. `2026-12-17T18:45:00Z` or `+05:30`)
 *   are parsed as exact instants in the user's local timezone.
 * - Naive SQLite / ISO timestamps without timezone (e.g. `2026-12-17 16:37:18` or `2026-12-17`)
 *   are parsed in local calendar time so same-day boundary filtering matches what is displayed.
 * - Relative mock timestamps (`15 mins ago`, `2 hours ago`, `1 day ago`) are resolved relative to `nowMs`.
 */
export function parseNotificationTimestamp(rawTimestamp, nowMs = Date.now()) {
  if (rawTimestamp == null) return null;
  if (rawTimestamp instanceof Date) {
    return Number.isNaN(rawTimestamp.getTime()) ? null : rawTimestamp;
  }

  const text = String(rawTimestamp).trim();
  if (!text) return null;

  if (HAS_TZ_RE.test(text)) {
    const isoNormalized = text.includes(' ') && !text.includes('T') ? text.replace(' ', 'T') : text;
    const parsed = new Date(isoNormalized);
    return Number.isNaN(parsed.getTime()) ? null : parsed;
  }

  const naiveMatch = NAIVE_DATETIME_RE.exec(text);
  if (naiveMatch) {
    const year = Number(naiveMatch[1]);
    const month = Number(naiveMatch[2]);
    const day = Number(naiveMatch[3]);
    const hour = Number(naiveMatch[4] ?? 0);
    const minute = Number(naiveMatch[5] ?? 0);
    const second = Number(naiveMatch[6] ?? 0);
    const msStr = (naiveMatch[7] || '0').slice(0, 3).padEnd(3, '0');
    const ms = Number(msStr);
    const localDate = new Date(year, month - 1, day, hour, minute, second, ms);
    if (
      Number.isNaN(localDate.getTime()) ||
      localDate.getFullYear() !== year ||
      localDate.getMonth() !== month - 1 ||
      localDate.getDate() !== day
    ) {
      return null;
    }
    return localDate;
  }

  const lower = text.toLowerCase();
  if (lower === 'just now' || lower === 'recently') {
    return new Date(nowMs);
  }
  const relMatch = /^(\d+)\s+(min|mins|minute|minutes|hour|hours|hr|hrs|day|days)\s+ago$/i.exec(lower);
  if (relMatch) {
    const amount = Number(relMatch[1]);
    const unit = relMatch[2].toLowerCase();
    const mult = unit.startsWith('min')
      ? 60_000
      : unit.startsWith('h')
      ? 3_600_000
      : 86_400_000;
    return new Date(nowMs - amount * mult);
  }

  const fallback = new Date(text);
  return Number.isNaN(fallback.getTime()) ? null : fallback;
}

/**
 * Parses a YYYY-MM-DD `<input type="date">` string as local start-of-day (00:00:00.000)
 * or local end-of-day (23:59:59.999) so boundary dates include same-day items.
 */
export function parseDateBoundary(dateStr, endOfDay = false) {
  if (!dateStr) return null;
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(dateStr).trim());
  if (!match) return null;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const d = endOfDay
    ? new Date(year, month - 1, day, 23, 59, 59, 999)
    : new Date(year, month - 1, day, 0, 0, 0, 0);
  if (
    Number.isNaN(d.getTime()) ||
    d.getFullYear() !== year ||
    d.getMonth() !== month - 1 ||
    d.getDate() !== day
  ) {
    return null;
  }
  return d;
}

/**
 * Returns true if the notification timestamp falls inclusively within [fromDate, toDate].
 */
export function isNotificationWithinDateRange(rawTimestamp, fromDate, toDate, nowMs = Date.now()) {
  const fromBoundary = parseDateBoundary(fromDate, false);
  const toBoundary = parseDateBoundary(toDate, true);
  if (!fromBoundary && !toBoundary) return true;

  const parsed = parseNotificationTimestamp(rawTimestamp, nowMs);
  if (!parsed) return false;

  const tsMs = parsed.getTime();
  if (fromBoundary && tsMs < fromBoundary.getTime()) return false;
  if (toBoundary && tsMs > toBoundary.getTime()) return false;
  return true;
}

/**
 * Formats parsed notification timestamps consistently in `YYYY-MM-DD HH:MM` local display.
 */
export function formatNotificationDisplayTime(rawTimestamp, nowMs = Date.now()) {
  if (!rawTimestamp) return 'Recently';
  const text = String(rawTimestamp).trim();
  const parsed = parseNotificationTimestamp(text, nowMs);
  if (!parsed || (!HAS_TZ_RE.test(text) && !NAIVE_DATETIME_RE.test(text))) {
    return text.length > 16 && NAIVE_DATETIME_RE.test(text) ? text.slice(0, 16) : text;
  }
  const y = parsed.getFullYear();
  const m = String(parsed.getMonth() + 1).padStart(2, '0');
  const d = String(parsed.getDate()).padStart(2, '0');
  const hh = String(parsed.getHours()).padStart(2, '0');
  const mm = String(parsed.getMinutes()).padStart(2, '0');
  return `${y}-${m}-${d} ${hh}:${mm}`;
}

/**
 * Filters a list of normalized notifications using search, category, priority,
 * read/unread state, branch selection, and inclusive From/To date bounds.
 */
export function filterNotifications(
  notifications = [],
  {
    searchQuery = '',
    category = 'All',
    priority = 'All',
    readStatus = 'All',
    branch = 'All Branches',
    fromDate = '',
    toDate = '',
    nowMs = Date.now()
  } = {}
) {
  const q = String(searchQuery || '').trim().toLowerCase();

  return notifications.filter((n) => {
    const matchesSearch =
      !q ||
      (n.title || '').toLowerCase().includes(q) ||
      (n.message || '').toLowerCase().includes(q) ||
      (n.category || '').toLowerCase().includes(q) ||
      (n.branch || '').toLowerCase().includes(q);

    const matchesCategory = category === 'All' || n.category === category;
    const matchesPriority = priority === 'All' || n.priority === priority;

    const matchesRead =
      readStatus === 'All' ||
      (readStatus === 'unread' && !n.isRead) ||
      (readStatus === 'read' && Boolean(n.isRead));

    const matchesBranch =
      !branch ||
      branch === 'All' ||
      branch === 'All Branches' ||
      branch === 'All Franchise Branches' ||
      (n.branch && n.branch === branch);

    const ts = n.rawTimestamp ?? n.created_at ?? n.timestamp;
    const matchesDate = isNotificationWithinDateRange(ts, fromDate, toDate, nowMs);

    return (
      matchesSearch &&
      matchesCategory &&
      matchesPriority &&
      matchesRead &&
      matchesBranch &&
      matchesDate
    );
  });
}
