import type { Metadata } from "next";

import { Callout } from "@/components/callout";
import { Card } from "@/components/card";
import { EmptyState } from "@/components/empty-state";
import { Pill } from "@/components/pill";
import { Stat } from "@/components/stat";
import { Table } from "@/components/table";
import { getScores, getStatus } from "@/lib/data";
import { count, fixed, shortHash, stamp } from "@/lib/format";
import { pageMetadata } from "@/lib/seo";

export const metadata: Metadata = pageMetadata({
  title: "Track record",
  description:
    "The public TaoTell scoreboard: mean Brier per settled question, cumulative score and the miner leaderboard, all recomputable from signed records.",
  path: "/track-record",
});

export default function TrackRecordPage() {
  const scores = getScores();
  const status = getStatus();
  const empty = scores.settled_questions === 0;

  const questionRows = scores.per_question.map((row) => ({
    key: row.id,
    cells: [
      <span className="table__title" key="q">
        {row.title}
        <span className="table__sub mono">{row.id}</span>
      </span>,
      row.category_label,
      row.outcome === 1 ? "YES" : "NO",
      count(row.n),
      fixed(row.mean_brier, 4),
      stamp(row.at),
    ],
    numeric: [3, 4],
  }));

  const cumulativeRows = scores.cumulative.map((point) => ({
    key: point.question_id,
    cells: [count(point.index), <span className="mono" key="id">{point.question_id}</span>, fixed(point.mean_brier, 4), stamp(point.at)],
    numeric: [0, 2],
  }));

  const leaderRows = scores.leaderboard.map((row) => ({
    key: row.miner_hotkey,
    cells: [
      <span className="mono" key="h">
        {shortHash(row.miner_hotkey, 8, 6)}
      </span>,
      count(row.n),
      fixed(row.mean_brier, 4),
      fixed(row.mean_score, 4),
      <Pill key="ranked" tone={row.ranked ? "accent" : "quiet"}>
        {row.ranked ? "ranked" : `needs ${scores.min_ranked_questions}`}
      </Pill>,
    ],
    numeric: [1, 2, 3],
  }));

  return (
    <div className="stack-lg" data-page="track-record" data-settled={scores.settled_questions} data-scores={scores.scores}>
      <section className="stack">
        <span className="eyebrow">Track record</span>
        <h1>Track record</h1>
        <p className="lede">
          The public scoreboard: mean Brier per settled question, the cumulative record and the
          miner leaderboard, all computed from signed records anyone can recompute.
        </p>
      </section>

      <Card tone="surface">
        <div className="grid grid-4">
          <Stat label="Settled questions" value={count(scores.settled_questions)} detail={`first settlement ${scores.first_settlement ?? "TBD"}`} />
          <Stat label="Scored forecasts" value={count(scores.scores)} detail="one score per revealed forecast" />
          <Stat label="Miners scored" value={count(scores.leaderboard.length)} detail={`ranked from ${scores.min_ranked_questions} finalized questions`} />
          <Stat label="Build" value={stamp(scores.generated_at)} detail={`newest record ${scores.updated_at ?? "none"}`} />
        </div>
      </Card>

      {empty ? (
        <EmptyState title="No settled questions yet">
          <p>
            The first official settlement is due {scores.first_settlement ?? "once a wave closes"}.
            Until a resolution record is final and the operator runs{" "}
            <code className="code--inline">taotell score</code>, this page holds no numbers — an
            empty leaderboard here means exactly that, not a broken table.
          </p>
          <p className="small">
            A worked settlement does exist: the G1 evidence run, shown step by step on{" "}
            <a href="/how-it-works#settlement-sample">how it works</a>.
          </p>
        </EmptyState>
      ) : null}

      <Card title="Mean Brier per question" meta="lower is better">
        {questionRows.length > 0 ? (
          <Table
            caption="Mean Brier across the revealed, scored forecasts for each settled question."
            head={["Question", "Category", "Outcome", "Scores", "Mean Brier", "Settled"]}
            rows={questionRows}
          />
        ) : (
          <EmptyState title="No question has a score">
            <p>Per-question rows appear with the first finalized resolution.</p>
          </EmptyState>
        )}
      </Card>

      <Card title="Cumulative" meta="running mean Brier, one point per settled question">
        {cumulativeRows.length > 0 ? (
          <Table head={["#", "Question", "Cumulative mean Brier", "Settled"]} rows={cumulativeRows} />
        ) : (
          <EmptyState title="No points to plot">
            <p>A cumulative line needs at least one settled question.</p>
          </EmptyState>
        )}
      </Card>

      <Card title="Miner leaderboard" meta={`min ${scores.min_ranked_questions} finalized questions to rank`}>
        {leaderRows.length > 0 ? (
          <Table
            caption="Ranked by mean score; an unranked row has too few settled questions to count."
            head={["Hotkey", "Scored", "Mean Brier", "Mean score", "Ranked"]}
            rows={leaderRows}
          />
        ) : (
          <EmptyState title="No miner has a scored forecast">
            <p>
              A leaderboard row appears when a miner has a revealed forecast on a settled question.
              Bootstrap miners are disclosed as bootstrap, not presented as an external cohort.
            </p>
          </EmptyState>
        )}
      </Card>

      <div className="grid grid-2">
        <Card title="How the arithmetic works">
          <dl className="deflist">
            <dt>Brier</dt>
            <dd>(probability − outcome)², with outcome 1 for YES and 0 for NO. Lower is better.</dd>
            <dt>Question score</dt>
            <dd>1 − Brier, in basis points (9600 bp = 0.96).</dd>
            <dt>Per question</dt>
            <dd>Mean Brier over that question&apos;s scored forecasts.</dd>
            <dt>Cumulative</dt>
            <dd>Running mean across settled questions, oldest first.</dd>
            <dt>Weights</dt>
            <dd>
              Stake-weighted, time-decayed score; eligible from {scores.min_ranked_questions}{" "}
              finalized questions. Raw weight = (decayed score − 5000 bp) × √stake, capped at 2000
              bp per coldkey.
            </dd>
          </dl>
        </Card>

        <Card title="Check a number">
          <p>
            The store is append-only and every record carries a hash, so a score can be recomputed
            rather than trusted.
          </p>
          <code className="code--inline mono">{status.verify.record_store}</code>
          <p className="small muted">
            Attack results are simulated unless a line says otherwise; collusion is not
            implemented in v1 and is published as a gap.
          </p>
          <Callout tone="plain">
            <p>
              Testnet results, no monetary value. Weights are relative and emissions are not money.
            </p>
          </Callout>
        </Card>
      </div>
    </div>
  );
}
