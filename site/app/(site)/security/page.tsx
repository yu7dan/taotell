import type { Metadata } from "next";
import Link from "next/link";

import { Callout } from "@/components/callout";
import { Card } from "@/components/card";
import { Code } from "@/components/code";
import { Pill } from "@/components/pill";
import { Table } from "@/components/table";
import { getStatus } from "@/lib/data";
import { REPO_URL } from "@/lib/routes";
import { pageMetadata } from "@/lib/seo";

export const metadata: Metadata = pageMetadata({
  title: "Security and limits",
  description:
    "The TaoTell v1 trust boundary: operator-authoritative weights, minimal exact-vector collusion cap, testnet only, no custody, simulated attack results, and exactly how to disclose a problem.",
  path: "/security",
});

export default function SecurityPage() {
  const status = getStatus();
  return (
    <div className="stack-lg" data-page="security">
      <section className="stack">
        <span className="eyebrow">Security</span>
        <h1>Boundaries, stated before the claim</h1>
        <p className="lede">
          TaoTell v1 is operator-validator authoritative, ships a minimal exact-vector clone-cluster
          collusion cap, and runs on testnet with no user funds. Each limit below is implemented or
          omitted in code, recorded in the repository, and shown here rather than left for a reader
          to discover.
        </p>
        <div className="cluster">
          <Pill tone="warn">Operator-authoritative v1</Pill>
          <Pill tone="warn">Collusion: exact-vector cap only</Pill>
          <Pill tone="accent">Testnet · no funds</Pill>
          <Pill tone="quiet">No custody</Pill>
        </div>
      </section>

      <section className="section" aria-labelledby="boundaries">
        <div className="section__head">
          <h2 id="boundaries">The boundaries</h2>
          <span className="section__note">
            A boundary is a statement about what the code does, not a promise about what it will do.
          </span>
        </div>
        <Table
          head={["Boundary", "State", "What it means for a reader"]}
          rows={[
            {
              key: "operator",
              cells: [
                "Weights are operator-authoritative",
                <Pill key="p" tone="warn">
                  v1 limit
                </Pill>,
                "Independent validators can reproduce scores from the records, but the operator's attestation is the one used for weights. This is not a fully decentralized validator set.",
              ],
            },
            {
              key: "collusion",
              cells: [
                "Collusion defense",
                <Pill key="p" tone="warn">
                  Exact-vector cap only
                </Pill>,
                "Miners with identical finalized score vectors are grouped and the cluster's combined raw weight is capped at its strongest member's raw weight. Statistical near-clone or correlated-strategy detection is not implemented.",
              ],
            },
            {
              key: "testnet",
              cells: [
                "Network",
                <Pill key="p" tone="accent">
                  Testnet
                </Pill>,
                `Scoring runs on Bittensor testnet NetUID ${status.network.netuid ?? "674"}. Testnet TAO has no market value, and no mainnet subnet is registered.`,
              ],
            },
            {
              key: "funds",
              cells: [
                "User funds and custody",
                <Pill key="p" tone="accent">
                  None
                </Pill>,
                "There is no deposit, no order book, no outcome token and no server-side signing. The only spend in the flow is a testnet UID registration burn the user initiates.",
              ],
            },
            {
              key: "write",
              cells: [
                "Write API",
                <Pill key="p" tone="accent">
                  None
                </Pill>,
                "The API is GET-only. Commits and reveals are signed JSON records: the browser console signs them with your hotkey and exports a receipt, and the CLI verifies that receipt before appending it.",
              ],
            },
            {
              key: "coldkey",
              cells: [
                "Coldkey exposure",
                <Pill key="p" tone="accent">
                  None in the page
                </Pill>,
                "The console asks the Polkadot.js extension for a signing account, never for a seed or a private key, and nothing is signed on a server or stored by the site. It cannot tell a hotkey from a coldkey and does not check UID registration or stake: the record names whichever address signs, so use the hotkey you registered.",
              ],
            },
            {
              key: "audit",
              cells: [
                "Third-party audit",
                <Pill key="p" tone="warn">
                  None recorded
                </Pill>,
                "The repository records no external security audit or formal verification. Read the code and the evidence; do not infer an audit from a passing harness.",
              ],
            },
          ]}
        />
      </section>

      <section className="section" aria-labelledby="defends">
        <div className="section__head">
          <h2 id="defends">What the mechanism does defend</h2>
        </div>
        <div className="grid grid-2">
          <Card title="Copying an open forecast" meta="simulated pass">
            <p>
              Before the close only <span className="mono">sha256(canonical_json(preimage))</span> is
              public. A commit at or after <span className="mono">closes_at</span> is rejected, and a
              revealed forecast cannot be copied without one&apos;s own commit (
              <span className="mono">NoSubmission</span>).
            </p>
          </Card>
          <Card title="Selective reveal" meta="windows + cooldown">
            <p>
              A reveal is accepted only in{" "}
              <span className="mono">[closes_at, reveal_ends_at)</span>. A committed-but-unrevealed
              submission scores nothing and makes the hotkey ineligible for every question in the
              next round.
            </p>
          </Card>
          <Card title="Sybil weight" meta="simulated pass">
            <p>
              Weight uses linear uncapped stake, so splitting one wallet across hotkeys or coldkeys
              with the same total stake and skill cannot increase weight: there is no sqrt
              concavity and no per-hotkey/per-coldkey cap to evade. Identical exact-score-vector
              clones are additionally capped by their cluster. The coldkey is still resolved from
              the metagraph at the anchor; a missing mapping is an error rather than a synthetic
              fallback.
            </p>
          </Card>
          <Card title="Stale and lazy submissions" meta="simulated pass">
            <p>
              A reveal before the close is rejected, a commit after the close is rejected, and a
              missed reveal produces the next-round cooldown. Each result is recomputed from signed
              records.
            </p>
          </Card>
        </div>
        <p className="small muted">
          The checks are simulated, not live exploit runs. Raw results and the exact commands are in{" "}
          <Link href="/evidence">Evidence</Link>.
        </p>
      </section>

      <section className="section" aria-labelledby="disclosure">
        <div className="section__head">
          <h2 id="disclosure">Disclosure</h2>
        </div>
        <div className="grid grid-2">
          <Card title="How to report a problem" meta="the only channel recorded">
            <p>
              The repository publishes no dedicated security contact, no bug bounty and no email
              address. The only public channel recorded in this project is the repository itself:
            </p>
            <Code label="Repository" blocks={[REPO_URL]} />
            <p className="small muted">
              Open an issue with the smallest reproduction you can, and mark it clearly if it is a
              vulnerability. Do not include a mnemonic, a private key or a wallet file in any report.
            </p>
          </Card>
          <Card title="What to include" meta="useful, not required">
            <ul className="link-list">
              <li>The question id, record id or command that reproduces it.</li>
              <li>The store path and the output of <span className="mono">taotell verify</span>.</li>
              <li>
                Whether the problem is in a signed record, the scoring arithmetic, the runtime or the
                static site.
              </li>
            </ul>
            <p className="small muted">
              No response time or reward is promised, because none is recorded.
            </p>
          </Card>
        </div>
      </section>

      <section className="section" aria-labelledby="non-goals">
        <div className="section__head">
          <h2 id="non-goals">Non-goals</h2>
        </div>
        <div className="grid grid-3">
          <Card title="Not a financial product">
            <p>
              No betting, no funds, no yield and no financial advice. Testnet emissions are not
              income and are not presented as a return.
            </p>
          </Card>
          <Card title="Not a market dashboard">
            <p>
              The board shows forecasts and outcomes. It does not offer a price, an order book or a
              token.
            </p>
          </Card>
          <Card title="Not an audit">
            <p>
              A green <span className="mono">verify</span> means the records are consistent and
              signed. It does not certify the operator, the questions or the absence of bugs.
            </p>
          </Card>
        </div>
      </section>

      <Callout tone="warn" title="If you are looking for a guarantee">
        <p>
          There is none in v1 beyond reproducible records. The honest summary is: testnet, no funds,
          operator-authoritative weights, and only a minimal exact-vector collusion cap (no
          statistical near-clone detection). If that is not acceptable for your use, do not rely on
          this deployment.
        </p>
        <p>
          The legal statement and licence are on <Link href="/legal">Legal and licence</Link>.
        </p>
      </Callout>

      <div className="doc-next">
        <span>
          Next: <Link href="/legal">Legal and licence</Link>
        </span>
        <span>
          <Link href="/evidence">Evidence</Link> · <Link href="/docs/verify">Verify a score</Link>
        </span>
      </div>
    </div>
  );
}
