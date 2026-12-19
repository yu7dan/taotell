import type { Metadata } from "next";
import Link from "next/link";

import { Callout } from "@/components/callout";
import { Card } from "@/components/card";
import { Code } from "@/components/code";
import { Pill } from "@/components/pill";
import { Table } from "@/components/table";
import { getStatus } from "@/lib/data";
import { count } from "@/lib/format";
import { pageMetadata } from "@/lib/seo";

export const metadata: Metadata = pageMetadata({
  title: "Evidence",
  description:
    "TaoTell evidence with the exact command for each claim: G1 registration and weights, G2 six finalized questions and 18 scores, seven simulated attack checks, and the live Gate.io price settlement.",
  path: "/evidence",
});

const RISK_LABEL: Record<string, "accent" | "warn" | "danger" | "neutral"> = {
  pass: "accent",
  fail: "danger",
  not_implemented: "warn",
  pending_core_fix: "warn",
};

export default function EvidencePage() {
  const status = getStatus();
  const { attacks, network, verify } = status;
  const passing = attacks.checks.filter((check) => check.status === "pass").length;

  return (
    <div className="stack-lg" data-page="evidence">
      <section className="stack">
        <span className="eyebrow">Evidence</span>
        <h1>Evidence, with the command that reproduces it</h1>
        <p className="lede">
          Four evidence sets, each a committed store or a reproducible script: G1 on public testnet,
          G2 on six finalized questions, the simulated attack harness, and the live exchange-candle
          settlement. Every block number, hash and result below is in the repository.
        </p>
        <div className="cluster">
          <Pill tone="accent">Testnet NetUID {network.netuid ?? "674"}</Pill>
          <Pill tone="warn">Simulated checks are labelled</Pill>
          <Pill tone="quiet">No external miners; bootstrap identities only</Pill>
        </div>
      </section>

      <section className="section" aria-labelledby="g1">
        <div className="section__head">
          <h2 id="g1">G1 · registration, one settlement, weights on chain</h2>
          <span className="section__note">
            Public Bittensor testnet, 5–6 December 2026. The record store is committed so a clone can
            re-verify it offline.
          </span>
        </div>
        <Table
          caption="G1 §10 live lifecycle run: the first registration, one settlement and the first weight row. The committed record set in §12 is a later, separate run; both are labelled below."
          head={["Criterion", "Value", "Verdict"]}
          rows={[
            {
              key: "netuid",
              cells: ["NetUID exists", "674, registered block 8597537, tx 8597537-0008", <Pill tone="accent" key="p">Pass</Pill>],
            },
            {
              key: "started",
              cells: ["Subnet activated", "tx 8597584-0006", <Pill tone="accent" key="p">Pass</Pill>],
            },
            {
              key: "validator",
              cells: ["Validator identity", "UID 0, validator_permit=true", <Pill tone="accent" key="p">Pass</Pill>],
            },
            {
              key: "miner",
              cells: ["Miner identity", "UID 1, burn 855,594,986 rao, tx 8597620-0008", <Pill tone="accent" key="p">Pass</Pill>],
            },
            {
              key: "resolve",
              cells: ["Question resolved from chain (live run)", "§10 anchor 8597701, SubnetworkN[674] = 2, outcome 1", <Pill tone="accent" key="p">Pass</Pill>],
            },
            {
              key: "score",
              cells: ["Score", "p=8000 bp, Brier 400 bp, score 9600 bp", <Pill tone="accent" key="p">Pass</Pill>],
            },
            {
              key: "weights",
              cells: ["Weights on chain", "Weights[674][0] = {1: 1.0}, commit 8597707-0005, revealed block 8597956", <Pill tone="accent" key="p">Pass</Pill>],
            },
          ]}
        />
        <div className="grid grid-2">
          <Card title="Re-verify the committed store" meta="G1 §12 · offline">
            <dl className="facts">
              <dt>Question</dt>
              <dd className="mono">g1-netuid674-uids-20261206T053722Z</dd>
              <dt>Anchor</dt>
              <dd>§12 block 8599429, observed 4 UIDs, outcome 1</dd>
              <dt>Finalized</dt>
              <dd className="mono">sha256:a7cc8e86…e927</dd>
              <dt>Score</dt>
              <dd>p=8000 bp, Brier 400 bp, score 9600 bp, weight 0</dd>
            </dl>
            <Code label="Shell" blocks={[verify.g1_sample]} />
            <p className="small muted">
              The store under <span className="mono">docs/evidence/g1/data</span> carries the
              snapshot, journal, finalized resolution and score for this §12 run. It is the same
              source named by the export&rsquo;s worked settlement, and it is <em>not</em> the §10
              anchor above; the two are different runs.
            </p>
          </Card>
          <Card title="Read the weights row live" meta="needs network">
            <Code
              label="docs/evidence/g1.md §10"
              blocks={[
                ".venv/bin/python scripts/g1/06-verify-weights.py --network test --netuid 674 \\\n  --validator-hotkey 5GYZJnTTe9FikD9xnpARDhdJFGNeap3KaU5U4pjJvCTEjohn \\\n  --expect-revealed --timeout 900 --poll-seconds 15 --verbose",
              ]}
            />
            <p className="small muted">
              This is a fresh chain read, not an offline check. It prints the head block, the
              validator neuron and the <span className="mono">Weights</span> storage row.
            </p>
          </Card>
        </div>
      </section>

      <section className="section" aria-labelledby="g2">
        <div className="section__head">
          <h2 id="g2">G2 · six finalized questions, eighteen scores</h2>
          <span className="section__note">
            One runtime run with one validator and three bootstrap miners. Five testnet thresholds
            and one mainnet <span className="mono">Emission</span> formula question.
          </span>
        </div>
        <div className="grid grid-2">
          <Card title="What the run produced" meta="docs/evidence/g2.md">
            <dl className="facts">
              <dt>Questions finalized</dt>
              <dd>6 / 6</dd>
              <dt>Scores</dt>
              <dd>18 (3 miners × 6 questions)</dd>
              <dt>Evidence joins</dt>
              <dd>6</dd>
              <dt>Journal</dt>
              <dd className="mono">
                78 lines, head sha256:a83d41e0669fb181d6583680a0289476193f594a0722fa2efaff39e46e3e71ce
              </dd>
              <dt>Weight push</dt>
              <dd>
                extrinsic 8600485-0006, uids [1, 2, 3], weights [0, 13107, 13107], reveal round
                34582949
              </dd>
              <dt>Revealed row</dt>
              <dd className="mono">{`Weights[674][0] = {"2": 0.5, "3": 0.5}`}</dd>
            </dl>
          </Card>
          <Card title="Why UID 1 has weight 0" meta="the rule, not a bug">
            <p>
              UID 1&apos;s hotkey holds no alpha stake on 674, so{" "}
              <span className="mono">
                raw_weight = (decayed_score_bp − 7500) × linear_stake_tao
              </span>{" "}
              is zero. This G2 row was published under the earlier v1 rule (sqrt(stake) with a
              2000 bp per-coldkey cap); since the 2026-12-19 revision the rule is a strict 7500 bp
              skill floor, linear stake, exact-vector clone-cluster cap and UID 0 burn routing.
            </p>
            <Code
              label="Re-verify G2 offline"
              blocks={["uv run python -m taotell.cli verify --all --data docs/evidence/g2/data"]}
            />
          </Card>
        </div>
      </section>

      <section className="section" aria-labelledby="attacks">
        <div className="section__head">
          <h2 id="attacks">Attack checks · all simulated</h2>
          <span className="section__note">
            {passing} pass, {attacks.checks.length - passing} reported without a pass. They use real
            signed records and the real scoring code, but no live chain is modified and no wallet is
            used.
          </span>
        </div>
        <Table
          caption={
            attacks.source
              ? `Results read from ${attacks.source} (generated ${attacks.generated_at ?? "—"}).`
              : "No results file in this build, so no check is reported as run."
          }
          head={["Check", "Status", "What it shows", "Raw result"]}
          rows={attacks.checks.map((check) => ({
            key: check.name,
            cells: [
              <>
                {check.name} {check.simulated ? <Pill tone="quiet">simulated</Pill> : null}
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
        <div className="grid grid-2">
          <Card title="Reproduce the harness" meta="writes to data/attacks">
            <Code
              label="Shell"
              blocks={[
                "PYTHONPATH=src uv run python -m taotell.mechanism.cli attacks --out data/attacks",
              ]}
            />
            <p className="small muted">
              The harness runs in a temporary data root and never writes{" "}
              <span className="mono">data/questions</span> or{" "}
              <span className="mono">data/records</span>.
            </p>
          </Card>
          <Card title="Run the attack tests" meta="part of the full suite">
            <Code
              label="Shell"
              blocks={["uv run pytest -q tests/mechanism/test_attacks.py"]}
            />
            <p className="small muted">
              <span className="mono">collusion</span> is a minimal exact-vector clone-cluster
              cap: miners with identical finalized score vectors share a cap equal to the strongest
              member&apos;s raw weight. Statistical near-clone/correlation detection is not
              implemented and is not claimed.
            </p>
          </Card>
        </div>
        <Callout tone="warn" title="What the checks do not claim">
          <p>
            These are not live-chain exploit runs. They are deterministic simulations with a fixed
            clock, labelled <span className="mono">simulated: true</span> in every raw file.{" "}
            <Link href="/security">Security and limits</Link> states the boundary in full.
          </p>
        </Callout>
      </section>

      <section className="section" aria-labelledby="price">
        <div className="section__head">
          <h2 id="price">Price settlement · one real candle</h2>
          <span className="section__note">
            Gate.io TAO_USDT daily candle opening 4 December 2026, settled on testnet.
          </span>
        </div>
        <div className="grid grid-2">
          <Card title="The candle and the resolution" meta="docs/evidence/price-live.md">
            <dl className="facts">
              <dt>Candle</dt>
              <dd>TAO_USDT, open 2026-12-04T00:00:00Z, close 143.4</dd>
              <dt>Price e8</dt>
              <dd>14,340,000,000</dd>
              <dt>Observed</dt>
              <dd>14,340,000,000 → outcome 1 (≥ 14.00 TAO)</dd>
              <dt>Finalized</dt>
              <dd>2026-12-06T10:28:43Z, 5-second demo dispute window</dd>
              <dt>Resolution</dt>
              <dd className="mono">
                sha256:37a7befe7e12338991145a19653d23aa26387a2845fca4d2b93f259f67347295
              </dd>
              <dt>Snapshot</dt>
              <dd className="mono">
                sha256:bb0cff6e5c933ef16f6d85815e901fa5b7de0b038f59c06508543e5f00b3ebae
              </dd>
            </dl>
          </Card>
          <Card title="Fetch it, then verify it" meta="two commands">
            <Code
              label="Fetch the real candle"
              blocks={[
                "uv run python -c \"from taotell.mechanism.gate import daily_close, price_e8; \\\n  c = daily_close('TAO_USDT','2026-12-04'); print(c.close, price_e8(c.close), c.window_closed)\"",
              ]}
            />
            <Code
              label="Verify the committed store"
              blocks={["uv run python -m taotell.cli verify --all --data docs/evidence/price-live"]}
            />
            <p className="small muted">
              Expected: the settlement checks pass, and{" "}
              <span className="mono">scores_present</span> plus{" "}
              <span className="mono">evidence_record_present</span> fail because this rehearsal has
              no submissions. <Link href="/docs/verify">Verify a score</Link> explains why the schema
              makes a live score and a closed candle mutually exclusive.
            </p>
          </Card>
        </div>
      </section>

      <section className="section" aria-labelledby="limits">
        <div className="section__head">
          <h2 id="limits">What this evidence is not</h2>
        </div>
        <div className="grid grid-3">
          <Card title="Not a mainnet claim">
            <p>
              All on-chain evidence is on public testnet NetUID {network.netuid ?? "674"}. Testnet
              TAO has no market value; no mainnet subnet is registered.
            </p>
          </Card>
          <Card title="Not external adoption">
            <p>
              UID 1–3 are three clearly labelled bootstrap miners, but only UID 2 and UID 3 have
              their own coldkeys. UID 1 is on the same funder coldkey as the validator (g1.md §11), so
              it is one identity's second neuron, not a fourth independent participant. They are not
              outside users, and the site does not describe them as a market.
            </p>
          </Card>
          <Card title="Not an audit">
            <p>
              The repository records no third-party security audit. The attack results are a
              simulated harness, and the operator-authoritative v1 boundary remains.
            </p>
          </Card>
        </div>
      </section>

      <Card title="One command, every claim" meta={`build ${status.generated_at}`}>
        <p>
          The full verifier prints one JSON object and exits 1 on a failing check. Unsettled
          questions before <span className="mono">resolves_at</span> are reported as{" "}
          <span className="mono">pending</span> with{" "}
          <span className="mono">n_pending</span>, not as failures; an overdue question with no
          resolution still fails. The official store currently holds{" "}
          {count(status.counts.questions)} questions and {count(status.counts.settled)} official
          settlements at this build.
        </p>
        <Code label="Official store" blocks={[verify.record_store]} />
        <p>
          <Link href="/docs/verify">Verify a score</Link> ·{" "}
          <Link href="/security">Security and limits</Link> ·{" "}
          <Link href="/docs/changelog">Changelog</Link>
        </p>
      </Card>
    </div>
  );
}
