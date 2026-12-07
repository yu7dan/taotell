import type { Metadata } from "next";
import Link from "next/link";

import { Callout } from "@/components/callout";
import { Card } from "@/components/card";
import { Code } from "@/components/code";
import { Table } from "@/components/table";
import { pageMetadata } from "@/lib/seo";

export const metadata: Metadata = pageMetadata({
  title: "Settlement and scoring",
  description:
    "How a TaoTell resolution becomes final, how integer Brier scores are written, how the capped weight vector is built, and every edge case the contract defines.",
  path: "/docs/settlement",
});

export default function SettlementDocsPage() {
  return (
    <div className="stack-lg" data-page="docs-settlement">
      <section className="stack">
        <span className="eyebrow">Docs · settlement</span>
        <h1>Settlement, scoring and weights</h1>
        <p className="lede">
          A resolution is proposed, waits out a dispute window, and only then becomes final. Scores
          are written after finality, never before; weights aggregate those scores with stake and
          time, and one coldkey cannot exceed a hard cap.
        </p>
        <div className="cluster">
          <span className="pill pill--accent">Integer arithmetic, round half up</span>
          <span className="pill">Scores only after finalization</span>
          <span className="pill pill--warn">One coldkey ≤ 2000 bp</span>
        </div>
      </section>

      <section className="section" aria-labelledby="finality">
        <div className="section__head">
          <h2 id="finality">Finality</h2>
          <span className="section__note">
            Contract default: 24 hours. The tournament waves plan an explicit 2-hour window.
          </span>
        </div>
        <div className="grid grid-2">
          <Card title="States" meta="no score before the last one">
            <Code
              label="docs/interfaces.md §5"
              blocks={[
                "proposed -> finalized | disputed -> finalized | void\n\nscores  written only after finalized\nweights set     only after finalized",
              ]}
            />
            <p>
              A correction after finalization is a new resolution with{" "}
              <span className="mono">supersedes</span> and a new score set. Already-set weights are
              corrected in the next tempo. Nothing is mutated.
            </p>
          </Card>
          <Card title="What is pinned" meta="so the value can be re-read">
            <dl className="facts">
              <dt>Chain</dt>
              <dd>
                <span className="mono">chain_id</span>,{" "}
                <span className="mono">block_number</span>, <span className="mono">block_hash</span>
              </dd>
              <dt>Exchange</dt>
              <dd>
                <span className="mono">kind=candle_close</span>, exchange, pair, candle open time,{" "}
                <span className="mono">must_be_closed=true</span>
              </dd>
              <dt>Snapshot</dt>
              <dd>
                file <span className="mono">sha256</span> and the normalized selector{" "}
                <span className="mono">state_hash</span>
              </dd>
            </dl>
          </Card>
        </div>
        <Callout tone="warn" title="The dispute window is a parameter, not a claim">
          <p>
            The contract default is 24 hours. The wave plan uses{" "}
            <span className="mono">--dispute-window-hours 2</span> so a chain question resolving at
            00:00Z finalizes by 02:00Z. That is a planned run parameter recorded in{" "}
            <span className="mono">docs/questions-v2.md</span> §2; it is not a claim that a
            settlement has already happened.
          </p>
        </Callout>
      </section>

      <section className="section" aria-labelledby="brier">
        <div className="section__head">
          <h2 id="brier">Brier, in basis points</h2>
          <span className="section__note">
            One implementation: <span className="mono">mechanism.scoring</span> re-exports{" "}
            <span className="mono">subnet.scoring</span>.
          </span>
        </div>
        <Code
          label="docs/interfaces.md §6 — integer, round half up"
          blocks={[
            "brier_bp = ((probability_bp - outcome * 10000)^2 + 5000) / 10000\nscore_bp = 10000 - brier_bp",
          ]}
        />
        <div className="grid grid-2">
          <Card title="Worked example · contract" meta="p = 7200 bp, outcome 1">
            <Code
              label="Arithmetic"
              blocks={[
                "brier_bp = ((7200 - 10000)^2 + 5000) / 10000 = 784\nscore_bp = 10000 - 784 = 9216",
              ]}
            />
            <p>
              The same values appear in the contract&apos;s score record example, so the formula and
              the record shape cannot drift apart silently.
            </p>
          </Card>
          <Card title="Worked example · published G1" meta="p = 8000 bp, outcome 1">
            <Code
              label="Arithmetic"
              blocks={[
                "brier_bp = ((8000 - 10000)^2 + 5000) / 10000 = 400\nscore_bp = 10000 - 400 = 9600",
              ]}
            />
            <p>
              This is the finalized G1 record: probability 8000, Brier 400, score 9600. The score
              record&apos;s <span className="mono">weight_bp</span> is 0 because a single question
              cannot meet the five-question eligibility rule.
            </p>
          </Card>
        </div>
      </section>

      <section className="section" aria-labelledby="weights">
        <div className="section__head">
          <h2 id="weights">The weight vector</h2>
          <span className="section__note">
            Weights are relative, not money. On testnet an emission has no market value.
          </span>
        </div>
        <Code
          label="docs/interfaces.md §6 — frozen before G2; docs/mechanism.md §6 must match"
          blocks={[
            "eligible      = (questions_finalized >= 5) and (decayed_score_bp >= 5000)\ndecayed_score = sum(score_bp * 2^(-age_days/14)) / sum(2^(-age_days/14))\neffective_stake_rao = min(stake_rao, 10_000 * 1e9)\nraw_weight    = (decayed_score_bp - 5000) * isqrt(effective_stake_rao / 1e9)\nweight_bp     = normalize(raw_weight to sum 10000)\nu16           = round(weight_bp * 65535 / 10000)",
          ]}
        />
        <Table
          caption="Rules that change the outcome of the formula."
          head={["Situation", "Result"]}
          rows={[
            {
              key: "fewer",
              cells: ["Fewer than 5 finalized questions", "not_ranked — not a zero score."],
            },
            {
              key: "zero",
              cells: [
                "decayed_score_bp < 5000",
                "Not eligible for weight; the row still exists as a score.",
              ],
            },
            {
              key: "stake",
              cells: [
                "Zero stake",
                "raw_weight = 0. The hotkey can still commit and reveal; it earns no weight.",
              ],
            },
            {
              key: "cap",
              cells: [
                "One coldkey above 2000 bp",
                "Excess is redistributed only to coldkeys below the cap. If every coldkey is at the cap, the vector sums below 10000 and is not renormalized above the cap.",
              ],
            },
            {
              key: "allzero",
              cells: [
                "All eligible raw weights are zero",
                "Eligible miners get equal weight.",
              ],
            },
            {
              key: "coldkey",
              cells: [
                "Missing hotkey → coldkey mapping",
                "The validator refuses to score. It never uses the hotkey as a synthetic coldkey.",
              ],
            },
            {
              key: "aggregate",
              cells: [
                "A validator with only the current question",
                "It cannot produce a five-question aggregate and must not set weights.",
              ],
            },
          ]}
        />
        <p className="small muted">
          The coldkey is resolved from the metagraph at the anchor block; it is not a record field.
          This is why a mainnet question can be scored with a testnet delivery identity: the
          resolution snapshot is the question&apos;s chain, while stake and the cap come from the
          scoring subnet.
        </p>
      </section>

      <section className="section" aria-labelledby="consensus">
        <div className="section__head">
          <h2 id="consensus">The consensus view</h2>
        </div>
        <div className="grid grid-2">
          <Card title="Published" meta="integer bp">
            <p>
              <span className="mono">n</span>, <span className="mono">median_bp</span>,{" "}
              <span className="mono">mean_bp</span>, <span className="mono">p25_bp</span>,{" "}
              <span className="mono">p75_bp</span>, <span className="mono">stake_mode</span>,{" "}
              <span className="mono">cap_tao</span>,{" "}
              <span className="mono">total_stake_rao</span>. Rows with{" "}
              <span className="mono">eligible=false</span> are removed before any statistic.
            </p>
          </Card>
          <Card title="Dust and whales" meta="why the median is hard to buy">
            <p>
              Stake below 1 TAO is dust and counts as zero, both for the eligible count and for the
              weighted calculation. With fewer than five miners holding at least 1 TAO the view is
              unweighted and <span className="mono">cap_tao</span> is null. Otherwise each miner is
              capped at <span className="mono">max(1 TAO, 3 × median(meaningful stakes))</span>.
            </p>
            <p className="small muted">
              Three miners with 1, 1 and 10,000 TAO are unweighted. Five miners where four have zero
              stake and one has 10,000 TAO are unweighted. Weighted mode starts only when at least
              five miners hold at least 1 TAO each.
            </p>
          </Card>
        </div>
      </section>

      <section className="section" aria-labelledby="edges">
        <div className="section__head">
          <h2 id="edges">Edge cases</h2>
          <span className="section__note">
            A missing value is VOID or ineligible. It is never silently scored as zero.
          </span>
        </div>
        <Table
          head={["Case", "What the mechanism does"]}
          rows={[
            {
              key: "unrevealed",
              cells: [
                "Committed, never revealed",
                "The submission is invalid, produces no score, and the hotkey is ineligible for every question in the next round.",
              ],
            },
            {
              key: "early",
              cells: [
                "Reveal before closes_at",
                "Rejected. It would let other miners copy the answer while commits are still open.",
              ],
            },
            {
              key: "late",
              cells: [
                "Reveal at or after reveal_ends_at",
                "No pairing, no score.",
              ],
            },
            {
              key: "version",
              cells: [
                "Reveal names an older commit version",
                "Ignored. The latest version with created_at < closes_at is the only one that can score.",
              ],
            },
            {
              key: "void",
              cells: [
                "Missing subnet, item, share denominator or candle",
                "VOID with the matching structured reason. No scores are written.",
              ],
            },
            {
              key: "open",
              cells: [
                "Exchange candle still open",
                "The question stays in price_waiting and never resolves as a close. An open candle is not a close.",
              ],
            },
            {
              key: "outage",
              cells: [
                "Gate.io unreachable at settlement",
                "The runtime retries and keeps the question waiting; with a declared exchange_candle_missing condition it proposes VOID instead of crashing.",
              ],
            },
            {
              key: "correct",
              cells: [
                "A finalized resolution was wrong",
                "A new resolution with supersedes, then a new score set; on-chain weights are corrected at the next tempo.",
              ],
            },
          ]}
        />
      </section>

      <Card title="Check the arithmetic yourself" meta="one command per store">
        <p>
          <Link href="/docs/verify">Verify a score</Link> shows one record re-derived end to end. The
          short version:
        </p>
        <Code label="Official store" blocks={["uv run taotell verify --all --data data"]} />
        <p className="small muted">
          Before the first resolution this prints <span className="mono">ok=true</span> with{" "}
          <span className="mono">n_pending=20</span>; a question past its{" "}
          <span className="mono">resolves_at</span> with no resolution is a failure.
        </p>
        <Code
          label="Published evidence"
          blocks={[
            "uv run python -m taotell.cli verify --all --data docs/evidence/g1/data\nuv run python -m taotell.cli verify --all --data docs/evidence/g2/data",
          ]}
        />
      </Card>

      <div className="doc-next">
        <span>
          Next: <Link href="/docs/verify">Verify a score</Link>
        </span>
        <span>
          <Link href="/evidence">Evidence</Link> ·{" "}
          <Link href="/security">Security and limits</Link>
        </span>
      </div>
    </div>
  );
}
