import type { Metadata } from "next";
import Link from "next/link";

import { Callout } from "@/components/callout";
import { Card } from "@/components/card";
import { Code } from "@/components/code";
import { Table } from "@/components/table";
import { pageMetadata } from "@/lib/seo";

export const metadata: Metadata = pageMetadata({
  title: "CLI reference",
  description:
    "Every TaoTell command, its flags and the exit codes: doctor, build-site, serve, question, miner, validator, resolve, finalize, score, verify, consensus, weights and the mechanism-only tools.",
  path: "/docs/cli",
});

const PRODUCT: { command: string; flags: string; what: string }[] = [
  {
    command: "taotell --version",
    flags: "—",
    what: "Print the installed version and exit 0.",
  },
  {
    command: "taotell doctor",
    flags: "--network test|finney|local · --web <dir> · --data <dir>",
    what: "Print one JSON object: version, Python, bittensor, the endpoint for the network and the record store it can read. Offline-safe; it does not probe the chain.",
  },
  {
    command: "taotell build-site",
    flags: "--out build · --format json · --now <RFC3339> · --label <text> · --sample <dir> · --data <dir>",
    what: "Export build/*.json for this site. Only the JSON format is supported here. --now pins the observation instant; --sample points at the evidence store used for the worked settlement.",
  },
  {
    command: "taotell serve",
    flags: "--host 127.0.0.1 · --port 8080 · --web <dir> · --data <dir>",
    what: "Serve the read-only JSON API, optionally next to a static site directory.",
  },
  {
    command: "taotell question add",
    flags: "--file <json> · --force",
    what: "Seal and add one frozen question file to the store.",
  },
  {
    command: "taotell question list",
    flags: "—",
    what: "List the questions in the store, one JSON object.",
  },
  {
    command: "taotell question show",
    flags: "--question <id>",
    what: "Show one question with its records.",
  },
  {
    command: "taotell miner commit",
    flags:
      "--question <id> · --keypair-uri <uri> OR --wallet-name <name> --hotkey <name> · --probability-bp <0..10000> or --probability <0..1> · --reason <text> · --nonce <64 hex> · --submission-id <32 hex> · --anchor validator_log|chain · --tx-hash <hash>",
    what: "Sign and write a commit record before closes_at. The key comes from --keypair-uri, or from a bittensor wallet on disk with --wallet-name/--hotkey (no mnemonic in the shell). If --nonce is omitted the CLI generates one and prints it with submission_id and commit_hash. --anchor chain requires --tx-hash.",
  },
  {
    command: "taotell miner reveal",
    flags:
      "--question <id> · --keypair-uri <uri> OR --wallet-name <name> --hotkey <name> · --submission-id <id> · --probability-bp or --probability · --reason <text> · --nonce <64 hex>",
    what: "Sign and write a reveal in [closes_at, reveal_ends_at). The reveal must recompute the commit from the same probability, reason and nonce, so keep the nonce the commit printed.",
  },
  {
    command: "taotell miner submit",
    flags: "--file <receipt.json> · --store <dir> (default: --data, ./data)",
    what: "Append a receipt exported by the browser console. The CLI verifies the receipt envelope, the record id, the sr25519 signature over the canonical payload, the question's record domain, the timestamp inside the record, the arrival time and duplicates before it writes; a refusal writes nothing and exits 1 with a stable code. Arrival is a real check: a commit that arrives after closes_at, or a reveal after reveal_ends_at, is refused even if the signer's own created_at says otherwise (2 minutes of clock-drift tolerance, ARRIVAL_TOLERANCE_MINUTES). A commit receipt also carries the preimage, and the CLI checks that its domain, nonce, reason and probability hash to the signed commit, so the reveal stays possible.",
  },
  {
    command: "taotell miner status",
    flags: "--hotkey <hotkey> · --data <dir>",
    what: "Read-only: the forecasts, reveals and scores for one hotkey. Writes nothing.",
  },
  {
    command: "taotell miner run",
    flags: "--data <dir> · --validator-url <url> · --wallet-name <name> · --hotkey <name> · --seed <n> · --poll <seconds>",
    what: "Run the miner loop. The runtime parser is the authority for these flags; the list is the one used in docs/runbook.md.",
  },
  {
    command: "taotell validator run",
    flags:
      "--data <dir> · --network test|finney|local · --netuid <n> · --wallet-name <name> · --hotkey <name> · --port <port> · --dispute-seconds <n> · --poll <seconds>",
    what: "Run the validator loop: resolve, finalize, score and push weights. One writer per record store.",
  },
  {
    command: "taotell resolve",
    flags:
      "--question <id> · --snapshot <file> · --operator-uri <uri> · --supersede · --dispute-window-hours <n> (default 24)",
    what: "Propose a resolution against a pinned snapshot. The snapshot's sha256 and state hash are stored with it.",
  },
  {
    command: "taotell finalize",
    flags: "--question <id> · --operator-uri <uri>",
    what: "Promote a proposed resolution to finalized after the dispute window.",
  },
  {
    command: "taotell score",
    flags: "--question <id> · --operator-uri <uri> · --stakes <json>",
    what: "Write the Brier scores for a finalized question.",
  },
  {
    command: "taotell verify",
    flags: "--question <id> or --all",
    what: "Re-check signatures, the journal, attestations, snapshots and resolution arithmetic. Exit 1 on a failing check.",
  },
  {
    command: "taotell consensus",
    flags: "--question <id> · --stake-cap <tao>",
    what: "Publish the consensus statistics for one question.",
  },
  {
    command: "taotell weights",
    flags: "--coldkeys <json>",
    what: "Compute the weight report from the store.",
  },
];

const MECHANISM: { command: string; flags: string; what: string }[] = [
  {
    command: "record",
    flags: "--question <id>",
    what: "Print the records for one question.",
  },
  {
    command: "show",
    flags: "--question <id>",
    what: "Show one question document.",
  },
  {
    command: "snapshot",
    flags:
      "--date <date> · --network mainnet|test|local · --endpoint <url> · --netuids <csv> · --pairs <csv> · --candle-date <date> · --suffix <text>",
    what: "Capture and save a chain snapshot and the requested exchange candles.",
  },
  {
    command: "baseline",
    flags:
      "--network mainnet|test|local · --endpoint <url> · --netuids <csv> · --pairs <csv> · --block <n> · --candle-date <date>",
    what: "Build the sealed baseline artifact for the question registry.",
  },
  {
    command: "questions-v2",
    flags: "--dir <dir> · --baseline <file>",
    what: "Validate the twenty schema-2 questions and settle them against the pinned baseline.",
  },
  {
    command: "attacks",
    flags: "--out <dir> (default data/attacks)",
    what: "Run the seven simulated attack checks and write raw results plus results.json.",
  },
  {
    command: "loop",
    flags:
      "--netuid <n> · --field <name> · --op <op> · --threshold <n> · --network <net> · --close-after <s> · --resolve-after <s> · --stake <tao> · --hotkeys <n> · --poll-seconds <s>",
    what: "Live signed demo loop. It writes under the data root you pass, not the official registry.",
  },
];

function CommandTable({ rows }: { rows: { command: string; flags: string; what: string }[] }) {
  return (
    <Table
      head={["Command", "Flags", "What it does"]}
      rows={rows.map((row) => ({
        key: row.command,
        cells: [
          <span className="mono" key="c">
            {row.command}
          </span>,
          <span className="mono small" key="f">
            {row.flags}
          </span>,
          row.what,
        ],
      }))}
    />
  );
}

export default function CliDocsPage() {
  return (
    <div className="stack-lg" data-page="docs-cli">
      <section className="stack">
        <span className="eyebrow">Docs · CLI</span>
        <h1>Command reference</h1>
        <p className="lede">
          One entry point, <span className="mono">taotell</span>. One-shot commands print one JSON
          object and never prompt; <span className="mono">serve</span> and the{" "}
          <span className="mono">miner run</span>/<span className="mono">validator run</span> loops
          print operational output instead. A failed check exits non-zero.
        </p>
        <div className="cluster">
          <span className="pill pill--accent">0 success</span>
          <span className="pill">1 check failed</span>
          <span className="pill pill--warn">2 usage or missing component</span>
        </div>
      </section>

      <Callout tone="plain" title="Two surfaces, one implementation">
        <p>
          The <span className="mono">taotell</span> command dispatches to the mechanism for
          question, miner, resolution, scoring and verification work. The tools that have no product
          wrapper — snapshot, baseline, questions-v2, record, attacks and the demo loop — are run
          directly:
        </p>
        <Code
          label="Mechanism entry point"
          blocks={["PYTHONPATH=src uv run python -m taotell.mechanism.cli <command> ..."]}
        />
        <p className="small muted">
          There is no second implementation: a record written by either surface is the same record.
        </p>
      </Callout>

      <section className="section" aria-labelledby="product">
        <div className="section__head">
          <h2 id="product">The taotell commands</h2>
          <span className="section__note">
            Global flags: <span className="mono">--data</span> (default{" "}
            <span className="mono">data</span>) and <span className="mono">--version</span>.
          </span>
        </div>
        <CommandTable rows={PRODUCT} />
      </section>

      <section className="section" aria-labelledby="mechanism">
        <div className="section__head">
          <h2 id="mechanism">Mechanism-only commands</h2>
          <span className="section__note">
            Also accept <span className="mono">--data</span> and{" "}
            <span className="mono">--now &lt;RFC3339&gt;</span> before the command name.
          </span>
        </div>
        <CommandTable rows={MECHANISM} />
      </section>

      <section className="section" aria-labelledby="exit">
        <div className="section__head">
          <h2 id="exit">Exit codes and output</h2>
        </div>
        <div className="grid grid-2">
          <Card title="Exit codes" meta="src/taotell/cli.py">
            <dl className="facts">
              <dt>0</dt>
              <dd>Success. The JSON object may still contain a false value for a specific check.</dd>
              <dt>1</dt>
              <dd>A check failed, for example a record that does not verify.</dd>
              <dt>2</dt>
              <dd>Usage error, or a component the branch does not include. Nothing was run.</dd>
            </dl>
          </Card>
          <Card title="When a component is missing" meta="one line, no traceback">
            <p>
              A delegated command imports the mechanism lazily. If the module is not installed, the
              command prints{" "}
              <span className="mono">
                {`{"ok": false, "error": "… needs the mechanism workstream … Nothing was run."}`}
              </span>{" "}
              and exits 2.
            </p>
          </Card>
        </div>
      </section>

      <Card title="A full miner run in order" meta="the commands, not a script">
        <Code
          label="Shell"
          blocks={[
            "uv sync\nuv run taotell doctor --network test\n\nuv run taotell question list --data data\n\nuv run taotell miner commit --question <id> \\\n  --wallet-name <wallet-name> --hotkey miner \\\n  --probability-bp 7200 --reason \"one sentence\"\n\nuv run taotell miner reveal --question <id> \\\n  --wallet-name <wallet-name> --hotkey miner \\\n  --submission-id <printed-id> --probability-bp 7200 \\\n  --reason \"one sentence\" --nonce <printed-nonce>\n\nuv run taotell miner status --hotkey <hotkey> --data data",
          ]}
        />
        <p>
          The step-by-step version, with the registration cost and the windows, is in{" "}
          <Link href="/docs/quickstart">Quickstart</Link> and{" "}
          <Link href="/docs/miner">Miner guide</Link>.
        </p>
      </Card>

      <div className="doc-next">
        <span>
          Next: <Link href="/docs/api">JSON API</Link>
        </span>
        <span>
          <Link href="/docs/quickstart">Quickstart</Link> ·{" "}
          <Link href="/docs/miner">Miner guide</Link>
        </span>
      </div>
    </div>
  );
}
