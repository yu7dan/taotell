import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { Callout } from "@/components/callout";
import { Card } from "@/components/card";
import { Code } from "@/components/code";
import { EmptyState } from "@/components/empty-state";
import { Histogram } from "@/components/histogram";
import { Pill, statusTone } from "@/components/pill";
import { Stat } from "@/components/stat";
import { Table } from "@/components/table";
import { Day, Time } from "@/components/time";
import { Timeline } from "@/components/timeline";
import { getQuestion, getQuestionIds, getStatus } from "@/lib/data";
import { count, fixed, shortHash, stamp } from "@/lib/format";
import { pageMetadata } from "@/lib/seo";

type Params = { id: string };

export function generateStaticParams(): Params[] {
  return getQuestionIds().map((id) => ({ id }));
}

export async function generateMetadata({
  params,
}: {
  params: Promise<Params>;
}): Promise<Metadata> {
  const { id } = await params;
  const detail = getQuestion(id);
  return pageMetadata({
    title: detail.question.title,
    description: `Rules, window${detail.settlement ? ", settlement" : ""} and score inputs for TaoTell question ${id}.`,
    path: `/questions/${id}`,
  });
}

export default async function QuestionPage({ params }: { params: Promise<Params> }) {
  const { id } = await params;
  if (!getQuestionIds().includes(id)) {
    notFound();
  }
  const detail = getQuestion(id);
  const status = getStatus();
  const { question, network, settlement, consensus } = detail;

  const scoreRows = detail.scores.map((row) => ({
    key: row.miner_hotkey,
    cells: [
      <span className="mono" key="hotkey">
        {shortHash(row.miner_hotkey, 8, 6)}
      </span>,
      row.probability === null ? "—" : `${(row.probability * 100).toFixed(1)}%`,
      row.brier === null ? "—" : fixed(row.brier, 4),
      row.score === null ? "—" : fixed(row.score, 4),
    ],
    numeric: [1, 2, 3],
  }));

  return (
    <div className="stack-lg" data-page="question" data-question-id={detail.id}>
      <section className="stack">
        <div className="cluster">
          <Pill tone={statusTone(detail.status)}>{detail.status_label}</Pill>
          <Pill tone="quiet">{detail.category_label}</Pill>
          {detail.series === "daily" ? <Pill tone="quiet">Daily round</Pill> : null}
          <Pill tone="quiet">
            Settles <Day value={detail.settlement_date} />
          </Pill>
        </div>
        <h1>{question.title}</h1>
        <p className="lede">
          One frozen question: the rule that decides it, the window that bounds it, and every
          signed forecast and score once the record store has them.
        </p>
      </section>

      <div className="grid grid-2">
        <Card title="The four frozen lines" meta="set before the question opens">
          <dl className="deflist">
            {detail.rules.map((rule) => (
              <div key={rule.label} style={{ display: "contents" }}>
                <dt>{rule.label}</dt>
                <dd>{rule.value}</dd>
              </div>
            ))}
          </dl>
        </Card>

        <Card title="Window" meta={<>resolves <Time value={question.resolves_at} /></>}>
          <Timeline items={detail.timeline} />
        </Card>
      </div>

      <div className="grid grid-2">
        <Card title="Where the data comes from" meta={network.kind === "chain" ? "chain state" : "exchange candle"}>
          <dl className="deflist">
            <dt>Question data</dt>
            <dd>
              {network.label}
              <br />
              <span className="small muted">{network.source}</span>
            </dd>
            {network.kind === "exchange" ? (
              <>
                <dt>Signing domain (record domain)</dt>
                <dd>
                  {network.chain_id ? (
                    <span className="mono">chain_id {network.chain_id}</span>
                  ) : (
                    "none"
                  )}
                  <br />
                  <span className="small muted">
                    the network the signed commit and reveal records belong to — not where this
                    candle is read from
                  </span>
                </dd>
                <dt>Signing-domain genesis</dt>
                <dd>
                  {network.genesis_hash ? (
                    <span className="mono">{shortHash(network.genesis_hash, 14, 8)}</span>
                  ) : (
                    <span className="muted">not set for this domain</span>
                  )}
                  <br />
                  <span className="small muted">the signing network, not the data source</span>
                </dd>
              </>
            ) : (
              <>
                <dt>Chain</dt>
                <dd>
                  {network.chain_id ? (
                    <span className="mono">chain_id {network.chain_id}</span>
                  ) : (
                    "none"
                  )}
                </dd>
                <dt>Genesis hash</dt>
                <dd>
                  {network.genesis_hash ? (
                    <span className="mono">{shortHash(network.genesis_hash, 14, 8)}</span>
                  ) : (
                    <span className="muted">not a chain — an exchange candle resolves this question</span>
                  )}
                </dd>
              </>
            )}
            <dt>Scoring subnet</dt>
            <dd>
              {detail.scoring_chain.label} · NetUID {status.network.netuid ?? "—"} · genesis{" "}
              <span className="mono">{shortHash(detail.scoring_chain.genesis_hash, 14, 8)}</span>
            </dd>
          </dl>
          <p className="small muted">
            {network.kind === "exchange"
              ? "The signing domain names the network each signed record belongs to; the value itself comes from the exchange candle above. The scoring subnet only scores those records."
              : "A signed commit names the chain it is about; the subnet only scores it. The two networks above are never merged into one badge."}
          </p>
          {!network.signable && network.signable_note ? (
            <Callout tone="warn" title="Not signable under contract v2 yet">
              <p>{network.signable_note}</p>
            </Callout>
          ) : null}
        </Card>

        <Card title="Consensus" meta={`${count(detail.revealed_total)} revealed`}>
          <div className="cluster">
            <Stat label="Median" value={consensus.median === null ? "—" : `${(consensus.median * 100).toFixed(0)}%`} />
            <Stat label="Revealed" value={count(detail.revealed_total)} />
            <Stat label="Total commits" value={count(detail.forecasts_total)} />
          </div>
          <Histogram bins={detail.histogram} total={detail.revealed_total} />
          {detail.forecasts_total === 0 ? (
            <p className="small muted">
              No commits yet. A commit is a hash, so even after miners commit, the numbers stay
              hidden until the reveal window.
            </p>
          ) : null}
        </Card>
      </div>

      <Card
        title="Settlement"
        meta={settlement ? settlement.outcome_label : <>due <Day value={detail.settlement_date} /></>}
      >
        {settlement ? (
          <div className="stack">
            <div className="grid grid-4">
              <Stat label="Outcome" value={settlement.outcome_label} detail={`observed ${settlement.observed.raw ?? "—"}`} />
              <Stat label="Anchor block" value={count(settlement.anchor.block_number)} detail={shortHash(settlement.anchor.block_hash, 10, 6)} />
              <Stat label="Status" value={settlement.status ?? "—"} detail={settlement.finalized_at ? `final ${stamp(settlement.finalized_at)}` : `proposed ${stamp(settlement.proposed_at)}`} />
              <Stat label="Scores" value={count(settlement.n_scores)} detail={settlement.attestations ? `${settlement.attestations} attestation` : "no attestation"} />
            </div>
            <dl className="deflist">
              <dt>Snapshot</dt>
              <dd className="mono">{settlement.snapshot.sha256 ?? "—"}</dd>
              <dt>Anchor hash</dt>
              <dd className="mono">{settlement.anchor.block_hash ?? "—"}</dd>
            </dl>
          </div>
        ) : (
          <EmptyState title={<>No resolution record yet — due <Day value={detail.settlement_date} /></>}>
            <p>
              The operator publishes a pinned snapshot or a closed candle at the anchor, then a
              dispute window runs. Until the resolution is final, this page shows no outcome.
            </p>
          </EmptyState>
        )}
      </Card>

      <Card title="Scores" meta={settlement ? `${count(detail.scores.length)} scored` : "after settlement"}>
        {detail.scores.length > 0 ? (
          <Table
            caption="Brier = (probability − outcome)²; score = 1 − Brier. Outcome is 1 for YES, 0 for NO."
            head={["Miner hotkey", "Probability", "Brier", "Score"]}
            rows={scoreRows}
          />
        ) : settlement && (settlement.status === "finalized" || settlement.status === "settled") ? (
          <EmptyState title="No scored forecasts">
            <p>
              This question settled with no revealed forecasts, so no score rows exist. It counts as
              settled, not scored — no placeholder score is ever written.
            </p>
          </EmptyState>
        ) : (
          <EmptyState title="Nothing scored yet">
            <p>
              Scores appear after the settlement finalizes and the operator runs{" "}
              <code className="code--inline">uv run taotell score</code>. The record is append-only, so a
              score never changes silently.
            </p>
          </EmptyState>
        )}
      </Card>

      <Card title="Submit a forecast" meta="CLI, or the browser console">
        <p>{detail.miner_entry.note}</p>
        <Code
          label="Commit before the window closes"
          blocks={[detail.miner_entry.commit]}
        />
        <Code label="Reveal after the close, before the reveal deadline" blocks={[detail.miner_entry.reveal]} />
        <Code label="Check what the store has for your hotkey" blocks={[detail.miner_entry.status]} />
        <Callout tone="warn" title="Keep the receipt">
          <p>
            The commit prints a <span className="mono">submission_id</span> and a{" "}
            <span className="mono">nonce</span>. Without both, the reveal is impossible and the
            miner sits out the next-round cooldown. The browser console exports exactly that
            receipt, and the CLI path prints it today.
          </p>
        </Callout>
        <p className="small muted">
          Recompute every record for this store:{" "}
          <code className="code--inline">{status.verify.record_store}</code>
        </p>
        <p>
          <Link href="/docs/quickstart">Full quickstart: install, fund, register, commit</Link>{" "}
          · <Link href="/mine">sign in the browser instead</Link>
        </p>
      </Card>

      {detail.void_conditions.length > 0 ? (
        <Card title="Void conditions" meta="a question can resolve void, not just yes or no">
          <ul className="link-list">
            {detail.void_conditions.map((condition) => (
              <li key={condition}>{condition}</li>
            ))}
          </ul>
        </Card>
      ) : null}
    </div>
  );
}
