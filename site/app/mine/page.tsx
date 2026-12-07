import type { Metadata } from "next";
import Link from "next/link";

import { Callout } from "@/components/callout";
import { Card } from "@/components/card";
import { Code } from "@/components/code";
import { Pill } from "@/components/pill";
import { Table } from "@/components/table";
import { getStatus } from "@/lib/data";
import { shortHash, stamp } from "@/lib/format";
import { pageMetadata } from "@/lib/seo";

export const metadata: Metadata = pageMetadata({
  title: "Miner console",
  description:
    "TaoTell's browser signing surface: your hotkey signs canonical Commit and Reveal records in the Polkadot.js extension, the page exports a receipt, and nothing is submitted by the site.",
  path: "/mine",
});

export default function MinePage() {
  const status = getStatus();
  const network = status.network;

  return (
    <div className="stack-lg" data-page="mine" data-surface="explainer">
      <section className="stack">
        <span className="eyebrow">Miner console</span>
        <h1>Miner console — a signing surface, not a wallet</h1>
        <p className="lede">
          The page that builds a canonical Commit or Reveal record, shows you the decoded payload,
          asks your Polkadot.js extension to sign it with the hotkey, and exports a signed receipt
          file. No keys reach this site and no transaction leaves it.
        </p>
        <div className="cluster">
          <Pill tone="warn">Not live in this build</Pill>
          <Pill tone="quiet">Coming next</Pill>
          <Pill tone="accent">Hotkey only · coldkey stays away</Pill>
        </div>
      </section>

      <Callout tone="warn" title="Use the CLI today">
        <p>
          The console is not implemented yet: this page describes it so the miner entry point has
          no dead button. Until it ships, the working route is{" "}
          <Link href="/docs/quickstart">the quickstart</Link>, which goes from install to a revealed
          forecast.
        </p>
      </Callout>

      <section className="section" aria-labelledby="truth">
        <div className="section__head">
          <h2 id="truth">What the console can and cannot do</h2>
          <span className="section__note">
            v1 has no forecast extrinsic and no write API: a forecast is a signed JSON record, not
            a chain transaction.
          </span>
        </div>
        <div className="grid grid-2">
          <Card title="It will do">
            <ul className="link-list">
              <li>Build the canonical Commit/Reveal record for one question.</li>
              <li>Show the decoded payload and both chain hashes before you sign.</li>
              <li>Ask the extension for an sr25519 signature with your hotkey.</li>
              <li>Export a signed receipt file you keep.</li>
            </ul>
          </Card>
          <Card title="It will never do">
            <ul className="link-list">
              <li>Ask for a seed, a mnemonic or the coldkey.</li>
              <li>Sign on a server, or store your receipt.</li>
              <li>Submit a transaction or call a write API.</li>
              <li>Load third-party scripts on the signing page.</li>
            </ul>
          </Card>
        </div>
      </section>

      <section className="section" aria-labelledby="networks">
        <div className="section__head">
          <h2 id="networks">Two networks, shown separately</h2>
          <span className="section__note">
            The signed payload uses the question&apos;s <code className="code--inline">chain_id</code>;
            the subnet only scores it. A single &quot;network&quot; badge would produce invalid
            signatures, so both hashes are displayed.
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
                `${status.chains.scoring.label}${network.netuid ? ` · NetUID ${network.netuid}` : ""}`,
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
                "Question data",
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

      <section className="section" aria-labelledby="flow">
        <div className="section__head">
          <h2 id="flow">The planned flow</h2>
        </div>
        <ol className="steps">
          <li>
            <Card title="1 · Connect the extension" meta="no key material leaves it">
              <p>
                The page calls the Polkadot.js extension, lists accounts, and asks you to pick a
                <strong> hotkey</strong>. The coldkey is not requested and is not accepted.
              </p>
            </Card>
          </li>
          <li>
            <Card title="2 · Pick a question" meta="window aware">
              <p>
                Only questions inside their commit window are selectable. The page states the
                question&apos;s <span className="mono">chain_id</span> and shows the matching genesis
                hash next to the signing button.
              </p>
            </Card>
          </li>
          <li>
            <Card title="3 · Compose and decode" meta="you see exactly what you sign">
              <p>
                Probability, reason and nonce are composed into the canonical record (NFC, sorted
                keys, integers only). The decoded payload is shown in full before signing.
              </p>
            </Card>
          </li>
          <li>
            <Card title="4 · Sign in the extension" meta="sr25519">
              <p>
                The extension signs the payload hash. The page verifies the signature against the
                hotkey and refuses to continue on a mismatch.
              </p>
            </Card>
          </li>
          <li>
            <Card title="5 · Export the receipt" meta="required before you continue">
              <p>
                You download a receipt file holding the signed record, the{" "}
                <span className="mono">submission_id</span> and the{" "}
                <span className="mono">nonce</span>. The reveal flow will only accept that file.
              </p>
            </Card>
          </li>
          <li>
            <Card title="6 · Submit with the CLI" meta="ships with the console">
              <p>
                You hand the receipt to the CLI —{" "}
                <code className="code--inline">taotell miner submit --file receipt.json</code> — which
                stores it and prints where it landed. That command ships with the console, not in
                this build.
              </p>
            </Card>
          </li>
        </ol>
      </section>

      <div className="grid grid-2">
        <Card title="Failures are stated, not smoothed over">
          <ul className="link-list">
            <li>No extension installed → the page says so and links the CLI path.</li>
            <li>No account in the extension → nothing to sign, no fallback.</li>
            <li>Wrong network for the selected question → blocked, with the expected hash.</li>
            <li>Commit window closed → the question is not selectable.</li>
            <li>Hotkey not registered as a UID → warning before signing.</li>
            <li>Zero stake → allowed; it earns no weight, and the page says that.</li>
          </ul>
        </Card>
        <Card title="Receipts are load-bearing">
          <p>
            A commit receipt carries the <span className="mono">submission_id</span> and{" "}
            <span className="mono">nonce</span>. Lose it and the reveal is impossible: the forecast
            scores nothing and the next-round cooldown applies. The CLI prints both (plus{" "}
            <span className="mono">commit_hash</span>) and generates the nonce if you omit it; save
            the printed values before closing the terminal. The console will require the download
            before it lets you continue, and it will say so in place rather than in a tooltip.
          </p>
          <p className="small muted">
            Re-commits are versioned. A new commit before the close replaces the earlier one; the
            latest pre-close version is scored. Warnings appear after the close, never as a block on
            a legitimate re-commit.
          </p>
        </Card>
      </div>

      <Card title="Today&apos;s equivalent, in the CLI">
        <Code
          label="Commit, then reveal with the receipt values"
          blocks={[
            'uv run taotell miner commit --question <question-id> \\\n  --wallet-name <wallet-name> --hotkey miner \\\n  --probability-bp 7200 --reason "<one sentence>"',
            'uv run taotell miner reveal --question <question-id> \\\n  --wallet-name <wallet-name> --hotkey miner \\\n  --submission-id <submission-id> --probability-bp 7200 \\\n  --reason "<same reason>" --nonce <printed-nonce>',
          ]}
        />
        <p>
          <Link href="/docs/quickstart">Full quickstart</Link> · testnet{" "}
          {network.network ?? "Bittensor testnet"} · NetUID {network.netuid ?? "—"} · genesis{" "}
          {shortHash(status.chains.scoring.genesis_hash)}
        </p>
      </Card>
    </div>
  );
}
