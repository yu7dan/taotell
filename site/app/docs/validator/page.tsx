import type { Metadata } from "next";
import Link from "next/link";

import { Callout } from "@/components/callout";
import { Card } from "@/components/card";
import { Code } from "@/components/code";
import { Pill } from "@/components/pill";
import { Table } from "@/components/table";
import { getStatus } from "@/lib/data";
import { pageMetadata } from "@/lib/seo";

export const metadata: Metadata = pageMetadata({
  title: "Validator guide",
  description:
    "Run a TaoTell validator: read the question's chain, capture the pinned snapshot or closed candle, finalize after the dispute window, score with integer Brier, and set the capped weight vector on testnet.",
  path: "/docs/validator",
});

export default function ValidatorDocsPage() {
  const status = getStatus();
  return (
    <div className="stack-lg" data-page="docs-validator">
      <section className="stack">
        <span className="eyebrow">Docs · validator</span>
        <h1>What a validator runs and what it signs</h1>
        <p className="lede">
          One loop reads the chain named in each question, captures the value at the anchor,
          finalizes the resolution after a dispute window, writes integer Brier scores and pushes the
          aggregate weight vector to testnet NetUID {status.network.netuid ?? "674"}.
        </p>
        <div className="cluster">
          <Pill tone="accent">Resolve → finalize → score → weights</Pill>
          <Pill tone="warn">Operator-validator authoritative v1</Pill>
          <Pill tone="quiet">One validator per record store</Pill>
        </div>
      </section>

      <section className="section" aria-labelledby="run">
        <div className="section__head">
          <h2 id="run">Start the loop</h2>
          <span className="section__note">
            The flags below are the ones recorded in the live runbook for the wave window.
          </span>
        </div>
        <Code
          label="Validator loop (docs/runbook.md)"
          blocks={[
            "uv run taotell validator run --data data --network test \\\n  --netuid 674 --wallet-name taotell --hotkey validator \\\n  --port 8091 --dispute-seconds 7200 --poll 30",
          ]}
        />
        <p>
          Miners post to the same host with{" "}
          <span className="mono">taotell miner run --data data --validator-url http://127.0.0.1:8091</span>
          . The validator pushes weights on testnet, while it reads every question on the chain that
          question names — <span className="mono">mainnet</span> maps to finney and{" "}
          <span className="mono">test</span> maps to test.
        </p>
        <Callout tone="danger" title="One writer per store">
          <p>
            Never run a second validator against the same <span className="mono">data/</span>
            directory. Two loops would both try to resolve and push weights; the store serialises
            appends but the run does not become safe.
          </p>
        </Callout>
      </section>

      <section className="section" aria-labelledby="steps">
        <div className="section__head">
          <h2 id="steps">The four signed steps</h2>
        </div>
        <div className="grid grid-2">
          <Card title="1 · Resolve" meta="at the anchor, never before">
            <p>
              A chain question pins <span className="mono">chain_id</span>,{" "}
              <span className="mono">block_number</span> and <span className="mono">block_hash</span>{" "}
              from the first finalized block at or after <span className="mono">resolves_at</span>. A
              price question pins a closed Gate.io daily candle with{" "}
              <span className="mono">must_be_closed=true</span>. The snapshot file&apos;s sha256 and
              the normalized selector state hash are stored with the resolution.
            </p>
            <Code
              label="Mechanism CLI"
              blocks={[
                "PYTHONPATH=src uv run python -m taotell.mechanism.cli resolve \\\n  --question <id> --snapshot <file> --operator-uri <sr25519-uri> \\\n  --dispute-window-hours 24",
              ]}
            />
          </Card>
          <Card title="2 · Finalize" meta="after the dispute window">
            <p>
              A resolution starts as <span className="mono">proposed</span>. The contract default
              dispute window is 24 hours; the tournament waves use an explicit 2-hour window
              (<span className="mono">--dispute-seconds 7200</span>) so a question resolving at
              00:00Z finalizes by 02:00Z. Scores are written only after finalization.
            </p>
            <Code
              label="Finalize"
              blocks={[
                "PYTHONPATH=src uv run python -m taotell.mechanism.cli finalize \\\n  --question <id> --operator-uri <sr25519-uri>",
              ]}
            />
          </Card>
          <Card title="3 · Score" meta="integer Brier, half up">
            <Code
              label="Score one question"
              blocks={[
                "PYTHONPATH=src uv run python -m taotell.mechanism.cli score \\\n  --question <id> --operator-uri <sr25519-uri> --stakes stakes.json",
              ]}
            />
            <p>
              Brier = <span className="mono">((probability_bp − outcome×10000)² + 5000) / 10000</span>
              , score = 10000 − Brier. The score record also carries the stake and the weight that
              the aggregate formula assigned.
            </p>
          </Card>
          <Card title="4 · Set weights" meta="aggregate, capped, timelocked">
            <p>
              Weights aggregate every finalized question in the store. A validator that reads only
              the current question cannot produce a five-question aggregate and must not set
              weights. The on-chain value is{" "}
              <span className="mono">u16 = round(weight_bp × 65535 / 10000)</span>. On a subnet with{" "}
              <span className="mono">commit_reveal_weights_enabled</span>, the chain auto-reveals at
              the drand round.
            </p>
            <p className="small muted">
              G1: extrinsic 8597707-0005, revealed row at block 8597956. G2: extrinsic 8600485-0006,
              revealed as <span className="mono">{`{"2": 0.5, "3": 0.5}`}</span>.
            </p>
          </Card>
        </div>
      </section>

      <section className="section" aria-labelledby="weights">
        <div className="section__head">
          <h2 id="weights">The weight rule, and why a zero is designed</h2>
          <span className="section__note">
            Eligibility starts at five finalized questions. Fewer than five means{" "}
            <span className="mono">not_ranked</span>, never a zero score.
          </span>
        </div>
        <Table
          caption="Values from docs/interfaces.md §6 and docs/mechanism.md §6."
          head={["Term", "Rule", "Consequence"]}
          rows={[
            {
              key: "eligible",
              cells: [
                "Eligibility",
                <span className="mono" key="m">
                  questions_finalized ≥ 5 and decayed_score_bp ≥ 5000
                </span>,
                "A new hotkey is not ranked until it has five finalized questions.",
              ],
            },
            {
              key: "decay",
              cells: [
                "Time decay",
                <span className="mono" key="m">
                  score_bp × 2^(−age_days/14)
                </span>,
                "Older questions weigh less; age is measured from finalization, not submission.",
              ],
            },
            {
              key: "stake",
              cells: [
                "Stake",
                <span className="mono" key="m">
                  min(stake_rao, 10,000 TAO)
                </span>,
                "Stake scales the score, it does not buy a score. Zero stake yields zero weight.",
              ],
            },
            {
              key: "cap",
              cells: [
                "Per-coldkey cap",
                <span className="mono" key="m">
                  2000 bp
                </span>,
                "Excess is redistributed only to coldkeys below the cap. The cap is never exceeded.",
              ],
            },
            {
              key: "coldkey",
              cells: [
                "Coldkey source",
                "metagraph at the anchor block",
                "A missing coldkey mapping is an error: the validator refuses to score and never invents a coldkey.",
              ],
            },
          ]}
        />
      </section>

      <section className="section" aria-labelledby="consensus">
        <div className="section__head">
          <h2 id="consensus">Consensus is a published statistic, not a price</h2>
        </div>
        <div className="grid grid-2">
          <Card title="What is published" meta="integer basis points">
            <p>
              The consensus view returns <span className="mono">n</span>,{" "}
              <span className="mono">median_bp</span>, <span className="mono">mean_bp</span>, p25,
              p75, <span className="mono">stake_mode</span>, <span className="mono">cap_tao</span> and{" "}
              <span className="mono">total_stake_rao</span>. Rows with{" "}
              <span className="mono">eligible=false</span> are removed before any statistic.
            </p>
          </Card>
          <Card title="When it is weighted" meta="five funded keys">
            <p>
              Stake below 1 TAO is dust and counts as zero. With fewer than five miners holding at
              least 1 TAO, the view is unweighted and <span className="mono">cap_tao</span> is null.
              In weighted mode each miner is capped at{" "}
              <span className="mono">max(1 TAO, 3 × median(meaningful stakes))</span>. At this size a
              single whale cannot drag the median.
            </p>
          </Card>
        </div>
      </section>

      <Callout tone="warn" title="The v1 trust boundary">
        <p>
          v1 is operator-validator authoritative. Independent validators can reproduce the scores
          from the records, but the operator&apos;s attestation is the one used for weights. That is
          a stated limitation, not a claim of a fully decentralized validator set.
        </p>
        <p>
          Read <Link href="/security">Security and limits</Link> for what the mechanism does not
          defend.
        </p>
      </Callout>

      <Card title="Check the store" meta={`build ${status.generated_at}`}>
        <p>
          The independent verifier re-checks signatures, the journal, the attestation, the snapshot
          hashes and the resolution arithmetic. Run it after every settlement. Before a question
          reaches <span className="mono">resolves_at</span> it is reported as{" "}
          <span className="mono">pending</span> with <span className="mono">n_pending</span>; an
          overdue question with no resolution is the failure case.
        </p>
        <Code label="Verify the official store (pending until a question resolves)" blocks={[status.verify.record_store]} />
        <Code
          label="Verify the G2 evidence store"
          blocks={["uv run python -m taotell.cli verify --all --data docs/evidence/g2/data"]}
        />
        <p>
          <Link href="/docs/verify">Verify a score</Link> walks through one number.
        </p>
      </Card>

      <div className="doc-next">
        <span>
          Next: <Link href="/docs/cli">CLI reference</Link>
        </span>
        <span>
          <Link href="/evidence">Evidence</Link> · <Link href="/docs/settlement">Settlement</Link>
        </span>
      </div>
    </div>
  );
}
