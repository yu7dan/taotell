import type { Metadata } from "next";
import Link from "next/link";

import { Callout } from "@/components/callout";
import { Card } from "@/components/card";
import { Code } from "@/components/code";
import { Table } from "@/components/table";
import { pageMetadata } from "@/lib/seo";

export const metadata: Metadata = pageMetadata({
  title: "Verify a score",
  description:
    "One command per claim: re-derive the TaoTell G1 and G2 records, the price settlement and the attack checks from the repository, and see exactly what each check proves.",
  path: "/docs/verify",
});

const CHECKS = [
  "record store and journal — the append-only journal is intact",
  "question document — the sealed question matches its hash",
  "commit and reveal signatures — both are sr25519 over the canonical payload",
  "unrevealed commits — a commit without a reveal is reported, not silently dropped",
  "resolution present, signature and attestation — the operator attestation verifies",
  "resolution only after resolves_at — the anchor is not early",
  "snapshot integrity and state hash — the pinned file matches its recorded digests",
  "resolution recomputes — the outcome is re-derived from the snapshot, not trusted from the caller",
  "finalized_at — scores exist only after finalization",
  "scores present and evidence record present — the score set and its join exist",
  "scores_after_finalization — no score exists before the resolution is finalized",
  "scores_recompute_from_records — signed scores match a fresh computation from commits and the resolution",
];

export default function VerifyDocsPage() {
  return (
    <div className="stack-lg" data-page="docs-verify">
      <section className="stack">
        <span className="eyebrow">Docs · verify</span>
        <h1>Re-derive one score from the repository</h1>
        <p className="lede">
          Every published number has a store and a command. The verifier re-reads the signed records,
          re-checks the signatures and the journal, recomputes the outcome from the pinned snapshot,
          and fails with a non-zero exit when anything disagrees.
        </p>
        <div className="cluster">
          <span className="pill pill--accent">Read-only</span>
          <span className="pill">No network for the evidence stores</span>
          <span className="pill pill--warn">Exit 1 means a check failed</span>
        </div>
      </section>

      <section className="section" aria-labelledby="commands">
        <div className="section__head">
          <h2 id="commands">The commands</h2>
          <span className="section__note">
            Run them from the repository root. Each prints one JSON object. A question before its{" "}
            <span className="mono">resolves_at</span> is reported as{" "}
            <span className="mono">pending</span>, not as a failure.
          </span>
        </div>
        <Table
          head={["Claim", "Command", "What you should see"]}
          rows={[
            {
              key: "official",
              cells: [
                "The official store verifies, with unsettled questions pending",
                <span className="mono small" key="c">
                  uv run taotell verify --all --data data
                </span>,
                "Pre-open: ok=true with n_questions=20, n_pending=20, n_failed=0. A question past resolves_at with no resolution is a failure.",
              ],
            },
            {
              key: "g1",
              cells: [
                "G1: one settled question in the committed store",
                <span className="mono small" key="c">
                  uv run python -m taotell.cli verify --all --data docs/evidence/g1/data
                </span>,
                "ok=true. The finalized resolution and its score are inside the committed store.",
              ],
            },
            {
              key: "g2",
              cells: [
                "G2: six questions, 18 scores",
                <span className="mono small" key="c">
                  uv run python -m taotell.cli verify --all --data docs/evidence/g2/data
                </span>,
                "n_questions=6, ok=true; every question reports no failing check.",
              ],
            },
            {
              key: "price",
              cells: [
                "Price: one real Gate.io candle settled",
                <span className="mono small" key="c">
                  uv run python -m taotell.cli verify --all --data docs/evidence/price-live
                </span>,
                "The settlement checks pass. Two checks fail on purpose — see the next card.",
              ],
            },
            {
              key: "attacks",
              cells: [
                "Seven attack checks, simulated",
                <span className="mono small" key="c">
                  PYTHONPATH=src uv run python -m taotell.mechanism.cli attacks --out data/attacks
                </span>,
                "Writes raw results and results.json. Six pass or are reported honestly; collusion is not_implemented.",
              ],
            },
            {
              key: "tests",
              cells: [
                "The harness itself is tested",
                <span className="mono small" key="c">
                  uv run pytest -q tests/mechanism/test_attacks.py
                </span>,
                "The attack tests pass in the full suite.",
              ],
            },
          ]}
        />
        <Card title="A real pre-open output" meta="2026-12-07, 20 questions, 0 settled">
          <p>
            The command exits 0 and prints this shape (the long arrays are abbreviated). This is the
            actual verifier output for the shipped registry before the first resolution, not a
            promise about a future one.
          </p>
          <Code
            label="uv run taotell verify --all --data data"
            blocks={[
              '{\n  "checked_at": "2026-12-07T16:00:00Z",\n  "n_failed": 0,\n  "n_pending": 20,\n  "n_questions": 20,\n  "ok": true,\n  "pending": ["btcusdt-close-45000-20261225", "… 19 more"],\n  "reports": ["… one report per question"]\n}',
            ]}
          />
          <p className="small muted">
            Once a question is past <span className="mono">resolves_at</span>, a missing resolution is
            a failure and the command exits 1. That is the distinction the page relies on: pending
            is not the same as passed.
          </p>
        </Card>
      </section>

      <Card title="The price store fails two checks on purpose" meta="read this before quoting it">
  <p>
          The committed price rehearsal has a real candle fetch, a proposed and finalized resolution,
          and a verifier recomputation. It has no miner submissions, because the schema requires the
          settlement candle to open after reveals end — a closed candle therefore implies the reveal
          window is already in the past. So <span className="mono">scores_present</span> and{" "}
          <span className="mono">evidence_record_present</span> fail, and the command reports{" "}
          <span className="mono">ok=false</span>.
        </p>
        <p>
          What passes is the part that was exercised live:{" "}
          <span className="mono">
            record_store_and_journal, question_document, commit_and_reveal_signatures,
            unrevealed_commits, resolution_present, resolution_signature,
            resolution_attestation, resolution_only_after_resolves_at, snapshot_integrity,
            snapshot_state_hash, resolution_recomputes, resolution_has_finalized_at
          </span>
          . The scoring half of the price path is covered by deterministic tests against a
          closed-candle fixture, not presented as a live score.
        </p>
        <p className="small muted">
          Source: <span className="mono">docs/evidence/price-live.md</span>.
        </p>
      </Card>

      <section className="section" aria-labelledby="g1">
        <div className="section__head">
          <h2 id="g1">One resolution, end to end</h2>
          <span className="section__note">
            The G1 store is committed under <span className="mono">docs/evidence/g1/</span> so a
            clone can re-check every hash.
          </span>
        </div>
        <Code
          label="docs/evidence/g1.md §12 — re-verify from a clone"
          blocks={[
            `uv run python - <<'PY'\nfrom pathlib import Path\nfrom taotell.subnet.store import RecordStore\nfrom taotell.subnet.snapshot import Snapshot\nfrom taotell.subnet.validator import verify_attestation\nstore = RecordStore(Path("docs/evidence/g1/data"))\nprint(store.verify())\nresolution = [r for r in store.records("g1-netuid674-uids-20261206T053722Z", {"resolution"}) if r["status"] == "finalized"][0]\nprint(verify_attestation(resolution))\nSnapshot.load(resolution["source_snapshot"]["path"]).check(resolution["source_snapshot"])\nPY`,
          ]}
        />
        <div className="grid grid-2">
          <Card title="The values to compare" meta="G1 §12 committed record set">
            <dl className="facts">
              <dt>Question</dt>
              <dd className="mono">g1-netuid674-uids-20261206T053722Z</dd>
              <dt>Anchor block</dt>
              <dd>8599429 · 0x89aba1dcdaa8684b2568d1b3d5fcd1eaa7a8d020d7b9fc929a7e605c8cb90314</dd>
              <dt>Observed</dt>
              <dd>4 registered UIDs → outcome 1</dd>
              <dt>Probability</dt>
              <dd>8000 bp</dd>
              <dt>Brier / score</dt>
              <dd>400 bp / 9600 bp</dd>
              <dt>Finalized resolution</dt>
              <dd className="mono">
                sha256:a7cc8e86a0f9bb8425b3e1bf6adc3cbbc308302f8ada1bdcb84346802233e927
              </dd>
              <dt>Journal head</dt>
              <dd className="mono">
                sha256:6acd55388e4e63b59d18873b957d276279c7d496b3139ec5c30f528b2369aae3
              </dd>
            </dl>
          </Card>
          <Card title="Why this score has weight 0" meta="not a failure">
            <p>
              The committed G1 score record carries{" "}
              <span className="mono">weight_bp = 0</span> because the frozen rule ranks a miner only
              after five finalized questions, and this store is a single-question evidence run. The
              five-question aggregate is covered by{" "}
              <span className="mono">
                test_five_finalized_questions_produce_eligible_contract_weights
              </span>
              . Separately, the G1 §10 live lifecycle run pushed its own non-zero row{" "}
              <span className="mono">{`Weights[674][0] = {1: 1.0}`}</span> at block 8597956, and the
              G2 run has its own non-zero row; neither is this store&apos;s score.
            </p>
            <p>
              <Link href="/evidence">Evidence</Link> has the G2 values and the exact extrinsic.
            </p>
          </Card>
        </div>
      </section>

      <section className="section" aria-labelledby="checks">
        <div className="section__head">
          <h2 id="checks">What the verifier checks</h2>
        </div>
        <Card title="Checks reported per question" meta="from docs/evidence/price-live.md and the verifier output">
          <ul className="link-list">
            {CHECKS.map((check) => (
              <li key={check}>{check}</li>
            ))}
          </ul>
          <p className="small muted">
            The list is abbreviated. Before <span className="mono">resolves_at</span> the
            resolution, score and evidence checks are reported as <span className="mono">pending</span>
            ; an overdue question fails instead.
          </p>
        </Card>
      </section>

      <Callout tone="plain" title="What verification does not prove">
        <p>
          It proves the records are signed, consistent and recompute to the published outcome. It
          does not prove the operator is honest about which questions were asked, and it does not
          provide a collusion defense. v1 is operator-validator authoritative;{" "}
          <Link href="/security">Security and limits</Link> states the boundary.
        </p>
      </Callout>

      <Card title="Run it without network access" meta="the point of pinned snapshots">
        <p>
          The G1, G2 and price stores carry their own snapshots and journal. Verification recomputes
          from those files; it does not re-query the chain or the exchange. A fresh chain read is a
          different operation and is recorded in the evidence logs with its own block hashes.
        </p>
      </Card>

      <div className="doc-next">
        <span>
          Next: <Link href="/docs/changelog">Changelog</Link>
        </span>
        <span>
          <Link href="/evidence">Evidence</Link> · <Link href="/security">Security and limits</Link>
        </span>
      </div>
    </div>
  );
}
