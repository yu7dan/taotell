/** Display helpers. A missing value is an em dash, never a rounded zero. */

export const DASH = "—";

export function pct(value: number | null | undefined, digits = 0): string {
  if (value === null || value === undefined || Number.isNaN(value)) return DASH;
  return `${(value * 100).toFixed(digits)}%`;
}

export function fixed(value: number | null | undefined, digits = 4, suffix = ""): string {
  if (value === null || value === undefined || Number.isNaN(value)) return DASH;
  return `${value.toFixed(digits)}${suffix}`;
}

export function count(value: number | null | undefined): string {
  if (value === null || value === undefined) return DASH;
  return value.toLocaleString("en-US");
}

export function shortHash(hash: string | null | undefined, head = 10, tail = 6): string {
  if (!hash) return DASH;
  if (hash.length <= head + tail + 1) return hash;
  return `${hash.slice(0, head)}…${hash.slice(-tail)}`;
}

/** `2026-12-17T00:00:00Z` -> `2026-12-17 00:00Z`; long ISO strings stay readable. */
export function stamp(value: string | null | undefined): string {
  if (!value) return DASH;
  const whole = value.slice(0, 16).replace("T", " ");
  return whole.endsWith("Z") ? whole : `${whole}Z`;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** `2026-12-17T00:00:00Z` -> `17 Dec 2026, 00:00 UTC` (display only). */
export function humanTime(value: string | null | undefined): string {
  const parsed = parseTimestamp(value);
  if (!parsed) return DASH;
  return `${parsed.day} ${MONTHS[parsed.month]} ${parsed.year}, ${pad(parsed.hour)}:${pad(parsed.minute)} UTC`;
}

/** `2026-12-24` or an ISO instant -> `24 Dec 2026` (no clock, for dates). */
export function humanDate(value: string | null | undefined): string {
  const parsed = parseTimestamp(value);
  if (!parsed) return DASH;
  return `${parsed.day} ${MONTHS[parsed.month]} ${parsed.year}`;
}

function pad(value: number): string {
  return String(value).padStart(2, "0");
}

function parseTimestamp(
  value: string | null | undefined,
): { year: number; month: number; day: number; hour: number; minute: number } | null {
  if (!value) return null;
  const match = /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2}))?/.exec(value);
  if (!match) return null;
  const [, year, month, day, hour, minute] = match;
  return {
    year: Number(year),
    month: Number(month) - 1,
    day: Number(day),
    hour: Number(hour ?? "0"),
    minute: Number(minute ?? "0"),
  };
}

export function dateOnly(value: string | null | undefined): string {
  if (!value) return DASH;
  return value.slice(0, 10);
}

export function plural(n: number, one: string, many = `${one}s`): string {
  return `${count(n)} ${n === 1 ? one : many}`;
}
