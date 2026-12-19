import type { Metadata } from "next";
import Link from "next/link";

import { Callout } from "@/components/callout";
import { Card } from "@/components/card";
import { Code } from "@/components/code";
import { Pill } from "@/components/pill";
import { Table } from "@/components/table";
import { Time } from "@/components/time";
import { getStatus } from "@/lib/data";
import { pageMetadata } from "@/lib/seo";

export const metadata: Metadata = pageMetadata({
  title: "Miner guide",
  description:
    "The TaoTell miner loop: commit before the close, reveal in the window, keep the receipt, score by Brier, and earn weight only after five finalized questions.",
  path: "/docs/miner",
});

export default function MinerDocsPage() {
  const status = getStatus();
  return (
    <div className="stack-lg" data-page="docs-miner">
      <section className="stack">
        <span className="eyebrow">Docs · miner</span>
        <h1>The miner loop, window by window</h1>
        <p className="lede">
          A miner submits one probability per question: a commit before the close, a reveal after
          it, and a receipt that ties the two together. A commit without a reveal scores nothing
          and costs the hotkey the next round.
        </p>
        <div className="cluster">
          <Pill tone="accent">Commit → reveal → settle → score → weight</Pill>
          <Pill tone="warn">Testnet · no funds</Pill>
          <Pill tone="quiet">One probability per question</Pill>
        </div>
      </section>

      <section className="section" aria-labelledby="loop">
        <div className="section__head">
          <h2 id="loop">The five steps</h2>
          <span className="section__note">
            The same order as the mechanism: nothing is scored until the resolution is finalized.
          </span>
        </div>
        <div className="grid grid-2">
          <Card title="1 · Pick a question" meta="frozen before it opens">
            <p>
              Source, anchor, threshold and windows are fixed and hashed before the question opens.
              The rule in the file is what decides, not the title. Each question names the chain its
              data comes from: a mainnet block for chain questions, an exchange candle for price
              questions.
            </p>
            <p>
              <Link href="/board">The board</Link> lists the same questions the CLI reads.
            </p>
          </Card>
          <Card title="2 · Commit before the close" meta="only the hash is public">
            <p>
              A commit signs the probability, reason and nonce, and publishes only{" "}
              <span className="mono">commit = sha256(canonical_json(preimage))</span> plus a
              submission id. Copying an open forecast is therefore not possible.
            </p>
            <Code
              label="Commit with the CLI"
              blocks={[
                'uv run taotell miner commit --question <question-id> \\\n  --wallet-name <wallet-name> --hotkey miner \\\n  --probability-bp 7200 --reason "<one sentence>"',
              ]}
            />
          </Card>
          <Card title="3 · Keep the receipt" meta="submission_id + nonce">
            <p>
              The commit prints <span className="mono">submission_id</span>,{" "}
              <span className="mono">commit_hash</span> and <span className="mono">nonce</span>. If
              you omit <span className="mono">--nonce</span>, the CLI generates one and prints it,
              because the nonce is not stored in the commit record. The reveal is a hash check
              against the printed <span className="mono">submission_id</span> and{" "}
              <span className="mono">nonce</span>; losing either makes the reveal impossible and the
              hotkey is ineligible for the next round. Save them before the terminal closes.
            </p>
          </Card>
          <Card title="4 · Reveal in the window" meta="after close, before reveal_ends_at">
            <p>
              A reveal is accepted only in <span className="mono">[closes_at, reveal_ends_at)</span>
              . An early reveal is rejected because it would let other miners copy the answer while
              commits are still open. The reveal must recompute the commit and name the latest
              pre-close version.
            </p>
            <Code
              label="Reveal with the CLI"
              blocks={[
                'uv run taotell miner reveal --question <question-id> \\\n  --wallet-name <wallet-name> --hotkey miner \\\n  --submission-id <id> --probability-bp 7200 \\\n  --reason "<same reason>" --nonce <printed-nonce>',
              ]}
            />
          </Card>
        </div>
        <Card title="5 · Read your own record" meta="read-only query">
          <Code
            label="Status"
            blocks={["uv run taotell miner status --hotkey <hotkey> --data data"]}
          />
          <p>
            Status reads the signed store and prints the forecast, reveal and score rows for one
            hotkey. It does not write anything.
          </p>
        </Card>
      </section>

      <section className="section" aria-labelledby="windows">
        <div className="section__head">
          <h2 id="windows">The windows, in UTC</h2>
          <span className="section__note">
            A round is the set of questions that share one <span className="mono">closes_at</span>.
            These are the windows of the tournament waves and the daily round.
          </span>
        </div>
        <Table
          caption="Times from docs/questions-v2.md §2. Each question file carries its own copy of these values."
          head={["Round", "Opens", "Commit closes", "Reveal ends", "Chain anchor", "Price anchor"]}
          rows={[
            {
              key: "wave-1",
              cells: [
                "Wave 1 · Q1–Q10",
                <Time key="o" value="2026-12-17T00:00:00Z" />,
                <Time key="c" value="2026-12-23T12:00:00Z" />,
                <Time key="r" value="2026-12-23T18:00:00Z" />,
                <Time key="a" value="2026-12-24T00:00:00Z" />,
                <Time key="p" value="2026-12-25T00:05:00Z" />,
              ],
            },
            {
              key: "wave-2",
              cells: [
                "Wave 2 · Q11–Q20",
                <Time key="o" value="2026-12-24T00:00:00Z" />,
                <Time key="c" value="2026-12-30T12:00:00Z" />,
                <Time key="r" value="2026-12-30T18:00:00Z" />,
                <Time key="a" value="2026-12-31T00:00:00Z" />,
                <Time key="p" value="2027-01-01T00:05:00Z" />,
              ],
            },
            {
              key: "daily",
              cells: [
                "Daily · each day",
                <Time key="o" value="2026-12-09T00:05:00Z" />,
                <Time key="c" value="2026-12-09T12:00:00Z" />,
                <Time key="r" value="2026-12-09T13:00:00Z" />,
                <Time key="a" value="2026-12-09T15:00:00Z" />,
                "—",
              ],
            },
          ]}
        />
        <p className="small muted">
          Price questions resolve one day after the chain questions on purpose: their settlement
          candle opens after reveals end, so the close cannot be watched before a miner decides to
          reveal. A daily candle that does not exist yet cannot be observed at all.
        </p>
      </section>

      <section className="section" aria-labelledby="cooldown">
        <div className="section__head">
          <h2 id="cooldown">A missed reveal costs the next round</h2>
          <span className="section__note">
            The rule is mechanical and recomputed from signed records, not from a local timer.
          </span>
        </div>
        <div className="grid grid-2">
          <Card title="What happens" meta="committed, not revealed">
            <ol className="link-list">
              <li>Take the latest commit per hotkey with <span className="mono">created_at &lt; closes_at</span>.</li>
              <li>
                If the hotkey has no reveal with{" "}
                <span className="mono">closes_at ≤ reveal.created_at &lt; reveal_ends_at</span>, it
                missed the round.
              </li>
              <li>
                Every submission from that hotkey in the <strong>next round</strong> is
                ineligible and produces no score.
              </li>
              <li>The round after that is clean again.</li>
            </ol>
          </Card>
          <Card title="Worked example" meta="from docs/mechanism.md §3">
            <p>
              Round 1 closes at 22:00 and round 2 at 22:20. Alice commits in round 1 and never
              reveals. Her round-2 submissions are ineligible and score nothing. She commits and
              reveals normally in round 3 at 22:40, so round 3 counts.
            </p>
            <p className="small muted">
              The score view carries the audit object{" "}
              <span className="mono">
                {`{round, previous_round, cooldown: true, reason: "missed_reveal", question_id, submission_id}`}
              </span>
              , recomputed from the records.
            </p>
          </Card>
        </div>
      </section>

      <section className="section" aria-labelledby="scoring">
        <div className="section__head">
          <h2 id="scoring">How a forecast becomes a score</h2>
          <span className="section__note">
            Integer arithmetic only; no float is stored. Round half up at every step.
          </span>
        </div>
        <div className="grid grid-2">
          <Card title="Brier, in basis points" meta="probability 0..10000">
            <Code
              label="docs/interfaces.md §6"
              blocks={[
                "brier_bp = ((probability_bp - outcome * 10000)^2 + 5000) / 10000\nscore_bp = 10000 - brier_bp",
              ]}
            />
            <p>
              Example from the published G1 run: probability 8000 bp, outcome 1 → Brier 400 bp,
              score 9600 bp. A constant 50% forecast has a worse total Brier than one calibrated to
              the outcomes; that is the <span className="mono">noise</span> attack check.
            </p>
            <p>
              <Link href="/docs/settlement">Settlement and scoring</Link> has the full rule set and
              the edge cases.
            </p>
          </Card>
          <Card title="Weight, after five finalized questions" meta="not money on testnet">
            <Code
              label="Current formula (docs/interfaces.md §6, revised 2026-12-19)"
              blocks={[
                "eligible      = (questions_finalized >= 5) and (decayed_score_bp > 7500)\ndecayed_score = sum(score_bp * 2^(-age_days/14)) / sum(2^(-age_days/14))\neffective_stake_rao = min(stake_rao, 10_000 * 1e9)\nraw_weight    = (decayed_score_bp - 7500) * (effective_stake_rao // 1e9)\nweight_bp     = normalize(raw_weight to sum 10000)\nburn_bp       = 10000 - sum(weight_bp) -> UID 0 burn target\nu16           = round(weight_bp * 65535 / 10000)",
              ]}
            />
            <p>
              A 50/50 forecast (score 7500 bp) and anything worse earn zero weight; exact-vector
              clone clusters are capped at their strongest member, linear stake prevents coldkey
              splitting from amplifying weight, and unallocated weight burns to UID 0. A miner with
              fewer than five finalized questions is <span className="mono">not_ranked</span>, not
              zero-scored. A zero-stake hotkey can still submit; it earns no weight.
            </p>
          </Card>
        </div>
        <Callout tone="warn" title="Registration is a cost; the forecast is not">
          <p>
            Registering a UID burns testnet TAO: the G1 miner&apos;s burn was 855,594,986 rao, the
            cost read at block 8,597,617, with the registration landing in extrinsic 8597620-0008. A
            forecast commit itself costs no stake and holds no funds. Testnet emissions have no market
            value, and this site does not present them as income.
          </p>
        </Callout>
      </section>

      <section className="section" aria-labelledby="signing">
        <div className="section__head">
          <h2 id="signing">Two ways to sign the same record</h2>
          <span className="section__note">
            The record is identical; only the signer changes. Pick the one your machine supports.
          </span>
        </div>
        <Callout tone="plain" title="/mine needs the Polkadot.js extension">
          <p>
            The console at <Link href="/mine">/mine</Link> signs through{" "}
            <span className="mono">window.injectedWeb3[&quot;polkadot-js&quot;]</span>. Without the
            extension installed, the page says so and cannot sign: there is no built-in key, no
            server-side signer and no fallback. Use the CLI in that case — it needs no browser and
            produces the same Commit and Reveal records from a bittensor wallet on disk.
          </p>
        </Callout>
        <div className="grid grid-2">
          <Card title="Path A · CLI" meta="works without a browser">
            <p>
              <span className="mono">taotell miner commit</span> and{" "}
              <span className="mono">taotell miner reveal</span> sign with{" "}
              <span className="mono">--keypair-uri</span> or a wallet on disk (
              <span className="mono">--wallet-name</span>/<span className="mono">--hotkey</span>) and
              write straight into the store. The commit prints the{" "}
              <span className="mono">submission_id</span> and{" "}
              <span className="mono">nonce</span> the reveal needs.
            </p>
            <Code
              label="No extension required"
              blocks={[
                'uv run taotell miner commit --question <question-id> \
  --wallet-name <wallet-name> --hotkey miner \
  --probability-bp 7200 --reason "<one sentence>"',
              ]}
            />
          </Card>
          <Card title="Path B · /mine" meta="needs Polkadot.js">
            <p>
              The console builds the canonical record in the page, shows the decoded payload and its
              exact bytes, has the extension sign those bytes with the account you pick — no seed or
              private key enters the page — and exports a receipt. The store is written by{" "}
              <span className="mono">taotell miner submit --file &lt;receipt&gt; --store &lt;path&gt;</span>
              , which re-verifies the signature, the question&apos;s record domain, the timestamp in
              the record, the arrival time and duplicates before appending. It is the window gate as
              well as the format check: a receipt that arrives after the window is refused.
            </p>
            <p className="small muted">
              A browser commit is version 1: replacing an earlier commit is a CLI job. Nothing is
              signed or stored by the site itself. TaoTell records the address that signs and does
              not check whether it is a hotkey or a coldkey, or whether it is registered — pick the
              hotkey you registered for the subnet.
            </p>
          </Card>
        </div>
      </section>

      <section className="section" aria-labelledby="honest">
        <div className="section__head">
          <h2 id="honest">What the miner path does not have yet</h2>
        </div>
        <div className="grid grid-2">
          <Card title="A forecast transaction" meta="none in v1">
            <p>
              There is no forecast extrinsic and no write endpoint. Commit and Reveal are canonical
              signed JSON records stored append-only. That is why a receipt file, not a chain
              transaction, is the miner&apos;s proof.
            </p>
          </Card>
          <Card title="Re-commits from the browser" meta="CLI only">
            <p>
              A receipt from <Link href="/mine">/mine</Link> is always version 1, so a second
              commit for the same question has to go through{" "}
              <span className="mono">taotell miner commit</span>, which owns the version chain. The
              page refuses to export a replacement rather than signing a record the CLI would
              refuse.
            </p>
          </Card>
        </div>
      </section>

      <Card title="Verify before you trust" meta={`build ${status.generated_at}`}>
        <p>
          Both commands run in the repository and print one JSON object each. Before the first
          resolution, the official store reports each unsettled question as{" "}
          <span className="mono">pending</span> with <span className="mono">n_pending</span>; it is
          a failure only once a question is past its <span className="mono">resolves_at</span> with
          no resolution.
        </p>
        <Code label="Record store" blocks={[status.verify.record_store]} />
        <Code label="G1 evidence store" blocks={[status.verify.g1_sample]} />
        <p>
          The details are in <Link href="/docs/verify">Verify a score</Link>.
        </p>
      </Card>
    </div>
  );
}
