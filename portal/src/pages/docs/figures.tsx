import { useEffect, useState, type KeyboardEvent, type ReactNode } from "react";

import type { EpochPoint, Summary } from "../../lib/data";
import { FAMILIES } from "../../lib/format";
import { tip } from "../../ui/feedback";
import { Icon } from "../../ui/icons";
import { Figure, RUNGS, Word, factoryOf, revealDelay, word, type Ctx } from "./kit";

/* The figures of the docs: the scrubbable round, the two track-record charts,
   and the data-flow diagram. Inline SVG, no chart library. */

const two = (value: number) => String(value).padStart(2, "0");
/** Minutes after the open as "1:00"; seconds are shown only when there are any. */
function offset(seconds: number): string {
  const minutes = Math.ceil(seconds / 60);
  return `${Math.floor(minutes / 60)}:${two(minutes % 60)}`;
}

interface Station {
  time: string;
  name: string;
  what: ReactNode;
  where: ReactNode;
  check: ReactNode;
}

function stations(ctx: Ctx): Station[] {
  const { schedule, netuid } = ctx.live ?? ctx.summary;
  const factory = factoryOf(ctx);
  const commit = schedule.commit_window_minutes * 60;
  const reveal = commit + revealDelay(ctx);
  const latest = (ctx.live ?? ctx.summary).rounds.at(-1);
  const questions = latest?.questions ?? factory.subnets * factory.families.length * RUNGS.length;
  const horizons = schedule.horizons_hours.map((hours) => `T + ${(commit / 3600 + hours).toString()} h`).join(" · ");
  const files = schedule.horizons_hours.map((hours, index) => (
    <span key={hours}>
      {index > 0 && ", "}
      <code>resolution-{two(hours)}h.json</code>
    </span>
  ));
  return [
    {
      time: "T + 0:00",
      name: "Open",
      what: `The validator pins one mainnet block and builds ${questions} questions from its state: ${factory.subnets} subnets, ${word(factory.families.length)} question families, ${word(RUNGS.length)} levels each.`,
      where: (
        <>
          <code>rounds/k/round.json</code> with the block number, its hash and every threshold.
        </>
      ),
      check: "Rebuild the questions from that block. They must match byte for byte.",
    },
    {
      time: `T + ${offset(commit)}`,
      name: "Seal",
      what: "Each miner timelocks one sheet of answers to a future drand round and commits it with its hotkey. One transaction per round.",
      where: (
        <>
          <code>Commitments.set_commitment</code> on testnet NetUID {netuid}.
        </>
      ),
      check: "Read the ciphertexts from chain state at the close block.",
    },
    {
      time: `T + ${offset(reveal)}`,
      name: "Unlock",
      what: "drand publishes one signature. Every sheet that was on chain at the close block opens at the same moment.",
      where: (
        <>
          <code>sealed.json</code> and <code>sheets.json</code>, with a reason for every rejection.
        </>
      ),
      check: "Decrypt the same bytes offline with the public beacon signature.",
    },
    {
      time: horizons,
      name: "Resolve",
      what: "The validator reads each metric at the resolution block and compares it with the level. Yes or no.",
      where: <>{files} with the block and the values read.</>,
      check: "Read the same storage item from any archive node.",
    },
    {
      time: `every ${schedule.period_hours} h`,
      name: "Score",
      what: "Gate, rank, walk, burn. Integer arithmetic over the files above produces the weight vector.",
      where: (
        <>
          <code>epochs/t.json</code>, then <code>set_weights</code>.
        </>
      ),
      check: (
        <>
          Run <code>taotell oracle recompute</code>, or the Verify tab.
        </>
      ),
    },
  ];
}

const AUTO_MS = 3600;

/** A round from question to weight: five stations, stepped by hand or on a timer. */
export function RoundFigure({ ctx }: { ctx: Ctx }) {
  const list = stations(ctx);
  const [at, setAt] = useState(0);
  const [auto, setAuto] = useState(() => typeof window !== "undefined" && !window.matchMedia?.("(prefers-reduced-motion: reduce)").matches);

  useEffect(() => {
    if (!auto) return;
    const timer = window.setInterval(() => setAt((value) => (value + 1) % list.length), AUTO_MS);
    return () => window.clearInterval(timer);
  }, [auto, list.length]);

  const pick = (index: number) => {
    setAt(index);
    setAuto(false);
  };
  const onKey = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key !== "ArrowRight" && event.key !== "ArrowLeft") return;
    event.preventDefault();
    const next = (at + (event.key === "ArrowRight" ? 1 : list.length - 1)) % list.length;
    pick(next);
    (event.currentTarget.children[next] as HTMLElement | undefined)?.focus();
  };
  const current = list[at];
  return (
    <Figure
      path="a round"
      name="from question to weight"
      action={
        <button type="button" className="btn btn-sm" aria-pressed={auto} onClick={() => setAuto((value) => !value)}>
          {auto ? "❙❙ " : <Icon name="play" />}
          Auto-step
        </button>
      }
      caption={`${Word(list.length)} stages, three files each can be checked against. Select a stage, or let it step.`}
    >
      <div className="fig-rail" role="group" aria-label="Stages of a round" onKeyDown={onKey}>
        {list.map((station, index) => (
          <button key={station.name} type="button" className={`fig-st${index === at ? " is-on" : ""}`} aria-pressed={index === at} onClick={() => pick(index)}>
            <span className="t">{station.time}</span>
            <span className="nm">{station.name}</span>
          </button>
        ))}
      </div>
      <div className="fig-body" aria-live="polite">
        <div>
          <span>What happens</span>
          <p>{current.what}</p>
        </div>
        <div>
          <span>Where it is recorded</span>
          <p>{current.where}</p>
        </div>
        <div>
          <span>How anyone checks it</span>
          <p>{current.check}</p>
        </div>
      </div>
    </Figure>
  );
}

/* --- track record ----------------------------------------------------------- */

const GRID = "var(--line)";
const SERIES = "var(--oracle)";

/** Forecast against observed frequency, one disc per bin, sized by how many questions fell in it. */
export function CalibrationChart({ bins }: { bins: Summary["calibration"] }) {
  const size = 430;
  const pad = 40;
  const x = (bp: number) => pad + (bp / 10000) * (size - pad - 12);
  const y = (bp: number) => size - pad - (bp / 10000) * (size - pad - 12);
  const points = bins.filter((bin) => bin.n > 0 && bin.mean_forecast_bp !== null && bin.observed_bp !== null) as (Summary["calibration"][number] & {
    mean_forecast_bp: number;
    observed_bp: number;
  })[];
  const most = Math.max(1, ...points.map((bin) => bin.n));
  return (
    <svg viewBox={`0 0 ${size} ${size}`} className="dchart dchart-square" role="img" aria-label="Calibration: forecast probability against observed frequency">
      {[0, 2500, 5000, 7500, 10000].map((mark) => (
        <g key={mark}>
          <line x1={x(mark)} x2={x(mark)} y1={y(0)} y2={y(10000)} stroke={GRID} />
          <line x1={x(0)} x2={x(10000)} y1={y(mark)} y2={y(mark)} stroke={GRID} />
          <text x={x(mark)} y={size - pad + 18} textAnchor="middle" fontSize="10" fill="var(--ink-3)">
            {mark / 100}
          </text>
          <text x={pad - 9} y={y(mark) + 3.5} textAnchor="end" fontSize="10" fill="var(--ink-3)">
            {mark / 100}
          </text>
        </g>
      ))}
      <line x1={x(0)} y1={y(0)} x2={x(10000)} y2={y(10000)} stroke="var(--ref)" strokeDasharray="4 5" />
      <text x={x(8300)} y={y(9000)} fontSize="10" fill="var(--ink-3)" textAnchor="end">
        perfect
      </text>
      <path d={points.map((bin, index) => `${index ? "L" : "M"}${x(bin.mean_forecast_bp)} ${y(bin.observed_bp)}`).join(" ")} fill="none" stroke={SERIES} strokeWidth="2" />
      {points.map((bin) => (
        <circle
          key={bin.from_bp}
          cx={x(bin.mean_forecast_bp)}
          cy={y(bin.observed_bp)}
          r={4 + 6 * Math.sqrt(bin.n / most)}
          fill={SERIES}
          fillOpacity=".9"
          stroke="var(--s1)"
          strokeWidth="2"
          data-tip={tip(`Forecasts between ${bin.from_bp / 100}% and ${bin.to_bp / 100}%`, [
            ["said, on average", `${(bin.mean_forecast_bp / 100).toFixed(1)}%`],
            ["happened", `${(bin.observed_bp / 100).toFixed(1)}%`],
            ["questions", bin.n.toLocaleString("en-US")],
          ])}
        />
      ))}
      <text x={(x(0) + x(10000)) / 2} y={size - 4} textAnchor="middle" fontSize="10.5" fill="#7e8895">
        the oracle said (%)
      </text>
      <text transform={`translate(11 ${(y(0) + y(10000)) / 2}) rotate(-90)`} textAnchor="middle" fontSize="10.5" fill="#7e8895">
        it happened (%)
      </text>
    </svg>
  );
}

/** Share of the reference's error the oracle removed at each epoch, against the full-payout line. */
export function HistoryChart({ history, target }: { history: EpochPoint[]; target: number }) {
  const width = 720;
  const height = 190;
  const top = Math.max(target * 1.2, ...history.map((epoch) => epoch.skill_bp * 1.1));
  const x = (index: number) => 34 + (history.length > 1 ? index / (history.length - 1) : 0) * (width - 42);
  const y = (bp: number) => 10 + (1 - bp / top) * (height - 34);
  const line = history.map((epoch, index) => `${index ? "L" : "M"}${x(index).toFixed(1)} ${y(epoch.skill_bp).toFixed(1)}`).join(" ");
  const last = history.length - 1;
  const step = history.length > 1 ? (width - 42) / (history.length - 1) : width - 42;
  return (
    <svg viewBox={`0 0 ${width} ${height}`} className="dchart" role="img" aria-label="Share of the reference's error removed by the oracle at each epoch">
      <defs>
        <linearGradient id="docs-history" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={SERIES} stopOpacity=".28" />
          <stop offset="1" stopColor={SERIES} stopOpacity="0" />
        </linearGradient>
      </defs>
      {[0, target / 2, target].map((mark) => (
        <g key={mark}>
          <line x1="34" x2={width - 8} y1={y(mark)} y2={y(mark)} stroke={mark === target ? "var(--ref)" : "var(--line)"} strokeDasharray={mark === target ? "4 5" : undefined} />
          <text x="26" y={y(mark) + 3.5} textAnchor="end" fontSize="10" fill="var(--ink-3)">
            {mark / 100}
          </text>
        </g>
      ))}
      <text x={width - 8} y={y(target) - 6} textAnchor="end" fontSize="10" fill="var(--ink-3)">
        full payout
      </text>
      <path d={`${line} L${x(last)} ${y(0)} L${x(0)} ${y(0)} Z`} fill="url(#docs-history)" />
      <path d={line} fill="none" stroke={SERIES} strokeWidth="2" strokeLinejoin="round" />
      <circle cx={x(last)} cy={y(history[last].skill_bp)} r="4.5" fill={SERIES} stroke="var(--s1)" strokeWidth="2" />
      <text x="34" y={height - 4} fontSize="10" fill="var(--ink-3)">
        {history[0].batch.slice(5, 10)}
      </text>
      <text x={width - 8} y={height - 4} textAnchor="end" fontSize="10" fill="var(--ink-3)">
        {history[last].batch.slice(5, 10)}
      </text>
      {history.map((epoch, index) => (
        <rect
          key={epoch.batch}
          x={x(index) - step / 2}
          y="0"
          width={step}
          height={height - 18}
          fill="transparent"
          data-tip={tip(`Epoch ${epoch.batch.slice(0, 16).replace("T", " ")} UTC`, [
            ["error removed", `${(epoch.skill_bp / 100).toFixed(2)}%`],
            ["burned", `${(epoch.burn_bp / 100).toFixed(1)}%`],
            ["batches in window", String(epoch.batches)],
            ["miners past the gate", String(epoch.eligible.length)],
          ])}
        />
      ))}
    </svg>
  );
}

/* --- architecture ----------------------------------------------------------- */

function Box({ x, y, w, h = 46, title, sub, accent }: { x: number; y: number; w: number; h?: number; title: string; sub?: string; accent?: boolean }) {
  return (
    <g>
      <rect x={x} y={y} width={w} height={h} rx="8" fill={accent ? "var(--accent-soft)" : "var(--s3)"} stroke={accent ? "var(--accent-line)" : "var(--line-2)"} />
      <text x={x + w / 2} y={y + (sub ? 19 : h / 2 + 4)} textAnchor="middle" fontSize="11" fill="var(--ink)">
        {title}
      </text>
      {sub && (
        <text x={x + w / 2} y={y + 34} textAnchor="middle" fontSize="9.5" fill="var(--ink-3)">
          {sub}
        </text>
      )}
    </g>
  );
}

const Arrow = ({ d }: { d: string }) => <path d={d} fill="none" stroke="var(--line-3)" strokeWidth="1.2" markerEnd="url(#docs-arrow)" />;

/** From the pinned block to the weight vector, and from the files to everything that reads them. */
export function FlowDiagram({ ctx }: { ctx: Ctx }) {
  const { netuid } = ctx.live ?? ctx.summary;
  const column = (index: number) => 10 + index * 142;
  const w = 132;
  const files = ["round.json", "sealed.json", "sheets.json", "resolution-*.json", "epochs/t.json"];
  const inputs: [string, string][] = [
    ["mainnet state", "at the open block"],
    [`testnet ${netuid} commitments`, "at the close block"],
    ["drand signature", "of the round"],
    ["mainnet state", "at a resolve block"],
  ];
  return (
    <div className="dfig-scroll">
      <svg viewBox="0 0 720 318" className="dchart dchart-wide" role="img" aria-label="Data flow: pinned chain reads become files, files become weights and the read model">
        <defs>
          <marker id="docs-arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto">
            <path d="M0 0 L8 4 L0 8 z" fill="var(--line-3)" />
          </marker>
        </defs>
        <text x="10" y="14" fontSize="9.5" fill="var(--ink-4)">
          PINNED PUBLIC INPUTS
        </text>
        {inputs.map(([title, sub], index) => (
          <g key={index}>
            <Box x={column(index)} y={24} w={w} title={title} sub={sub} accent />
            <Arrow d={`M${column(index) + w / 2} 70 V104`} />
          </g>
        ))}
        <text x="10" y="100" fontSize="9.5" fill="var(--ink-4)">
          VALIDATOR
        </text>
        {files.map((name, index) => (
          <Box key={name} x={column(index)} y={108} w={w} title={name} sub={["open", "close", "reveal", "resolve", "score"][index]} />
        ))}
        <Arrow d={`M${column(3) + w} 131 H${column(4) - 2}`} />
        <Arrow d={`M${column(4) + w / 2} 108 V72`} />
        <Box x={column(4)} y={24} w={w} title="set_weights" sub={`testnet ${netuid}`} />
        <path d={`M${column(0) + w / 2} 154 V174 H${column(4) + w / 2} V154`} fill="none" stroke="var(--line-3)" strokeWidth="1.2" />
        <Arrow d="M360 174 V204" />
        <text x="10" y="200" fontSize="9.5" fill="var(--ink-4)">
          PUBLISHED
        </text>
        <Box x={column(0)} y={208} w={274} title="evidence bundle" sub="every file above, canonical JSON" />
        <Box x={column(2)} y={208} w={274} title="read model" sub="summary · rounds · subnets · miners" />
        <Arrow d={`M${column(0) + 274} 231 H${column(2) - 2}`} />
        <Box x={column(4)} y={208} w={w} title="HTTP API · MCP" sub="stateless functions" />
        <Arrow d={`M${column(2) + 274} 231 H${column(4) - 2}`} />
        <Box x={column(0)} y={268} w={274} h={40} title="taotell oracle recompute · Verify tab" />
        <Arrow d={`M${column(0) + 137} 254 V266`} />
        <Box x={column(2)} y={268} w={274} h={40} title="the app, in your browser" />
        <Arrow d={`M${column(2) + 137} 254 V266`} />
        <Box x={column(4)} y={268} w={w} h={40} title="agents, scripts" />
        <Arrow d={`M${column(4) + w / 2} 254 V266`} />
      </svg>
    </div>
  );
}

/** Labels for the five families in the order the site lists them, for tables. */
export const familyName = (key: string): string => FAMILIES.find((family) => family.key === key)?.short ?? key;
