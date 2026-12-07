import type { Metadata } from "next";
import Link from "next/link";

import { Callout } from "@/components/callout";
import { Card } from "@/components/card";
import { Code } from "@/components/code";
import { Table } from "@/components/table";
import { getStatus } from "@/lib/data";
import { count } from "@/lib/format";
import { pageMetadata } from "@/lib/seo";

export const metadata: Metadata = pageMetadata({
  title: "Documentation",
  description:
    "The TaoTell documentation map: quickstart, miner and validator guides, CLI, JSON API, question schema, settlement, verification and changelog — written from the repository, not from a private service.",
  path: "/docs",
});

const MAP: { href: string; label: string; answers: string; source: string }[] = [
  {
    href: "/docs/quickstart",
    label: "Quickstart",
    answers: "Install, fund, register a UID, commit, reveal — in order, with the preflight that stops a spend.",
    source: "docs/runbook.md, docs/evidence/g1.md §2–§6, README.md",
  },
  {
    href: "/docs/miner",
    label: "Miner guide",
    answers: "The miner loop, the commit and reveal windows, how a forecast is scored, and what earns weight.",
    source: "docs/mechanism.md §2–§6, docs/interfaces.md §2–§6",
  },
  {
    href: "/docs/validator",
    label: "Validator guide",
    answers: "Run the validator loop, resolve against a pinned snapshot, finalize, score and set weights.",
    source: "docs/runbook.md, docs/mechanism.md §4–§6, README.md",
  },
  {
    href: "/docs/cli",
    label: "CLI reference",
    answers: "Every command, its flags, which surface implements it, and the exit codes.",
    source: "src/taotell/cli.py, src/taotell/mechanism/cli.py",
  },
  {
    href: "/docs/api",
    label: "JSON API",
    answers: "The read-only endpoints, the response envelopes, error codes and the frozen build JSON.",
    source: "docs/interfaces.md §9, README.md, src/taotell/api/",
  },
  {
    href: "/docs/questions",
    label: "Question schema",
    answers: "How a question is written: source, anchor, rule, window, units and structured VOID conditions.",
    source: "docs/interfaces.md §1, docs/questions-v2.md, src/taotell/mechanism/questions_v2.py",
  },
  {
    href: "/docs/settlement",
    label: "Settlement and scoring",
    answers: "Finality, the dispute window, the Brier formula, the weight formula and the edge cases.",
    source: "docs/mechanism.md §4–§6, docs/interfaces.md §5–§6",
  },
  {
    href: "/docs/verify",
    label: "Verify a score",
    answers: "Re-derive one published number from the repository with one command, and see what each check proves.",
    source: "docs/evidence/g1.md §12, docs/evidence/g2.md, docs/evidence/price-live.md",
  },
  {
    href: "/docs/changelog",
    label: "Changelog",
    answers: "Versioned changes: contract v2, mechanism v2, the twenty-question registry, evidence runs and the site.",
    source: "docs/interfaces.md, docs/mechanism.md, docs/questions-v2.md, git history",
  },
];

export default function DocsOverviewPage() {
  const status = getStatus();
  return (
    <div className="stack-lg" data-page="docs-overview">
      <section className="stack">
        <span className="eyebrow">Docs</span>
        <h1>Documentation for miners, validators and readers</h1>
        <p className="lede">
          Ten pages that describe the code in this repository: how a question is written, how a
          forecast is committed and revealed, how a resolution becomes a score, and how to check
          any published number yourself. Every command runs from a clone.
        </p>
        <Callout tone="warn" title="What this documentation is about">
          <p>
            The scoring subnet is Bittensor testnet NetUID {status.network.netuid ?? "674"}; testnet
            TAO has no market value. There are no user funds, no custody, no betting and no write
            API. Anything not implemented is written as not implemented.
          </p>
        </Callout>
      </section>

      <section className="section" aria-labelledby="map">
        <div className="section__head">
          <h2 id="map">The nine pages below, plus this map</h2>
          <span className="section__note">
            Each page names the repository file it was written from, so a disagreement can be traced
            to the source instead of argued about.
          </span>
        </div>
        <Table
          caption="The docs set. Every route is built as a static page, and the sidebar lists all ten."
          head={["Page", "What it answers", "Written from"]}
          rows={MAP.map((row) => ({
            key: row.href,
            cells: [
              <Link key="l" href={row.href}>
                {row.label}
              </Link>,
              row.answers,
              <span className="mono small" key="s">
                {row.source}
              </span>,
            ],
          }))}
        />
      </section>

      <section className="section" aria-labelledby="paths">
        <div className="section__head">
          <h2 id="paths">Read it in the order that fits you</h2>
        </div>
        <div className="grid grid-2">
          <Card title="A miner" meta="zero to a revealed forecast">
            <ol className="link-list">
              <li>
                <Link href="/docs/quickstart">Quickstart</Link> — install, wallet, registration
                burn, commit, reveal.
              </li>
              <li>
                <Link href="/docs/miner">Miner guide</Link> — windows, receipt, cooldown, weight.
              </li>
              <li>
                <Link href="/docs/cli">CLI reference</Link> — the exact flags for each step.
              </li>
            </ol>
          </Card>
          <Card title="A validator or operator" meta="resolve, score, set weights">
            <ol className="link-list">
              <li>
                <Link href="/docs/validator">Validator guide</Link> — the loop and the two networks
                it touches.
              </li>
              <li>
                <Link href="/docs/settlement">Settlement and scoring</Link> — finality and the
                integer formulas.
              </li>
              <li>
                <Link href="/docs/verify">Verify a score</Link> — reproduce a record from the
                repository.
              </li>
            </ol>
          </Card>
          <Card title="A developer" meta="JSON, schemas, errors">
            <ol className="link-list">
              <li>
                <Link href="/docs/api">JSON API</Link> — endpoints, envelopes and status codes.
              </li>
              <li>
                <Link href="/docs/questions">Question schema</Link> — the data a client reads.
              </li>
              <li>
                <Link href="/docs/changelog">Changelog</Link> — what changed and when.
              </li>
            </ol>
          </Card>
          <Card title="A skeptic" meta="prove one number">
            <ol className="link-list">
              <li>
                <Link href="/evidence">Evidence</Link> — G1, G2, the attack checks and the price
                rehearsal.
              </li>
              <li>
                <Link href="/docs/verify">Verify a score</Link> — one command per claim.
              </li>
              <li>
                <Link href="/security">Security and limits</Link> — what the mechanism does not
                defend.
              </li>
            </ol>
          </Card>
        </div>
      </section>

      <section className="section" aria-labelledby="state">
        <div className="section__head">
          <h2 id="state">What is live in this build</h2>
          <span className="section__note">
            Counts read from the signed record store at build time. A zero is a real state, not a
            missing page.
          </span>
        </div>
        <div className="grid grid-2">
          <Card title="The network" meta={`NetUID ${status.network.netuid ?? "—"}`}>
            <dl className="facts">
              <dt>Scoring subnet</dt>
              <dd>{status.chains.scoring.label} · NetUID {status.network.netuid ?? "—"}</dd>
              <dt>Question data chain</dt>
              <dd>{status.chains.data.label}</dd>
              <dt>Questions</dt>
              <dd>{count(status.counts.questions)} official questions in two waves</dd>
              <dt>Settled</dt>
              <dd>{count(status.counts.settled)} official settlements at this build</dd>
            </dl>
          </Card>
          <Card title="The repository is the reference" meta="build inputs">
            <p>
              These pages describe the code that produced the data, not a separate specification.
              The export behind this site is one command:
            </p>
            <Code
              label="Export the site build"
              blocks={["uv run taotell build-site --data data --out build --format json"]}
            />
            <p className="small muted">
              The build stamp is {status.generated_at}; the newest record is{" "}
              {status.updated_at ?? "none"}.
            </p>
          </Card>
        </div>
      </section>

      <Callout tone="plain" title="Not claimed here">
        <p>
          The subnet is not on mainnet, the browser signing console is not live, the API is
          GET-only, and the v1 mechanism has no collusion discount. Each gap is stated on the page
          where a reader would look for it, and in <Link href="/security">Security and limits</Link>.
        </p>
      </Callout>

      <div className="doc-next">
        <span>
          Next: <Link href="/docs/quickstart">Quickstart — zero to a submitted forecast</Link>
        </span>
        <span>
          <Link href="/evidence">Evidence</Link> · <Link href="/glossary">Glossary</Link>
        </span>
      </div>
    </div>
  );
}
