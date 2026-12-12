"use client";

import Link from "next/link";
import { useState, type ReactNode } from "react";

import { splitDailyRounds } from "@/lib/board-daily";
import { count, plural } from "@/lib/format";
import type { QuestionRow, Series } from "@/lib/types";
import { EmptyState } from "./empty-state";
import { Pill, statusTone } from "./pill";
import { Table, type TableRow } from "./table";
import { Day, Time } from "./time";

export type BoardGroup = {
  /** `tournament` groups are waves; `daily` groups are one opening date. */
  kind: Series;
  label: string;
  opens_at: string | null;
  settles: string | null;
  /** Rows with no matching group render under "Unscheduled", outside the chips. */
  unscheduled?: boolean;
  questions: QuestionRow[];
};

const ALL = "all";
const DAILY = "daily";

/** The lifecycle segment. `resolving` is a closed question awaiting finality,
 * so it sits with `locked`; `scheduled`, `awaiting` and `void` are none of the
 * three and show under All, which is where a reader meets them first. */
type StatusKey = "all" | "open" | "locked" | "resolved";

const STATUS_OPTIONS: { key: StatusKey; label: string }[] = [
  { key: "all", label: "All" },
  { key: "open", label: "Open" },
  { key: "locked", label: "Locked" },
  { key: "resolved", label: "Resolved" },
];

function matchesStatus(row: QuestionRow, status: StatusKey): boolean {
  if (status === "all") return true;
  if (status === "locked") return row.status === "locked" || row.status === "resolving";
  return row.status === status;
}

type Filter = { key: string; label: string; count: number };

/** Chips are group names, not statuses: one `Daily` chip covers every daily
 * day, however many days the exporter listed, and a daily group is never
 * offered as a wave. */
function filtersFor(groups: BoardGroup[], total: number): Filter[] {
  const tournament = groups.filter((group) => group.kind !== "daily");
  const daily = groups.filter((group) => group.kind === "daily");
  const filters: Filter[] = [{ key: ALL, label: "All rounds", count: total }];
  for (const group of tournament) {
    if (group.unscheduled) continue;
    filters.push({ key: group.label, label: group.label, count: group.questions.length });
  }
  if (daily.length > 0) {
    filters.push({
      key: DAILY,
      label: "Daily",
      count: daily.reduce((sum, group) => sum + group.questions.length, 0),
    });
  }
  return filters;
}

function matches(group: BoardGroup, row: QuestionRow, filter: string): boolean {
  if (filter === ALL) return true;
  if (filter === DAILY) return group.kind === "daily";
  return group.label === filter;
}

export function BoardFilter({ groups, total }: { groups: BoardGroup[]; total: number }) {
  const filters = filtersFor(groups, total);
  const [status, setStatus] = useState<StatusKey>("all");
  const [filter, setFilter] = useState<string>(ALL);

  const allRows = groups.flatMap((group) => group.questions);
  const statusCounts = STATUS_OPTIONS.reduce<Record<StatusKey, number>>(
    (sums, option) => {
      sums[option.key] =
        option.key === "all"
          ? allRows.length
          : allRows.filter((row) => matchesStatus(row, option.key)).length;
      return sums;
    },
    { all: 0, open: 0, locked: 0, resolved: 0 },
  );
  const scheduled = allRows.filter((row) => row.status === "scheduled").length;

  const visible = groups
    .map((group) => ({
      ...group,
      questions: group.questions.filter(
        (row) => matches(group, row, filter) && matchesStatus(row, status),
      ),
    }))
    .filter((group) => group.questions.length > 0);
  const visibleCount = visible.reduce((sum, group) => sum + group.questions.length, 0);
  const active = filters.find((option) => option.key === filter) ?? filters[0];
  const activeStatus = STATUS_OPTIONS.find((option) => option.key === status) ?? STATUS_OPTIONS[0];

  // Inline means not yet settled: every daily round with an unsettled question
  // renders in date order up to the cap, so today's and tomorrow's rounds are
  // visible without a disclosure. Settled history and the unsettled overflow
  // each get one summary row. The Daily filter is how a reader asks for the
  // full history, so it expands every daily round and drops the disclosures.
  const daily = visible.filter((group) => group.kind === "daily");
  const {
    inline: inlineDaily,
    earlier: earlierDaily,
    upcoming: upcomingDaily,
  } = splitDailyRounds(daily);
  const collapseDaily = filter === ALL && daily.length > 0;

  const roundSection = (group: BoardGroup) => {
    const rows: TableRow[] = group.questions.map((row) => ({
      key: row.id,
      cells: [
        <span className="table__title" key="title">
          <Link href={`/questions/${row.id}`}>{row.title}</Link>
          <span className="table__sub">
            {row.category_label} · <span className="mono">{row.id}</span> · {row.network.label}
          </span>
        </span>,
        <Pill key="status" tone={statusTone(row.status)}>
          {row.status_label}
        </Pill>,
        row.consensus === null ? (
          <span className="lum-dash" key="consensus">
            —
          </span>
        ) : (
          row.consensus_pct
        ),
        row.closes_at_short ?? "—",
        count(row.forecasts_total),
      ],
      numeric: [4],
    }));
    return (
      <section className="stack lum-round" key={group.label} data-round={group.label} data-kind={group.kind}>
        <div className="lum-round__head">
          <h2>{group.label}</h2>
          <span className="lum-round__meta">
            opens <Time value={group.opens_at} /> · settles <Day value={group.settles} /> ·{" "}
            {plural(group.questions.length, "question")}
          </span>
        </div>
        <Table
          className="table--board"
          caption={`${group.label}: ${plural(group.questions.length, "question")} shown`}
          head={["Question", "Status", "Consensus", "Closes (UTC)", "Forecasts"]}
          rows={rows}
          emptyNote="No question in this round matches the filter."
        />
        {group.questions.every((row) => row.forecasts_total === 0) ? (
          <p className="lum-round__note">
            No forecasts yet in this round: a pre-open question has nothing to show, and the
            board does not invent a consensus.
          </p>
        ) : null}
      </section>
    );
  };

  const disclosure = (key: string, label: string, rounds: BoardGroup[]) => {
    const questions = rounds.reduce((sum, group) => sum + group.questions.length, 0);
    return (
      <details className="board-history" key={key} data-daily-history={key}>
        <summary>
          <span className="board-history__label">{label}</span>
          <span className="board-history__sep" aria-hidden="true">
            ·
          </span>
          <span className="board-history__meta">
            {plural(rounds.length, "round")} · {plural(questions, "question")}
          </span>
        </summary>
        <div className="stack board-history__body">{rounds.map(roundSection)}</div>
      </details>
    );
  };

  const dailyBlock: ReactNode[] = [];
  if (collapseDaily) {
    if (earlierDaily.length > 0) {
      dailyBlock.push(disclosure("daily-earlier", "Earlier daily rounds", earlierDaily));
    }
    dailyBlock.push(...inlineDaily.map(roundSection));
    if (upcomingDaily.length > 0) {
      dailyBlock.push(disclosure("daily-upcoming", "Upcoming daily rounds", upcomingDaily));
    }
  }

  const renderBlocks = (): ReactNode[] => {
    if (!collapseDaily) return visible.map(roundSection);
    const blocks: ReactNode[] = [];
    let dailyPlaced = false;
    for (const group of visible) {
      if (group.kind === "daily") {
        if (!dailyPlaced) {
          blocks.push(...dailyBlock);
          dailyPlaced = true;
        }
        continue;
      }
      blocks.push(roundSection(group));
    }
    return blocks;
  };

  const emptyHint = () => {
    if (status === "all") {
      return `The record store has ${plural(total, "question")}, and none of them is in this round right now. Switch the round back to All rounds to see every group.`;
    }
    if (status === "open" && scheduled > 0) {
      return `The record store has ${plural(total, "question")}; none is taking commits right now, and ${plural(scheduled, "question")} has not opened yet. Scheduled questions show under All.`;
    }
    if (status === "open") {
      return `The record store has ${plural(total, "question")}, and no question is taking commits right now. Switch the segment back to All to see every question.`;
    }
    if (status === "locked" && scheduled > 0) {
      return `No question has closed and is waiting on settlement, and ${plural(scheduled, "question")} has not opened yet. Scheduled questions show under All.`;
    }
    return `The record store has ${plural(total, "question")}, and none of them is ${activeStatus.label.toLowerCase()} in ${active.label}. Switch the segment back to All to see every question.`;
  };

  return (
    <div className="lum-board" data-board data-questions={total} data-visible={visibleCount}>
      <div className="lum-filters">
        <div className="lum-seg" role="group" aria-label="Filter questions by status">
          {STATUS_OPTIONS.map((option) => (
            <button
              key={option.key}
              type="button"
              aria-pressed={status === option.key}
              onClick={() => setStatus(option.key)}
              data-status-filter={option.key}
            >
              {option.label}
              <span className="lum-seg__count">{count(statusCounts[option.key])}</span>
            </button>
          ))}
        </div>

        <div className="lum-chips" role="group" aria-label="Filter questions by round">
          {filters.map((option) => (
            <button
              key={option.key}
              type="button"
              aria-pressed={filter === option.key}
              onClick={() => setFilter(option.key)}
              data-filter={option.key}
            >
              {option.label} <span className="lum-chips__count">{count(option.count)}</span>
            </button>
          ))}
        </div>
      </div>

      {visible.length === 0 ? (
        <EmptyState
          title={
            status === "all"
              ? `No questions in ${active.label}`
              : `No ${activeStatus.label.toLowerCase()} questions in ${active.label}`
          }
        >
          <p>{emptyHint()}</p>
        </EmptyState>
      ) : (
        renderBlocks()
      )}
    </div>
  );
}
