import { memo, useMemo, useState } from "react";

import { Link } from "../../lib/app";
import { nameOf, type Ladder } from "../../lib/data";
import { FAMILY, signed, val, when } from "../../lib/format";
import { BrandIcon, type BrandName } from "../../ui/brandIcons";
import { Code, Scale, tip } from "../../ui/feedback";
import { Icon } from "../../ui/icons";
import type { Shared } from "./shared";

/* Radar: translate the latest round's 400 probability questions into three
   actionable dTAO decision views — deregistration downside risk for subnet
   owners, emission yield shifts and pool depth flows for stakers and agents. */

const TELEGRAM_BOT_URL = "https://t.me/taotell_radar_bot";
const TELEGRAM_CHANNEL_URL = "https://t.me/taotell_live";

const MCP_AGENTS: { id: string; name: string; icon: BrandName; title: string; code: string }[] = [
  {
    id: "claudecode",
    name: "Claude Code",
    icon: "claudecode",
    title: "bash · Claude Code CLI",
    code: "claude mcp add --transport http taotell https://taotell-site.vercel.app/api/mcp",
  },
  {
    id: "codex",
    name: "Codex",
    icon: "codex",
    title: "bash · OpenAI Codex CLI",
    code: "codex mcp add taotell --url https://taotell-site.vercel.app/api/mcp",
  },
  {
    id: "cursor",
    name: "Cursor",
    icon: "cursor",
    title: "json · .cursor/mcp.json",
    code: '{\n  "mcpServers": {\n    "taotell": { "url": "https://taotell-site.vercel.app/api/mcp" }\n  }\n}',
  },
  {
    id: "claude",
    name: "Claude Desktop",
    icon: "claude",
    title: "json · claude_desktop_config.json",
    code: '{\n  "mcpServers": {\n    "taotell": {\n      "command": "npx",\n      "args": ["-y", "mcp-remote", "https://taotell-site.vercel.app/api/mcp"]\n    }\n  }\n}',
  },
  {
    id: "windsurf",
    name: "Windsurf",
    icon: "windsurf",
    title: "json · mcp_config.json",
    code: '{\n  "mcpServers": {\n    "taotell": { "serverUrl": "https://taotell-site.vercel.app/api/mcp" }\n  }\n}',
  },
  {
    id: "geminicli",
    name: "Gemini CLI",
    icon: "geminicli",
    title: "json · ~/.gemini/settings.json",
    code: '{\n  "mcpServers": {\n    "taotell": { "httpUrl": "https://taotell-site.vercel.app/api/mcp" }\n  }\n}',
  },
];

const prob = (ladder: Ladder, rungCode: string, fallback: number) => {
  const item = ladder.rungs.find((r) => r.rung === rungCode) ?? ladder.rungs[fallback];
  return (item.oracle_bp ?? item.reference_bp) / 100;
};

const refProb = (ladder: Ladder, rungCode: string, fallback: number) => {
  const item = ladder.rungs.find((r) => r.rung === rungCode) ?? ladder.rungs[fallback];
  return item.reference_bp / 100;
};

interface RiskItem {
  netuid: number;
  ladder: Ladder;
  pBelowOpen: number;
  pDrop08: number;
  pDrop25: number;
  deltaPts: number;
}

interface ShiftItem {
  netuid: number;
  family: string;
  ladder: Ladder;
  oraclePct: number;
  refPct: number;
  deltaPts: number;
}

export const Radar = memo(function Radar({ app }: { app: Shared }) {
  const { source, names, round, index } = app;
  const shown = round && round.index === index ? round : app.pending ? round : null;
  const [agentId, setAgentId] = useState<string>("claudecode");
  const [showDiscord, setShowDiscord] = useState(false);

  const { risks, emissions, reserves } = useMemo(() => {
    const riskList: RiskItem[] = [];
    const emList: ShiftItem[] = [];
    const resList: ShiftItem[] = [];
    for (const ladder of shown?.ladders ?? []) {
      const pOpen = prob(ladder, "z00", 2);
      const rOpen = refProb(ladder, "z00", 2);
      const deltaPts = pOpen - rOpen;
      if (ladder.metric === "moving_price") {
        riskList.push({
          netuid: ladder.netuid,
          ladder,
          pBelowOpen: 100 - pOpen,
          pDrop08: 100 - prob(ladder, "m08", 1),
          pDrop25: 100 - prob(ladder, "m25", 0),
          deltaPts,
        });
      } else if (ladder.metric === "tao_in_emission") {
        emList.push({
          netuid: ladder.netuid,
          family: `${ladder.metric}:${ladder.horizon}`,
          ladder,
          oraclePct: pOpen,
          refPct: rOpen,
          deltaPts,
        });
      } else if (ladder.metric === "tao_reserve") {
        resList.push({
          netuid: ladder.netuid,
          family: `${ladder.metric}:${ladder.horizon}`,
          ladder,
          oraclePct: pOpen,
          refPct: rOpen,
          deltaPts,
        });
      }
    }
    riskList.sort((a, b) => b.pDrop08 - a.pDrop08 || b.pBelowOpen - a.pBelowOpen);
    emList.sort((a, b) => Math.abs(b.deltaPts) - Math.abs(a.deltaPts));
    resList.sort((a, b) => Math.abs(b.deltaPts) - Math.abs(a.deltaPts));
    return { risks: riskList.slice(0, 6), emissions: emList.slice(0, 6), reserves: resList.slice(0, 6) };
  }, [shown]);

  const activeAgent = MCP_AGENTS.find((a) => a.id === agentId) ?? MCP_AGENTS[0];
  const curlCmd = `curl -s "https://taotell-site.vercel.app/api/signals?source=${source}&limit=5"`;
  const discordCmd = `python3 examples/dtao_alert_bot.py --discord-webhook "$DISCORD_WEBHOOK_URL" --once`;

  const jumpToDiscord = () => {
    setShowDiscord(true);
    requestAnimationFrame(() => document.getElementById("radar-connect")?.scrollIntoView({ behavior: "smooth", block: "start" }));
  };

  return (
    <>
      <header className="vh">
        <div>
          <h1>dTAO Radar</h1>
          <p>
            The latest round translated into three operational feeds: 24h moving-price downside risk for subnet owners watching the deregistration line, plus
            emission yield and pool-depth shifts for stakers and agents.
          </p>
        </div>
        <div className="vh-r">
          {shown && (
            <span className="chip">
              round <b>{shown.index}</b> · {source}
            </span>
          )}
          <span className="tag is-good">no key</span>
          <a
            className="bot-pill is-tg"
            href={TELEGRAM_CHANNEL_URL}
            target="_blank"
            rel="noreferrer"
            data-tip="<b>Subscribe to @taotell_live on Telegram.</b><br>Automated 6-hour dTAO briefings posted on every revealed NetUID 674 round."
          >
            <BrandIcon name="telegram" size={16} />
            <span>@taotell_live</span>
          </a>
          <a
            className="bot-pill is-tg"
            href={TELEGRAM_BOT_URL}
            target="_blank"
            rel="noreferrer"
            data-tip="<b>Open @taotell_radar_bot on Telegram.</b><br>Query /signals, /watch, /ask 64, or /verify in real time."
          >
            <BrandIcon name="telegram" size={16} />
            <span>Telegram Bot</span>
          </a>
          <button
            type="button"
            className="bot-circle is-dc"
            aria-label="Discord webhook setup"
            data-tip="<b>Discord alert webhook.</b><br>Jump to the one-line Discord webhook command."
            onClick={jumpToDiscord}
          >
            <BrandIcon name="discord" size={16} />
          </button>
        </div>
      </header>

      {!shown ? (
        <div className="empty">
          <b>No revealed round available yet</b>
          Signals populate as soon as a round unlocks.
        </div>
      ) : (
        <div style={{ display: "grid", gap: 20 }}>
          <section className="panel" style={{ padding: 20 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: 12, flexWrap: "wrap", marginBottom: 14 }}>
              <div>
                <span className="micro">1 · Subnet owners</span>
                <h2 style={{ fontSize: 19, fontWeight: 500, marginTop: 4 }}>Moving-price downside watch (deregistration risk, 24h)</h2>
              </div>
              <span className="small dim">Ranked by P(moving price drops &gt;0.8σ in 24h)</span>
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))", gap: 12 }}>
              {risks.map((item) => {
                const severe = item.pDrop08 >= 35;
                const refBelowOpen = item.pBelowOpen + item.deltaPts;
                return (
                  <button
                    key={item.netuid}
                    type="button"
                    className="card mover"
                    style={{ textAlign: "left" }}
                    onClick={() => app.ask({ netuid: item.netuid, family: "moving_price:86400", rung: 1 })}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                      <b>
                        SN {item.netuid} · {nameOf(names, item.netuid)}
                      </b>
                      <span className={`tag ${severe ? "is-bad" : "is-warn"}`}>{item.pDrop08.toFixed(1)}% drop risk</span>
                    </div>
                    <p className="small dim" style={{ marginTop: 6 }}>
                      At open {val(item.ladder.base_value, "moving_price:86400")} · resolves {when(item.ladder.resolves_at)}
                    </p>
                    <div className="nums" style={{ marginTop: 10 }}>
                      <b>{item.pBelowOpen.toFixed(1)}%</b>
                      <span>
                        P(below open) · −2.5σ tail {item.pDrop25.toFixed(1)}%
                      </span>
                    </div>
                    <Scale oracle={item.pBelowOpen} reference={refBelowOpen} />
                  </button>
                );
              })}
            </div>
          </section>

          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(340px, 1fr))", gap: 20 }}>
            <section className="panel" style={{ padding: 20 }}>
              <span className="micro">2 · Stakers &amp; allocators</span>
              <h2 style={{ fontSize: 18, fontWeight: 500, margin: "4px 0 12px" }}>Strongest emission yield shifts (6h / 24h)</h2>
              <div style={{ display: "grid", gap: 8 }}>
                {emissions.map((item) => (
                  <button
                    key={`${item.netuid}:${item.family}`}
                    type="button"
                    className="card"
                    style={{ padding: "12px 14px", display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, textAlign: "left" }}
                    data-tip={tip(`${nameOf(names, item.netuid)} · ${FAMILY[item.family].short}`, [
                      ["oracle P(>= open)", `${item.oraclePct.toFixed(1)}%`],
                      ["public reference", `${item.refPct.toFixed(1)}%`],
                    ])}
                    onClick={() => app.ask({ netuid: item.netuid, family: item.family, rung: 2 })}
                  >
                    <div>
                      <b>
                        SN {item.netuid} · {nameOf(names, item.netuid)}
                      </b>
                      <div className="small dim">{FAMILY[item.family].short}</div>
                    </div>
                    <div style={{ textAlign: "right" }} className="num">
                      <span className={`tag ${item.deltaPts >= 0 ? "is-good" : "is-warn"}`}>{signed(item.deltaPts)} pts</span>
                      <div className="small dim" style={{ marginTop: 4 }}>
                        {item.oraclePct.toFixed(1)}% vs {item.refPct.toFixed(1)}%
                      </div>
                    </div>
                  </button>
                ))}
              </div>
            </section>

            <section className="panel" style={{ padding: 20 }}>
              <span className="micro">3 · Liquidity &amp; slippage</span>
              <h2 style={{ fontSize: 18, fontWeight: 500, margin: "4px 0 12px" }}>Strongest pool TAO reserve flows (24h)</h2>
              <div style={{ display: "grid", gap: 8 }}>
                {reserves.map((item) => (
                  <button
                    key={`${item.netuid}:${item.family}`}
                    type="button"
                    className="card"
                    style={{ padding: "12px 14px", display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, textAlign: "left" }}
                    data-tip={tip(`${nameOf(names, item.netuid)} · TAO reserve 24h`, [
                      ["oracle P(>= open)", `${item.oraclePct.toFixed(1)}%`],
                      ["public reference", `${item.refPct.toFixed(1)}%`],
                    ])}
                    onClick={() => app.ask({ netuid: item.netuid, family: item.family, rung: 2 })}
                  >
                    <div>
                      <b>
                        SN {item.netuid} · {nameOf(names, item.netuid)}
                      </b>
                      <div className="small dim">Open reserve {val(item.ladder.base_value, item.family)}</div>
                    </div>
                    <div style={{ textAlign: "right" }} className="num">
                      <span className={`tag ${item.deltaPts >= 0 ? "is-good" : "is-warn"}`}>{signed(item.deltaPts)} pts</span>
                      <div className="small dim" style={{ marginTop: 4 }}>
                        {item.oraclePct.toFixed(1)}% vs {item.refPct.toFixed(1)}%
                      </div>
                    </div>
                  </button>
                ))}
              </div>
            </section>
          </div>

          <section id="radar-connect" style={{ display: "grid", gap: 12 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: 12, flexWrap: "wrap" }}>
              <div>
                <span className="micro">Consume automatically</span>
                <h2 style={{ fontSize: 18, fontWeight: 500, marginTop: 4 }}>Three ways to plug TaoTell into your workflow</h2>
              </div>
              <span className="small dim">Every channel serves the same publicly recomputable round bundle.</span>
            </div>

            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(310px, 1fr))", gap: 14 }}>
              {/* Card 1: HTTP API */}
              <div className="panel" style={{ padding: 18, display: "flex", flexDirection: "column", gap: 12, minWidth: 0 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                  <h3 style={{ fontSize: 15, fontWeight: 600, display: "inline-flex", alignItems: "center", gap: 8 }}>
                    <BrandIcon name="curl" size={16} />
                    <span>1 · HTTP API</span>
                  </h3>
                  <span className="tag is-good">REST · no key</span>
                </div>
                <p className="small dim">Ranked JSON feed for scripts, dashboards, and automated rebalancers.</p>
                <Code title="bash · GET /api/signals" text={curlCmd} />
                <div style={{ marginTop: "auto", paddingTop: 4 }}>
                  <Link className="btn btn-sm" to="/docs/http-api">
                    API reference <Icon name="arrow" />
                  </Link>
                </div>
              </div>

              {/* Card 2: MCP Server with official AI Agent logos */}
              <div className="panel" style={{ padding: 18, display: "flex", flexDirection: "column", gap: 12, minWidth: 0 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                  <h3 style={{ fontSize: 15, fontWeight: 600, display: "inline-flex", alignItems: "center", gap: 8 }}>
                    <BrandIcon name="mcp" size={16} />
                    <span>2 · MCP Server</span>
                  </h3>
                  <span className="tag is-acc">6 tools · AI agents</span>
                </div>
                <p className="small dim">
                  Attach <code>get_dtao_signals</code> &amp; 5 oracle tools directly to your coding or research agent.
                </p>
                <div className="agent-tabs" role="group" aria-label="MCP agent client">
                  {MCP_AGENTS.map((agent) => (
                    <button
                      key={agent.id}
                      type="button"
                      className="agent-tab"
                      aria-pressed={activeAgent.id === agent.id}
                      onClick={() => setAgentId(agent.id)}
                    >
                      <BrandIcon name={agent.icon} size={14} />
                      <span>{agent.name}</span>
                    </button>
                  ))}
                </div>
                <Code title={activeAgent.title} text={activeAgent.code} />
                <div style={{ marginTop: "auto", paddingTop: 4 }}>
                  <Link className="btn btn-sm" to="/docs/mcp-server">
                    Setup &amp; live test <Icon name="arrow" />
                  </Link>
                </div>
              </div>

              {/* Card 3: Alert Bots & Live Broadcast Channel */}
              <div className="panel" style={{ padding: 18, display: "flex", flexDirection: "column", gap: 12, minWidth: 0 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                  <h3 style={{ fontSize: 15, fontWeight: 600 }}>3 · Live Channel &amp; Alert Bots</h3>
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                    <BrandIcon name="telegram" size={15} />
                    <BrandIcon name="discord" size={15} />
                  </span>
                </div>
                <p className="small dim">
                  Subscribe to automated 6h briefings on <code>@taotell_live</code>, query <code>/signals</code> or <code>/ask 64</code> in{" "}
                  <code>@taotell_radar_bot</code>, or push alerts to Discord.
                </p>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  <a className="bot-pill is-tg" href={TELEGRAM_CHANNEL_URL} target="_blank" rel="noreferrer">
                    <BrandIcon name="telegram" size={16} />
                    <span>Join @taotell_live</span>
                  </a>
                  <a className="bot-pill is-tg" href={TELEGRAM_BOT_URL} target="_blank" rel="noreferrer">
                    <BrandIcon name="telegram" size={16} />
                    <span>@taotell_radar_bot</span>
                  </a>
                  <button type="button" className="bot-pill is-dc" aria-expanded={showDiscord} onClick={() => setShowDiscord((v) => !v)}>
                    <BrandIcon name="discord" size={16} />
                    <span>{showDiscord ? "Hide Discord CLI" : "Discord Webhook"}</span>
                  </button>
                </div>
                {showDiscord && <Code title="bash · Discord webhook" text={discordCmd} />}
                <p className="small dim" style={{ marginTop: "auto", paddingTop: 4 }}>
                  Public feed: <code>t.me/taotell_live</code> · Bot webhook: <code>/api/telegram</code>
                </p>
              </div>
            </div>

            <p className="small dim" style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <span style={{ width: 15, height: 15, flex: "none", display: "inline-flex" }}>
                <Icon name="info" />
              </span>
              <span>Click any subnet card above to inspect its full 5-level distribution in Ask.</span>
            </p>
          </section>
        </div>
      )}
    </>
  );
});
