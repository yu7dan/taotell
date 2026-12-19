import type { CSSProperties, ReactNode } from "react";

import { useJson, type Ladder, type MinerRow, type Summary } from "../../lib/data";
import { clamp } from "../../ui/feedback";

/* Helpers the landing sections share. Nothing here holds a number of its own. */

/** The stagger delay of a `.rv` element (and of sheet / waffle cells). */
export const delay = (ms: number): CSSProperties => ({ "--d": `${ms}ms` }) as CSSProperties;

/** What a ladder publishes at a rung: the oracle once miners are scored, the public reference until then. */
export const published = (ladder: Ladder, index: number): number => ladder.rungs[index].oracle_bp ?? ladder.rungs[index].reference_bp;

export const isValidator = (miner: MinerRow): boolean =>
  miner.label === "validator" || miner.hotkey === "validator" || (miner.role === null && miner.uid === 0);

export const isAdversary = (miner: MinerRow): boolean => (miner.role ?? "").startsWith("adversary");

export const hex = (byte: number): string => (byte & 0xff).toString(16).padStart(2, "0");

/** Little-endian bytes of an unsigned integer. */
export const littleEndian = (value: number, width: number): number[] => Array.from({ length: width }, (_, index) => Math.floor(value / 2 ** (8 * index)) & 0xff);

const BASE58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";

/** The 32-byte public key inside an ss58 address (prefix byte, key, two checksum bytes), or null if it is not one. */
export function ss58PublicKey(address: string): number[] | null {
  let value = 0n;
  for (const character of address) {
    const digit = BASE58.indexOf(character);
    if (digit < 0) return null;
    value = value * 58n + BigInt(digit);
  }
  const bytes: number[] = [];
  while (value > 0n) {
    bytes.unshift(Number(value & 0xffn));
    value >>= 8n;
  }
  for (const character of address) {
    if (character !== "1") break;
    bytes.unshift(0);
  }
  return bytes.length === 35 ? bytes.slice(1, 33) : null;
}

const WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"];

/** Small counts as words, the way the copy writes them ("Five of nine pass"). */
export function word(count: number, capital = false): string {
  const text = Number.isInteger(count) && count >= 0 && count < WORDS.length ? WORDS[count] : count.toLocaleString("en-US");
  return capital ? text.charAt(0).toUpperCase() + text.slice(1) : text;
}

/** "a fifth", "a third", … when the share is close to one, a percentage otherwise. */
export function shareWord(share: number): string {
  const named: [number, string][] = [
    [1 / 10, "a tenth"],
    [1 / 5, "a fifth"],
    [1 / 4, "a quarter"],
    [1 / 3, "a third"],
    [1 / 2, "half"],
  ];
  for (const [value, text] of named) if (Math.abs(share - value) < 0.02) return text;
  return `${(share * 100).toFixed(0)}%`;
}

/** The probability ramp of the sheet: dark for 0%, light blue for 100%. */
const STOPS: [number, [number, number, number]][] = [
  [0, [16, 26, 40]],
  [0.4, [29, 78, 134]],
  [0.75, [51, 140, 237]],
  [1, [157, 203, 255]],
];
export function ramp(probability: number): string {
  let index = 1;
  while (index < STOPS.length - 1 && probability > STOPS[index][0]) index += 1;
  const [from, low] = STOPS[index - 1];
  const [to, high] = STOPS[index];
  const k = clamp((probability - from) / (to - from), 0, 1);
  return `rgb(${low.map((channel, j) => Math.round(channel + (high[j] - channel) * k)).join(" ")})`;
}

const date = (iso: string | number) => new Date(iso);
const two = (value: number) => String(value).padStart(2, "0");
const clock = (d: Date) => `${two(d.getUTCHours())}:${two(d.getUTCMinutes())}`;
const month = (d: Date, style: "short" | "long") => d.toLocaleString("en-GB", { month: style, timeZone: "UTC" });

/** "19 Dec 2026, 20:00 UTC" */
export const stamp = (iso: string | number): string => `${date(iso).getUTCDate()} ${month(date(iso), "short")} ${date(iso).getUTCFullYear()}, ${clock(date(iso))} UTC`;
/** "19 December 2026" */
export const longDay = (iso: string | number): string => `${date(iso).getUTCDate()} ${month(date(iso), "long")} ${date(iso).getUTCFullYear()}`;
/** "19 Dec 18:00" */
export const shortStamp = (iso: string | number): string => `${date(iso).getUTCDate()} ${month(date(iso), "short")} ${clock(date(iso))}`;

interface BundleConfig {
  factory: { lookback_rounds: number; subnets: number };
  schedule: { period: number };
}

/** Days of mainnet state the replay read: its rounds plus the history the first round's reference looked back on. */
export function useReplayDays(replay: Summary | null): number | null {
  const config = useJson<BundleConfig>("/data/replay/bundle/config.json", false).data;
  if (!replay || !config || replay.status.rounds < 1) return null;
  return Math.round(((replay.status.rounds - 1 + config.factory.lookback_rounds) * config.schedule.period) / 86400);
}

/** Skill of the oracle over the reference on one question family, in percent; null before anything resolved. */
export function familySkill(summary: Summary | null, family: string): number | null {
  const row = summary?.families.find((item) => item.family === family);
  if (!row || !row.oracle_brier || !row.reference_brier) return null;
  return (1 - row.oracle_brier / row.reference_brier) * 100;
}

/** True when spot price is the family the oracle improves least, and by under two percent. */
export function spotIsHard(summary: Summary | null): boolean {
  const spot = familySkill(summary, "pool_price:86400");
  if (spot === null || !summary) return false;
  const all = summary.families.map((row) => familySkill(summary, row.family)).filter((value): value is number => value !== null);
  return spot < 2 && all.every((value) => value >= spot);
}

/** Ruler, headline and lead of a numbered section. */
export function SecHead({ index, label, title, children }: { index: string; label: string; title: ReactNode; children: ReactNode }) {
  return (
    <>
      <div className="ruler rv">
        <span className="micro">
          <span className="idx">{index}</span> — {label}
        </span>
      </div>
      <div className="sec-head">
        <h2 className="h2 rv">{title}</h2>
        <p className="lead rv" style={delay(80)}>
          {children}
        </p>
      </div>
    </>
  );
}
