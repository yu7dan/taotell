// POST /api/telegram — Serverless Telegram Bot webhook for TaoTell dTAO Radar.
//
// Reads the same published read model as the web app and HTTP API, so every
// reply in Telegram matches /app/radar, /app/ask, and /app/verify.
// Set TELEGRAM_BOT_TOKEN in Vercel environment variables and register the
// webhook via Telegram's setWebhook API.
import { METRICS, forecast, load, origin, signals } from "./_lib.js";

const BOT_HANDLE = process.env.TELEGRAM_BOT_USERNAME || "taotell_radar_bot";

async function readBody(req) {
  if (req.body !== undefined) return typeof req.body === "string" ? JSON.parse(req.body) : req.body;
  const chunks = [];
  for await (const chunk of req) chunks.push(chunk);
  return JSON.parse(Buffer.concat(chunks).toString("utf8") || "null");
}

function formatSignals(data) {
  const lines = [`TaoTell dTAO Radar — Round ${data.round} (${data.source})`, ""];
  lines.push("1) Moving-Price Downside Watch (24h):");
  for (const item of (data.deregistration_watch || []).slice(0, 3)) {
    const drop = ((item.p_drop_08sigma ?? 0) * 100).toFixed(1);
    const below = ((item.p_below_open ?? 0) * 100).toFixed(1);
    lines.push(`• SN${item.netuid}: ${drop}% drop risk (>0.8σ) | ${below}% below open (${item.delta_pts >= 0 ? "+" : ""}${item.delta_pts} pts)`);
  }
  lines.push("");
  lines.push("2) Strongest Emission Shifts (6h / 24h):");
  for (const item of (data.emission_shifts || []).slice(0, 3)) {
    const p = (item.p_at_or_above_open * 100).toFixed(1);
    lines.push(`• SN${item.netuid} (${item.horizon_hours}h): ${item.direction} ${p}% (${item.delta_pts >= 0 ? "+" : ""}${item.delta_pts} pts)`);
  }
  lines.push("");
  lines.push("3) Pool TAO Reserve Flows (24h):");
  for (const item of (data.reserve_flows || []).slice(0, 3)) {
    const p = (item.p_at_or_above_open * 100).toFixed(1);
    lines.push(`• SN${item.netuid}: ${item.direction} ${p}% (${item.delta_pts >= 0 ? "+" : ""}${item.delta_pts} pts)`);
  }
  lines.push("");
  lines.push("Commands: /watch · /ask 64 · /verify");
  lines.push("Web Radar: https://taotell-site.vercel.app/app/radar");
  return lines.join("\n");
}

function formatWatch(data) {
  const lines = [`Deregistration / Downside Watch — Round ${data.round} (24h moving price)`, ""];
  for (const item of (data.deregistration_watch || []).slice(0, 6)) {
    const drop = ((item.p_drop_08sigma ?? 0) * 100).toFixed(1);
    const tail = ((item.p_drop_25sigma ?? 0) * 100).toFixed(1);
    lines.push(`• SN${item.netuid}: ${drop}% (>0.8σ drop) · −2.5σ tail ${tail}%`);
  }
  lines.push("", "Inspect any subnet: /ask <netuid> (e.g. /ask 64)");
  return lines.join("\n");
}

function formatForecast(f) {
  const p = (f.probability * 100).toFixed(1);
  const r = (f.reference * 100).toFixed(1);
  const diff = (f.probability - f.reference) * 100;
  const lines = [
    `SN${f.netuid} · ${f.metric} (${f.horizon_hours}h) — Round ${f.round}`,
    f.question,
    "",
    `Oracle: ${p}% (Reference: ${r}%, Δ ${diff >= 0 ? "+" : ""}${diff.toFixed(1)} pts)`,
    f.note,
    "",
    "5-level ladder:",
    ...f.ladder.map((rung) => `• >= ${rung.at_or_above.toPrecision(6)}: ${rung.probability === null ? "sealed" : `${(rung.probability * 100).toFixed(1)}%`}`),
    "",
    `Verify: ${f.verify.how}`,
  ];
  return lines.join("\n");
}

async function handleText(req, raw) {
  const text = String(raw || "").trim();
  const parts = text.split(/\s+/);
  const cmd = (parts[0] || "").toLowerCase().split("@")[0];

  if (cmd === "/start" || cmd === "/help") {
    return [
      "Welcome to TaoTell Radar — a probability oracle for Bittensor (Testnet NetUID 674).",
      "",
      "Commands:",
      "/signals — Latest dTAO risk, emission & reserve shifts",
      "/watch — Top 24h moving-price downside risk (deregistration watch)",
      "/ask 64 — Query a subnet forecast (optional: /ask 64 tao_in_emission)",
      "/verify — Latest live epoch skill, burn & verification link",
      "",
      "Web App: https://taotell-site.vercel.app/app/radar",
    ].join("\n");
  }
  if (cmd === "/signals" || cmd === "/radar") {
    return formatSignals(await signals(req, { source: "live", limit: 3 }));
  }
  if (cmd === "/watch" || cmd === "/risk") {
    return formatWatch(await signals(req, { source: "live", limit: 6 }));
  }
  if (cmd === "/ask") {
    const netuid = Number(parts[1] || 64);
    const metric = parts[2] && METRICS[parts[2]] ? parts[2] : "moving_price";
    const level = parts[3] ? Number(parts[3]) : undefined;
    try {
      return formatForecast(await forecast(req, { source: "live", netuid, metric, level }));
    } catch (err) {
      return `Could not answer /ask ${parts.slice(1).join(" ")}: ${err.message}\nTry: /ask 64 or /ask 64 tao_in_emission`;
    }
  }
  if (cmd === "/verify") {
    const summary = await load(req, "live", "summary.json");
    const ep = summary.epoch;
    if (!ep) return "Live season has no scored epoch yet. Check https://taotell-site.vercel.app/app/verify";
    return [
      `TaoTell Live Verification — NetUID ${summary.netuid}`,
      `Latest epoch: ${ep.batch}`,
      `Resolved window: ${ep.questions.toLocaleString()} questions across ${ep.batches} batches`,
      `Oracle error removed: ${(ep.skill_bp / 100).toFixed(2)}% · Burned: ${(ep.burn_bp / 100).toFixed(1)}%`,
      `Inputs sha256: ${ep.inputs_digest.slice(0, 16)}...`,
      "",
      `Recompute in browser: ${origin(req)}/app/verify`,
      `2nd validator crosscheck: ${origin(req)}/data/live/crosscheck.json`,
    ].join("\n");
  }
  return "Send /signals for live dTAO alerts, /watch for downside risk, /ask 64 for a subnet forecast, or /verify for epoch proof.";
}

async function sendMessage(token, chatId, text) {
  await fetch(`https://api.telegram.org/bot${token}/sendMessage`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ chat_id: chatId, text, disable_web_page_preview: true }),
  });
}

export default async function handler(req, res) {
  res.setHeader("content-type", "application/json; charset=utf-8");
  const token = process.env.TELEGRAM_BOT_TOKEN;
  if (req.method !== "POST") {
    res.statusCode = 200;
    return res.end(
      JSON.stringify(
        {
          ok: true,
          bot: `https://t.me/${BOT_HANDLE}`,
          configured: Boolean(token),
          commands: ["/start", "/signals", "/watch", "/ask <netuid>", "/verify"],
        },
        null,
        1,
      ),
    );
  }
  try {
    const update = await readBody(req);
    const msg = update?.message || update?.edited_message;
    if (msg?.chat?.id && msg?.text && token) {
      const reply = await handleText(req, msg.text);
      await sendMessage(token, msg.chat.id, reply);
    }
    res.statusCode = 200;
    res.end(JSON.stringify({ ok: true }));
  } catch (error) {
    res.statusCode = 200;
    res.end(JSON.stringify({ ok: false, error: error.message }));
  }
}
