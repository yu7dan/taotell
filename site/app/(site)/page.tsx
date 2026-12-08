import { createHash } from "node:crypto";

import type { Metadata } from "next";

import { HomeLedger, type LedgerField } from "@/components/home-ledger";
import { getQuestion, getQuestions, getStatus } from "@/lib/data";
import { count, humanDate, plural, stamp } from "@/lib/format";
import { REPO_URL } from "@/lib/routes";
import { pageMetadata } from "@/lib/seo";
import type { QuestionDetail, QuestionRow } from "@/lib/types";

export const metadata: Metadata = pageMetadata({
  title: "A public forecast record for Bittensor",
  description:
    "TaoTell is a Bittensor subnet where miners forecast concrete, dated facts and every forecast is scored against a pinned block or a closed candle. Testnet NetUID 674, no funds.",
  path: "/",
});

/** The exporter keeps the question rule as a free-form record; these are the
 * fields this page reads. Everything shown on the card is derived from the
 * question's own source / rule / open / close / resolve values — the card has
 * no window of its own. */
type ExchangeSource = {
  kind?: string;
  exchange?: string;
  pair?: string;
  interval?: string;
  candle_open?: string;
};

type ChainSource = {
  kind?: string;
  chain_id?: string;
  pallet?: string;
  item?: string;
  netuid?: number;
};

type ResolutionRule = {
  kind?: string;
  name?: string;
  op?: string;
  threshold?: number;
  unit?: string;
};

/** Exchange ids as the prototype's card spelled them; unknown ids stay as-is. */
const EXCHANGES: Record<string, string> = {
  binance: "Binance",
  bybit: "Bybit",
  coinbase: "Coinbase",
  gateio: "Gate.io",
  kraken: "Kraken",
  okx: "OKX",
};

const INTERVALS: Record<string, string> = { "1d": "1D", "1h": "1H", "4h": "4H", "1w": "1W" };

/** How a rule's threshold is counted, by the unit the exporter stores it in. */
const UNITS: Record<string, { divisor: number; digits: number; suffix: string }> = {
  rao: { divisor: 1e9, digits: 2, suffix: " TAO" },
  price_e8: { divisor: 1e8, digits: 2, suffix: "" },
  bp: { divisor: 100, digits: 2, suffix: "%" },
  uids: { divisor: 1, digits: 0, suffix: "" },
};

/** The thing a formula measures, in the words the card has room for. */
const SUBJECTS: Record<string, string> = {
  emission_sum_rao: "emission sum",
  emission_top1_share_bp: "top-1 emission share",
  incentive_top1_share_bp: "top-1 incentive share",
  validator_permit_true_count: "validators",
};

const ITEMS: Record<string, string> = {
  SubnetworkN: "registered UIDs",
  ValidatorPermit: "validators",
  Emission: "emission",
  Incentive: "incentive",
};

function exchangeName(id: string | null | undefined): string {
  if (!id) return "—";
  return EXCHANGES[id] ?? id.charAt(0).toUpperCase() + id.slice(1);
}

function pairName(pair: string | null | undefined): string {
  return pair ? pair.replace("_", "/") : "—";
}

function operatorLabel(op: string | null | undefined): string {
  switch (op) {
    case ">=":
      return "≥";
    case "<=":
      return "≤";
    case ">":
      return ">";
    case "<":
      return "<";
    default:
      return op ?? "—";
  }
}

/** `2026-12-23T12:00:00Z` -> `2026-12-23 12:00` (one instant, no zone). */
function instant(value: string | null | undefined): string {
  if (!value) return "—";
  return value.slice(0, 16).replace("T", " ");
}

/** The forecast window, from the question's own open and close instants. */
function windowSpan(opens: string | null | undefined, closes: string | null | undefined): string {
  return `${instant(opens)} → ${instant(closes)} UTC`;
}

/** The rule line: subject, operator, threshold — with the unit it is stored in
 * turned into the unit the question talks about (rao→TAO, bp→%, e8→USDT). */
function thresholdLine(
  rule: ResolutionRule,
  source: ChainSource | ExchangeSource,
): string {
  if (rule.threshold === null || rule.threshold === undefined) return "—";
  const unit = UNITS[rule.unit ?? ""];
  const digits = unit?.digits ?? 2;
  const value = (rule.threshold / (unit?.divisor ?? 1)).toLocaleString("en-US", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
  const suffix = unit?.suffix ?? (rule.unit ? ` ${rule.unit}` : "");

  if (source.kind === "exchange") {
    const quote = pairName((source as ExchangeSource).pair).split("/")[1];
    return `close ${operatorLabel(rule.op)} ${value}${quote ? ` ${quote}` : ""}`;
  }
  const subject =
    SUBJECTS[rule.name ?? ""] ??
    ITEMS[(source as ChainSource).item ?? ""] ??
    "value";
  return `${subject} ${operatorLabel(rule.op)} ${value}${suffix}`;
}

/** The question as a sentence: the exported title ends with the resolve instant
 * (`… at 2026-12-24T00:00:00Z?`). The card shows that instant in its own two
 * rows (window, resolves), so the raw ISO string is lifted out of the sentence
 * instead of being repeated — and never re-formatted by hand. */
function displayTitle(title: string): string {
  return title.replace(/\s+(?:at|on|by)\s+\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z(?=\?)/, "");
}

/** The four lines of the record, in the short form the cards have room for. */
function recordFields(row: QuestionRow, detail: QuestionDetail): LedgerField[] {
  const { question, network } = detail;
  const source = question.resolution_source as ChainSource | ExchangeSource;
  const rule = question.resolution_rule as ResolutionRule;

  const sourceText =
    source.kind === "exchange"
      ? [
          exchangeName((source as ExchangeSource).exchange),
          pairName((source as ExchangeSource).pair),
          INTERVALS[(source as ExchangeSource).interval ?? ""] ??
            (source as ExchangeSource).interval,
        ]
          .filter(Boolean)
          .join(" · ")
      : network.source;

  return [
    { label: "Question", value: displayTitle(row.title) },
    { label: "Source", value: sourceText },
    { label: "Threshold", value: thresholdLine(rule, source) },
    { label: "Window", value: windowSpan(question.opens_at, question.closes_at) },
  ];
}

export default function HomePage() {
  const payload = getQuestions();
  const status = getStatus();
  const rows = payload.questions;

  // Wave grouping matches the exporter and the board: the opening instant to the minute.
  const minute = (value: string | null | undefined) => (value ? value.slice(0, 16) : null);
  const wave = payload.waves[0];
  const waveRows = wave
    ? rows.filter((row) => minute(row.opens_at) === minute(wave.opens_at))
    : rows;
  // The hero card is a curated pick, not "whatever is first": a Wave 1 chain
  // question whose own open/close/resolve instants tell one story (the earlier
  // exchange question's title named its candle open, which read as a window
  // that contradicted its close). Falls back to the first chain question, then
  // to the first row, so a store without this id still renders.
  const first =
    waveRows.find((row) => row.id === "sn22-emission-295-20261224") ??
    waveRows.find((row) => row.network.kind === "chain") ??
    waveRows[0] ??
    rows[0];

  if (!first) {
    // The exporter guarantees questions; failing loudly beats shipping an empty hero.
    throw new Error("questions.json has no question to show on the home page");
  }

  const detail = getQuestion(first.id);
  const fields = recordFields(first, detail);
  const index = waveRows.findIndex((row) => row.id === first.id);
  const number = String((index >= 0 ? index : rows.indexOf(first)) + 1).padStart(4, "0");

  // The hash the commit scene types out: sha-256 of exactly the payload on screen,
  // so the revealed front face and the committed hash are the same value.
  const payloadText = JSON.stringify({
    id: detail.id,
    title: detail.question.title,
    opens_at: detail.question.opens_at,
    closes_at: detail.question.closes_at,
    resolution_source: detail.question.resolution_source,
    resolution_rule: detail.question.resolution_rule,
  });
  const hash = createHash("sha256").update(payloadText).digest("hex");
  // The commit scene counts the payload's size on the same mechanical counter
  // as the other numbers: the bytes the hash is taken over, not a guess.
  const payloadBytes = Buffer.byteLength(payloadText, "utf8");

  const event = status.next_event;
  // One short line on the first screen (the top bar keeps only status + links).
  const next =
    event?.kind === "upcoming" && event.opens_at
      ? `Pre-open · ${event.label ?? "Next wave"} opens ${humanDate(event.opens_at)} · ${plural(
          event.questions,
          "question",
        )}`
      : (event?.text ?? "No wave is scheduled");

  return (
    <HomeLedger
      record={{
        number,
        wave: wave?.label ?? "Wave 1",
        title: displayTitle(first.title),
        statusLabel: first.status_label,
        href: `/questions/${first.id}`,
        closes: stamp(first.closes_at),
        resolves: stamp(detail.question.resolves_at),
        fields,
        hash,
        payloadBytes,
      }}
      stats={{
        questions: count(status.counts.questions),
        settled: count(status.counts.settled),
        netuid: String(status.network.netuid ?? "—"),
      }}
      next={next}
      buildStamp={status.generated_at}
      repoUrl={REPO_URL}
    />
  );
}
