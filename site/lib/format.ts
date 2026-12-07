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

export function dateOnly(value: string | null | undefined): string {
  if (!value) return DASH;
  return value.slice(0, 10);
}

export function plural(n: number, one: string, many = `${one}s`): string {
  return `${count(n)} ${n === 1 ? one : many}`;
}
