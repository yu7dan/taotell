import type { Metadata } from "next";
import Link from "next/link";

import { Callout } from "@/components/callout";
import { Card } from "@/components/card";
import { Code } from "@/components/code";
import { MineConsole } from "@/components/mine-console";
import { Pill } from "@/components/pill";
import { Table } from "@/components/table";
import { getQuestion, getQuestions, getStatus } from "@/lib/data";
import { shortHash, stamp } from "@/lib/format";
import type { ConsoleNetwork, ConsoleQuestion } from "@/lib/mine";
import { pageMetadata } from "@/lib/seo";

export const metadata: Metadata = pageMetadata({
  title: "Miner console",
  description:
    "Sign a TaoTell commit or reveal with the hotkey in your Polkadot.js extension: the page shows the canonical payload, exports a signed receipt, and the CLI verifies and stores it. No custody, no server-side signing.",
  path: "/mine",
});

export default function MinePage() {
  const status = getStatus();
  const payload = getQuestions();
  const scoring: ConsoleNetwork = {
    role: "scoring",
    chainId: status.chains.scoring.chain_id,
    label: status.chains.scoring.label,
    genesisHash: status.chains.scoring.genesis_hash,
    rpc: status.chains.scoring.rpc,
    netuid: status.network.netuid ?? null,
    note: "Scores forecasts, sets weights and holds the records.",
  };
  const dataChain: ConsoleNetwork = {
    role: "data",
    chainId: status.chains.data.chain_id,
    label: status.chains.data.label,
    genesisHash: status.chains.data.genesis_hash,
    rpc: status.chains.data.rpc,
    netuid: null,
    note: "Where official questions get their answer, by each question's own chain_id.",
  };

  const questions: ConsoleQuestion[] = payload.questions.map((row) => {
    const detail = getQuestion(row.id);
    return {
      id: row.id,
      title: row.title,
      signable: row.network.signable && Boolean(row.network.chain_id),
      note:
        row.network.signable_note ??
        `This question resolves from ${row.network.source}, so there is no chain to sign for.`,
      chainId: row.network.chain_id,
      chainLabel: row.network.label,
      genesisHash: row.network.genesis_hash,
      explorer: row.network.explorer,
      opensAt: row.opens_at,
      closesAt: row.closes_at,
      revealEndsAt: detail.question.reveal_ends_at ?? null,
      statusLabel: row.status_label,
    };
  });
  const signable = questions.filter((question) => question.signable).length;

  return (
    <div
      className="stack-lg"
      data-page="mine"
      data-surface="signing"
      data-questions={questions.length}
      data-signable={signable}
    >
      <section className="stack">
        <span className="eyebrow">Miner console</span>
        <h1>Sign a forecast with your hotkey</h1>
        <p className="lede">
          The page builds the canonical Commit or Reveal record, shows you the decoded payload and
          its exact bytes, asks the Polkadot.js extension to sign them with your hotkey, and saves a
          signed receipt file. No key material reaches this site and no transaction leaves it.
        </p>
        <div className="cluster">
          <Pill tone="accent">Hotkey only · the coldkey stays in your wallet</Pill>
          <Pill tone="quiet">No account, no server, no cookies</Pill>
          <Pill tone="warn">Nothing is submitted by this page</Pill>
        </div>
      </section>

      <Callout tone="warn" title="A commit receipt is the only way back to the reveal">
        <p>
          The receipt carries <span className="mono">submission_id</span> and{" "}
          <span className="mono">nonce</span>, and the commit record holds nothing but their hash.
          Lose the file and the reveal cannot be reproduced: the forecast scores nothing, and the
          next-round cooldown applies to that hotkey. Download it, keep it, and submit it with the
          command the page prints.
        </p>
      </Callout>

      <MineConsole questions={questions} scoring={scoring} dataChain={dataChain} />

      <section className="section" aria-labelledby="verify">
        <div className="section__head">
          <h2 id="verify">What the CLI checks before it writes anything</h2>
          <span className="section__note">
            {signable} of {payload.questions.length} questions in this store carry a chain_id and can
            be signed.
          </span>
        </div>
        <div className="grid grid-2">
          <Card title="Six checks, in order">
            <ol className="link-list">
              <li>The receipt kind, schema and content address — a file edited after signing fails here.</li>
              <li>The record id and the sr25519 signature over the canonical payload, keyed to the hotkey inside the record.</li>
              <li>The question exists in the store you point at, and its frozen chain_id matches the record.</li>
              <li>The timestamp inside the signed record is inside the commit or reveal window.</li>
              <li>The submission is not already in the store, and a reveal pairs with its stored commit.</li>
              <li>Only then is the record appended, with a journal line, to the store you named.</li>
            </ol>
          </Card>
          <Card title="Run it against your own store">
            <Code
              label="Commit receipt, then the reveal receipt"
              blocks={[
                "taotell miner submit --file taotell-commit-<question>-<id>.json \\\n  --store <path-to-store>",
                "taotell miner submit --file taotell-reveal-<question>-<id>.json \\\n  --store <path-to-store>",
              ]}
            />
            <p className="small muted">
              The store is the directory that holds <span className="mono">questions/</span> and{" "}
              <span className="mono">records/</span> — <span className="mono">data</span> in this
              repository. The command prints one JSON object: the record id, the submission id, the
              nonce and the path it wrote. A refusal writes nothing.
            </p>
          </Card>
        </div>
      </section>

      <section className="section" aria-labelledby="networks">
        <div className="section__head">
          <h2 id="networks">Two networks, shown separately</h2>
          <span className="section__note">
            The signature is bound to the question&apos;s <span className="mono">chain_id</span>; the
            scoring subnet only decides weight. A single &quot;network&quot; badge would produce
            invalid signatures.
          </span>
        </div>
        <Table
          caption={`Genesis hashes read from each chain on ${stamp(status.chains.checked_at)}.`}
          head={["Role", "Chain", "Genesis hash", "Endpoint"]}
          rows={[
            {
              key: "scoring",
              cells: [
                "Scoring subnet",
                `${scoring.label}${scoring.netuid ? ` · NetUID ${scoring.netuid}` : ""}`,
                <span className="mono" key="g">
                  {scoring.genesisHash}
                </span>,
                <span className="mono" key="r">
                  {scoring.rpc ?? "—"}
                </span>,
              ],
            },
            {
              key: "data",
              cells: [
                "Question data",
                dataChain.label,
                <span className="mono" key="g">
                  {dataChain.genesisHash}
                </span>,
                <span className="mono" key="r">
                  {dataChain.rpc ?? "—"}
                </span>,
              ],
            },
          ]}
        />
      </section>

      <div className="grid grid-2">
        <Card title="When the page stops you">
          <ul className="link-list">
            <li>No extension installed → the page says so and points at the CLI path.</li>
            <li>No account in the extension → nothing to sign, and no fallback signer.</li>
            <li>
              Hotkey pinned to the wrong genesis hash → refused, with both hashes and both network
              names on screen.
            </li>
            <li>Commit window closed or not open yet → the payload is a preview only; signing is disabled.</li>
            <li>Non-sr25519 account → refused, because every record is sr25519.</li>
            <li>
              Zero stake is not a blocker: it only means no weight, and the page says that instead of
              inventing a check.
            </li>
          </ul>
        </Card>
        <Card title="What this page cannot do">
          <ul className="link-list">
            <li>It cannot sign on a server, hold a key, or store your receipt.</li>
            <li>It cannot submit a transaction or call a write API: the CLI is the writer.</li>
            <li>It cannot replace an earlier commit: a browser receipt is version 1.</li>
            <li>It cannot load a third-party script, set a cookie or use localStorage on this page.</li>
          </ul>
          <p className="small muted">
            Need the command line instead? The <Link href="/docs/quickstart">quickstart</Link> goes
            from install to a revealed forecast, and{" "}
            <Link href="/docs/cli">the CLI reference</Link> lists every flag.
          </p>
        </Card>
      </div>

      <p className="small muted">
        Console built from the same encoder as the mechanism, pinned by shared fixtures:{" "}
        {shortHash(status.chains.data.genesis_hash)} is the question domain,{" "}
        {shortHash(status.chains.scoring.genesis_hash)} is the scoring subnet.
      </p>
    </div>
  );
}
