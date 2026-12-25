import { memo, useMemo, useState } from "react";

import { Link } from "../../lib/app";
import { nameOf, type Ladder } from "../../lib/data";
import { FAMILY, signed, val, when } from "../../lib/format";
import { CopyButton, Scale, tip } from "../../ui/feedback";
import { Icon } from "../../ui/icons";
import type { Shared } from "./shared";

/* Radar: translate the latest round's 400 probability questions into three
   actionable dTAO decision views — deregistration downside risk for subnet
   owners, emission yield shifts and pool depth flows for stakers and agents. */

const TELEGRAM_BOT_URL = "https://t.me/taotell_radar_bot";

const prob = (ladder: Ladder, rungCode: string, fallback: number) => {
  const item = ladder.rungs.find((r) => r.rung === rungCode) ?? ladder.rungs[fallback];
  return (item.oracle_bp ?? item.reference_bp) / 100;
};

const refProb = (ladder: Ladder, rungCode: string, fallback: number) => {
  const item = ladder.rungs.find((r) => r.rung === rungCode) ?? ladder.rungs[fallback];
  return item.reference_bp / 100;
};

function TelegramLogo() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" style={{ width: 16, height: 16, flex: "none" }}>
      <path d="M20.665 3.717l-17.73 6.837c-1.21.486-1.203 1.161-.222 1.462l4.552 1.42 10.532-6.645c.498-.303.953-.14.579.192l-8.533 7.701h-.002l.002.001-.314 4.692c.46 0 .663-.211.921-.46l2.211-2.15 4.599 3.397c.848.467 1.457.227 1.668-.785l3.019-14.228c.309-1.239-.473-1.8-1.282-1.434z" />
    </svg>
  );
}

function DiscordLogo() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" style={{ width: 16, height: 16, flex: "none" }}>
      <path d="M20.317 4.37a19.791 19.791 0 0 0-4.885-1.515.074.074 0 0 0-.079.037c-.21.375-.444.864-.608 1.25a18.27 18.27 0 0 0-5.487 0 12.64 12.64 0 0 0-.617-1.25.077.077 0 0 0-.079-.037A19.736 19.736 0 0 0 3.677 4.37a.07.07 0 0 0-.032.027C.533 9.046-.32 13.58.099 18.057a.082.082 0 0 0 .031.057 19.9 19.9 0 0 0 5.993 3.03.078.078 0 0 0 .084-.028c.462-.63.874-1.295 1.226-1.994.021-.041.001-.09-.041-.106a13.107 13.107 0 0 1-1.872-.892.077.077 0 0 1-.008-.128 10.2 10.2 0 0 0 .372-.292.074.074 0 0 1 .077-.01c3.928 1.793 8.18 1.793 12.062 0a.074.074 0 0 1 .078.01c.12.098.246.198.373.292a.077.077 0 0 1-.006.127 12.299 12.299 0 0 1-1.873.892.077.077 0 0 0-.041.107c.36.698.772 1.362 1.225 1.993a.076.076 0 0 0 .084.028 19.839 19.839 0 0 0 6.002-3.03.077.077 0 0 0 .032-.054c.5-5.177-.838-9.674-3.549-13.66a.061.061 0 0 0-.031-.028zM8.02 15.33c-1.183 0-2.157-1.085-2.157-2.419 0-1.333.956-2.419 2.157-2.419 1.21 0 2.176 1.096 2.157 2.42 0 1.333-.956 2.418-2.157 2.418zm7.975 0c-1.183 0-2.157-1.085-2.157-2.419 0-1.333.955-2.419 2.157-2.419 1.21 0 2.176 1.096 2.157 2.42 0 1.333-.946 2.418-2.157 2.418z" />
    </svg>
  );
}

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
  const [mcpClient, setMcpClient] = useState<"claude" | "cursor">("claude");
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

  const curlCmd = `curl -s "https://taotell-site.vercel.app/api/signals?source=${source}&limit=5"`;
  const mcpSnippet =
    mcpClient === "claude"
      ? `claude mcp add --transport http taotell https://taotell-site.vercel.app/api/mcp`
      : `{\n  "mcpServers": {\n    "taotell": { "url": "https://taotell-site.vercel.app/api/mcp" }\n  }\n}`;
  const discordCmd = `python3 examples/dtao_alert_bot.py --discord-webhook "$DISCORD_WEBHOOK_URL" --once`;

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

          <section style={{ display: "grid", gap: 12 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: 12, flexWrap: "wrap" }}>
              <div>
                <span className="micro">Consume automatically</span>
                <h2 style={{ fontSize: 18, fontWeight: 500, marginTop: 4 }}>Three ways to plug TaoTell into your workflow</h2>
              </div>
              <span className="small dim">Every channel serves the same publicly recomputable round bundle.</span>
            </div>

            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(290px, 1fr))", gap: 14 }}>
              {/* Card 1: HTTP API */}
              <div className="panel" style={{ padding: 18, display: "flex", flexDirection: "column", gap: 12, minWidth: 0 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                  <h3 style={{ fontSize: 15, fontWeight: 600 }}>1 · HTTP API</h3>
                  <span className="tag is-good">REST · no key</span>
                </div>
                <p className="small dim">Ranked JSON feed for scripts, dashboards, and automated rebalancers.</p>
                <div className="code" style={{ minWidth: 0, margin: 0 }}>
                  <CopyButton text={curlCmd} />
                  <pre style={{ overflowX: "auto", margin: 0 }}>{curlCmd}</pre>
                </div>
                <div style={{ marginTop: "auto", paddingTop: 4 }}>
                  <Link className="btn btn-sm" to="/docs/http-api">
                    API reference <Icon name="arrow" />
                  </Link>
                </div>
              </div>

              {/* Card 2: MCP Server */}
              <div className="panel" style={{ padding: 18, display: "flex", flexDirection: "column", gap: 12, minWidth: 0 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                  <h3 style={{ fontSize: 15, fontWeight: 600 }}>2 · MCP Server</h3>
                  <span className="tag is-acc">6 tools · AI agents</span>
                </div>
                <p className="small dim">
                  Attach <code>get_dtao_signals</code> &amp; 5 oracle tools directly to your coding or research agent.
                </p>
                <div style={{ display: "flex", gap: 6 }}>
                  <button
                    type="button"
                    className={`sample${mcpClient === "claude" ? " is-on" : ""}`}
                    aria-pressed={mcpClient === "claude"}
                    onClick={() => setMcpClient("claude")}
                  >
                    Claude Code
                  </button>
                  <button
                    type="button"
                    className={`sample${mcpClient === "cursor" ? " is-on" : ""}`}
                    aria-pressed={mcpClient === "cursor"}
                    onClick={() => setMcpClient("cursor")}
                  >
                    Cursor / Desktop
                  </button>
                </div>
                <div className="code" style={{ minWidth: 0, margin: 0 }}>
                  <CopyButton text={mcpSnippet} />
                  <pre style={{ overflowX: "auto", margin: 0 }}>{mcpSnippet}</pre>
                </div>
                <div style={{ marginTop: "auto", paddingTop: 4 }}>
                  <Link className="btn btn-sm" to="/docs/mcp-server">
                    Setup &amp; live test <Icon name="arrow" />
                  </Link>
                </div>
              </div>

              {/* Card 3: Alert Bots (Telegram + Discord) */}
              <div className="panel" style={{ padding: 18, display: "flex", flexDirection: "column", gap: 12, minWidth: 0 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                  <h3 style={{ fontSize: 15, fontWeight: 600 }}>3 · Alert Bots</h3>
                  <span className="tag">Telegram &amp; Discord</span>
                </div>
                <p className="small dim">
                  Query <code>/signals</code>, <code>/watch</code>, or <code>/ask 64</code> in Telegram, or push scheduled alerts into a Discord channel.
                </p>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  <a
                    className="btn btn-sm btn-p"
                    href={TELEGRAM_BOT_URL}
                    target="_blank"
                    rel="noreferrer"
                    style={{ display: "inline-flex", alignItems: "center", gap: 7 }}
                  >
                    <TelegramLogo />
                    <span>Open Telegram Bot</span>
                  </a>
                  <button
                    type="button"
                    className="btn btn-sm"
                    aria-expanded={showDiscord}
                    onClick={() => setShowDiscord((v) => !v)}
                    style={{ display: "inline-flex", alignItems: "center", gap: 7 }}
                  >
                    <DiscordLogo />
                    <span>{showDiscord ? "Hide Discord CLI" : "Discord Webhook"}</span>
                  </button>
                </div>
                {showDiscord && (
                  <div className="code" style={{ minWidth: 0, margin: 0 }}>
                    <CopyButton text={discordCmd} />
                    <pre style={{ overflowX: "auto", margin: 0 }}>{discordCmd}</pre>
                  </div>
                )}
                <p className="small dim" style={{ marginTop: "auto", paddingTop: 4 }}>
                  Webhook endpoint: <code>/api/telegram</code> · CLI script: <code>examples/dtao_alert_bot.py</code>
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
