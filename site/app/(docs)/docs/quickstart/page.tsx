import type { Metadata } from "next";
import Link from "next/link";

import { Callout } from "@/components/callout";
import { Card } from "@/components/card";
import { Code } from "@/components/code";
import { Pill } from "@/components/pill";
import { Table } from "@/components/table";
import { getStatus } from "@/lib/data";
import { count, shortHash, stamp } from "@/lib/format";
import { pageMetadata } from "@/lib/seo";

export const metadata: Metadata = pageMetadata({
  title: "Miner quickstart",
  description:
    "Zero to a submitted forecast on TaoTell testnet: install, wallet, testnet TAO, register a UID, commit, reveal — with the preflight that stops you before you burn TAO.",
  path: "/docs/quickstart",
});

export default function QuickstartPage() {
  const status = getStatus();
  const network = status.network;
  const netuid = network.netuid ?? 674;

  return (
    <div className="stack-lg" data-page="quickstart">
      <section className="stack">
        <span className="eyebrow">Docs · quickstart</span>
        <h1>Zero to a submitted forecast</h1>
        <p className="lede">
          The CLI path from a clean checkout to a revealed forecast on testnet NetUID {netuid}, in
          order, with the preflight that stops you before you spend TAO.
        </p>
        <div className="cluster">
          <Pill tone="accent">Path A · CLI · works today</Pill>
          <Pill tone="quiet">
            Path B · <Link href="/mine">browser signing</Link>
          </Pill>
          <Pill tone="warn">Testnet · no funds at stake</Pill>
        </div>
      </section>

      <Callout tone="warn" title="Read this before you start">
        <p>
          Two different networks are involved and they are not interchangeable. Your wallet lives
          on <strong>Bittensor testnet</strong> (scoring subnet NetUID {netuid}); the questions
          resolve against <strong>mainnet chain state</strong> or a Gate.io candle. Your commit
          payload names the question&apos;s chain, not the subnet&apos;s.
        </p>
        <p>
          Testnet TAO has no market value, but registering a UID burns some, and there is{" "}
          <strong>no working public faucet</strong> — see step 3.
        </p>
      </Callout>

      <Card title="1 · Install and check what your machine sees">
        <Code
          label="Shell"
          blocks={[
            "git clone https://github.com/yu7dan/taotell && cd taotell\nuv sync\nuv run taotell doctor --network test",
          ]}
        />
        <p>
          <code className="code--inline">doctor</code> prints one JSON object: the taotell version,
          the Python it runs on, the bittensor version, the record store it can read (question
          count, record count) and the endpoint for <code className="code--inline">--network test</code>.
          If bittensor is null, the install is incomplete — stop here.
        </p>
        <p className="small muted">
          <code className="code--inline">python-socks[asyncio]</code> is a hard dependency:
          bittensor reaches the chain over websockets, and a SOCKS system proxy fails without it.
        </p>
      </Card>

      <Card title="2 · Wallet: coldkey holds TAO, hotkey signs forecasts">
        <Code
          label="Shell"
          blocks={[
            "uv run btcli wallet create --wallet <wallet-name> --wallet-hotkey miner\nuv run btcli wallet balance --wallet <wallet-name>",
          ]}
        />
        <dl className="deflist">
          <dt>Coldkey</dt>
          <dd>
            Holds TAO and pays the registration burn. It stays in your wallet directory and, in the
            browser console, never enters the page.
          </dd>
          <dt>Hotkey</dt>
          <dd>
            Signs commit and reveal records. This is the account to choose in the miner console;
            the page cannot tell a hotkey from a coldkey, so pick this one.
          </dd>
        </dl>
        <p>
          The miner commands below read the signing key straight from this wallet with{" "}
          <span className="mono">--wallet-name &lt;wallet-name&gt; --hotkey miner</span>. That keeps
          the mnemonic out of the shell history: the CLI loads the keypair object from{" "}
          <span className="mono">~/.bittensor/wallets/</span> and never prints or asks for the seed.
          The alternative{" "}
          <span className="mono">--keypair-uri &lt;sr25519-uri&gt;</span> is for a development URI
          such as <span className="mono">//Alice</span>; never paste a real mnemonic into a command
          line or a shell history file.
        </p>
      </Card>

      <Card title="3 · Testnet TAO: a funded transfer, not a faucet">
        <p>
          The public testnet faucet returns 404 and the testnet explorer has no faucet form; the
          faucet extrinsic is only compiled into local chains. Recorded with raw output in{" "}
          <span className="mono">docs/evidence/g1.md</span> §3. The only route is a transfer from
          an account that already holds testnet TAO.
        </p>
        <Code
          label="Ask for a transfer to your coldkey address (shown by `btcli wallet list`)"
          blocks={[
            "uv run btcli wallet list --wallet <wallet-name>\nuv run btcli wallet balance --wallet <wallet-name>",
          ]}
        />
        <p>
          For this hackathon, ask the TaoTell team for a testnet transfer — the operator funded the
          G1 run this way with 2 TAO, and every later step was fee-only.
        </p>
        <Callout tone="warn" title="Budget for the burn, not the forecast">
          <p>
            Registering a UID burns testnet TAO (it floats — check it before you commit to it). The
            G1 miner hotkey was registered for 855,594,986 rao (≈0.856 TAO): the cost was read at
            block 8,597,617 and the registration landed in extrinsic 8597620-0008. The run started
            from 2 TAO. A forecast commit itself costs no stake: a zero-stake hotkey can submit, it
            just earns no weight.
          </p>
        </Callout>
      </Card>

      <Card title="4 · Preflight the registration before you burn anything">
        <Code
          label="Cost and a dry run (no --confirm means nothing is submitted)"
          blocks={[
            "uv run btcli subnets burn-cost 674 --network test\nuv run python scripts/g1/03-register-neurons.py --network test --netuid 674 \\\n  --wallet-name <wallet-name> --hotkeys miner",
          ]}
        />
        <p>
          The dry run prints the cost, your coldkey balance and the hotkey ss58; it submits nothing.
          Continue only if `coldkey_balance_rao` covers the burn plus fees.
        </p>
        <Code
          label="Register the hotkey as a UID on NetUID 674"
          blocks={[
            "uv run python scripts/g1/03-register-neurons.py --network test --netuid 674 \\\n  --wallet-name <wallet-name> --hotkeys miner --confirm",
          ]}
        />
        <p className="small muted">
          The result shows <span className="mono">uid_after</span> and an extrinsic id. No UID, no
          score — an unregistered hotkey&apos;s commit is still recorded but can never be scored.
        </p>
      </Card>

      <Card title="5 · Pick a question inside its window">
        <Code
          label="Board and CLI show the same question set"
          blocks={["uv run taotell question list --data data"]}
        />
        <p>
          Each question has <span className="mono">opens_at</span>,{" "}
          <span className="mono">closes_at</span>, <span className="mono">reveal_ends_at</span> and{" "}
          <span className="mono">resolves_at</span>. Commit only before{" "}
          <span className="mono">closes_at</span>; reveal after the close and before{" "}
          <span className="mono">reveal_ends_at</span>. Miss either window and the forecast scores
          nothing.
        </p>
        <p>
          <Link href="/board">The board</Link> is the same data, grouped by wave.
        </p>
      </Card>

      <Card title="6 · Commit, and keep the receipt">
        <Code
          label="Commit (before closes_at)"
          blocks={[
            'uv run taotell miner commit --question <question-id> \\\n  --wallet-name <wallet-name> --hotkey miner \\\n  --probability-bp 7200 --reason "<one sentence>"',
          ]}
        />
        <p>
          The command prints <span className="mono">submission_id</span>,{" "}
          <span className="mono">commit_hash</span> and <span className="mono">nonce</span>. If you
          omit <span className="mono">--nonce</span>, the CLI generates one and prints it; it is
          never written into the commit record, which stores only the hash. Save the printed{" "}
          <span className="mono">submission_id</span> and <span className="mono">nonce</span> — they
          are the receipt, and the reveal is a hash check against them.
        </p>
        <Callout tone="danger" title="Losing the receipt loses the forecast">
          <p>
            Without the <span className="mono">submission_id</span> and{" "}
            <span className="mono">nonce</span> the reveal is impossible: the forecast scores
            nothing and the hotkey is ineligible for every question in the next round. Save both
            values outside the shell history before you close the terminal. The browser console will
            export exactly this receipt as a file and require the download before it continues.
          </p>
        </Callout>
      </Card>

      <Card title="7 · Reveal, then check your own record">
        <Code
          label="Reveal (after the close, before reveal_ends_at)"
          blocks={[
            'uv run taotell miner reveal --question <question-id> \\\n  --wallet-name <wallet-name> --hotkey miner \\\n  --submission-id <submission-id> --probability-bp 7200 \\\n  --reason "<same reason>" --nonce <printed-nonce>',
          ]}
        />
        <Code
          label="Status: your forecasts, reveals and scores"
          blocks={["uv run taotell miner status --hotkey <hotkey> --data data"]}
        />
        <p>
          Re-commits are versioned: a second commit before the close replaces the first, and the
          latest pre-close version is what gets scored. A warning after the close means the window
          is gone, not that you did something wrong.
        </p>
      </Card>

      <div className="grid grid-2">
        <Card title="What you earn on testnet" meta="no monetary value">
          <p>
            Weights are relative and emissions on testnet have no market value. Eligibility starts
            at five finalized questions and a score strictly above the 7500 bp 50/50 floor; raw
            weight = (decayed score − 7500 bp) × linear stake, with exact-vector clones sharing a
            cluster cap and unallocated weight burned to UID 0.
          </p>
          <p className="small muted">
            Registration is a burn (a cost), forecast submission is free (a signal). Those are
            different steps and different risks.
          </p>
        </Card>
        <Card title="Verify before you trust">
          <Code label="Repository record store" blocks={[status.verify.record_store]} />
          <p className="small muted">
            Run it from the repository root. Before the first resolution it prints{" "}
            <span className="mono">ok=true</span> with <span className="mono">n_pending=20</span>,
            not a failure; a question past its <span className="mono">resolves_at</span> with no
            resolution is the failure case. Build {stamp(status.generated_at)} · questions{" "}
            {count(status.counts.questions)} · settled {count(status.counts.settled)} · genesis{" "}
            {shortHash(status.chains.scoring.genesis_hash)}.
          </p>
        </Card>
      </div>

      <Card title="Path B: browser signing" meta="same records, signed in your extension">
        <p>
          <Link href="/mine">The miner console</Link> builds the same canonical Commit/Reveal record
          in the page, has your Polkadot.js extension sign it with the hotkey, shows the decoded
          payload first, and exports a signed receipt file. You then submit that file with{" "}
          <code className="code--inline">taotell miner submit --file receipt.json --store data</code>,
          which re-checks the signature, the question&apos;s record domain, the timestamp in the
          record, the arrival time and duplicates before appending anything. Nothing is signed or
          submitted by the site.
        </p>
        <p className="small muted">
          The console needs the Polkadot.js extension: without it the page cannot sign and says so.
          If you cannot install it, stay on Path A — the CLI signs the same records and needs no
          browser.
        </p>
        <Table
          head={["Surface", "Status", "What it proves"]}
          rows={[
            {
              key: "cli",
              cells: [
                "CLI (this page)",
                <Pill key="p" tone="accent">
                  live
                </Pill>,
                "The complete path, end to end, recorded as signed JSON",
              ],
            },
            {
              key: "browser",
              cells: [
                "Browser signing console",
                <Pill key="p" tone="accent">
                  live
                </Pill>,
                "Same records, signed in your extension, receipt exported locally",
              ],
            },
          ]}
        />
      </Card>
    </div>
  );
}
