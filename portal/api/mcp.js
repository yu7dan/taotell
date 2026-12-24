// POST /api/mcp — a Model Context Protocol server over HTTP (JSON-RPC 2.0).
//
// Stateless: every request is answered from the published read model, so an
// agent gets exactly what the site shows and what the bundle proves. No key.
//
//   { "mcpServers": { "taotell": { "url": "https://<host>/api/mcp" } } }
import { METRICS, forecast, load, origin, signals } from "./_lib.js";

const SERVER = { name: "taotell", version: "1.0.0" };
const PROTOCOL = "2025-03-26";

const source = { type: "string", enum: ["live", "replay"], description: "live = the testnet oracle (default); replay = 27 days of mainnet history run through the same engine" };

const TOOLS = [
  {
    name: "get_forecast",
    description:
      "Probability that a metric of a Bittensor subnet will be at or above a level at the round's resolve time. Metrics: moving_price (the on-chain price EMA that decides deregistration), tao_in_emission (TAO per block into the pool), tao_reserve (pool depth, TAO), pool_price (spot). Returns the oracle probability, the public reference it has to beat, the ladder it was read from and where to verify it. Omit at_or_above to ask about the value at the round's open.",
    inputSchema: {
      type: "object",
      properties: {
        netuid: { type: "integer", description: "Subnet id. Rounds cover the 16 subnets with the most emission." },
        metric: { type: "string", enum: Object.keys(METRICS) },
        horizon: { type: "string", description: "'24h' (all metrics) or '6h' (tao_in_emission only). Default: 24h." },
        at_or_above: { type: "number", description: "Level in TAO (TAO per block for emission). Default: the value at the round's open." },
        source,
      },
      required: ["netuid", "metric"],
    },
  },
  {
    name: "list_subnets",
    description: "The subnets in the latest round with, for each question family, the probability that the metric ends at or above its value at the open, and the oracle's Brier score against the reference on that subnet.",
    inputSchema: { type: "object", properties: { source } },
  },
  {
    name: "get_round",
    description: "The latest round (or a given one): phase (open, sealed, revealed, resolved), open/close/reveal times, question count, sheets sealed, admitted and rejected with reasons.",
    inputSchema: { type: "object", properties: { index: { type: "integer" }, source } },
  },
  {
    name: "track_record",
    description: "How the oracle has done: Brier score against the public reference per question family, calibration bins, the share of the reference's error it removes in the current 14-day window, and how much emission was paid and burned.",
    inputSchema: { type: "object", properties: { source } },
  },
  {
    name: "explain_weight",
    description: "Why a miner has the weight it has: its skill against the reference, whether it passed the significance gate, its rank, the share of its deviation the oracle adopts, and its sheets admitted or rejected. Omit hotkey to list every miner.",
    inputSchema: { type: "object", properties: { hotkey: { type: "string" }, source } },
  },
  {
    name: "get_dtao_signals",
    description:
      "Actionable Bittensor dTAO risk and flow signals from the latest round: moving-price downside risk (deregistration watch for subnet owners), emission yield shifts (6h/24h), and TAO pool reserve flows, ranked by miner conviction vs. the public base rate.",
    inputSchema: {
      type: "object",
      properties: {
        limit: { type: "integer", description: "Max signals per category (1..16, default 5)." },
        source,
      },
    },
  },
];

const pick = (value) => (value === "replay" ? "replay" : "live");

async function call(req, name, args) {
  const src = pick(args.source);
  if (name === "get_forecast") {
    return forecast(req, { source: src, netuid: Number(args.netuid), metric: String(args.metric), horizon: args.horizon, level: args.at_or_above });
  }
  if (name === "get_dtao_signals") {
    return signals(req, { source: src, limit: args.limit });
  }
  if (name === "list_subnets") {
    const list = await load(req, src, "subnets.json");
    return {
      source: src,
      updated_at: list.updated_at,
      subnets: list.subnets.map((row) => ({
        netuid: row.netuid,
        round: row.round,
        resolved_questions: row.resolved,
        oracle_brier: row.oracle_brier,
        reference_brier: row.reference_brier,
        p_at_or_above_open: Object.fromEntries(
          Object.entries(row.families).map(([key, value]) => {
            const [metric, horizon] = key.split(":");
            return [`${metric}_${Number(horizon) / 3600}h`, value.oracle_bp === null ? null : value.oracle_bp / 10000];
          }),
        ),
      })),
    };
  }
  const summary = await load(req, src, "summary.json");
  if (name === "get_round") {
    const rows = summary.rounds;
    const row = args.index === undefined ? rows[rows.length - 1] : rows.find((item) => item.index === Number(args.index));
    if (!row) return { error: rows.length ? "no such round" : "no round has opened yet", next_round_opens_at: summary.status.next_round_opens_at };
    return { source: src, ...row, open_round: summary.status.open_round, next_round_opens_at: summary.status.next_round_opens_at, schedule: summary.schedule, read_model: `${origin(req)}/data/${src}/rounds/${String(row.index).padStart(5, "0")}.json` };
  }
  if (name === "track_record") {
    return {
      source: src,
      updated_at: summary.updated_at,
      status: summary.status,
      window: summary.epoch && {
        until: summary.epoch.batch,
        questions: summary.epoch.questions,
        batches: summary.epoch.batches,
        share_of_reference_error_removed: summary.epoch.skill_bp / 10000,
        paid_to_miners: summary.epoch.miners_total_bp / 10000,
        burned: summary.epoch.burn_bp / 10000,
        inputs_digest: summary.epoch.inputs_digest,
      },
      families: summary.families.map((row) => ({
        metric: row.metric,
        horizon_hours: row.horizon / 3600,
        resolved_questions: row.questions,
        scored_questions: row.scored_questions ?? row.questions,
        oracle_brier: row.oracle_brier,
        reference_brier: row.reference_brier,
      })),
      calibration: summary.calibration.filter((bin) => bin.n > 0).map((bin) => ({ forecast: bin.mean_forecast_bp / 10000, observed: bin.observed_bp / 10000, n: bin.n })),
      note: "Lower Brier is better. A published forecast is prospective: it uses coefficients fitted before the round's sheets unlocked. Warm-up rounds before the gate opened are excluded from oracle_brier/reference_brier (null until the first post-gate round resolves).",
    };
  }
  if (name === "explain_weight") {
    const shape = (miner) => ({
      hotkey: miner.hotkey,
      uid: miner.uid,
      declared_role: miner.role,
      weight: miner.weight_bp / 10000,
      skill_vs_reference: miner.skill,
      scored_answers: miner.scored_answers,
      gate: miner.gate,
      share_of_deviation_adopted: miner.coefficient / 1e9,
      sheets_admitted: miner.admitted,
      sheets_rejected: miner.rejected,
      last_rejection: miner.last_rejection,
    });
    if (!args.hotkey) return { source: src, burned: summary.epoch ? summary.epoch.burn_bp / 10000 : 1, miners: summary.miners.map(shape) };
    const miner = summary.miners.find((item) => item.hotkey === args.hotkey);
    if (!miner) return { error: "unknown hotkey" };
    return {
      source: src,
      ...shape(miner),
      rule: "Miners are ranked by proven skill (seniority first; overtaking needs 5% more skill and a significant paired difference). Each is paid the squared error it removes from what the miners ranked above it left.",
    };
  }
  const error = new Error(`unknown tool ${name}`);
  error.code = -32602;
  throw error;
}

function reply(id, result) {
  return { jsonrpc: "2.0", id, result };
}

function problem(id, code, message) {
  return { jsonrpc: "2.0", id: id ?? null, error: { code, message } };
}

async function handle(req, message) {
  const { id, method, params } = message;
  if (method === "initialize") {
    return reply(id, {
      protocolVersion: params?.protocolVersion || PROTOCOL,
      capabilities: { tools: { listChanged: false } },
      serverInfo: SERVER,
      instructions:
        "TaoTell is a forecast oracle for Bittensor's own economy. Probabilities come from competing miners whose sheets are sealed on chain; outcomes are read from chain state. Use get_forecast for a number, track_record before relying on it.",
    });
  }
  if (method === "ping") return reply(id, {});
  if (method === "tools/list") return reply(id, { tools: TOOLS });
  if (method === "tools/call") {
    try {
      const result = await call(req, params?.name, params?.arguments || {});
      return reply(id, { content: [{ type: "text", text: JSON.stringify(result, null, 1) }], isError: Boolean(result?.error) });
    } catch (error) {
      if (error.code) return problem(id, error.code, error.message);
      return reply(id, { content: [{ type: "text", text: error.message }], isError: true });
    }
  }
  if (id === undefined) return null; // a notification: nothing to answer
  return problem(id, -32601, `method not found: ${method}`);
}

async function readBody(req) {
  if (req.body !== undefined) return typeof req.body === "string" ? JSON.parse(req.body) : req.body;
  const chunks = [];
  for await (const chunk of req) chunks.push(chunk);
  return JSON.parse(Buffer.concat(chunks).toString("utf8") || "null");
}

export default async function handler(req, res) {
  res.setHeader("access-control-allow-origin", "*");
  res.setHeader("access-control-allow-headers", "content-type, accept, mcp-session-id, mcp-protocol-version");
  res.setHeader("access-control-allow-methods", "POST, GET, OPTIONS");
  if (req.method === "OPTIONS") {
    res.statusCode = 204;
    return res.end();
  }
  res.setHeader("content-type", "application/json; charset=utf-8");
  if (req.method !== "POST") {
    res.statusCode = 200;
    return res.end(JSON.stringify({ server: SERVER, protocol: "Model Context Protocol over HTTP (JSON-RPC 2.0, POST)", tools: TOOLS.map((tool) => tool.name), docs: `${origin(req)}/developers` }, null, 1));
  }
  let message;
  try {
    message = await readBody(req);
  } catch {
    res.statusCode = 400;
    return res.end(JSON.stringify(problem(null, -32700, "parse error")));
  }
  const batch = Array.isArray(message);
  const answers = (await Promise.all((batch ? message : [message]).map((item) => handle(req, item)))).filter(Boolean);
  if (!answers.length) {
    res.statusCode = 202;
    return res.end();
  }
  res.statusCode = 200;
  res.end(JSON.stringify(batch ? answers : answers[0]));
}
