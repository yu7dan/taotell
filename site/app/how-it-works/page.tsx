import type { Metadata } from "next";
import Link from "next/link";

import { Callout } from "@/components/callout";
import { Card } from "@/components/card";
import { Code } from "@/components/code";
import { EmptyState } from "@/components/empty-state";
import { Pill } from "@/components/pill";
import { Table } from "@/components/table";
import { getStatus } from "@/lib/data";
import { count, fixed, shortHash, stamp } from "@/lib/format";
import { pageMetadata } from "@/lib/seo";

export const metadata: Metadata = pageMetadata({
  title: "How it works",
  description:
    "Commit, reveal, settle, score, weights: the five steps of a TaoTell forecast, with real block numbers and a published settlement sample.",
  path: "/how-it-works",
});

const RISK_LABEL: Record<string, "accent" | "warn" | "danger" | "neutral"> = {
  pass: "accent",
  fail: "danger",
  not_implemented: "warn",
  pending_core_fix: "warn",
};

export default function HowItWorksPage() {
  const status = getStatus();
  const sample = status.sample_settlement;
  const network = status.network;
  const settlement = sample?.settlement ?? null;
  const commit = sample?.commits[0] ?? null;
  const reveal = sample?.reveals[0] ?? null;
  const score = sample?.score_records[0] ?? null;

  return (
    <div className="stack-lg" data-page="how-it-works">
      <section className="stack">
        <span className="eyebrow">Mechanism</span>
        <h1>How a forecast becomes a score</h1>
        <p className="lede">
          Five steps from a miner&apos;s commit to a weight — and the same five steps again with the
          real block numbers and record ids from the published G1 run, so nothing here is a
          diagram you have to take on faith.
        </p>
      </section>

      <ol className="steps" aria-label="The five steps">
        <li>
          <Card title="1 · Question" meta="frozen before it opens">
            <p>
              Source, anchor, threshold and window are fixed and hashed. The title is just a title;
              the rule is what decides. Each question names the chain its data comes from.
            </p>
          </Card>
        </li>
        <li>
          <Card title="2 · Commit" meta="before the close">
            <p>
              A miner signs a commit record: probability, reason and nonce, hashed. Only the hash
              and a submission id are public until the reveal window, so forecasts cannot be copied
              while they are still open.
            </p>
          </Card>
        </li>
        <li>
          <Card title="3 · Reveal" meta="after the close, before the deadline">
            <p>
              The miner reveals probability, reason and nonce. The reveal must hash to the commit;
              a reveal after the deadline, or without a commit, produces no score.
            </p>
          </Card>
        </li>
        <li>
          <Card title="4 · Settle" meta="pinned anchor + dispute window">
            <p>
              At the anchor the operator publishes the pinned block state or the closed candle with
              its sha256. A dispute window runs (24 hours by default, 2 hours for tournament waves)
              before the resolution is final.
            </p>
          </Card>
        </li>
        <li>
          <Card title="5 · Score and weights" meta="Brier, then stake and time">
            <p>
              Brier = (probability − outcome)², score = 1 − Brier. Weights use the stake-weighted,
              time-decayed score, eligible from five finalized questions, capped per coldkey.
            </p>
          </Card>
        </li>
      </ol>

      <section className="section" id="settlement-sample" aria-labelledby="sample">
        <div className="section__head">
          <h2 id="sample">The same five steps, with real numbers</h2>
          <span className="section__note">
            Sample: {sample ? sample.source : "no sample store"} — a G1 evidence run on testnet
            NetUID {network.netuid ?? "—"}. It is labelled a sample because it is not an official
            wave.
          </span>
        </div>

        {sample && settlement ? (
          <div className="stack">
            <div className="grid grid-3">
              <Card title="2 · Commit" meta={stamp(commit?.committed_at)}>
                <dl className="deflist">
                  <dt>Submission</dt>
                  <dd className="mono">{commit?.submission_id ?? "—"}</dd>
                  <dt>Commit hash</dt>
                  <dd className="mono">{shortHash(commit?.commit, 12, 8)}</dd>
                  <dt>Miner</dt>
                  <dd className="mono">{shortHash(commit?.miner_hotkey, 8, 6)}</dd>
                </dl>
              </Card>
              <Card title="3 · Reveal" meta={stamp(reveal?.revealed_at)}>
                <dl className="deflist">
                  <dt>Probability</dt>
                  <dd>
                    {reveal?.probability_bp !== null && reveal?.probability_bp !== undefined
                      ? `${count(reveal.probability_bp)} bp (${(reveal.probability_bp / 100).toFixed(0)}%)`
                      : "—"}
                  </dd>
                  <dt>Submission</dt>
                  <dd className="mono">{reveal?.submission_id ?? "—"}</dd>
                  <dt>Nonce</dt>
                  <dd className="mono">
                    {reveal?.nonce ? shortHash(reveal.nonce, 10, 6) : "—"}
                  </dd>
                </dl>
              </Card>
              <Card title="4 · Settle" meta={settlement.status ?? "—"}>
                <dl className="deflist">
                  <dt>Anchor block</dt>
                  <dd>{count(settlement.anchor_block)}</dd>
                  <dt>Observed</dt>
                  <dd>
                    {settlement.observed ?? "—"} UIDs → {settlement.outcome_label}
                  </dd>
                  <dt>Anchor hash</dt>
                  <dd className="mono">{shortHash(settlement.anchor_hash, 12, 8)}</dd>
                </dl>
              </Card>
            </div>

            <Card title="The record line by line" meta="every value below is in the published store">
              <Table
                caption={`Sample source: ${sample.source}. Verify with: ${sample.verify}`}
                head={["Step", "When (UTC)", "What the record says"]}
                rows={[
                  {
                    key: "commit",
                    cells: [
                      "Commit",
                      stamp(commit?.committed_at),
                      <>
                        submission <span className="mono">{commit?.submission_id ?? "—"}</span>, commit
                        hash <span className="mono">{shortHash(commit?.commit, 12, 8)}</span>, version{" "}
                        {commit?.version ?? "—"}
                      </>,
                    ],
                  },
                  {
                    key: "reveal",
                    cells: [
                      "Reveal",
                      stamp(reveal?.revealed_at),
                      <>
                        probability{" "}
                        {reveal?.probability_bp !== undefined && reveal?.probability_bp !== null
                          ? `${count(reveal.probability_bp)} bp`
                          : "—"}
                        , hashed nonce, reason
                      </>,
                    ],
                  },
                  {
                    key: "resolution",
                    cells: [
                      "Resolution",
                      stamp(settlement.proposed_at),
                      <>
                        anchor block {count(settlement.anchor_block)}, snapshot{" "}
                        <span className="mono">{shortHash(settlement.snapshot_sha256, 12, 8)}</span>,
                        observed {settlement.observed ?? "—"}, outcome {settlement.outcome_label}
                      </>,
                    ],
                  },
                  {
                    key: "score",
                    cells: [
                      "Score",
                      stamp(score?.computed_at),
                      <>
                        Brier{" "}
                        {score?.brier !== null && score?.brier !== undefined
                          ? count(Math.round(score.brier * 10_000))
                          : "—"}{" "}
                        bp → score{" "}
                        {score?.score !== null && score?.score !== undefined
                          ? count(Math.round(score.score * 10_000))
                          : "—"}{" "}
                        bp, stake {fixed(score?.stake_tao, 2)} TAO, weight {fixed(score?.weight, 4)}
                      </>,
                    ],
                  },
                ]}
              />
              <Callout tone="warn" title="What this sample does and does not prove">
                <p>
                  The store ends at a <strong>proposed</strong> resolution (
                  {settlement.status ?? "unknown"}) with a computed score; the G1 evidence log
                  records finalization at 2026-12-06T05:56:01Z. This page shows the store&apos;s own
                  status instead of upgrading it, and the sample is a testnet evidence run, not an
                  official wave.
                </p>
                <p className="small">
                  Recompute it: <code className="code--inline">{status.verify.g1_sample}</code>
                </p>
              </Callout>
            </Card>
          </div>
        ) : (
          <EmptyState title="No published settlement sample in this build">
            <p>
              The export carries no evidence store, so this section has nothing to show. It never
              falls back to invented numbers.
            </p>
          </EmptyState>
        )}
      </section>

      <section className="section" aria-labelledby="weights">
        <div className="section__head">
          <h2 id="weights">Weights, in the chain&apos;s own terms</h2>
          <span className="section__note">
            Weights are relative, not money. On testnet an emission has no market value.
          </span>
        </div>
        <div className="grid grid-2">
          <Card title="First weights set" meta={status.weights.state}>
            <p>{status.weights.label}</p>
            <p className="small muted">{status.weights.detail}</p>
            <dl className="deflist">
              <dt>Reveal block</dt>
              <dd>{count(network.weights_reveal_block)}</dd>
              <dt>Commit extrinsic</dt>
              <dd className="mono">{network.weights_extrinsic ?? "—"}</dd>
              <dt>Revealed row</dt>
              <dd className="mono">{network.weights_revealed_row ?? "—"}</dd>
              <dt>Source</dt>
              <dd className="mono">{status.weights.source || "—"}</dd>
            </dl>
          </Card>
          <Card title="The formula" meta="decay, stake, cap">
            <ul className="link-list">
              {status.sources.map((source) => (
                <li key={source.name}>
                  <strong>{source.name}.</strong> {source.detail}
                </li>
              ))}
            </ul>
            <Callout tone="plain">
              <p>
                A zero-stake hotkey can still commit and reveal; it earns no weight. Registration
                is a separate burn, not a forecast cost.
              </p>
            </Callout>
          </Card>
        </div>
      </section>

      <section className="section" aria-labelledby="networks">
        <div className="section__head">
          <h2 id="networks">Two networks, checked separately</h2>
          <span className="section__note">
            A signed commit names the chain its question is about. The subnet scores it on a
            different chain, so both are shown with their genesis hash.
          </span>
        </div>
        <Table
          caption={`Genesis hashes read from each chain on ${stamp(status.chains.checked_at)}.`}
          head={["Role", "Chain", "Genesis hash", "Endpoint"]}
          rows={[
            {
              key: "scoring",
              cells: [
                status.chains.scoring.role ?? "scoring subnet",
                status.chains.scoring.label,
                <span className="mono" key="g">
                  {status.chains.scoring.genesis_hash}
                </span>,
                <span className="mono" key="r">
                  {status.chains.scoring.rpc ?? "—"}
                </span>,
              ],
            },
            {
              key: "data",
              cells: [
                "question data source",
                status.chains.data.label,
                <span className="mono" key="g">
                  {status.chains.data.genesis_hash}
                </span>,
                <span className="mono" key="r">
                  {status.chains.data.rpc ?? "—"}
                </span>,
              ],
            },
          ]}
        />
      </section>

      <section className="section" aria-labelledby="attacks">
        <div className="section__head">
          <h2 id="attacks">Attack checks, published as they are</h2>
          <span className="section__note">
            A pass means a harness produced a recorded result. Simulated checks use synthetic keys;
            a missing mechanism is published as not implemented.
          </span>
        </div>
        <Table
          caption={
            status.attacks.source
              ? `Results read from ${status.attacks.source} (generated ${status.attacks.generated_at ?? "—"}).`
              : "No attack results file in this build, so every check is unrun."
          }
          head={["Check", "Status", "What it means here", "Evidence"]}
          rows={status.attacks.checks.map((check) => ({
            key: check.name,
            cells: [
              <>
                {check.name}
                {check.simulated ? (
                  <>
                    {" "}
                    <Pill tone="quiet">simulated</Pill>
                  </>
                ) : null}
              </>,
              <Pill key="s" tone={RISK_LABEL[check.status] ?? "neutral"}>
                {check.status_label}
              </Pill>,
              check.summary,
              <span className="mono small" key="e">
                {check.evidence || "—"}
              </span>,
            ],
          }))}
        />
      </section>

      <div className="grid grid-2">
        <Card title="Published limits" meta="v1, not a roadmap promise">
          <ul className="link-list">
            {status.limits.map((limit) => (
              <li key={limit}>{limit}</li>
            ))}
          </ul>
        </Card>
        <Card title="Check it yourself">
          <p>Every number on this page comes from the repository, not from a private service.</p>
          <Code
            label="Repository record store"
            blocks={[status.verify.record_store]}
          />
          <Code label="G1 sample store" blocks={[status.verify.g1_sample]} />
          <p>
            <Link href="/board">Open the board</Link> ·{" "}
            <Link href="/docs/quickstart">Run a miner</Link>
          </p>
        </Card>
      </div>
    </div>
  );
}
