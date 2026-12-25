import { useEffect, useState } from "react";

import { METRICS, forecast } from "../../../api/_lib.js";
import { REPO } from "../../lib/app";
import { minerName } from "../../lib/data";
import { pct, thousands, when } from "../../lib/format";
import { BrandIcon, type BrandName } from "../../ui/brandIcons";
import {
  ARCHIVE,
  DRAND,
  H2,
  In,
  Json,
  LOOPS,
  Note,
  Pending,
  Plain,
  RUNGS,
  SCHEDULE_DEFAULTS,
  SHEET,
  Sh,
  Src,
  Step,
  Steps,
  Table,
  Tag,
  Word,
  batchDays,
  dateTime,
  daysText,
  factoryOf,
  liveState,
  percent,
  revealDelay,
  windowDays,
  word,
  zOf,
  type Ctx,
  type Page,
} from "./kit";

/* Build and verify: the HTTP API, the MCP server, the badge, verification, and
   every constant. Endpoints, fields and statuses are those of portal/api/*.js. */

const FILE = "build.tsx";

const metricList = Object.keys(METRICS);
const code = (text: string) => <code key={text}>{text}</code>;
const codes = (items: string[]) =>
  items.map((item, index) => (
    <span key={item}>
      {index > 0 && (index === items.length - 1 ? " or " : ", ")}
      <code>{item}</code>
    </span>
  ));

/* ---------- HTTP API ---------- */

type Sample = { state: "loading" } | { state: "done"; body: Record<string, unknown> } | { state: "error"; message: string };

/** The forecast endpoint's own code, run in this tab against the published files. */
function useForecastSample(ready: boolean, netuid: number, level: number | null): Sample {
  const [sample, setSample] = useState<Sample>({ state: "loading" });
  useEffect(() => {
    if (!ready) return;
    let cancelled = false;
    setSample({ state: "loading" });
    const request = { headers: { host: window.location.host, "x-forwarded-proto": window.location.protocol.replace(":", "") } };
    forecast(request, { source: "live", netuid, metric: "moving_price", horizon: "24h", level: level ?? undefined }).then(
      (body) => !cancelled && setSample({ state: "done", body }),
      (error: unknown) => !cancelled && setSample({ state: "error", message: error instanceof Error ? error.message : String(error) }),
    );
    return () => {
      cancelled = true;
    };
  }, [ready, netuid, level]);
  return sample;
}

function HttpApi({ ctx }: { ctx: Ctx }) {
  const { origin, example } = ctx;
  const sample = useForecastSample(ctx.liveSubnets.data !== null || ctx.liveSubnets.error !== null, example.netuid, example.level);
  const call = `${origin}/api/forecast?netuid=${example.netuid}&metric=moving_price&horizon=24h${example.level === null ? "" : `&at_or_above=${example.level}`}`;
  const adopted = ctx.live?.miners.some((miner) => miner.coefficient > 0) ?? false;
  return (
    <>
      <p>
        Three GET endpoints. They hold no data of their own: every answer is read from the same published files the site reads, so it can always be checked
        against them. Responses allow any origin and are cached for a few seconds.
      </p>

      <H2 id="forecast">GET /api/forecast</H2>
      <p>The probability that a metric ends at or above a level. Exact at the round’s five thresholds, linear between them.</p>
      <Table
        head={["Parameter", "Type", "Meaning"]}
        rows={[
          [code("netuid"), "integer", `Subnet id. Required. Rounds cover the ${factoryOf(ctx).subnets} subnets with the most emission.`],
          [code("metric"), "string", <>{codes(metricList)}. Default <code>moving_price</code>.</>],
          [code("horizon"), "string", <><code>24h</code> for every metric, <code>6h</code> for emission. Default <code>24h</code>.</>],
          [code("at_or_above"), "number", "Level in TAO (TAO per block for emission). Default: the value at the round’s open."],
          [code("source"), "string", <><code>live</code> (default) or <code>replay</code>.</>],
        ]}
      />
      <Sh title="request" text={`curl "${call}"`} />
      {sample.state === "done" ? (
        <div className="dscroll">
          <Json title="200 · application/json" text={JSON.stringify(sample.body, null, 1)} />
        </div>
      ) : sample.state === "error" ? (
        <div className="empty" style={{ marginBottom: 20 }}>
          <b>The example response could not be built</b>
          {sample.message}
        </div>
      ) : (
        <Pending what="The example response" lines={6} />
      )}
      <p className="dcap">
        Built in this tab by the endpoint’s own code (<Src path="portal/api/_lib.js" />) from the published file it reads, so it is what the request above
        returns for the latest read model.
      </p>
      <Note warn>
        While a round’s sheets are still timelocked, <code>sealed</code> is <code>true</code> and <code>probability</code> is the public reference. Nobody,
        including this API, can read the miners’ answers early.
        {ctx.live && !adopted ? " In the live season no miner is past the gate yet, so the two are equal after the unlock as well." : ""}
      </Note>
      <Table
        wrap
        head={["Field", "Meaning"]}
        rows={[
          [code("probability"), "The oracle’s probability that the metric is at or above the level at the resolve time, between 0 and 1."],
          [code("reference"), "The public reference at the same level: the number every miner has to beat."],
          [code("sealed"), "True while the round’s sheets are timelocked."],
          [code("note"), "Whether the level is one of the round’s thresholds or was interpolated."],
          [code("question"), "The question in words, with the level and the resolve time."],
          [<>{code("at_or_above")}, {code("value_at_open")}, {code("unit")}</>, "The level asked, the metric at the round’s open block, and the unit of both."],
          [code("volatility_scale"), "The subnet’s scale for this metric and horizon, as a fraction. The ladder’s levels are multiples of it."],
          [<>{code("round")}, {code("opens_at")}, {code("resolves_at")}</>, "The round the answer came from and its times."],
          [code("ladder"), "The round’s levels for this subnet and metric: level, oracle probability, reference, and outcome once resolved."],
          [code("verify"), "Where to check it: the round’s read-model file, the bundle directory for a live round, and the Verify tab."],
        ]}
      />
      <p>Beyond the outermost levels the curve is closed at five scales from the opening value, at 99.5% below and 0.5% above.</p>

      <H2 id="subnet">GET /api/subnet</H2>
      <p>Every family’s forecast for one subnet in its latest round, with the oracle’s Brier score against the reference on that subnet.</p>
      <Table
        head={["Parameter", "Type", "Meaning"]}
        rows={[
          [code("netuid"), "integer", "Subnet id. Leave it out for the list of subnets that have been in a round."],
          [code("source"), "string", <><code>live</code> (default) or <code>replay</code>.</>],
        ]}
      />
      <Sh title="request" text={`curl "${origin}/api/subnet?netuid=${example.netuid}"`} />
      <Table
        wrap
        head={["Field", "Meaning"]}
        rows={[
          [<>{code("netuid")}, {code("round")}, {code("rounds")}</>, "The subnet, the latest round it was in, and how many rounds it has been in."],
          [code("resolved_questions"), "Questions about this subnet that have resolved."],
          [<>{code("oracle_brier")}, {code("reference_brier")}</>, "Mean squared error of the oracle and of the reference on them. Lower is better; null until something resolves."],
          [
            code("families"),
            <>
              One entry per family, keyed like <code>moving_price_24h</code>: <code>value_at_open</code>, <code>p_at_or_above_open</code> (null while sealed),{" "}
              <code>reference</code>, <code>sealed</code>, with the label, unit and horizon.
            </>,
          ],
        ]}
      />

      <H2 id="round">GET /api/round</H2>
      <p>A round’s phase and times, and the sheets sealed, admitted and rejected with reasons.</p>
      <Table
        head={["Parameter", "Type", "Meaning"]}
        rows={[
          [code("index"), "integer", "Round index. Default: the latest round."],
          [code("source"), "string", <><code>live</code> (default) or <code>replay</code>.</>],
        ]}
      />
      <Sh title="request" text={`curl "${origin}/api/round"`} />
      <Table
        wrap
        head={["Field", "Meaning"]}
        rows={[
          [<>{code("index")}, {code("phase")}</>, <>The round and where it stands: {codes(["open", "sealed", "revealed", "resolved"])}.</>],
          [<>{code("opens_at")}, {code("closes_at")}, {code("reveals_at")}</>, "The schedule times of the round."],
          [<>{code("questions")}, {code("sealed")}, {code("admitted")}</>, "How many questions, and how many sheets were on chain at the close and admitted. The counts are null until read."],
          [code("rejected"), "Hotkey to reason, for every sheet that was on chain and not admitted."],
          [code("resolved_horizons"), "The horizons, in hours, whose outcomes have been read."],
          [<>{code("open_round")}, {code("next_round_opens_at")}, {code("schedule")}</>, "The round open for sealing, if any, when the next one opens, and the season’s schedule."],
          [<>{code("questions_file")}, {code("read_model")}</>, "The round’s question file in the bundle (live only) and its read-model file."],
        ]}
      />

      <H2 id="errors">Errors</H2>
      <p>
        An error is JSON with <code>"ok": false</code> and an <code>error</code> message.
      </p>
      <Table
        head={["Status", "When"]}
        rows={[
          ["400", "A parameter is missing or not one of the listed values: an unknown metric, a horizon the metric does not have, a level that is not a positive number."],
          ["404", "The subnet has not been in a round, it has no ladder for that metric and horizon, or there is no such round."],
          ["502", "The published read model could not be fetched. Retry in a few seconds."],
        ]}
      />

      <H2 id="files">Or read the files</H2>
      <p>The read model and the evidence bundle are plain JSON on the same host. The API adds nothing to them.</p>
      <Plain
        title="read model"
        text={`${origin}/data/live/summary.json
${origin}/data/live/subnets.json
${origin}/data/live/subnets/${example.netuid}.json
${origin}/data/live/rounds/00000.json
${origin}/data/live/bundle/rounds/00000/round.json
${origin}/data/live/bundle.tar.gz`}
      />
      <p>
        Replace <code>live</code> with <code>replay</code> for the replay of mainnet history; only the live season has the one-file archive. What each
        bundle file holds is on{" "}
        <In to="/docs/verify#the-evidence-bundle">Verify an epoch</In>.
      </p>
    </>
  );
}

/* ---------- MCP server ---------- */

const TOOL_ROWS: [string, string, string][] = [
  ["get_forecast", "netuid, metric; optional horizon, at_or_above, source", "A probability for a subnet, metric and level: the same body as GET /api/forecast."],
  ["get_dtao_signals", "optional limit (1..16), source", "Actionable dTAO radar: 24h moving-price downside risk (deregistration watch), emission shifts and pool reserve flows."],
  ["list_subnets", "optional source", "The subnets that have been in a round, with the probability of ending at or above the opening value for each family, and the oracle’s Brier score on each."],
  ["get_round", "optional index, source", "Phase, times and sheets of the latest or a given round."],
  ["track_record", "optional source", "Brier against the reference by family, calibration bins, and what the latest window removed, paid and burned."],
  ["explain_weight", "optional hotkey, source", "Why a miner has the weight it has: skill, gate, share of its deviation adopted, sheets admitted and rejected. Without a hotkey: every miner."],
];

const MCP_CLIENTS: { id: "claude-code" | "codex" | "cursor" | "claude-desktop" | "windsurf" | "gemini-cli"; name: string; icon: BrandName }[] = [
  { id: "claude-code", name: "Claude Code", icon: "claudecode" },
  { id: "codex", name: "Codex", icon: "codex" },
  { id: "cursor", name: "Cursor", icon: "cursor" },
  { id: "claude-desktop", name: "Claude Desktop", icon: "claude" },
  { id: "windsurf", name: "Windsurf", icon: "windsurf" },
  { id: "gemini-cli", name: "Gemini CLI", icon: "geminicli" },
];

function McpServer({ ctx }: { ctx: Ctx }) {
  const { origin, example } = ctx;
  const [clientTab, setClientTab] = useState<(typeof MCP_CLIENTS)[number]["id"]>("claude-code");
  const [probe, setProbe] = useState<{ state: "idle" | "loading" | "done" | "error"; text: string }>({ state: "idle", text: "" });
  const rpc = (id: number, name: string, args: Record<string, unknown>) =>
    `curl -s ${origin}/api/mcp -H 'content-type: application/json' \\\n  -d '${JSON.stringify({ jsonrpc: "2.0", id, method: "tools/call", params: { name, arguments: args } })}'`;

  const runLiveProbe = async () => {
    setProbe({ state: "loading", text: "" });
    try {
      const response = await fetch(`${origin}/api/mcp`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/call", params: { name: "get_dtao_signals", arguments: { limit: 2, source: "live" } } }),
      });
      const json = await response.json();
      const inner = json?.result?.content?.[0]?.text ?? JSON.stringify(json, null, 2);
      setProbe({ state: "done", text: inner });
    } catch (error) {
      setProbe({ state: "error", text: error instanceof Error ? error.message : String(error) });
    }
  };

  return (
    <>
      <p>
        One URL gives an agent {word(TOOL_ROWS.length)} tools. The server is stateless and read-only: every call is answered from the published read model,
        so an agent gets exactly what the site shows. No API key, no account.
      </p>

      <H2 id="connect">1-minute setup</H2>
      <div className="agent-tabs" role="group" aria-label="MCP client" style={{ marginBottom: 14 }}>
        {MCP_CLIENTS.map((client) => (
          <button key={client.id} type="button" className="agent-tab" aria-pressed={clientTab === client.id} onClick={() => setClientTab(client.id)}>
            <BrandIcon name={client.icon} size={15} />
            <span>{client.name}</span>
          </button>
        ))}
      </div>
      {clientTab === "claude-code" && (
        <>
          <Sh title="Run once in terminal · Claude Code" text={`claude mcp add --transport http taotell ${origin}/api/mcp`} />
          <p className="dcap">Verify with <code>claude mcp list</code>, then ask Claude: “Check TaoTell dTAO signals for the highest deregistration risk.”</p>
        </>
      )}
      {clientTab === "codex" && (
        <>
          <Sh title="Run once in terminal · OpenAI Codex CLI" text={`codex mcp add taotell --url ${origin}/api/mcp`} />
          <p className="dcap">Registers TaoTell in <code>~/.codex/config.toml</code> so Codex can call <code>get_dtao_signals</code> and <code>get_forecast</code> natively.</p>
        </>
      )}
      {clientTab === "cursor" && (
        <>
          <Json title="~/.cursor/mcp.json (or .cursor/mcp.json)" text={`{\n  "mcpServers": {\n    "taotell": {\n      "url": "${origin}/api/mcp"\n    }\n  }\n}`} />
          <p className="dcap">Save the file and reload Cursor MCP servers in Settings → Tools &amp; MCP. All six tools appear automatically.</p>
        </>
      )}
      {clientTab === "claude-desktop" && (
        <>
          <Json
            title="~/Library/Application Support/Claude/claude_desktop_config.json"
            text={`{\n  "mcpServers": {\n    "taotell": {\n      "command": "npx",\n      "args": ["-y", "mcp-remote", "${origin}/api/mcp"]\n    }\n  }\n}`}
          />
          <p className="dcap">Restart Claude Desktop after saving. Uses the standard remote HTTP bridge with no API key.</p>
        </>
      )}
      {clientTab === "windsurf" && (
        <>
          <Json title="~/.codeium/windsurf/mcp_config.json" text={`{\n  "mcpServers": {\n    "taotell": {\n      "serverUrl": "${origin}/api/mcp"\n    }\n  }\n}`} />
          <p className="dcap">Save and click Refresh in Cascade’s MCP drawer. All six TaoTell tools appear with zero auth.</p>
        </>
      )}
      {clientTab === "gemini-cli" && (
        <>
          <Json title="~/.gemini/settings.json" text={`{\n  "mcpServers": {\n    "taotell": {\n      "httpUrl": "${origin}/api/mcp"\n    }\n  }\n}`} />
          <p className="dcap">Add under <code>mcpServers</code> in Gemini CLI settings to expose all six oracle tools.</p>
        </>
      )}
      <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap", margin: "10px 0 16px" }}>
        <span className="small dim">Also compatible with:</span>
        <span className="chip" style={{ height: 26, padding: "0 9px", fontSize: 12 }}>
          <BrandIcon name="cline" size={13} />
          Cline
        </span>
        <span className="chip" style={{ height: 26, padding: "0 9px", fontSize: 12 }}>
          <BrandIcon name="copilot" size={13} />
          GitHub Copilot
        </span>
        <span className="chip" style={{ height: 26, padding: "0 9px", fontSize: 12 }}>
          <BrandIcon name="mcp" size={13} />
          Any MCP HTTP client
        </span>
      </div>

      <div className="card" style={{ padding: 16, margin: "18px 0" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
          <div>
            <b>Test the live MCP endpoint right here</b>
            <p className="small dim" style={{ margin: "4px 0 0" }}>
              Sends a real JSON-RPC 2.0 <code>tools/call</code> for <code>get_dtao_signals</code> to <code>{origin}/api/mcp</code>.
            </p>
          </div>
          <button type="button" className="btn btn-sm btn-primary" disabled={probe.state === "loading"} onClick={() => void runLiveProbe()}>
            {probe.state === "loading" ? "Calling…" : "Call get_dtao_signals"}
          </button>
        </div>
        {probe.state === "done" && (
          <div className="dscroll" style={{ marginTop: 12 }}>
            <Json title="200 · live MCP response" text={probe.text} />
          </div>
        )}
        {probe.state === "error" && (
          <p className="small bad" style={{ marginTop: 10 }}>
            Request failed: {probe.text}
          </p>
        )}
      </div>

      <p>
        The server speaks JSON-RPC 2.0 over POST and answers <code>initialize</code>, <code>ping</code>, <code>tools/list</code> and{" "}
        <code>tools/call</code>. A batch is an array. A GET returns the server’s name and tool list.
      </p>

      <H2 id="tools">Tools</H2>
      <Table head={["Tool", "Arguments", "Returns"]} rows={TOOL_ROWS.map(([name, args, returns]) => [code(name), args, returns])} />
      <p>
        <code>metric</code> is {codes(metricList)}. <code>source</code> is <code>live</code> (default) or <code>replay</code>. A tool result is one text
        block of JSON; a failed lookup comes back with <code>isError: true</code> and the reason, not as a transport error.
      </p>
      <Note>
        <b>Call <code>track_record</code> before relying on a number.</b> The server’s own instructions say so, and the answer tells an agent which
        families the oracle is good at and which it is not.
      </Note>

      <H2 id="an-example-session">An example session</H2>
      <p>An agent deciding where to move stake needs three calls. Without a client, they are three POSTs.</p>
      <Steps>
        <Step title="What is covered">
          <Sh text={rpc(1, "list_subnets", {})} />
          <p>One row per subnet, with the probability that each metric ends at or above today’s value.</p>
        </Step>
        <Step title="One number">
          <Sh text={rpc(2, "get_forecast", { netuid: example.netuid, metric: "moving_price" })} />
          <p>
            The probability that the moving price of {example.name} ends at or above its value at the round’s open, with the ladder it was read from and
            where to verify it.
          </p>
        </Step>
        <Step title="How much to trust it">
          <Sh text={rpc(3, "track_record", { source: "replay" })} />
          <p>
            Brier scores by family and the calibration bins. <code>source: "replay"</code> asks for the replay of mainnet history
            {liveState(ctx) === "no-epoch" ? "; the live season has no scored epoch yet" : ""}.
          </p>
        </Step>
      </Steps>
      <Table
        head={["JSON-RPC error", "When"]}
        rows={[
          [code("-32700"), "The body is not JSON. HTTP status 400."],
          [code("-32601"), "The method is not one of the four above."],
          [code("-32602"), "The tool name is not one of the six."],
        ]}
      />
    </>
  );
}

/* ---------- badge ---------- */

function Badge({ ctx }: { ctx: Ctx }) {
  const { origin, example } = ctx;
  const [failed, setFailed] = useState(false);
  const path = `/api/badge?netuid=${example.netuid}&metric=moving_price`;
  return (
    <>
      <p>
        An SVG badge for a README or a dashboard: the probability that a metric of a subnet ends at or above its value at the round’s open. It is drawn on
        each request from the same read model as everything else.
      </p>
      <div className="panel fig">
        <div className="panel-bar">
          <span className="path">
            badge / <b>{example.name}, moving price</b>
          </span>
        </div>
        <div className="dbadge">
          {failed ? (
            <span className="dim">The preview needs the deployed API; this host serves the static site only.</span>
          ) : (
            <img src={path} alt={`TaoTell badge for subnet ${example.netuid}, moving price`} height={22} onError={() => setFailed(true)} />
          )}
        </div>
        <div className="fig-cap">Left: the subnet, the metric and the horizon. Right: the probability, with an arrow for “at or above the open”.</div>
      </div>

      <H2 id="embed">Embed</H2>
      <Sh title="markdown" text={`[![TaoTell forecast](${origin}${path})](${origin}/app/ask)`} />
      <Sh title="html" text={`<a href="${origin}/app/ask"><img src="${origin}${path}" alt="TaoTell forecast" height="22"></a>`} />
      <Table
        head={["The badge shows", "When"]}
        rows={[
          [<Tag key="t" kind="acc">NN% ↑</Tag>, "The round’s sheets are open: the oracle’s probability, rounded to a whole percent, in blue."],
          [<Tag key="t">sealed NN% ↑</Tag>, "The sheets are still timelocked: the public reference, in grey."],
          [<Tag key="t">n/a</Tag>, "The subnet is not in a round, or the metric is unknown. The badge still renders, greyed out."],
        ]}
      />

      <H2 id="parameters">Parameters</H2>
      <p>
        The same as the <In to="/docs/http-api#forecast">forecast endpoint</In>, without a level: a badge always asks about the value at the round’s open.
      </p>
      <Table
        head={["Parameter", "Type", "Meaning"]}
        rows={[
          [code("netuid"), "integer", "Subnet id."],
          [code("metric"), "string", <>{codes(metricList)}. Default <code>moving_price</code>.</>],
          [code("horizon"), "string", <><code>24h</code>, or <code>6h</code> for emission. Default <code>24h</code>.</>],
          [code("source"), "string", <><code>live</code> (default) or <code>replay</code>.</>],
        ]}
      />
      <p>The image is cached for about two minutes, so a README does not show a new round the second it unlocks.</p>
    </>
  );
}

/* ---------- verify ---------- */

function Verify({ ctx }: { ctx: Ctx }) {
  const { origin, scored } = ctx;
  const epoch = scored?.epoch ?? null;
  const state = liveState(ctx);
  const name = (hotkey: string) => {
    const miner = scored?.miners.find((item) => item.hotkey === hotkey);
    return miner ? minerName(miner) : hotkey;
  };
  return (
    <>
      <p>
        A validator is a pure function of public data. Its inputs and its outputs are published as files; rebuild the outputs and compare bytes.
      </p>

      <H2 id="in-the-browser">In the browser</H2>
      <p>
        The <In to="/app/verify">Verify</In> tab recomputes the latest epoch in your tab. Nothing is taken on trust, including the page: the scoring code is
        the TypeScript that CI checks bit for bit against the validator.
      </p>
      <Steps>
        <Step title="Read the published epoch">
          <p>
            <code>bundle/epochs/&lt;unix&gt;.json</code> lists every file the epoch was computed from, each with its sha256.
          </p>
        </Step>
        <Step title="Fetch every input and hash it">
          <p>
            The round, sealed, sheets and resolution files of the scoring window
            {epoch ? `: ${epoch.inputs} files for the epoch of ${dateTime(epoch.batch)}` : ""}. Each digest must match the one the epoch recorded, and the
            list itself must hash to the epoch’s <code>inputs_digest</code>.
          </p>
        </Step>
        <Step title="Rebuild the scoring inputs">
          <p>Resolved questions with their references and outcomes, each miner’s answers, and each hotkey’s seniority at the close block the epoch names.</p>
        </Step>
        <Step title="Score and compare">
          <p>Run the scoring function. Every weight, rank, gate result and coefficient must equal the published one, and so must the totals.</p>
        </Step>
      </Steps>
      {(state === "no-epoch" || state === "no-round") && (
        <Note warn>
          The live season has no epoch to recompute yet: the first one is written when the first batch resolves. Until then the Verify tab runs on the
          replay’s latest epoch.
        </Note>
      )}

      <H2 id="from-a-clone">From a clone</H2>
      <Sh
        text={`git clone ${REPO} && cd taotell
uv sync --extra miner
mkdir -p live && curl -sL ${origin}/data/live/bundle.tar.gz | tar xz -C live
uv run taotell oracle recompute --data live`}
      />
      <p>
        It rebuilds every derived file from the stored chain reads, ciphertexts and drand signatures, and compares it with the stored one. No chain, no
        network.
      </p>
      <Table
        head={["In the output", "Meaning"]}
        rows={[
          [code("ok"), "True when nothing differs. The command exits non-zero otherwise."],
          [code("checked"), "How many round, sheets, resolution and epoch files were rebuilt."],
          [code("mismatches"), "The files whose rebuilt bytes differ from the stored ones, or whose input is missing."],
          [code("latest_epoch"), <>The latest epoch’s batch, its <code>inputs_digest</code> and the u16 weights it implies.</>],
        ]}
      />
      <Note>
        <b>Identical means bytes.</b> Each file is rebuilt in memory and serialised as canonical JSON: sorted keys, no whitespace. It passes only if that is
        the same byte string as the stored file.
      </Note>
      {epoch && scored ? (
        <>
          <p>The numbers to compare for the latest {ctx.scoredSource === "replay" ? "replay" : "live"} epoch:</p>
          <Table
            head={["Epoch", dateTime(epoch.batch)]}
            rows={[
              ["Window", `${thousands(epoch.questions)} questions in ${epoch.batches} batches, from ${when(epoch.window_from)}`],
              ["Input files", String(epoch.inputs)],
              ["Inputs digest", <code key="d" className="dbreak">{epoch.inputs_digest}</code>],
              [
                "Weights (u16)",
                <span key="w" className="mono dbreak">
                  {Object.entries(epoch.weights_u16)
                    .map(([hotkey, weight]) => `${name(hotkey)} ${weight}`)
                    .join(" · ") || "none"}
                </span>,
              ],
              ["Burned", pct(epoch.burn_bp, 2)],
              [
                "On chain",
                scored.weights_on_chain
                  ? `set at block ${thousands(scored.weights_on_chain.block)}${scored.weights_on_chain.extrinsic ? ` (${scored.weights_on_chain.extrinsic})` : ""}`
                  : ctx.scoredSource === "replay"
                    ? "a replay sets no weights"
                    : "not set yet",
              ],
            ]}
          />
        </>
      ) : (
        <Pending what="The latest epoch" lines={5} />
      )}
      <p>
        The replay’s bundle is published without its sections, which is enough to recompute epochs in the browser. To rebuild the replay end to end, see{" "}
        <In to="/docs/track-record#how-the-replay-is-built">how the replay is built</In>.
      </p>

      <H2 id="the-evidence-bundle">The evidence bundle</H2>
      <Table
        head={["File", "Holds", "Is"]}
        rows={[
          [code("config.json"), "Schedule, networks, every parameter", "written once per season"],
          [code("sections/<unix>.json"), "Mainnet storage values at a schedule time, with the block and its hash", "input: a chain read at a pinned block"],
          [code("rounds/<k>/round.json"), "Open anchor, base rates, the questions", "derived from sections"],
          [code("rounds/<k>/sealed.json"), "Close anchor, registered hotkeys, ciphertexts", "input: a chain read at the close block"],
          [code("rounds/<k>/sheets.json"), "drand signature, opened sheets, rejections", "input: one drand signature; the rest derived"],
          [code("rounds/<k>/resolution-<h>h.json"), "Resolve anchor, the values read, the outcomes", "derived from sections"],
          [code("epochs/<unix>.json"), "Ranking, coefficients, pays, weights, inputs digest", "derived from all of the above"],
        ]}
      />
      <Plain
        title="how the digest is formed"
        text={`inputs        = sorted list of [ path, sha256(file bytes) ]
                for the round, sealed, sheets and resolution files in the window
inputs_digest = sha256( canonical JSON of inputs )`}
      />
      <p>
        No file contains the wall-clock time of the machine that wrote it. The layout is <Src path="src/taotell/oracle/store.py" />; the live bundle
        starts at{" "}
        <a className="in" href="/data/live/bundle/config.json" target="_blank" rel="noreferrer">
          /data/live/bundle/config.json
        </a>
        .
      </p>

      <H2 id="second-validator">Second validator</H2>
      <p>
        Recomputing checks that the outputs follow from the inputs. A second validator checks the inputs themselves, by reading them from the chain again.
        The loop has a mode for it that computes and stores and never sets weights.
      </p>
      <Sh
        text={`mkdir -p second/oracle
curl -s ${origin}/data/live/bundle/config.json -o second/oracle/config.json     # the same season
uv run taotell oracle validator --data second --no-weights

# compare any file with the published one
shasum -a 256 second/oracle/rounds/00000/sealed.json
curl -s ${origin}/data/live/bundle/rounds/00000/sealed.json | shasum -a 256`}
      />
      <p>
        It is built to read mainnet and the testnet itself, find the same anchors, and write its own bundle. A step is skipped when its file exists, so it
        can be stopped and restarted. Blocks older than a few hours come from an archive endpoint (<code>{ARCHIVE}</code>), paced to respect its rate limit.
      </p>
      <Note warn>
        This has not been demonstrated on an independent machine yet. Today the operator runs the only validator.{" "}
        <In to="/docs/limits#one-validator">Limits →</In>
      </Note>
      <p>The repository runs three more checks on every push:</p>
      <Sh
        text={`uv run taotell prove-mechanism --compare      # the attack table
uv run --extra miner taotell oracle backtest  # recorded mainnet history
uv run pytest -q                              # everything else`}
      />
    </>
  );
}

/* ---------- parameters ---------- */

function Parameters({ ctx }: { ctx: Ctx }) {
  const { summary } = ctx;
  const scoring = summary.scoring;
  const schedule = (ctx.live ?? summary).schedule;
  const factory = factoryOf(ctx);
  const z = zOf(scoring.z2_num, scoring.z2_den);
  const rankZ = zOf(scoring.rank_z2_num, scoring.rank_z2_den);
  const known: Record<string, [string, string] | null> = {
    z2_num: [`Z² = ${scoring.z2_num}/${scoring.z2_den}, Z ≈ ${z}`, "The gate. A miner’s mean batch skill must exceed this many standard errors. It is the one-sided 5% level across 256 UID slots, which keeps an army of no-skill identities from passing by luck."],
    z2_den: null,
    min_batches: [String(scoring.min_batches), `Resolved batches the window must hold before anyone is eligible: about ${daysText(batchDays(summary))} of rounds.`],
    min_answered: [String(scoring.min_answered), "Answers a miner must have inside the window."],
    rank_min_gain_bp: [pct(scoring.rank_min_gain_bp), "The margin. A miner overtakes a more senior one only with this much higher skill per question over the batches since it registered. It is what stops a jittered copy from overtaking by luck."],
    rank_z2_num: [`Z² = ${scoring.rank_z2_num}/${scoring.rank_z2_den}, Z = ${rankZ}`, "…and only if the paired, batch-clustered difference of their skill clears this."],
    rank_z2_den: null,
    full_payout_skill_bp: [pct(scoring.full_payout_skill_bp), "Miners receive all the emission once the oracle removes this share of the reference’s error; below it, pro rata, and the rest is burned."],
  };
  const order = ["z2_num", "min_batches", "min_answered", "rank_min_gain_bp", "rank_z2_num", "full_payout_skill_bp"];
  const place = (key: string) => (order.includes(key) ? order.indexOf(key) : order.length);
  const scoringRows = Object.keys(scoring)
    .filter((key) => known[key] !== null)
    .sort((a, b) => place(a) - place(b))
    .map((key) => {
      const entry = known[key];
      const label = key.endsWith("_num") ? `${key} / ${key.replace(/_num$/, "_den")}` : key;
      return [code(label), entry ? entry[0] : String(scoring[key]), entry ? entry[1] : "A scoring constant this page does not describe yet."];
    });
  return (
    <>
      <p>
        Every constant of the deployed rule. The values on this page are read from the published season: the scoring and schedule tables from the read
        model, the question factory from the bundle’s <code>config.json</code>. Changing any of them changes the weight vector.
      </p>

      <H2 id="scoring">Scoring</H2>
      <Table head={["Constant", "Value", "Meaning"]} rows={scoringRows} />
      <p>
        Defined in <Src path="src/taotell/oracle/contribution.py">contribution.Params</Src>. Two more are fixed by the arithmetic: probabilities are basis
        points, and a coefficient is a fixed-point number with nine decimals, capped at 1.
      </p>
      <Table
        head={["Constant", "Value", "Meaning"]}
        rows={[
          [code("window_days"), `${windowDays(ctx)} days`, "The scoring window: questions resolved in this many days before an epoch."],
          ["published forecast", "1% to 99%", "The oracle’s probability for a question is kept inside this range, then each ladder is made non-increasing."],
        ]}
      />

      <H2 id="schedule">Schedule</H2>
      <Table
        head={["Constant", "Value", "Meaning"]}
        rows={[
          [code("period"), `${schedule.period_hours} h`, "A round opens this often, and an epoch is scored this often."],
          [code("commit_window"), `${schedule.commit_window_minutes} min`, "How long a round is open for sealing."],
          [code("reveal_delay"), `${revealDelay(ctx)} s`, `Sheets unlock this long after the close, at the next drand round (one every ${DRAND.period} s).`],
          [code("horizons"), schedule.horizons_hours.map((hours) => `${hours} h`).join(", "), "From the close to each resolution."],
          [code("genesis"), ctx.live ? when(ctx.live.schedule.genesis) : "–", "The open time of the live season’s round 0. Every other time follows from it."],
        ]}
      />
      <p>
        Defined in <Src path="src/taotell/oracle/rounds.py">rounds.Schedule</Src>. The loops add three operational margins that do not affect any result.
      </p>
      <Table
        head={["Margin", "Value", "Meaning"]}
        rows={[
          ["Miner", `${LOOPS.seal_margin} s`, "The reference miner does not start a sheet this close to the close time."],
          ["Validator", `${LOOPS.finality_margin} s`, "How long after a schedule time the validator waits before reading its anchor, so the block is finalized."],
          ["Weights", `${LOOPS.weight_interval_blocks} blocks`, "An unchanged weight vector is set again after this many blocks."],
        ]}
      />

      <H2 id="questions">Questions</H2>
      <Table
        head={["Constant", "Value", "Meaning"]}
        rows={[
          [code("subnets"), String(factory.subnets), "Subnets per round: the top ones by TAO emission into the pool at the open block."],
          [code("families"), String(factory.families.length), <>Metric and horizon pairs: {factory.families.map(([metric, horizon]) => `${metric} ${horizon / 3600} h`).join(", ")}.</>],
          ["rungs", RUNGS.map((rung) => (rung.tenths > 0 ? `+${rung.tenths / 10}` : rung.tenths < 0 ? `−${Math.abs(rung.tenths) / 10}` : "0")).join(", "), "Levels per ladder, as multiples of the subnet’s volatility scale."],
          ["rung priors", RUNGS.map((rung) => pct(rung.prior_bp)).join(", "), "The prior probability of yes on each level, which the reference starts from."],
          [code("lookback_rounds"), `${factory.lookback_rounds} rounds`, `History used for the volatility scale: ${(factory.lookback_rounds * schedule.period_hours) / 24} days.`],
          [code("min_samples"), String(factory.min_samples), "Past changes needed to estimate a scale. With fewer, the family is skipped for that subnet."],
          [<>{code("min_scale_ppm")}, {code("max_scale_ppm")}</>, `${percent(factory.min_scale_ppm / 1e6, 2)} to ${percent(factory.max_scale_ppm / 1e6, 0)}`, "The scale is kept inside this range."],
          [code("prior_weight"), String(factory.prior_weight), "Pseudo-observations behind each rung prior in the reference."],
          [<>{code("min_reference_bp")}, {code("max_reference_bp")}</>, `${pct(factory.min_reference_bp)} to ${pct(factory.max_reference_bp)}`, "The reference is kept inside this range."],
        ]}
      />
      <p>
        Defined in <Src path="src/taotell/oracle/factory.py">factory.FactoryParams</Src> and <code>factory.RUNGS</code>.
        {ctx.config ? "" : ` While the season config loads, this table shows the code’s defaults (window ${SCHEDULE_DEFAULTS.window_days} days, reveal delay ${SCHEDULE_DEFAULTS.reveal_delay} s).`}
      </p>

      <H2 id="sheets">Sheets</H2>
      <Table
        head={["Constant", "Value", "Meaning"]}
        rows={[
          ["Resolution", `${SHEET.step_bp / 100}%`, `One byte per answer: 1 to ${SHEET.max_value}, in steps of ${SHEET.step_bp / 100}%. 0 abstains.`],
          ["Header", `${SHEET.header_bytes} bytes`, "Magic, version, round index, hotkey public key, question count."],
          ["Largest round", `${SHEET.max_questions} questions`, "What fits in one commitment with the header."],
        ]}
      />
      <p>
        Defined in <Src path="src/taotell/oracle/sheet.py" />. {Word(RUNGS.length)} levels, {word(factory.families.length)} families and {factory.subnets} subnets
        make {RUNGS.length * factory.families.length * factory.subnets} questions, inside that bound.
      </p>
    </>
  );
}

export const BUILD: Page[] = [
  {
    id: "http-api",
    group: "Build and verify",
    title: "HTTP API",
    lede: "Read-only JSON over HTTPS. No key. Every response names the round it came from.",
    data: true,
    file: FILE,
    body: (ctx) => <HttpApi ctx={ctx} />,
  },
  {
    id: "mcp-server",
    group: "Build and verify",
    title: "MCP server",
    lede: "The oracle as six tools an agent can call.",
    data: false,
    file: FILE,
    body: (ctx) => <McpServer ctx={ctx} />,
  },
  {
    id: "badge",
    group: "Build and verify",
    title: "Badge",
    lede: "A live probability as an image.",
    data: false,
    file: FILE,
    body: (ctx) => <Badge ctx={ctx} />,
  },
  {
    id: "verify",
    group: "Build and verify",
    title: "Verify an epoch",
    lede: "Recompute the weights yourself, in a browser or from a clone.",
    data: true,
    file: FILE,
    body: (ctx) => <Verify ctx={ctx} />,
  },
  {
    id: "parameters",
    group: "Build and verify",
    title: "Parameters",
    lede: "Every constant in the deployed rule, in one table.",
    data: true,
    file: FILE,
    body: (ctx) => <Parameters ctx={ctx} />,
  },
];
