import type { Metadata } from "next";
import Link from "next/link";

import { Card } from "@/components/card";
import { Table } from "@/components/table";
import { REPO_URL } from "@/lib/routes";
import { pageMetadata } from "@/lib/seo";

export const metadata: Metadata = pageMetadata({
  title: "Changelog",
  description:
    "Versioned TaoTell changes: contract v2, mechanism v2, the twenty-question registry, the G1/G2 and price evidence runs, the licence and this site — with the repository file or commit for each entry.",
  path: "/docs/changelog",
});

type Entry = {
  date: string;
  shown: string;
  version: string;
  change: string;
  source: string;
  href?: string;
};

const ENTRIES: Entry[] = [
  {
    date: "2026-12-19",
    shown: "19 Dec 2026",
    version: "Mechanism revision: strict skill floor, linear stake, clone cap",
    change:
      "Weight eligibility now requires decayed_score_bp > 7500 (a 50/50 forecast earns zero weight). The concave isqrt(stake) factor and the 2000 bp per-coldkey cap were replaced by linear effective stake (10,000 TAO cap) so splitting a wallet cannot amplify weight. Exact-vector clone clusters are capped at their strongest member's raw weight, unallocated weight burns to UID 0, the runtime HTTP intake enforces server wall-clock windows plus 30s skew, ensure_scores applies the next-round cooldown, and set_weights renews after the weight interval even when the vector matches chain.",
    source: "src/taotell/subnet/scoring.py, src/taotell/subnet/validator.py, src/taotell/subnet/runtime.py, data/attacks/results.json",
  },
  {
    date: "2026-12-07",
    shown: "7 Dec 2026",
    version: "Console review fixes",
    change:
      "/mine now signs the payload it shows: the record timestamp is frozen per input set instead of rebuilt at click time, the preview's record id and payload sha256 are the signed ones, and the signed canonical bytes are shown after export. `taotell miner submit` is the arrival-time gate as well as a format check — a commit that arrives after closes_at, or a reveal after reveal_ends_at, is refused with two minutes of clock-drift tolerance and exit 1 with a stable code — and it refuses a commit whose preimage names a domain a reveal could never recompute. Copy no longer implies the page can tell a hotkey from a coldkey or checks UID registration, a question with no genesis hash is refused instead of reported as a match, and a locked extension is told to unlock rather than to approve.",
    source:
      "site/components/mine-console.tsx, site/lib/mine.ts, src/taotell/mechanism/submit.py",
  },
  {
    date: "2026-12-19",
    shown: "19 Dec 2026",
    version: "Mechanism revision: strict skill floor, linear stake, clone cap",
    change:
      "Weight eligibility now requires decayed_score_bp > 7500 (a 50/50 forecast earns zero weight). The concave isqrt(stake) factor and the 2000 bp per-coldkey cap were replaced by linear effective stake (10,000 TAO cap) so splitting a wallet cannot amplify weight. Exact-vector clone clusters are capped at their strongest member's raw weight, unallocated weight burns to UID 0, the runtime HTTP intake enforces server wall-clock windows plus 30s skew, ensure_scores applies the next-round cooldown, and set_weights renews after the weight interval even when the vector matches chain.",
    source: "src/taotell/subnet/scoring.py, src/taotell/subnet/validator.py, src/taotell/subnet/runtime.py, data/attacks/results.json",
  },
  {
    date: "2026-12-07",
    shown: "7 Dec 2026",
    version: "Miner console · receipts",
    change:
      "/mine signs a Commit or Reveal record with the hotkey in the Polkadot.js extension, shows the decoded payload and its exact canonical bytes before signing, and exports a receipt carrying submission_id and nonce. `taotell miner submit --file <receipt> --store <path>` re-verifies the sr25519 signature, the record id, the question's frozen chain_id, the commit/reveal window and duplicates before appending; shared canonical fixtures pin the browser encoder to the Python one. A browser commit is version 1, so a re-commit stays a CLI job.",
    source:
      "src/taotell/mechanism/submit.py, site/lib/canonical.ts, site/components/mine-console.tsx, tests/fixtures/canonical/",
  },
  {
    date: "2026-12-06",
    shown: "6 Dec 2026",
    version: "Contract v2",
    change:
      "Interface contract v2: fixed-point units only, canonical_json for hashing and signing, flat signed records, a miner-chosen submission_id, the one-round cooldown, the frozen weight formula, and the operator-authoritative v1 trust statement.",
    source: "docs/interfaces.md",
  },
  {
    date: "2026-12-06",
    shown: "6 Dec 2026",
    version: "Mechanism v2",
    change:
      "One canonical encoding, sealed question and snapshot documents, signed commit/reveal/resolution/score records, commit–reveal pairing rules, resolution finality through a dispute window, and the consensus dust floor.",
    source: "docs/mechanism.md",
  },
  {
    date: "2026-12-06",
    shown: "6 Dec 2026",
    version: "Questions v2 · schema 2",
    change:
      "The twenty-question registry in two waves, all validated against one pinned mainnet baseline at block 9659014: sixteen chain questions and four price questions, with structured VOID conditions and price settlement one day after chain settlement.",
    source: "docs/questions-v2.md, data/questions/",
  },
  {
    date: "2026-12-05",
    shown: "5 Dec 2026",
    version: "NetUID 674",
    change:
      "Subnet 674 registered on public Bittensor testnet (block 8597537, extrinsic 8597537-0008), activated (8597584-0006), and the miner hotkey registered as UID 1 (8597620-0008).",
    source: "docs/evidence/g1.md §4–§6",
  },
  {
    date: "2026-12-06",
    shown: "6 Dec 2026",
    version: "G1 weights row",
    change:
      "The G1 §10 live lifecycle run pushed its weight commit (extrinsic 8597707-0005) and the row revealed at block 8597956 as Weights[674][0] = {1: 1.0}. This is a separate run from the §12 record set below.",
    source: "docs/evidence/g1.md §10",
  },
  {
    date: "2026-12-06",
    shown: "6 Dec 2026",
    version: "G1 record set",
    change:
      "A reproducible single-question settlement committed under docs/evidence/g1/: finalized resolution, snapshot digests, a five-line journal and verify.json. Brier 400 bp, score 9600 bp, weight 0 because fewer than five questions are finalized.",
    source: "docs/evidence/g1.md §12",
  },
  {
    date: "2026-12-06",
    shown: "6 Dec 2026",
    version: "G2 runtime run",
    change:
      "Six questions finalized (five testnet thresholds and one mainnet Emission formula), 18 scores, 6 evidence joins, store verify ok with a 78-line journal, and a stake-weighted weight push (extrinsic 8600485-0006) that revealed as 0.5 / 0.5 for UIDs 2 and 3.",
    source: "docs/evidence/g2.md",
  },
  {
    date: "2026-12-06",
    shown: "6 Dec 2026",
    version: "Price settlement",
    change:
      "A real Gate.io TAO_USDT daily candle (close 143.4 → 14,340,000,000 e8) fetched, snapshotted, proposed and finalized on testnet. No live score: the schema requires the candle to open after reveals end, so the scoring half is proven with a closed-candle test.",
    source: "docs/evidence/price-live.md",
  },
  {
    date: "2026-12-06",
    shown: "6 Dec 2026",
    version: "Attack harness",
    change:
      "Seven simulated checks with raw results: honest, lazy, copy, sybil, stale and noise pass; collusion is reported not_implemented because v1 has no homogeneous-cluster discount. Simulated results are labelled as such. (Superseded 2026-12-19: collusion now passes with a minimal exact-vector clone-cluster cap, noise asserts zero weight for 50/50, and sybil asserts coldkey splitting cannot increase weight.)",
    source: "docs/evidence/attacks.md",
  },
  {
    date: "2026-12-19",
    shown: "19 Dec 2026",
    version: "Mechanism revision: strict skill floor, linear stake, clone cap",
    change:
      "Weight eligibility now requires decayed_score_bp > 7500 (a 50/50 forecast earns zero weight). The concave isqrt(stake) factor and the 2000 bp per-coldkey cap were replaced by linear effective stake (10,000 TAO cap) so splitting a wallet cannot amplify weight. Exact-vector clone clusters are capped at their strongest member's raw weight, unallocated weight burns to UID 0, the runtime HTTP intake enforces server wall-clock windows plus 30s skew, ensure_scores applies the next-round cooldown, and set_weights renews after the weight interval even when the vector matches chain.",
    source: "src/taotell/subnet/scoring.py, src/taotell/subnet/validator.py, src/taotell/subnet/runtime.py, data/attacks/results.json",
  },
  {
    date: "2026-12-07",
    shown: "7 Dec 2026",
    version: "Verification and receipts",
    change:
      "verify now reports a question before resolves_at as pending (ok=true with n_pending) instead of failing it; a question past resolves_at with no resolution still fails. The export prefers a finalized resolution over a proposed one with the same timestamp, and the commit CLI prints submission_id, commit_hash and the nonce it generated (or was given) so the reveal is reproducible.",
    source: "src/taotell/mechanism/verify.py, src/taotell/api/dataset.py, src/taotell/mechanism/cli.py",
  },
  {
    date: "2026-12-06",
    shown: "6 Dec 2026",
    version: "Licence",
    change:
      "Apache License 2.0, with the project notice and third-party notices for bittensor 11.3.8 and python-socks 3.2.2.",
    source: "LICENSE, NOTICE",
    href: `${REPO_URL}/commit/5da203f`,
  },
  {
    date: "2026-12-19",
    shown: "19 Dec 2026",
    version: "Mechanism revision: strict skill floor, linear stake, clone cap",
    change:
      "Weight eligibility now requires decayed_score_bp > 7500 (a 50/50 forecast earns zero weight). The concave isqrt(stake) factor and the 2000 bp per-coldkey cap were replaced by linear effective stake (10,000 TAO cap) so splitting a wallet cannot amplify weight. Exact-vector clone clusters are capped at their strongest member's raw weight, unallocated weight burns to UID 0, the runtime HTTP intake enforces server wall-clock windows plus 30s skew, ensure_scores applies the next-round cooldown, and set_weights renews after the weight interval even when the vector matches chain.",
    source: "src/taotell/subnet/scoring.py, src/taotell/subnet/validator.py, src/taotell/subnet/runtime.py, data/attacks/results.json",
  },
  {
    date: "2026-12-07",
    shown: "7 Dec 2026",
    version: "Site v2",
    change:
      "Static Next.js site built from the exported JSON: board and question pages, track record, miner explainer, then the documentation, evidence, security, about, FAQ, glossary and legal pages. No third-party script, no client-side page data.",
    source: "site/",
    href: `${REPO_URL}/commits/main/site`,
  },
];

export default function ChangelogDocsPage() {
  return (
    <div className="stack-lg" data-page="docs-changelog">
      <section className="stack">
        <span className="eyebrow">Docs · changelog</span>
        <h1>What changed, and where to check it</h1>
        <p className="lede">
          The repository has no tagged releases. Changes are recorded by date and version name, and
          each row names the file or commit that carries the change, so a reader can compare the
          claim with the code.
        </p>
        <div className="cluster">
          <span className="pill pill--accent">Schema 2 questions</span>
          <span className="pill">Contract v2</span>
          <span className="pill">Mechanism v2</span>
        </div>
      </section>

      <section className="section" aria-labelledby="entries">
        <div className="section__head">
          <h2 id="entries">Revisions</h2>
          <span className="section__note">
            Newest first. A version name describes a scope, not a package release.
          </span>
        </div>
        <Table
          caption="Dates are UTC. The source column is the repository path a reader can open."
          head={["Date", "Scope", "Change", "Source"]}
          rows={ENTRIES.map((entry) => ({
            key: `${entry.version}-${entry.date}`,
            cells: [
              <time key="d" dateTime={entry.date}>
                {entry.shown}
              </time>,
              <strong key="v">{entry.version}</strong>,
              entry.change,
              entry.href ? (
                <a className="mono small" key="s" href={entry.href}>
                  {entry.source}
                </a>
              ) : (
                <span className="mono small" key="s">
                  {entry.source}
                </span>
              ),
            ],
          }))}
        />
      </section>

      <section className="section" aria-labelledby="rules">
        <div className="section__head">
          <h2 id="rules">How a change ships</h2>
        </div>
        <div className="grid grid-2">
          <Card title="Contract first" meta="then code, then tests">
            <p>
              The contract in <span className="mono">docs/interfaces.md</span> and the mechanism in{" "}
              <span className="mono">docs/mechanism.md</span> must agree. A weight change is frozen
              before the evidence run that exercises it; the G2 run is the reference.
            </p>
          </Card>
          <Card title="Evidence is append-only" meta="nothing is retyped">
            <p>
              Each evidence file states the UTC time, the command and the raw output. A later run
              appends a new section; it does not rewrite an earlier result. That is why the old
              pre-fix E2E in G1 §7 is still present as history.
            </p>
          </Card>
        </div>
        <p className="small muted">
          The verifier is the cross-check: <span className="mono">uv run taotell verify --all</span>{" "}
          re-reads the records instead of trusting the changelog. See{" "}
          <Link href="/docs/verify">Verify a score</Link>.
        </p>
      </section>

      <Card title="Not in this changelog">
        <p>
          No mainnet subnet registration, no browser signing release, no write API and no
          statistical near-clone collusion detection (only the minimal exact-vector cluster cap is
          shipped). Those are not shipped, so they are not listed as changes.{" "}
          <Link href="/about">About</Link> states the conditional path to mainnet.
        </p>
      </Card>
    </div>
  );
}
