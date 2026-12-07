"use client";

import Link from "next/link";
import { useState } from "react";

import { count, plural } from "@/lib/format";
import type { QuestionRow } from "@/lib/types";
import { EmptyState } from "./empty-state";
import { Pill, statusTone } from "./pill";
import { Table, type TableRow } from "./table";
import { Day, Time } from "./time";

export type BoardGroup = {
  label: string;
  opens_at: string | null;
  settles: string | null;
  questions: QuestionRow[];
};

const FILTERS = ["all", "scheduled", "open", "locked", "settled"] as const;
type Filter = (typeof FILTERS)[number];

const FILTER_LABELS: Record<Filter, string> = {
  all: "All",
  scheduled: "Scheduled",
  open: "Open",
  locked: "Locked",
  settled: "Settled",
};

function matches(row: QuestionRow, filter: Filter): boolean {
  if (filter === "all") return true;
  if (filter === "settled") return row.has_resolution || row.status === "resolved" || row.status === "void";
  return row.status === filter;
}

export function BoardFilter({ groups, total }: { groups: BoardGroup[]; total: number }) {
  const [filter, setFilter] = useState<Filter>("all");

  const visible = groups
    .map((group) => ({
      ...group,
      questions: group.questions.filter((row) => matches(row, filter)),
    }))
    .filter((group) => group.questions.length > 0);
  const visibleCount = visible.reduce((sum, group) => sum + group.questions.length, 0);

  return (
    <div className="stack-lg" data-board data-questions={total} data-visible={visibleCount}>
      <div className="filter" role="group" aria-label="Filter questions">
        {FILTERS.map((option) => {
          const n = groups
            .flatMap((group) => group.questions)
            .filter((row) => matches(row, option)).length;
          return (
            <button
              key={option}
              type="button"
              aria-pressed={filter === option}
              onClick={() => setFilter(option)}
              data-filter={option}
            >
              {FILTER_LABELS[option]} <span className="filter__count">{count(n)}</span>
            </button>
          );
        })}
      </div>

      {visible.length === 0 ? (
        <EmptyState title={`No questions are ${FILTER_LABELS[filter].toLowerCase()}`}>
          <p>
            The record store has {plural(total, "question")}, and none of them is in this state
            right now. Switch the filter back to All to see every wave.
          </p>
        </EmptyState>
      ) : (
        visible.map((group) => {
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
            <section className="stack" key={group.label} data-wave={group.label}>
              <div className="split">
                <h2>{group.label}</h2>
                <span className="small muted">
                  opens <Time value={group.opens_at} /> · settles{" "}
                  <Day value={group.settles} /> · {plural(group.questions.length, "question")}
                </span>
              </div>
              <Table
                className="table--board"
                caption={`${group.label}: ${plural(group.questions.length, "question")} shown`}
                head={["Question", "Status", "Consensus", "Closes (UTC)", "Forecasts"]}
                rows={rows}
                emptyNote="No question in this wave matches the filter."
              />
              {group.questions.every((row) => row.forecasts_total === 0) ? (
                <p className="small muted">
                  No forecasts yet in this wave: a pre-open question has nothing to show, and the
                  board does not invent a consensus.
                </p>
              ) : null}
            </section>
          );
        })
      )}
    </div>
  );
}
