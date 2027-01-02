import { Fragment, useEffect, useState, type CSSProperties, type ReactNode } from "react";

import type { AskSelection } from "../../ask/Ask";
import { dataUrl, minerName, type Ladder, type MinerRow, type RoundRow, type RoundView, type Source, type SubnetRow, type Summary } from "../../lib/data";
import { countdown, FAMILIES, FAMILY, RUNG_MULTIPLES, thousands, val, when } from "../../lib/format";
import { clamp, escapeHtml, tip } from "../../ui/feedback";
import { Icon } from "../../ui/icons";

/* Pieces the five views share: the step hints, meters, the small ladder chart,
   and the live season's state (timeline, admission list, the note). */

/** What every view receives from the page. */
export interface Shared {
  source: Source;
  summary: Summary;
  names: Record<string, string>;
  /** The round in view, the latest readable one, and every round that can be stepped to. */
  index: number | null;
  latest: number | null;
  readable: number[];
  round: RoundView | null;
  roundError: string | null;
  /** True while another round is being fetched and the previous one is still on screen. */
  pending: boolean;
  subnets: SubnetRow[] | null;
  /** Set while the live season has no scored epoch. */
  season: Season | null;
  /** Days of mainnet state the replay covers, once known. */
  replayDays: number | null;
  setRound: (index: number) => void;
  /** Point the Ask console at a subnet (and optionally a metric and a level) and open it. */
  ask: (target: Partial<AskSelection> & { netuid: number }) => void;
  toReplay: () => void;
}

export interface Season {
  /** The season's first round, for the timeline. */
  first: RoundView | null;
  /** The latest round whose sheets were read, for the admission list. */
  latest: RoundView | null;
  /** Hotkeys whose seal landed after the close block, with that block. */
  late: Record<string, number>;
  /** Commit block of every sheet in the close state of the latest round. */
  commits: Record<string, number>;
}

const NUMBER_WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"];
/** "five" for small counts, digits otherwise. */
export const words = (count: number): string => NUMBER_WORDS[count] ?? thousands(count);
export const plural = (count: number, one: string, many: string): string => (count === 1 ? one : many);
export const capital = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);
export const networkName = (chain: string): string => (chain === "test" ? "testnet" : chain);

export function ordinal(value: number): string {
  const tail = value % 100;
  if (tail >= 11 && tail <= 13) return `${value}th`;
  return `${value}${["th", "st", "nd", "rd"][value % 10] ?? "th"}`;
}

export const isValidator = (miner: MinerRow): boolean => miner.label === "validator" || (!miner.role && miner.uid === 0);
export const isAdversary = (miner: { role: string | null }): boolean => (miner.role ?? "").startsWith("adversary");

/** No miner can be paid yet: there is no epoch, or its window is shorter than the gate allows. */
export const unscored = (summary: Summary): boolean => !summary.epoch || summary.epoch.batches < summary.scoring.min_batches;

export function Hints({ steps, style }: { steps: string[]; style?: CSSProperties }) {
  return (
    <div className="hints" style={style}>
      {steps.map((step, index) => (
        <Fragment key={step}>
          {index > 0 && <span className="sl">/</span>}
          <span>
            <span className="n">{index + 1}</span>
            {step}
          </span>
        </Fragment>
      ))}
    </div>
  );
}

/** True one frame after mount, so a bar can grow from zero. */
export function useMounted(): boolean {
  const [on, setOn] = useState(false);
  useEffect(() => {
    const frame = requestAnimationFrame(() => setOn(true));
    return () => cancelAnimationFrame(frame);
  }, []);
  return on;
}

/** A thin bar with its number. `value` is 0..100. */
export function Meter({ value, label, color, labelColor, tipHtml }: { value: number; label: string; color?: string; labelColor?: string; tipHtml?: string }) {
  const on = useMounted();
  return (
    <span className="meter" data-tip={tipHtml}>
      <span className="tr">
        <i style={{ width: `${on ? clamp(value, 0, 100) : 0}%`, background: color }} />
      </span>
      <b style={{ color: labelColor }}>{label}</b>
    </span>
  );
}

/* ---------- small ladder chart ---------- */

const outcomeKnown = (ladder: Ladder): boolean => ladder.rungs.some((rung) => rung.outcome !== null);

/** Five published probabilities against the reference. Once the ladder has resolved, a row of rings above the plot says which levels the value ended at or above. */
export function MiniLadder({ ladder, family }: { ladder: Ladder; family: string }) {
  const marks = outcomeKnown(ladder);
  const W = 220, H = marks ? 132 : 118, L = 6, R = 6, T = marks ? 22 : 8, B = 18;
  const x = (index: number) => L + ((RUNG_MULTIPLES[index] + 2.5) / 5) * (W - L - R);
  const y = (bp: number) => T + (1 - bp / 10000) * (H - T - B);
  const oracle = ladder.rungs.map((rung) => rung.oracle_bp ?? rung.reference_bp);
  const reference = ladder.rungs.map((rung) => rung.reference_bp);
  const line = (values: number[]) => values.map((value, index) => `${index ? "L" : "M"}${x(index).toFixed(1)} ${y(value).toFixed(1)}`).join(" ");
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${FAMILY[family].short} ladder`}>
      <line x1={L} x2={W - R} y1={y(5000)} y2={y(5000)} stroke="var(--line)" />
      <line x1={L} x2={W - R} y1={y(0)} y2={y(0)} stroke="var(--line-2)" />
      <path d={line(reference)} fill="none" stroke="var(--ref)" strokeWidth="1.3" strokeDasharray="3 3" />
      <path d={line(oracle)} fill="none" stroke="var(--oracle)" strokeWidth="2" strokeLinejoin="round" />
      {ladder.rungs.map((rung, index) => {
        const rows: [string, string][] = [
          ["oracle", rung.oracle_bp === null ? "sealed" : `${(rung.oracle_bp / 100).toFixed(1)}%`],
          ["reference", `${(rung.reference_bp / 100).toFixed(1)}%`],
        ];
        if (rung.outcome !== null) rows.push(["outcome", rung.outcome === 1 ? "at or above" : "below"]);
        const html = tip(`≥ ${val(rung.threshold, family)}`, rows);
        return (
          <g key={rung.id}>
            {rung.outcome !== null && (
              <circle
                cx={x(index)}
                cy={9}
                r="3.3"
                fill={rung.outcome === 1 ? "var(--ink-2)" : "none"}
                stroke={rung.outcome === 1 ? "var(--ink-2)" : "var(--ink-3)"}
                strokeWidth="1.4"
                data-tip={html}
              />
            )}
            <circle cx={x(index)} cy={y(oracle[index])} r="3.6" fill="var(--oracle)" stroke="var(--s1)" strokeWidth="1.6" data-tip={html} />
          </g>
        );
      })}
      <text x={L} y={H - 3} fontSize="9.5" fill="var(--ink-3)">
        {val(ladder.rungs[0].threshold, family, false)}
      </text>
      <text x={W - R} y={H - 3} textAnchor="end" fontSize="9.5" fill="var(--ink-3)">
        {val(ladder.rungs[ladder.rungs.length - 1].threshold, family, false)}
      </text>
    </svg>
  );
}

/** The legend line that goes with the rings. */
export function OutcomeLegend() {
  return (
    <span className="bd-legend">
      <span>
        <i className="yes" />
        ended at or above the level
      </span>
      <span>
        <i />
        ended below it
      </span>
    </span>
  );
}

/* ---------- the live season ---------- */

interface SeasonItem {
  at: number;
  title: string;
  body: string;
  done: boolean;
}

const HOUR = 3600e3;

function familyNouns(ladders: Ladder[] | undefined, horizonHours: number): string[] {
  const known = ladders ? new Set(ladders.map((ladder) => `${ladder.metric}:${ladder.horizon}`)) : null;
  const nouns: string[] = [];
  for (const family of FAMILIES) {
    if (family.horizon !== horizonHours * 3600 || (known && !known.has(family.key))) continue;
    if (!nouns.includes(family.noun)) nouns.push(family.noun);
  }
  return nouns;
}

const sentenceList = (items: string[]): string => (items.length < 2 ? items.join("") : `${items.slice(0, -1).join(", ")} and ${items[items.length - 1]}`);

/** When the first epoch with enough batches for the gate is due: one batch resolves every period, starting one short horizon after the first close. */
export function firstScoredAt(summary: Summary): number | null {
  const first = summary.rounds[0];
  const closes = first ? Date.parse(first.closes_at) : Date.parse(summary.schedule.genesis) + summary.schedule.commit_window_minutes * 60e3;
  const shortest = Math.min(...summary.schedule.horizons_hours);
  if (!Number.isFinite(closes) || !Number.isFinite(shortest)) return null;
  return closes + shortest * HOUR + (summary.scoring.min_batches - 1) * summary.schedule.period_hours * HOUR;
}

function seasonItems(summary: Summary, season: Season): SeasonItem[] {
  const row: RoundRow | undefined = summary.rounds[0];
  const view = season.first;
  const index = row?.index ?? 0;
  const opens = row ? Date.parse(row.opens_at) : Date.parse(summary.schedule.genesis);
  const closes = row ? Date.parse(row.closes_at) : opens + summary.schedule.commit_window_minutes * 60e3;
  const reveals = row ? Date.parse(row.reveals_at) : closes;
  const phase = row?.phase ?? "scheduled";
  const opened = phase !== "scheduled";
  const closed = phase === "sealed" || phase === "revealed" || phase === "resolved";
  const unlocked = phase === "revealed" || phase === "resolved";
  const horizons = [...summary.schedule.horizons_hours].sort((a, b) => a - b);
  const shortest = horizons[0];
  const longest = horizons[horizons.length - 1];
  const questions = row?.questions ?? view?.questions ?? null;

  const rejected = Object.values(row?.rejected ?? {});
  const reasons = [...new Set(rejected)];
  const late = view && season.latest && view.index === season.latest.index ? Object.keys(season.late).length : 0;
  const unlockedParts = [`${row?.admitted ?? 0} admitted`];
  if (rejected.length) unlockedParts.push(`${rejected.length} rejected${reasons.length === 1 ? `: ${reasons[0]}` : ""}`);
  if (late) unlockedParts.push(`${late} sealed after the close, never read`);

  const items: SeasonItem[] = [
    {
      at: opens,
      title: opened ? `Round ${index} opened` : `Round ${index} opens`,
      body:
        questions === null
          ? `Questions are built from ${summary.data_network} state at the open block`
          : view
            ? `${thousands(questions)} questions built from ${networkName(view.open_anchor.chain)} block #${thousands(view.open_anchor.block)}`
            : `${thousands(questions)} questions built from ${summary.data_network} state`,
      done: opened,
    },
    {
      at: closes,
      title: closed ? "Sealing closed" : "Sealing closes",
      body:
        closed && row?.sealed !== null && row?.sealed !== undefined
          ? `${row.sealed} ${plural(row.sealed, "sheet", "sheets")} in the state of ${view?.close_anchor ? `${networkName(view.close_anchor.chain)} block #${thousands(view.close_anchor.block)}` : "the close block"}`
          : "Only sheets in the state of the close block are read",
      done: closed,
    },
    {
      at: reveals,
      title: unlocked ? "The beacon unlocked them" : "The beacon unlocks them",
      body: unlocked ? unlockedParts.join(" · ") : "Every sealed sheet opens at once, after the close",
      done: unlocked,
    },
  ];
  if (shortest !== undefined && shortest !== longest) {
    const nouns = familyNouns(view?.ladders, shortest);
    items.push({
      at: closes + shortest * HOUR,
      title: "First resolution",
      body: `The ${shortest}-hour ${sentenceList(nouns)} questions resolve by storage read`,
      done: !!row?.resolved_horizons.includes(shortest),
    });
  }
  if (longest !== undefined) {
    items.push({
      at: closes + longest * HOUR,
      title: `${longest}-hour questions resolve`,
      body: capital(sentenceList(familyNouns(view?.ladders, longest))),
      done: !!row?.resolved_horizons.includes(longest),
    });
  }
  // The validator's own extrinsic. Its time is estimated from the close block (12 s blocks on the scoring chain).
  const onChain = summary.weights_on_chain;
  if (onChain && view?.close_anchor) {
    const targets = Object.entries(onChain.uids).filter(([, weight]) => weight > 0);
    const burnOnly = targets.length === 1 && targets[0][0] === "0";
    items.push({
      at: view.close_anchor.timestamp_ms + (onChain.block - view.close_anchor.block) * 12e3,
      title: "Weights set on chain",
      body: `${onChain.extrinsic ? `Extrinsic ${onChain.extrinsic}` : `Block #${thousands(onChain.block)}`} on ${networkName(view.close_anchor.chain)}: ${
        burnOnly ? "the whole vector to UID 0, burned until miners are scored" : `${targets.length} ${plural(targets.length, "target", "targets")} from the latest epoch`
      }`,
      done: true,
    });
    items.sort((left, right) => left.at - right.at);
  }
  const scored = firstScoredAt(summary);
  if (scored !== null)
    items.push({
      at: scored,
      title: "First scored epoch",
      body: `The gate needs ${summary.scoring.min_batches} batches. Until then every epoch burns.`,
      done: !unscored(summary),
    });
  return items;
}

export function Timeline({ summary, season, now }: { summary: Summary; season: Season; now: number }) {
  const items = seasonItems(summary, season);
  const next = items.findIndex((item) => !item.done);
  return (
    <div className="panel tl">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 20, gap: 12, flexWrap: "wrap" }}>
        <span className="micro">The live season so far</span>
        <span className="chip">
          <span className="dot live" />
          {networkName(summary.scoring_network)} <b>NetUID {summary.netuid}</b>
        </span>
      </div>
      {items.map((item, index) => {
        const isNext = index === next;
        return (
          <div key={item.title} className={`tl-item${item.done ? " is-done" : isNext ? " is-next" : ""}`}>
            <span className="pt">{item.done && <Icon name="check" />}</span>
            <div>
              <b>{item.title}</b>
              <span>{item.body}</span>
            </div>
            <span className="when">
              {when(item.at)}
              {isNext && (
                <>
                  <br />
                  <span className="warn">{item.at > now ? `next · in ${countdown(item.at - now)}` : "next"}</span>
                </>
              )}
            </span>
          </div>
        );
      })}
    </div>
  );
}

export interface Admission {
  text: string;
  tone: "is-good" | "is-bad" | "is-warn" | "";
  reason: string;
}

/** What happened to one miner's sheet in the round the season is showing. */
export function admissionOf(miner: MinerRow, season: Season): Admission | null {
  const view = season.latest;
  if (!view) return null;
  if (view.admitted?.includes(miner.hotkey)) return { text: "admitted", tone: "is-good", reason: "" };
  const rejection = view.rejected?.[miner.hotkey];
  if (rejection !== undefined) return { text: "rejected", tone: "is-bad", reason: rejection };
  if (view.sealed?.includes(miner.hotkey)) return { text: "sealed", tone: "is-warn", reason: "In the close state, not opened yet" };
  const lateBlock = season.late[miner.hotkey];
  if (lateBlock !== undefined)
    return {
      text: "not read",
      tone: "is-bad",
      reason: `sealed in block #${thousands(lateBlock)}, after the close block${view.close_anchor ? ` #${thousands(view.close_anchor.block)}` : ""}`,
    };
  if (view.sealed) return { text: "no sheet", tone: "", reason: "No sheet in the state of the close block" };
  return { text: "open", tone: "", reason: "The round is still open for sealing" };
}

/** Registered miners in UID order, without the validator. */
export const registered = (summary: Summary): MinerRow[] =>
  summary.miners.filter((miner) => !isValidator(miner)).sort((a, b) => (a.uid ?? 1e9) - (b.uid ?? 1e9) || minerName(a).localeCompare(minerName(b)));

export function AdmitList({ summary, season }: { summary: Summary; season: Season }) {
  const view = season.latest;
  const miners = registered(summary);
  return (
    <div className="panel">
      <div className="panel-bar">
        <span className="path">
          round {view?.index ?? summary.rounds[summary.rounds.length - 1]?.index ?? 0} / <b>admission</b>
        </span>
      </div>
      <div className="admit">
        {miners.map((miner) => {
          const state = admissionOf(miner, season);
          const html =
            `<b>${escapeHtml(minerName(miner))}</b>` +
            (miner.role ? `<br>${escapeHtml(miner.role)}` : "") +
            (state?.reason ? `<br><span class='${state.tone === "is-bad" ? "bad" : "dim"}'>${escapeHtml(state.reason)}</span>` : "");
          return (
            <div key={miner.hotkey} className="admit-row" data-tip={html}>
              <span className="uid">{miner.uid ?? "–"}</span>
              <span className={`nm${isAdversary(miner) ? " adv" : ""}`}>{minerName(miner)}</span>
              {state ? <span className={`tag ${state.tone}`}>{state.text}</span> : <span className="skel" style={{ width: 64, height: 20, margin: 0 }} />}
            </div>
          );
        })}
        {miners.length === 0 && <div className="small faint" style={{ padding: "18px 10px" }}>No miner is registered yet.</div>}
      </div>
    </div>
  );
}

export function LiveNote({ summary, replayDays, onReplay }: { summary: Summary; replayDays: number | null; onReplay: () => void }): ReactNode {
  const scored = firstScoredAt(summary);
  const genesis = Date.parse(summary.schedule.genesis);
  const days = scored === null ? null : Math.round((scored - genesis) / (24 * HOUR));
  return (
    <div className="empty" style={{ marginTop: 16, textAlign: "left", padding: "22px 24px" }}>
      <b>Why there are no live scores yet</b>
      A miner is scored once it has {summary.scoring.min_answered} answers across {summary.scoring.min_batches} batches
      {days !== null && days > 0 ? `, about ${words(days)} ${plural(days, "day", "days")} in` : ""}. Until then the live oracle publishes the public reference and all emission burns. The
      replay shows the same engine on {replayDays ? `${replayDays} days of ` : ""}mainnet history.{" "}
      <button type="button" className="acc" style={{ borderBottom: "1px solid var(--accent-line)" }} onClick={onReplay}>
        Show the replay
      </button>
    </div>
  );
}

/* ---------- late seals ---------- */

interface MinerFile {
  hotkey: string;
  receipts?: { round: number; extrinsic: string | null }[];
}

/** Registered hotkeys with no sheet in the close state whose own receipt shows a seal in a later block. */
export function useLateSeals(source: Source, view: RoundView | null, miners: MinerRow[]): Record<string, number> {
  const [late, setLate] = useState<Record<string, number>>({});
  const closeBlock = view?.close_anchor?.block ?? null;
  const absent = view?.sealed && closeBlock !== null ? miners.filter((miner) => !isValidator(miner) && !view.sealed!.includes(miner.hotkey)).map((miner) => miner.hotkey) : [];
  const key = view && closeBlock !== null ? `${source}|${view.index}|${closeBlock}|${absent.join(",")}` : "";

  useEffect(() => {
    if (!key) {
      setLate({});
      return;
    }
    const [from, round, block, hotkeys] = key.split("|");
    let cancelled = false;
    void Promise.all(
      hotkeys
        .split(",")
        .filter(Boolean)
        .map(async (hotkey): Promise<[string, number] | null> => {
          try {
            const response = await fetch(dataUrl(from as Source, `miners/${hotkey}.json`), { cache: "no-store" });
            if (!response.ok) return null;
            const file = (await response.json()) as MinerFile;
            const receipt = file.receipts?.find((item) => item.round === Number(round) && item.extrinsic);
            const sealedAt = receipt?.extrinsic ? Number(receipt.extrinsic.split("-")[0]) : NaN;
            return Number.isFinite(sealedAt) && sealedAt > Number(block) ? [hotkey, sealedAt] : null;
          } catch {
            return null;
          }
        }),
    ).then((found) => {
      if (!cancelled) setLate(Object.fromEntries(found.filter((item): item is [string, number] => item !== null)));
    });
    return () => {
      cancelled = true;
    };
  }, [key]);

  return late;
}
