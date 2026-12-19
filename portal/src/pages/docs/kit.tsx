import { Fragment, type ReactNode } from "react";

import { Link, REPO } from "../../lib/app";
import type { Evidence, Loaded, MinerRow, Source, SubnetRow, Summary } from "../../lib/data";
import { Code } from "../../ui/feedback";
import { Icon } from "../../ui/icons";

/* The pieces every docs page is built from. A page is a function of `Ctx`, so
   the same function renders the article and feeds the search index. */

/** `bundle/config.json`: the season's full configuration as the validator wrote it. */
export interface BundleConfig {
  netuid: number;
  scoring_network: string;
  data_network: string;
  window_days: number;
  replay?: boolean;
  schedule: { genesis: number; period: number; commit_window: number; reveal_delay: number; horizons: number[] };
  factory: {
    subnets: number;
    families: [string, number][];
    min_samples: number;
    lookback_rounds: number;
    min_scale_ppm: number;
    max_scale_ppm: number;
    prior_weight: number;
    min_reference_bp: number;
    max_reference_bp: number;
  };
  scoring: Record<string, number>;
}

/** Lab rows as `scripts/portal-evidence.py` writes them (the shared type lists fewer fields). */
export type LabRow = Evidence["lab"]["rows"][number] & { kind?: "identity" | "noskill"; gain?: number | null };

export interface Backtest {
  sections: number;
  first_block: number;
  last_block: number;
  rounds: number;
  resolved: number;
  voided: number;
}

export interface Ctx {
  /** The source the visitor is looking at, and its summary. */
  source: Source;
  summary: Summary;
  live: Summary | null;
  replay: Summary | null;
  /** The summary whose latest epoch is used for worked examples: the selected one if it has an epoch, otherwise the replay. */
  scored: Summary | null;
  scoredSource: Source | null;
  names: Record<string, string>;
  evidence: Loaded<Evidence>;
  /** The published season config; `FACTORY` and `SCHEDULE_DEFAULTS` stand in while it loads. */
  config: BundleConfig | null;
  /** The subnet index of the live read model: null data while it loads, an error if it could not. */
  liveSubnets: { data: SubnetRow[] | null; error: string | null };
  /** Host of this deployment: example requests point at it. */
  origin: string;
  /** A subnet of the latest live round, for examples. */
  example: { netuid: number; name: string; level: number | null };
}

export type Group = "Start here" | "Protocol" | "Build and verify";

export interface Page {
  id: string;
  group: Group;
  title: string;
  lede: string | ((ctx: Ctx) => string);
  /** True when the page shows numbers read from the published read model (the footer says so). */
  data: boolean;
  /** The source file under portal/src/pages/docs, for "Edit this page". */
  file: string;
  body: (ctx: Ctx) => ReactNode;
}

export const ledeOf = (page: Page, ctx: Ctx): string => (typeof page.lede === "function" ? page.lede(ctx) : page.lede);

/* --- fixed constants, copied from the code that defines them ---------------- */

/** `factory.FactoryParams` defaults (src/taotell/oracle/factory.py). Overridden by the published config once it has loaded. */
export const FACTORY: BundleConfig["factory"] = {
  subnets: 16,
  families: [
    ["moving_price", 86400],
    ["tao_in_emission", 21600],
    ["tao_in_emission", 86400],
    ["tao_reserve", 86400],
    ["pool_price", 86400],
  ],
  min_samples: 8,
  lookback_rounds: 28,
  min_scale_ppm: 500,
  max_scale_ppm: 250000,
  prior_weight: 100,
  min_reference_bp: 300,
  max_reference_bp: 9700,
};

/** `factory.RUNGS`: label, multiple of the volatility scale in tenths, prior P(yes) in basis points. */
export const RUNGS: { label: string; tenths: number; prior_bp: number }[] = [
  { label: "m25", tenths: -25, prior_bp: 9100 },
  { label: "m08", tenths: -8, prior_bp: 6900 },
  { label: "z00", tenths: 0, prior_bp: 4200 },
  { label: "p08", tenths: 8, prior_bp: 1900 },
  { label: "p25", tenths: 25, prior_bp: 600 },
];

/** `rounds.Schedule` and `store.config_document` defaults not carried by `summary.schedule`. */
export const SCHEDULE_DEFAULTS = { reveal_delay: 60, window_days: 14 };

/** `sheet.py`. */
export const SHEET = { header_bytes: 41, step_bp: 50, max_value: 199, max_questions: 440 };

/** `rounds.py`: drand quicknet. */
export const DRAND = { genesis: 1_692_803_367, period: 3 };

/** `miner.SEAL_DEADLINE_MARGIN`, `validator.FINALITY_MARGIN`, `validator.LITE_STATE_SECONDS`, `validator.WEIGHT_INTERVAL_BLOCKS`. */
export const LOOPS = { seal_margin: 90, finality_margin: 45, lite_state_hours: 2, weight_interval_blocks: 100 };

export const ARCHIVE = "wss://archive.chain.opentensor.ai:443";

export const factoryOf = (ctx: Ctx) => ctx.config?.factory ?? FACTORY;
export const revealDelay = (ctx: Ctx) => ctx.config?.schedule.reveal_delay ?? SCHEDULE_DEFAULTS.reveal_delay;
export const windowDays = (ctx: Ctx) => ctx.config?.window_days ?? SCHEDULE_DEFAULTS.window_days;

/* --- numbers ---------------------------------------------------------------- */

const WORDS = [
  "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
  "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty",
];
/** Small counts as words, as the prose uses them. */
export const word = (value: number): string => WORDS[value] ?? String(value);
export const Word = (value: number): string => {
  const text = word(value);
  return text.charAt(0).toUpperCase() + text.slice(1);
};
export const plural = (count: number, one: string, many = `${one}s`): string => `${count.toLocaleString("en-US")} ${count === 1 ? one : many}`;

/** "19 December 2026" */
export const longDate = (iso: string | number): string =>
  new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
/** "19 December, 18:00 UTC" */
export const dateTime = (iso: string | number): string => {
  const date = new Date(iso);
  const day = date.toLocaleDateString("en-GB", { day: "numeric", month: "long", timeZone: "UTC" });
  return `${day}, ${String(date.getUTCHours()).padStart(2, "0")}:${String(date.getUTCMinutes()).padStart(2, "0")} UTC`;
};

export const percent = (fraction: number, digits = 1): string => `${(fraction * 100).toFixed(digits)}%`;
/** The gate's Z from its squared form. */
export const zOf = (num: number, den: number): string => Math.sqrt(num / den).toFixed(2).replace(/\.?0+$/, "");
/** Days until a window can hold `batches` batches: one batch resolves per round period. */
export const batchDays = (summary: Summary): number => (summary.scoring.min_batches * summary.schedule.period_hours) / 24;
export const daysText = (days: number): string => `${Number.isInteger(days) ? word(days) : days.toFixed(1)} ${days === 1 ? "day" : "days"}`;

export const ranked = (summary: Summary): MinerRow[] => summary.miners.filter((miner) => miner.rank > 0).sort((a, b) => a.rank - b.rank);
export const isAdversary = (miner: { role: string | null }): boolean => (miner.role ?? "").startsWith("adversary");
export const roleText = (miner: { role: string | null }): string => (miner.role ?? "").replace(/^adversary:\s*/, "");

/** Where the live season stands, for the sentences that depend on it. */
export function liveState(ctx: Ctx): "loading" | "no-round" | "no-epoch" | "warming" | "burning" | "paying" {
  const live = ctx.live;
  if (!live) return "loading";
  if (!live.rounds.length) return "no-round";
  if (!live.epoch) return "no-epoch";
  if (live.epoch.batches < live.scoring.min_batches) return "warming";
  return live.epoch.miners_total_bp > 0 ? "paying" : "burning";
}

/* --- article components ----------------------------------------------------- */

export function H2({ id, children }: { id: string; children: ReactNode }) {
  return (
    <h2 id={id}>
      <a className="hash" href={`#${id}`} aria-label="Link to this section">
        #
      </a>
      {children}
    </h2>
  );
}

/** The callout: the one thing on a page a reader must not miss. */
export function Note({ warn, children }: { warn?: boolean; children: ReactNode }) {
  return (
    <div className={`callout${warn ? " is-warn" : ""}`} role="note">
      <Icon name="shield" />
      <p>{children}</p>
    </div>
  );
}

/** `numeric` columns use tabular figures; `wrap` lets a long first column break (it does not by default). */
export function Table({ head, rows, numeric = [], wrap }: { head: ReactNode[]; rows: ReactNode[][]; numeric?: number[]; wrap?: boolean }) {
  return (
    <div className="dtable-wrap">
      <table className={`dtable${wrap ? " is-wrap" : ""}`}>
        <thead>
          <tr>
            {head.map((cell, index) => (
              <th key={index}>{cell}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={index}>
              {row.map((cell, column) => (
                <td key={column} className={numeric.includes(column) ? "num" : undefined}>
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** A table that is still loading, or could not load: the table's place, not a blank. */
export function Pending({ what, error, lines = 4 }: { what: string; error?: string | null; lines?: number }) {
  if (error)
    return (
      <div className="empty" style={{ marginBottom: 20 }}>
        <b>{what} could not be loaded</b>
        {error}
      </div>
    );
  return (
    <div className="dtable-wrap dpending" aria-busy="true" aria-label={`Loading ${what}`}>
      {Array.from({ length: lines }, (_, index) => (
        <div key={index} className="skel" style={{ width: `${[64, 82, 72, 56, 78, 68][index % 6]}%`, height: 14 }} />
      ))}
    </div>
  );
}

/** A link in running text: to another page of the site, or out. */
export function In({ to, children }: { to: string; children: ReactNode }) {
  return (
    <Link className="in" to={to}>
      {children}
    </Link>
  );
}

/** A link to a source file in the repository. */
export function Src({ path, children }: { path: string; children?: ReactNode }) {
  return (
    <Link className="in" to={`${REPO}/blob/main/${path}`}>
      {children ?? <code>{path.split("/").pop()}</code>}
    </Link>
  );
}

export function Cards({ items }: { items: { label: ReactNode; text: ReactNode }[] }) {
  return (
    <div className="cards4">
      {items.map((item, index) => (
        <div className="card" key={index}>
          <span className="micro">{item.label}</span>
          <p>{item.text}</p>
        </div>
      ))}
    </div>
  );
}

export function Steps({ children }: { children: ReactNode }) {
  return <div className="qsteps">{children}</div>;
}

export function Step({ title, children }: { title: ReactNode; children: ReactNode }) {
  return (
    <div className="qstep">
      <div>
        <h3>{title}</h3>
        {children}
      </div>
    </div>
  );
}

export function Tag({ kind, children, tip }: { kind?: "good" | "warn" | "bad" | "acc"; children: ReactNode; tip?: string }) {
  return (
    <span className={`tag${kind ? ` is-${kind}` : ""}`} data-tip={tip}>
      {children}
    </span>
  );
}

/** A figure in the article: a titled panel, its content, a caption. */
export function Figure({ path, name, action, caption, children }: { path: string; name: string; action?: ReactNode; caption?: ReactNode; children: ReactNode }) {
  return (
    <div className="panel fig">
      <div className="panel-bar">
        <span className="path">
          {path} / <b>{name}</b>
        </span>
        <span className="sp" />
        {action}
      </div>
      {children}
      {caption && <div className="fig-cap">{caption}</div>}
    </div>
  );
}

/* --- code blocks ------------------------------------------------------------ */

const PYTHON = "import|from|as|def|async|await|for|in|if|else|return|print|with|open|not|and|or|None|True|False";

function paint(text: string, keywords: string | null): ReactNode[] {
  const pattern = new RegExp(
    `(#[^\\n]*)|("(?:[^"\\\\\\n]|\\\\.)*"|'(?:[^'\\\\\\n]|\\\\.)*')|\\b(\\d+(?:\\.\\d+)?)\\b${keywords ? `|\\b(${keywords})\\b` : ""}`,
    "g",
  );
  const out: ReactNode[] = [];
  let last = 0;
  for (const match of text.matchAll(pattern)) {
    const at = match.index ?? 0;
    if (at > last) out.push(text.slice(last, at));
    const kind = match[1] ? "c" : match[2] ? "s" : match[3] ? "n" : "k";
    out.push(
      <span key={at} className={kind}>
        {match[0]}
      </span>,
    );
    last = at + match[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

function paintJson(text: string): ReactNode[] {
  const out: ReactNode[] = [];
  let last = 0;
  for (const match of text.matchAll(/("(?:[^"\\]|\\.)*")(\s*:)?|\b(-?\d+(?:\.\d+)?(?:e-?\d+)?|true|false|null)\b/g)) {
    const at = match.index ?? 0;
    if (at > last) out.push(text.slice(last, at));
    if (match[1]) {
      out.push(
        <span key={at} className={match[2] ? "k" : "s"}>
          {match[1]}
        </span>,
      );
      if (match[2]) out.push(match[2]);
    } else
      out.push(
        <span key={at} className="n">
          {match[0]}
        </span>,
      );
    last = at + match[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

/** A shell block: comments dimmed, quoted strings coloured. */
export const Sh = ({ text, title = "bash" }: { text: string; title?: string }) => (
  <Code title={title} text={text}>
    {paint(text, null)}
  </Code>
);

export const Py = ({ text, title = "python" }: { text: string; title?: string }) => (
  <Code title={title} text={text}>
    {paint(text, PYTHON)}
  </Code>
);

export const Json = ({ text, title = "json" }: { text: string; title?: string }) => (
  <Code title={title} text={text}>
    {paintJson(text)}
  </Code>
);

/** Plain preformatted text: layouts, formulas, file trees. */
export const Plain = ({ text, title }: { text: string; title?: string }) => <Code title={title} text={text} />;

/** Join nodes with a separator, for lists written inline. */
export function joined(items: ReactNode[], last = " and "): ReactNode {
  return items.map((item, index) => (
    <Fragment key={index}>
      {index > 0 && (index === items.length - 1 ? last : ", ")}
      {item}
    </Fragment>
  ));
}
