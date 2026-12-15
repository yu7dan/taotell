import type { Metadata } from "next";

import { BoardFilter, type BoardGroup } from "@/components/board-filter";
import { NextEventCallout } from "@/components/next-event";
import { Stat } from "@/components/stat";
import { getHealth, getQuestions, getStatus } from "@/lib/data";
import { count, plural } from "@/lib/format";
import { pageMetadata } from "@/lib/seo";

export const metadata: Metadata = pageMetadata({
  title: "Question board",
  description:
    "Every TaoTell question grouped by round, with its status, close time and consensus once forecasts are revealed.",
  path: "/board",
});

export default function BoardPage() {
  const payload = getQuestions();
  const status = getStatus();
  // The four headline numbers come from the frozen `/health` envelope: the
  // export states the size of the whole store there, so the cards cannot drift
  // from the data the API serves.
  const health = getHealth().data;
  const rows = payload.questions;

  // Groups come from the exporter, which knows the series: tournament waves key
  // on the opening instant, daily rounds on the UTC opening date. The page
  // filters the rows with the same rule, so a daily round never joins a wave.
  const minute = (value: string | null | undefined) => (value ? value.slice(0, 16) : null);
  const day = (value: string | null | undefined) => (value ? value.slice(0, 10) : null);
  const groups: BoardGroup[] = payload.waves.map((wave) => ({
    kind: wave.kind,
    label: wave.label,
    opens_at: wave.opens_at,
    settles: wave.settles,
    questions: rows.filter((row) =>
      wave.kind === "daily"
        ? row.series === "daily" && day(row.opens_at) === day(wave.opens_at)
        : row.series !== "daily" && minute(row.opens_at) === minute(wave.opens_at),
    ),
  }));
  const grouped = new Set(groups.flatMap((group) => group.questions.map((row) => row.id)));
  const ungrouped = rows.filter((row) => !grouped.has(row.id));
  if (ungrouped.length > 0) {
    groups.push({
      kind: "tournament",
      label: "Unscheduled",
      opens_at: null,
      settles: null,
      unscheduled: true,
      questions: ungrouped,
    });
  }

  const dailyRounds = payload.waves.filter((wave) => wave.kind === "daily").length;

  return (
    <div className="lum-page" data-page="board">
      <section className="lum-head">
        <span className="lum-eyebrow">Board</span>
        <h1>Question board</h1>
        <p className="lum-lede">
          Every TaoTell question in one place, grouped by round: each row is a frozen question
          with its rules, its close time and its consensus once forecasts are revealed.
        </p>
        <NextEventCallout event={payload.next_event} />
      </section>

      <section className="lum-stats" aria-label="Record store">
        <Stat
          label="Questions"
          value={count(health.questions)}
          detail={`two waves · ${plural(dailyRounds, "daily round")}`}
        />
        <Stat
          label="Miners"
          value={count(health.miners)}
          detail="forecasting in the record store"
        />
        <Stat
          label="Records"
          value={count(health.records)}
          detail="signed commits, reveals and scores"
        />
        <Stat
          label="Settled"
          value={count(health.settled)}
          detail={`${count(health.scored_questions)} scored questions · ${count(status.scoreboard.scores)} scored forecasts`}
        />
      </section>

      <BoardFilter groups={groups} total={rows.length} />

      <p className="lum-note">
        Status is computed at build time ({payload.generated_at}) from the question windows; a
        question that has not opened shows Scheduled, not Open. Newest record in the store:{" "}
        {payload.updated_at ?? "none"}.
      </p>
    </div>
  );
}
