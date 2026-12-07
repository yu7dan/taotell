import { createHash } from "node:crypto";

import type { Metadata } from "next";

import { HomeLedger, type LedgerField } from "@/components/home-ledger";
import { getQuestion, getQuestions, getStatus } from "@/lib/data";
import { count, humanTime, plural, stamp } from "@/lib/format";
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
 * fields an exchange-candle threshold question carries (the shape this page
 * renders). Anything else falls back to the exported prose rules. */
type ExchangeSource = {
  kind?: string;
  exchange?: string;
  pair?: string;
  interval?: string;
  field?: string;
  candle_open?: string;
};

type ThresholdRule = {
  kind?: string;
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

function exchangeName(id: string | null | undefined): string {
  if (!id) return "—";
  return EXCHANGES[id] ?? id.charAt(0).toUpperCase() + id.slice(1);
}

function pairName(pair: string | null | undefined): string {
  return pair ? pair.replace("_", "/") : "—";
}

/** `4500000000000` price_e8 -> `45,000.00`. Other units keep their raw value. */
function thresholdNumber(value: number | null | undefined, unit: string | null | undefined): string {
  if (value === null || value === undefined) return "—";
  if (unit === "price_e8") {
    return (value / 1e8).toLocaleString("en-US", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    });
  }
  return value.toLocaleString("en-US");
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

/** The candle window, in the prototype card's `2026-12-24 00:00–23:59 UTC` shape. */
function candleWindow(open: string | null | undefined, interval: string | null | undefined): string {
  if (!open) return "—";
  const day = open.slice(0, 10);
  if (!interval || interval === "1d") return `${day} 00:00–23:59 UTC`;
  return `${stamp(open)} · ${INTERVALS[interval] ?? interval}`;
}

/** The four frozen lines, in the short form the record card has room for.
 * Structured fields are preferred; the exporter's prose rules are the fallback
 * (backticks stripped) so a question of another shape still renders. */
function recordFields(row: QuestionRow, detail: QuestionDetail): LedgerField[] {
  const { question, network } = detail;
  const source = question.resolution_source as ExchangeSource;
  const rule = question.resolution_rule as ThresholdRule;
  const fallback = new Map(detail.rules.map((item) => [item.label, item.value.replaceAll("`", "")]));

  const sourceText =
    source.kind === "exchange"
      ? `${exchangeName(source.exchange)} · ${pairName(source.pair)} · ${
          INTERVALS[source.interval ?? ""] ?? source.interval ?? "—"
        } closed candle`
      : network.label;

  const quote = pairName(source.pair).split("/")[1];
  const thresholdText =
    rule.kind === "threshold" && rule.threshold !== null && rule.threshold !== undefined
      ? `close ${operatorLabel(rule.op)} ${thresholdNumber(rule.threshold, rule.unit)}${
          rule.unit === "price_e8" && quote ? ` ${quote}` : ""
        }`
      : (fallback.get("Rule") ?? "—");

  const windowText =
    source.kind === "exchange"
      ? candleWindow(source.candle_open, source.interval)
      : `closes ${stamp(question.closes_at)}`;

  return [
    { label: "Question", value: row.title },
    { label: "Source", value: sourceText },
    { label: "Threshold", value: thresholdText },
    { label: "Window", value: windowText },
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
  const first = waveRows[0] ?? rows[0];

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

  const event = status.next_event;
  const next = event?.kind === "upcoming" && event.opens_at
    ? `Pre-open · ${event.label ?? "Next wave"} opens ${humanTime(event.opens_at)} · ${plural(
        event.questions,
        "question",
      )}`
    : (event?.text ?? "No wave is scheduled");

  return (
    <HomeLedger
      record={{
        number,
        wave: wave?.label ?? "Wave 1",
        title: first.title,
        statusLabel: first.status_label,
        href: `/questions/${first.id}`,
        closes: stamp(first.closes_at),
        fields,
        hash,
        forecasts: count(first.forecasts_total),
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
