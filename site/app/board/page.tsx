import type { Metadata } from "next";

import { BoardFilter, type BoardGroup } from "@/components/board-filter";
import { Card } from "@/components/card";
import { NextEventCallout } from "@/components/next-event";
import { Stat } from "@/components/stat";
import { getQuestions, getStatus } from "@/lib/data";
import { count, plural } from "@/lib/format";
import { pageMetadata } from "@/lib/seo";

export const metadata: Metadata = pageMetadata({
  title: "Question board",
  description:
    "Every TaoTell question grouped by wave, with its status, close time and consensus once forecasts are revealed.",
  path: "/board",
});

export default function BoardPage() {
  const payload = getQuestions();
  const status = getStatus();
  const rows = payload.questions;

  // Wave grouping matches the exporter: the opening instant to the minute.
  const minute = (value: string | null | undefined) => (value ? value.slice(0, 16) : null);
  const groups: BoardGroup[] = payload.waves.map((wave) => ({
    label: wave.label,
    opens_at: wave.opens_at,
    settles: wave.settles,
    questions: rows.filter((row) => minute(row.opens_at) === minute(wave.opens_at)),
  }));
  const grouped = new Set(groups.flatMap((group) => group.questions.map((row) => row.id)));
  const ungrouped = rows.filter((row) => !grouped.has(row.id));
  if (ungrouped.length > 0) {
    groups.push({ label: "Unscheduled", opens_at: null, settles: null, questions: ungrouped });
  }

  const { counts } = payload;

  return (
    <div className="stack-lg" data-page="board">
      <section className="stack">
        <span className="eyebrow">Board</span>
        <h1>Question board</h1>
        <p className="lede">
          Every TaoTell question in one place, grouped by wave: each row is a frozen question with
          its rules, its close time and its consensus once forecasts are revealed.
        </p>
        <NextEventCallout event={payload.next_event} />
      </section>

      <Card tone="surface">
        <div className="grid grid-4">
          <Stat label="Questions" value={count(counts.questions)} detail="two waves" />
          <Stat
            label="Scheduled"
            value={count(counts.scheduled)}
            detail={`${count(counts.open)} open · ${count(counts.locked)} locked`}
          />
          <Stat
            label="Forecasts"
            value={count(counts.forecasts)}
            detail={`${plural(counts.miners, "miner")} in the record store`}
          />
          <Stat
            label="Settled"
            value={count(counts.settled)}
            detail={
              counts.settled === 0
                ? `first settlement ${payload.next_event?.settles ?? "TBD"}`
                : `${count(status.scoreboard.scores)} scored forecasts`
            }
          />
        </div>
      </Card>

      <BoardFilter groups={groups} total={rows.length} />

      <p className="small muted">
        Status is computed at build time ({payload.generated_at}) from the question windows; a
        question that has not opened shows Scheduled, not Open. Newest record in the store:{" "}
        {payload.updated_at ?? "none"}.
      </p>
    </div>
  );
}
