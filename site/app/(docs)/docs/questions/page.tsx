import type { Metadata } from "next";
import Link from "next/link";

import { Callout } from "@/components/callout";
import { Card } from "@/components/card";
import { Code } from "@/components/code";
import { Table } from "@/components/table";
import { Time } from "@/components/time";
import { pageMetadata } from "@/lib/seo";

export const metadata: Metadata = pageMetadata({
  title: "Question schema",
  description:
    "How a TaoTell question is written: a fixed source, anchor, rule and window; fixed-point units; structured VOID conditions; and why the answer must be unobservable before reveals end.",
  path: "/docs/questions",
});

const FIELDS = [
  ["id", "Stable question id, also the file name under data/questions/."],
  ["schema", "2 for every official question. The v1 draft is not accepted."],
  ["title", "A label. The resolution_rule decides; the title does not."],
  ["opens_at, closes_at, reveal_ends_at, resolves_at", "The four windows. They must be strictly increasing."],
  ["resolution_source", "Where the value comes from: one Subtensor storage item, or one exchange candle."],
  ["resolution_anchor", "The exact block or candle that is read, chosen deterministically."],
  ["resolution_rule", "The comparison: threshold or a named formula, with its unit and op."],
  ["void_conditions", "Structured predicates, not prose. Missing data becomes VOID, never a guess."],
  [
    "series",
    'Optional: "tournament" (the default when omitted) or "daily". It only chooses the board group and label — Wave N or Daily · 9 Dec 2026 — never the source, anchor, rule or window.',
  ],
  ["status", "The only field that may change after the question opens."],
];

const VOIDS = [
  ["netuid_missing", "The subnet does not exist at the anchor."],
  ["storage_item_missing", "The named Subtensor item is absent at the anchor."],
  ["undefined_share", "A share has a zero denominator; 0% would be a different claim."],
  ["exchange_candle_missing", "The settlement candle does not exist after the retry."],
  ["exchange_candle_not_closed", "The candle is still open. An open candle is never a close."],
];

export default function QuestionsDocsPage() {
  return (
    <div className="stack-lg" data-page="docs-questions">
      <section className="stack">
        <span className="eyebrow">Docs · questions</span>
        <h1>How a question is written</h1>
        <p className="lede">
          One question is one probability on one fixed metric, one fixed source and one fixed
          expiry. Source, anchor, rule and windows are frozen before it opens, so a reader can audit
          the claim before any forecast exists.
        </p>
        <div className="cluster">
          <span className="pill pill--accent">Schema 2</span>
          <span className="pill">Fixed-point units only</span>
          <span className="pill pill--warn">Equality is not an operator</span>
        </div>
      </section>

      <section className="section" aria-labelledby="example">
        <div className="section__head">
          <h2 id="example">A real question file, abbreviated</h2>
          <span className="section__note">
            Q1 from docs/questions-v2.md §6. The file in{" "}
            <span className="mono">data/questions/</span> carries the same fields.
          </span>
        </div>
        <Code
          label="data/questions/sn42-uids-450-20261224.json (structure)"
          blocks={[
            '{\n  "id": "sn42-uids-450-20261224",\n  "schema": 2,\n  "title": "Will CADmind (netuid 42) have at least 450 registered UIDs at 2026-12-24T00:00:00Z?",\n  "opens_at": "2026-12-17T00:00:00Z",\n  "closes_at": "2026-12-23T12:00:00Z",\n  "reveal_ends_at": "2026-12-23T18:00:00Z",\n  "resolves_at": "2026-12-24T00:00:00Z",\n  "resolution_source": {\n    "kind": "chain", "chain_id": "mainnet",\n    "pallet": "SubtensorModule", "item": "SubnetworkN", "netuid": 42\n  },\n  "resolution_anchor": {\n    "kind": "block_time", "chain_id": "mainnet",\n    "at": "2026-12-24T00:00:00Z", "selection": "first_block_at_or_after"\n  },\n  "resolution_rule": { "kind": "threshold", "unit": "uids", "op": ">=", "threshold": 450 },\n  "void_conditions": [\n    { "kind": "netuid_missing", "netuid": 42, "at": "anchor" },\n    { "kind": "storage_item_missing", "item": "SubnetworkN", "netuid": 42, "at": "anchor" }\n  ],\n  "status": "open"\n}',
          ]}
        />
      </section>

      <section className="section" aria-labelledby="fields">
        <div className="section__head">
          <h2 id="fields">The fields</h2>
          <span className="section__note">
            Contract: docs/interfaces.md §1. The validator in{" "}
            <span className="mono">questions_v2.check_question</span> enforces every rule below.
          </span>
        </div>
        <Table
          head={["Field", "Meaning"]}
          rows={FIELDS.map(([field, meaning]) => ({
            key: field,
            cells: [
              <span className="mono" key="f">
                {field}
              </span>,
              meaning,
            ],
          }))}
        />
      </section>

      <section className="section" aria-labelledby="rules">
        <div className="section__head">
          <h2 id="rules">Rules, units and rounding</h2>
          <span className="section__note">
            No float is stored. Display layers may format; hashing uses the integer.
          </span>
        </div>
        <div className="grid grid-2">
          <Card title="Threshold rules" meta="the common case">
            <Table
              head={["Unit", "Meaning", "Rounding"]}
              rows={[
                { key: "uids", cells: ["uids", "Registered UIDs or validator permits", "exact count"] },
                { key: "rao", cells: ["rao", "TAO, 1e9 per TAO", "exact sum"] },
                { key: "bp", cells: ["bp", "Share, 0..10000 basis points", "half up"] },
                { key: "price", cells: ["price_e8", "Price, 1e8 per unit", "half up"] },
              ]}
            />
            <p>
              Legal operators are <span className="mono">&gt;=</span>,{" "}
              <span className="mono">&lt;=</span>, <span className="mono">&gt;</span> and{" "}
              <span className="mono">&lt;</span>. <span className="mono">==</span> is rejected;
              equality counts as YES for <span className="mono">&gt;=</span> and{" "}
              <span className="mono">&lt;=</span>.
            </p>
          </Card>
          <Card title="Formula rules" meta="named, with a worked example">
            <p>
              A formula name must exist in the validator registry{" "}
              <span className="mono">FORMULAS</span> in{" "}
              <span className="mono">src/taotell/mechanism/questions_v2.py</span>, and the formula
              fixes the storage item and the unit. The four names used by the questions are
              there; <span className="mono">docs/mechanism.md</span> describes the mechanism and
              points at the same code.
            </p>
            <ul className="link-list">
              <li>
                <span className="mono">emission_sum_rao</span> — netuid 22 at block 9659014:{" "}
                294,529,544,828 rao.
              </li>
              <li>
                <span className="mono">emission_top1_share_bp</span> — netuid 34: max
                134,943,103,930 / sum 295,201,646,961 → 4571 bp.
              </li>
              <li>
                <span className="mono">incentive_top1_share_bp</span> — netuid 18: max 38,624 / sum
                65,515 → 5895 bp.
              </li>
              <li>
                <span className="mono">validator_permit_true_count</span> — netuid 64: 20 true of
                256 permits.
              </li>
              <li>
                Exchange close — TAO_USDT 2026-12-04 close 143.4 → 14,340,000,000 e8.
              </li>
            </ul>
          </Card>
        </div>
        <Callout tone="warn" title="One concentration metric is frozen">
          <p>
            <span className="mono">top1_of_earning</span> is{" "}
            <span className="mono">max(Emission) / sum(Emission)</span> over the{" "}
            <span className="mono">Emission</span> vector only. The{" "}
            <span className="mono">Incentive</span> vector is never used as its baseline: at block
            9659007 netuid 34 reads 0.457122 under Emission and 0.850014 under Incentive, which
            would flip the answer. Q18 uses Incentive explicitly and says so.
          </p>
        </Callout>
      </section>

      <section className="section" aria-labelledby="sources">
        <div className="section__head">
          <h2 id="sources">Where the value comes from</h2>
        </div>
        <div className="grid grid-2">
          <Card title="Chain source" meta="one Subtensor item">
            <p>
              <span className="mono">{`{chain_id, pallet, item, netuid}`}</span>. The item must be a
              real Subtensor storage function: <span className="mono">SubnetworkN</span>,{" "}
              <span className="mono">ValidatorPermit</span>, <span className="mono">Emission</span>{" "}
              or <span className="mono">Incentive</span> in these questions.
            </p>
            <p>
              The chain questions read <strong>mainnet finney</strong> at the baseline and at
              settlement, even though scoring runs on testnet. <span className="mono">chain_id</span>{" "}
              is inside every signed payload to prevent cross-network replay.
            </p>
          </Card>
          <Card title="Exchange source" meta="a closed candle">
            <p>
              <span className="mono">{`{exchange, pair, interval, candle_open, field, must_be_closed}`}</span>
              . Price questions use Gate.io, interval <span className="mono">1d</span>, field{" "}
              <span className="mono">close</span>, and{" "}
              <span className="mono">must_be_closed=true</span>. An open candle is never treated as
              a close.
            </p>
          </Card>
        </div>
      </section>

      <section className="section" aria-labelledby="anchor">
        <div className="section__head">
          <h2 id="anchor">Anchors and the unobservable rule</h2>
          <span className="section__note">
            A guess is allowed; the resolution value must not exist yet when reveals are open.
          </span>
        </div>
        <div className="grid grid-2">
          <Card title="Chain anchor" meta="time, not a guessed block">
            <p>
              <span className="mono">first_block_at_or_after</span> a UTC time. The settlement block
              number is not knowable in advance, so the question pins the time and the resolution
              records the block number and hash afterwards. A pre-written block guess could land
              before reveals close and make the outcome observable.
            </p>
          </Card>
          <Card title="Exchange anchor" meta="a candle after reveals">
            <p>
              The settlement candle must open at or after{" "}
              <span className="mono">reveal_ends_at</span> and resolve at least 24 hours later. That
              is why the four price questions settle one day after the chain questions: a candle
              that does not exist yet cannot be watched while a miner decides whether to reveal.
            </p>
          </Card>
        </div>
        <Table
          caption="Times from docs/questions-v2.md §2."
          head={["Wave", "Opens", "Closes", "Reveals end", "Chain resolves", "Price resolves"]}
          rows={[
            {
              key: "w1",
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
              key: "w2",
              cells: [
                "Wave 2 · Q11–Q20",
                <Time key="o" value="2026-12-24T00:00:00Z" />,
                <Time key="c" value="2026-12-30T12:00:00Z" />,
                <Time key="r" value="2026-12-30T18:00:00Z" />,
                <Time key="a" value="2026-12-31T00:00:00Z" />,
                <Time key="p" value="2027-01-01T00:05:00Z" />,
              ],
            },
          ]}
        />
      </section>

      <section className="section" aria-labelledby="void">
        <div className="section__head">
          <h2 id="void">VOID conditions</h2>
          <span className="section__note">
            When the data is missing, the question is VOID with a reason code. It is never scored as
            zero and never guessed.
          </span>
        </div>
        <Table
          head={["Condition", "Meaning"]}
          rows={VOIDS.map(([code, meaning]) => ({
            key: code,
            cells: [
              <span className="mono" key="c">
                {code}
              </span>,
              meaning,
            ],
          }))}
        />
      </section>

      <section className="section" aria-labelledby="registry">
        <div className="section__head">
          <h2 id="registry">The official questions</h2>
          <span className="section__note">
            Twenty-four schema-2 files in <span className="mono">data/questions/</span>: twenty
            tournament questions in two waves (sixteen chain, four price) plus four daily questions
            that read testnet netuid 674.
          </span>
        </div>
        <div className="grid grid-2">
          <Card title="Baseline" meta="one pinned block for the twenty tournament questions">
            <dl className="facts">
              <dt>Block</dt>
              <dd>9659014 on mainnet finney</dd>
              <dt>Hash</dt>
              <dd className="mono">
                0x4d0de1a3e6695d10538a9f7c2a1c6e385d1c91e267602c2874625191bdcbfdbc
              </dd>
              <dt>Captured</dt>
              <dd>
                <Time value="2026-12-05T23:17:45Z" />
              </dd>
              <dt>Artifact</dt>
              <dd className="mono">data/baselines/mainnet/9659014.json</dd>
            </dl>
            <p className="small muted">
              Settlement blocks are chosen by the time anchor and recorded in each resolution with
              their own block number and hash.
            </p>
          </Card>
          <Card title="Validate and settle" meta="the registry check">
            <Code
              label="docs/questions-v2.md §7"
              blocks={[
                "PYTHONPATH=src uv run python -m taotell.mechanism.cli questions-v2 \\\n  --dir data/questions \\\n  --baseline data/baselines/mainnet/9659014.json",
              ]}
            />
            <p className="small muted">
              All twenty-four validate. The twenty tournament questions settle or VOID against the
              pinned mainnet baseline: the sixteen chain questions read block 9659014, and the four
              price questions return <span className="mono">VOID exchange_candle_missing</span>{" "}
              because their settlement candles do not exist yet. The four daily questions are listed
              as <span className="mono">baseline_skipped</span>, because that block has no netuid
              674. That is the honest baseline read, not a failure.
            </p>
          </Card>
        </div>
        <Callout tone="plain" title="The old draft is superseded">
          <p>
            <span className="mono">docs/questions.md</span> is kept as a placeholder and says so
            itself. Its rules are not implemented and must not be cited. The contract is{" "}
            <span className="mono">docs/interfaces.md</span>; the registry is{" "}
            <span className="mono">docs/questions-v2.md</span>.
          </p>
        </Callout>
      </section>
    </div>
  );
}
