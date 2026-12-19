import type { Metric } from "./data";

const RAO = 1e9;

export const METRIC_LABEL: Record<Metric, string> = {
  moving_price: "Moving price",
  tao_in_emission: "Emission",
  tao_reserve: "Pool depth",
  pool_price: "Spot price",
};

export const METRIC_BLURB: Record<Metric, string> = {
  moving_price:
    "The on-chain price EMA. The lowest moving price among non-immune subnets is the next subnet to be deregistered.",
  tao_in_emission: "TAO injected into the subnet's pool each block — a staker's yield.",
  tao_reserve: "TAO held in the subnet's pool — how much a trade moves the price.",
  pool_price: "TAO reserve divided by alpha reserve. The hard one: past prices say almost nothing about it.",
};

export function familyLabel(metric: Metric, horizonSeconds: number): string {
  return `${METRIC_LABEL[metric]} · ${Math.round(horizonSeconds / 3600)}h`;
}

export function pct(bp: number | null | undefined, digits = 0): string {
  if (bp === null || bp === undefined) return "–";
  return `${(bp / 100).toFixed(digits)}%`;
}

export function signedPct(fraction: number | null | undefined, digits = 1): string {
  if (fraction === null || fraction === undefined || Number.isNaN(fraction)) return "–";
  const value = fraction * 100;
  const sign = value > 0 ? "+" : value < 0 ? "−" : "";
  return `${sign}${Math.abs(value).toFixed(digits)}%`;
}

export function brier(value: number | null | undefined): string {
  return value === null || value === undefined ? "–" : value.toFixed(4);
}

/** A metric value (raw chain integer as a string) in readable units. */
export function metricValue(metric: Metric, raw: string | number): string {
  const value = Number(raw);
  if (metric === "pool_price" || metric === "moving_price") {
    const tao = value / RAO;
    return `${tao >= 0.1 ? tao.toFixed(4) : tao.toFixed(6)} τ`;
  }
  if (metric === "tao_reserve") return `${compact(value / RAO)} τ`;
  return `${(value / RAO).toFixed(5)} τ/block`;
}

export function compact(value: number): string {
  if (Math.abs(value) >= 1e6) return `${(value / 1e6).toFixed(2)}M`;
  if (Math.abs(value) >= 1e3) return `${(value / 1e3).toFixed(1)}k`;
  return value.toFixed(value >= 100 ? 0 : 2);
}

export function shortKey(hotkey: string): string {
  return hotkey.length > 14 ? `${hotkey.slice(0, 6)}…${hotkey.slice(-4)}` : hotkey;
}

export function utc(iso: string, withDate = true): string {
  const date = new Date(iso);
  const time = `${String(date.getUTCHours()).padStart(2, "0")}:${String(date.getUTCMinutes()).padStart(2, "0")}`;
  if (!withDate) return `${time} UTC`;
  const month = date.toLocaleString("en-GB", { month: "short", timeZone: "UTC" });
  return `${date.getUTCDate()} ${month}, ${time} UTC`;
}

export function countdown(ms: number): string {
  const total = Math.max(0, Math.floor(ms / 1000));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const seconds = total % 60;
  const two = (value: number) => String(value).padStart(2, "0");
  return hours > 0 ? `${hours}:${two(minutes)}:${two(seconds)}` : `${two(minutes)}:${two(seconds)}`;
}

export function ago(iso: string, now: number): string {
  const seconds = Math.max(0, Math.round((now - Date.parse(iso)) / 1000));
  if (seconds < 90) return `${seconds}s ago`;
  if (seconds < 5400) return `${Math.round(seconds / 60)} min ago`;
  if (seconds < 172800) return `${Math.round(seconds / 3600)} h ago`;
  return `${Math.round(seconds / 86400)} d ago`;
}

/** Implied distribution over the six intervals a five-rung ladder cuts.
 * `survival[j]` is P(value >= threshold j), made non-increasing first. */
export function bins(survival: number[]): number[] {
  const monotone: number[] = [];
  let ceiling = 10000;
  for (const value of survival) {
    ceiling = Math.min(ceiling, value);
    monotone.push(ceiling);
  }
  const out = [10000 - monotone[0]];
  for (let index = 1; index < monotone.length; index += 1) out.push(monotone[index - 1] - monotone[index]);
  out.push(monotone[monotone.length - 1]);
  return out;
}

/** Which of the six intervals the outcome fell in, from the rung outcomes. */
export function landedBin(outcomes: (0 | 1 | null)[]): number | null {
  if (outcomes.some((value) => value === null)) return null;
  let index = 0;
  for (const value of outcomes) if (value === 1) index += 1;
  return index;
}
