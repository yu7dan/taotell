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

type Filter = { key: string; label: string; count: number };

/** Chips are group names, not statuses: one `Daily` chip covers every daily
 * day, however many days the exporter listed, and a daily group is never
 * offered as a wave. */
function filtersFor(groups: BoardGroup[], total: number): Filter[] {
  const tournament = groups.filter((group) => group.kind !== "daily");
  const daily = groups.filter((group) => group.kind === "daily");
  const filters: Filter[] = [{ key: ALL, label: "All", count: total }];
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
  const [filter, setFilter] = useState<string>(ALL);

  const visible = groups
    .map((group) => ({
      ...group,
      questions: group.questions.filter((row) => matches(group, row, filter)),
    }))
    .filter((group) => group.questions.length > 0);
  const visibleCount = visible.reduce((sum, group) => sum + group.questions.length, 0);
  const active = filters.find((option) => option.key === filter) ?? filters[0];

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
        row.consensus === null ? "—" : row.consensus_pct,
        row.closes_at_short ?? "—",
        count(row.forecasts_total),
      ],
      numeric: [4],
    }));
    return (
      <section className="stack" key={group.label} data-round={group.label} data-kind={group.kind}>
        <div className="split">
          <h2>{group.label}</h2>
          <span className="small muted">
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
          <p className="small muted">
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

  return (
    <div className="stack-lg" data-board data-questions={total} data-visible={visibleCount}>
      <div className="filter" role="group" aria-label="Filter questions by round">
        {filters.map((option) => {
          return (
            <button
              key={option.key}
              type="button"
              aria-pressed={filter === option.key}
              onClick={() => setFilter(option.key)}
              data-filter={option.key}
            >
              {option.label} <span className="filter__count">{count(option.count)}</span>
            </button>
          );
        })}
      </div>

      {visible.length === 0 ? (
        <EmptyState title={`No questions in ${active.label}`}>
          <p>
            The record store has {plural(total, "question")}, and none of them is in this round
            right now. Switch the filter back to All to see every round.
          </p>
        </EmptyState>
      ) : (
        renderBlocks()
      )}
    </div>
  );
}
