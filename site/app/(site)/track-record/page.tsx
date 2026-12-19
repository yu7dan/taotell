import type { Metadata } from "next";

import { Callout } from "@/components/callout";
import { Card } from "@/components/card";
import { EmptyState } from "@/components/empty-state";
import { Pill } from "@/components/pill";
import { Stat } from "@/components/stat";
import { Table } from "@/components/table";
import { Time } from "@/components/time";
import { TrackRecordTabs } from "@/components/track-record-tabs";
import { getScores, getStatus } from "@/lib/data";
import { count, fixed, humanDate, humanTime, shortHash } from "@/lib/format";
import { pageMetadata } from "@/lib/seo";

export const metadata: Metadata = pageMetadata({
  title: "Track record",
  description:
    "The public TaoTell scoreboard: mean Brier per scored question, cumulative score and the miner leaderboard, all recomputable from signed records.",
  path: "/track-record",
});

export default function TrackRecordPage() {
  const scores = getScores();
  const status = getStatus();
  const empty = scores.scored_questions === 0;
  const zeroScore = scores.settled_questions - scores.scored_questions;

  // The empty leaderboard names the same event the rest of the site names, so
  // the sentence stays true when a round date moves. A daily round is named as
  // a round, never as a wave.
  const next = status.next_event;
  const roundOpens = next?.opens_at
    ? next.kind_label === "daily"
      ? `the daily round opens ${humanTime(next.opens_at)}`
      : `${next.label ?? "Wave 1"} opens ${humanDate(next.opens_at)}`
    : `the first round opens ${scores.first_settlement ?? "soon"}`;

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
      <Time key="settled" value={row.at} />,
    ],
    numeric: [3, 4],
  }));

  const cumulativeRows = scores.cumulative.map((point) => ({
    key: point.question_id,
    cells: [
      count(point.index),
      <span className="mono" key="id">
        {point.question_id}
      </span>,
      fixed(point.mean_brier, 4),
      <Time key="settled" value={point.at} />,
    ],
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
    <div
      className="stack-lg"
      data-page="track-record"
      data-settled={scores.settled_questions}
      data-scored={scores.scored_questions}
      data-scores={scores.scores}
    >
      <section className="stack">
        <span className="eyebrow">Track record</span>
        <h1>Track record</h1>
        <p className="lede">
          One page, two records: the scoreboard for settled questions and the miner leaderboard.
          Both are computed from signed records anyone can recompute.
        </p>
      </section>

      <TrackRecordTabs
        questions={
          <div className="stack-lg">
            <Card tone="surface">
              <div className="grid grid-4">
                <Stat
                  label="Settled questions"
                  value={count(scores.settled_questions)}
                  detail={`first settlement ${scores.first_settlement ?? "TBD"}`}
                />
                <Stat
                  label="Scored questions"
                  value={count(scores.scored_questions)}
                  detail={
                    zeroScore > 0
                      ? `${zeroScore} settled with no forecasts`
                      : "settled questions with a score"
                  }
                />
                <Stat
                  label="Scored forecasts"
                  value={count(scores.scores)}
                  detail="one score per revealed forecast"
                />
                <Stat
                  label="Miners scored"
                  value={count(scores.leaderboard.length)}
                  detail={`ranked from ${scores.min_ranked_questions} finalized questions`}
                />
              </div>
            </Card>

            {empty ? (
              <EmptyState title="No scored questions yet">
                <p>
                  The first official settlement is due{" "}
                  {scores.first_settlement ?? "once a round closes"}. Until a resolution record is
                  final and the operator runs <code className="code--inline">taotell score</code>,
                  this page holds no numbers — an empty table here means exactly that, not a broken
                  one.
                </p>
                <p className="small">
                  {scores.settled_questions > 0
                    ? `${scores.settled_questions} settled question(s) had no forecasts, so they add no score rows. `
                    : ""}
                  A worked settlement does exist: the G1 evidence run, shown step by step on{" "}
                  <a href="/how-it-works#settlement-sample">how it works</a>.
                </p>
              </EmptyState>
            ) : zeroScore > 0 ? (
              <p className="small muted" data-zero-score={zeroScore}>
                {scores.settled_questions} questions are settled; {scores.scored_questions} have scored
                forecasts. {zeroScore} settled{" "}
                {zeroScore === 1 ? "question had" : "questions had"} no forecasts and therefore no
                score rows (settled, not scored).
              </p>
            ) : null}

            <Card title="Mean Brier per question" meta={`lower is better · ${scores.scored_questions} scored of ${scores.settled_questions} settled`}>
              {questionRows.length > 0 ? (
                <Table
                  className="table--scores"
                  caption="Mean Brier across the revealed, scored forecasts for each scored question."
                  head={["Question", "Category", "Outcome", "Scores", "Mean Brier", "Settled"]}
                  rows={questionRows}
                />
              ) : (
                <EmptyState title="No question has a score">
                  <p>Per-question rows appear with the first scored settlement.</p>
                </EmptyState>
              )}
            </Card>

            <Card title="Cumulative" meta="running mean Brier, one point per scored question">
              {cumulativeRows.length > 0 ? (
                <Table
                  className="table--cumulative"
                  head={["#", "Question", "Cumulative mean Brier", "Settled"]}
                  rows={cumulativeRows}
                />
              ) : (
                <EmptyState title="No points to plot">
                  <p>A cumulative line needs at least one scored question.</p>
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
                  <dd>Mean Brier over that scored question&apos;s scored forecasts.</dd>
                  <dt>Cumulative</dt>
                  <dd>Running mean across scored questions, oldest first.</dd>
                  <dt>Weights</dt>
                  <dd>
                    Time-decayed Brier skill; eligible from {scores.min_ranked_questions}{" "}
                    finalized questions and strictly above the 7500 bp 50/50 floor. Raw weight =
                    (decayed score − 7500 bp) × linear stake (10,000 TAO effective cap),
                    exact-vector clones share a cluster cap, and unallocated weight burns to UID 0.
                  </dd>
                </dl>
              </Card>

              <Card title="Check a number">
                <p>
                  The store is append-only and every record carries a hash, so a score can be
                  recomputed rather than trusted.
                </p>
                <code className="code--inline mono">{status.verify.record_store}</code>
                <p className="small muted">
                  Attack results are simulated unless a line says otherwise; collusion is a minimal
                  exact-vector clone-cluster cap, and statistical near-clone detection is disclosed
                  as unimplemented.
                </p>
                <Callout tone="plain">
                  <p>
                    Testnet results, no monetary value. Weights are relative and emissions are not
                    money.
                  </p>
                </Callout>
              </Card>
            </div>
          </div>
        }
        miners={
          <div className="stack-lg">
            <Card
              title="Miner leaderboard"
              meta={`min ${scores.min_ranked_questions} finalized questions to rank`}
            >
              <Table
                className="table--miners"
                caption="Ranked by mean score; an unranked row has too few scored questions to count."
                head={["Hotkey", "Scored", "Mean Brier", "Mean score", "Ranked"]}
                rows={leaderRows}
                emptyRow={
                  <div className="miners-empty" data-miners="0">
                    <p className="miners-empty__title">
                      No miners registered yet. {roundOpens}.
                    </p>
                    <p>
                      The table keeps its columns so the first row lands in the same place it will
                      always land. A row appears when a miner has a revealed forecast on a scored
                      question; {scores.min_ranked_questions} finalized questions are needed before
                      a row is ranked.
                    </p>
                    <p className="small muted">
                      Bootstrap miners are disclosed as bootstrap, not presented as an external
                      cohort.
                    </p>
                  </div>
                }
              />
            </Card>

            <Card title="How a row is earned" meta="one score per revealed forecast">
              <dl className="deflist">
                <dt>Register</dt>
                <dd>
                  A hotkey registers on the testnet subnet, then commits a forecast before the
                  window closes.
                </dd>
                <dt>Reveal</dt>
                <dd>
                  After close, the miner reveals the payload. The hash must match what was
                  committed.
                </dd>
                <dt>Score</dt>
                <dd>
                  Each revealed forecast gets one Brier score against the finalized outcome; a
                  miner&apos;s mean is the average of those scores.
                </dd>
                <dt>Rank</dt>
                <dd>
                  Ranked from {scores.min_ranked_questions} finalized questions. Until then the row
                  still shows, marked <span className="mono">needs {scores.min_ranked_questions}</span>,
                  so a small sample is never mistaken for a result.
                </dd>
              </dl>
              <p className="small muted">
                Weights are relative and emissions are not money. Nothing on this page is bought,
                sold or staked through the site.
              </p>
            </Card>
          </div>
        }
      />
    </div>
  );
}
