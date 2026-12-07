import type { Metadata } from "next";
import Link from "next/link";

import { Callout } from "@/components/callout";
import { Card } from "@/components/card";
import { Code } from "@/components/code";
import { Table } from "@/components/table";
import { pageMetadata } from "@/lib/seo";

export const metadata: Metadata = pageMetadata({
  title: "JSON API",
  description:
    "The TaoTell read-only API: GET endpoints, success and error envelopes, error codes, pagination rules and the frozen build JSON the static site renders.",
  path: "/docs/api",
});

const ERRORS: { code: string; http: string }[] = [
  { code: "invalid_question", http: "400" },
  { code: "question_closed", http: "409" },
  { code: "already_committed", http: "409" },
  { code: "not_revealed", http: "409" },
  { code: "not_found", http: "404" },
  { code: "rate_limited", http: "429" },
  { code: "internal", http: "500" },
];

export default function ApiDocsPage() {
  return (
    <div className="stack-lg" data-page="docs-api">
      <section className="stack">
        <span className="eyebrow">Docs · API</span>
        <h1>A read-only JSON API</h1>
        <p className="lede">
          Questions, consensus, records, miners and health, all GET. There is no write endpoint and
          no forecast transaction: commits and reveals are signed JSON records, not HTTP requests.
        </p>
        <div className="cluster">
          <span className="pill pill--accent">GET only</span>
          <span className="pill">One envelope for every response</span>
          <span className="pill pill--warn">429 code reserved; no limiter implemented</span>
        </div>
      </section>

      <section className="section" aria-labelledby="endpoints">
        <div className="section__head">
          <h2 id="endpoints">Endpoints</h2>
          <span className="section__note">
            Paths from docs/interfaces.md §9. Query parameters are shown with their defaults.
          </span>
        </div>
        <Table
          head={["Method and path", "Query", "Returns"]}
          rows={[
            {
              key: "questions",
              cells: [
                <span className="mono" key="p">
                  GET /questions
                </span>,
                <span className="mono small" key="q">
                  status=open · limit=50 (max 100) · cursor
                </span>,
                "The question list with a next cursor. The contract does not fix an ordering beyond the opaque cursor.",
              ],
            },
            {
              key: "question",
              cells: [
                <span className="mono" key="p">
                  GET /questions/:id
                </span>,
                "—",
                "One question: source, anchor, rule, windows, VOID conditions and status.",
              ],
            },
            {
              key: "consensus",
              cells: [
                <span className="mono" key="p">
                  GET /questions/:id/consensus
                </span>,
                "—",
                "The integer consensus statistics: n, median, mean, p25, p75, stake mode and total stake.",
              ],
            },
            {
              key: "records",
              cells: [
                <span className="mono" key="p">
                  GET /questions/:id/records
                </span>,
                <span className="mono small" key="q">
                  limit=50 (max 100) · cursor
                </span>,
                "Signed commits, reveals, resolutions and scores for one question.",
              ],
            },
            {
              key: "miner",
              cells: [
                <span className="mono" key="p">
                  GET /miners/:hotkey
                </span>,
                "—",
                "One miner: submissions and scores keyed by the hotkey.",
              ],
            },
            {
              key: "calibration",
              cells: [
                <span className="mono" key="p">
                  GET /miners/:hotkey/calibration
                </span>,
                "—",
                "The calibration view for one hotkey.",
              ],
            },
            {
              key: "health",
              cells: [
                <span className="mono" key="p">
                  GET /health
                </span>,
                "—",
                "Runtime health for the process serving the store.",
              ],
            },
          ]}
        />
      </section>

      <section className="section" aria-labelledby="envelope">
        <div className="section__head">
          <h2 id="envelope">Envelopes</h2>
          <span className="section__note">
            <span className="mono">updated_at</span> is the newest record time. A client can cache by
            it instead of polling blindly.
          </span>
        </div>
        <div className="grid grid-2">
          <Card title="Success" meta="HTTP 200">
            <Code
              label="Shape"
              blocks={[
                '{\n  "ok": true,\n  "data": {},\n  "updated_at": "2026-12-13T00:10:00Z",\n  "next_cursor": null\n}',
              ]}
            />
          </Card>
          <Card title="Error" meta="the listed HTTP status">
            <Code
              label="Shape"
              blocks={[
                '{\n  "ok": false,\n  "error": {\n    "code": "question_closed",\n    "message": "question is closed",\n    "details": { "question_id": "..." }\n  }\n}',
              ]}
            />
          </Card>
        </div>
        <Table
          caption="Error codes and the HTTP status each maps to. The contract fixes these two values and does not define a longer message per code, so this page does not invent one."
          head={["Code", "HTTP"]}
          rows={ERRORS.map((row) => ({
            key: row.code,
            cells: [
              <span className="mono" key="c">
                {row.code}
              </span>,
              row.http,
            ],
          }))}
        />
      </section>

      <section className="section" aria-labelledby="paging">
        <div className="section__head">
          <h2 id="paging">Pagination and limits, exactly as written</h2>
        </div>
        <div className="grid grid-2">
          <Card title="Pagination">
            <ul className="link-list">
              <li>
                <span className="mono">limit</span> is capped at 100.
              </li>
              <li>
                <span className="mono">cursor</span> is opaque; a client must not parse it.
              </li>
              <li>
                <span className="mono">next_cursor</span> is null on the last page.
              </li>
            </ul>
          </Card>
          <Card title="Caching and polling">
            <p>
              The server sends <span className="mono">Cache-Control: no-store</span> on JSON
              responses; the contract defines no caching policy beyond{" "}
              <span className="mono">updated_at</span>. The{" "}
              <span className="mono">rate_limited</span> (429) code is reserved, but no limiter is
              implemented, so this page does not state a numeric limit. The static build is the
              stable publication path for this site.
            </p>
          </Card>
        </div>
      </section>

      <section className="section" aria-labelledby="transport">
        <div className="section__head">
          <h2 id="transport">How a forecast is actually submitted</h2>
          <span className="section__note">
            This is the v1 design: signed records, not transactions.
          </span>
        </div>
        <div className="grid grid-2">
          <Card title="Path A · CLI" meta="works today">
            <p>
              <span className="mono">taotell miner commit</span> and{" "}
              <span className="mono">taotell miner reveal</span> write canonical signed JSON records
              to the store. This route always works.
            </p>
          </Card>
          <Card title="Path B · browser" meta="signing surface">
            <p>
              <Link href="/mine">/mine</Link> builds the same record, shows the decoded payload and
              both chain hashes, has the Polkadot.js extension sign it with the hotkey, and exports a
              receipt. The miner then runs{" "}
              <span className="mono">taotell miner submit --file receipt.json</span>, which verifies
              the signature, the question&apos;s record domain, the window in the record and at
              arrival before it appends anything.
            </p>
          </Card>
        </div>
        <Callout tone="warn" title="POST /forecasts is deferred, not available">
          <p>
            The hosted-miner ingest endpoint is documented as post-v1 and is not implemented:
          </p>
          <Code
            label="Deferred"
            blocks={["POST /forecasts   Authorization: Bearer <hosted-miner-key>"]}
          />
          <p>
            There is no write endpoint today, and this page does not present one as live.
          </p>
        </Callout>
      </section>

      <section className="section" aria-labelledby="build">
        <div className="section__head">
          <h2 id="build">The static build JSON</h2>
          <span className="section__note">
            This site renders at build time from the exporter, not from a browser fetch.
          </span>
        </div>
        <div className="grid grid-2">
          <Card title="Publish contract" meta="build/*.json">
            <Code
              label="Export"
              blocks={["uv run taotell build-site --data data --out build --format json"]}
            />
            <ul className="link-list">
              <li>
                <span className="mono">build/questions.json</span> — board rows, counts, waves.
              </li>
              <li>
                <span className="mono">build/questions/&lt;id&gt;.json</span> — one question detail.
              </li>
              <li>
                <span className="mono">build/scores.json</span> — settled rows, calibration,
                leaderboard.
              </li>
              <li>
                <span className="mono">build/status.json</span> — network, chains, counts, sample
                settlement.
              </li>
            </ul>
          </Card>
          <Card title="Serve it locally" meta="read-only">
            <Code
              label="Shell"
              blocks={[
                "uv run taotell serve --data data --web web --port 8080\n# http://127.0.0.1:8080/",
              ]}
            />
            <p className="small muted">
              The live Python API is not deployed. The deployed static site carries a frozen,
              read-only copy under <span className="mono">web/api/</span>;{" "}
              <span className="mono">web/</span> is a pinned snapshot, not a live view.
            </p>
          </Card>
        </div>
      </section>

      <Card title="Where to go next">
        <p>
          The shapes a client reads are defined in <Link href="/docs/questions">Question schema</Link>{" "}
          and <Link href="/docs/settlement">Settlement and scoring</Link>. To check a response
          against the store, use <Link href="/docs/verify">Verify a score</Link>.
        </p>
      </Card>

      <div className="doc-next">
        <span>
          Next: <Link href="/docs/questions">Question schema</Link>
        </span>
        <span>
          <Link href="/docs/cli">CLI reference</Link> ·{" "}
          <Link href="/docs/settlement">Settlement</Link>
        </span>
      </div>
    </div>
  );
}
