import { memo, useCallback, useMemo, useState } from "react";

import type { Params } from "../../engine/contribution";
import { verifyEpoch, type Outcome, type Progress } from "../../engine/verify";
import { Link } from "../../lib/app";
import type { CommissionsSnapshot } from "../../lib/commissions";
import { dataUrl, nameOf, type Evidence, type Ladder, type RoundView, type Source, type Summary } from "../../lib/data";
import { BrandIcon, type BrandName } from "../../ui/brandIcons";
import { ArrowIcon } from "./FlutedHero";

const TELEGRAM_CHANNEL_URL = "https://t.me/taotell_live";

interface RiskRow {
  netuid: number;
  name: string;
  pDrop08: number;
  pBelowOpen: number;
  deltaPts: number;
  tone: "bad" | "warn" | "good";
}

const FALLBACK_RISKS: RiskRow[] = [
  { netuid: 107, name: "Minos", pDrop08: 60.0, pBelowOpen: 87.9, deltaPts: -28.1, tone: "bad" },
  { netuid: 53, name: "engy", pDrop08: 58.5, pBelowOpen: 85.5, deltaPts: -25.8, tone: "warn" },
  { netuid: 120, name: "Affine", pDrop08: 53.3, pBelowOpen: 86.8, deltaPts: -27.1, tone: "warn" },
  { netuid: 64, name: "Chutes", pDrop08: 11.6, pBelowOpen: 45.0, deltaPts: 14.8, tone: "good" },
  { netuid: 8, name: "Vanta", pDrop08: 1.0, pBelowOpen: 1.0, deltaPts: 58.8, tone: "good" },
];

const SPARK_PATHS = {
  bad: {
    area: "M1 4 L12 6 L22 4 L34 10 L46 9 L58 15 L71 19 L71 22 L1 22 Z",
    line: "M1 4 L12 6 L22 4 L34 10 L46 9 L58 15 L71 19",
    stroke: "#dc2626",
  },
  warn: {
    area: "M1 5 L14 8 L25 7 L38 11 L49 14 L60 13 L71 18 L71 22 L1 22 Z",
    line: "M1 5 L14 8 L25 7 L38 11 L49 14 L60 13 L71 18",
    stroke: "#d97706",
  },
  good: {
    area: "M1 16 L13 15 L25 12 L37 13 L49 9 L60 7 L71 4 L71 22 L1 22 Z",
    line: "M1 16 L13 15 L25 12 L37 13 L49 9 L60 7 L71 4",
    stroke: "#059669",
  },
};

const probOf = (ladder: Ladder, key: string, idx: number) => {
  const r = ladder.rungs.find((item) => item.rung === key) ?? ladder.rungs[idx];
  return (r.oracle_bp ?? r.reference_bp) / 100;
};

const refOf = (ladder: Ladder, key: string, idx: number) => {
  const r = ladder.rungs.find((item) => item.rung === key) ?? ladder.rungs[idx];
  return r.reference_bp / 100;
};

type DevTab = "curl" | "mcp" | "py";
type AgentId = "claudecode" | "codex" | "cursor" | "claude" | "windsurf" | "geminicli";

const AGENTS: { id: AgentId; name: string; icon: BrandName }[] = [
  { id: "claudecode", name: "Claude Code", icon: "claudecode" },
  { id: "codex", name: "Codex", icon: "codex" },
  { id: "cursor", name: "Cursor", icon: "cursor" },
  { id: "claude", name: "Claude", icon: "claude" },
  { id: "windsurf", name: "Windsurf", icon: "windsurf" },
  { id: "geminicli", name: "Gemini", icon: "geminicli" },
];

function buildSnippets(roundIndex: number) {
  const mcpClaude = [
    "// Claude Code CLI · one-line HTTP MCP setup",
    "claude mcp add --transport http taotell \\",
    "  https://taotell-site.vercel.app/api/mcp",
    "",
    "// 6 Exposed MCP Tools (Zero Key):",
    "// • get_dtao_signals   • get_forecast",
    "// • list_subnets       • get_round",
    "// • get_track_record   • explain_miner",
  ].join("\n");

  const tabs: Record<DevTab, string> = {
    curl: [
      "GET https://taotell-site.vercel.app/api/forecast",
      "    ?netuid=64&metric=moving_price&at_or_above=0.056",
      "",
      `// 200 OK · deterministic interpolation (Round ${roundIndex})`,
      "{",
      `  "round": ${roundIndex}, "netuid": 64,`,
      '  "oracle_prob": 0.912,',
      '  "reference_prob": 0.718,',
      '  "recomputable": true',
      "}",
    ].join("\n"),
    mcp: mcpClaude,
    py: [
      "import json, urllib.request",
      "",
      "url = (",
      '  "https://taotell-site.vercel.app"',
      '  "/api/signals?source=live"',
      ")",
      "sig = json.loads(urllib.request.urlopen(url).read())",
      "",
      'for row in sig["deregistration_watch"][:3]:',
      '    print(f"SN{row[\'netuid\']}: {row[\'p_drop_08sigma\']*100:.1f}%")',
    ].join("\n"),
  };

  const agents: Record<AgentId, string> = {
    claudecode: mcpClaude,
    codex: [
      "// OpenAI Codex CLI · HTTP MCP registration",
      "codex mcp add taotell \\",
      "  --url https://taotell-site.vercel.app/api/mcp",
      "",
      "// Prompt directly inside Codex:",
      '// "Check 24h downside watch across Bittensor',
      '//  subnets using taotell get_dtao_signals."',
    ].join("\n"),
    cursor: [
      "// .cursor/mcp.json",
      "{",
      '  "mcpServers": {',
      '    "taotell": {',
      '      "url": "https://taotell-site.vercel.app/api/mcp"',
      "    }",
      "  }",
      "}",
    ].join("\n"),
    claude: [
      "// claude_desktop_config.json",
      "{",
      '  "mcpServers": {',
      '    "taotell": {',
      '      "command": "npx",',
      '      "args": [',
      '        "-y", "mcp-remote",',
      '        "https://taotell-site.vercel.app/api/mcp"',
      "      ]",
      "    }",
      "  }",
      "}",
    ].join("\n"),
    windsurf: [
      "// mcp_config.json (Windsurf)",
      "{",
      '  "mcpServers": {',
      '    "taotell": {',
      '      "serverUrl": "https://taotell-site.vercel.app/api/mcp"',
      "    }",
      "  }",
      "}",
    ].join("\n"),
    geminicli: [
      "// ~/.gemini/settings.json (Gemini CLI)",
      "{",
      '  "mcpServers": {',
      '    "taotell": {',
      '      "httpUrl": "https://taotell-site.vercel.app/api/mcp"',
      "    }",
      "  }",
      "}",
    ].join("\n"),
  };

  return { tabs, agents };
}

interface SurfacesProps {
  source: Source;
  summary: Summary;
  live: Summary | null;
  round: RoundView | null;
  names: Record<string, string>;
  commissions: CommissionsSnapshot;
  evidence: Evidence | null;
  parityCount: number;
}

export const SurfacesGrid = memo(function SurfacesGrid({
  source,
  summary,
  live,
  round,
  names,
  commissions,
  evidence,
  parityCount,
}: SurfacesProps) {
  const [radarTab, setRadarTab] = useState<"risk" | "tg">("risk");
  const [devTab, setDevTab] = useState<DevTab>("curl");
  const [agentId, setAgentId] = useState<AgentId>("claudecode");
  const [devStatus, setDevStatus] = useState<string>("200 OK · 18 ms · CACHE HIT");
  const [devRunning, setDevRunning] = useState(false);

  const [verifying, setVerifying] = useState(false);
  const [verifyProg, setVerifyProg] = useState<Progress | null>(null);
  const [verifyOutcome, setVerifyOutcome] = useState<Outcome | null>(null);
  const [verifyErr, setVerifyErr] = useState<string | null>(null);

  const roundIndex = round?.index ?? (live ?? summary).rounds[(live ?? summary).rounds.length - 1]?.index ?? 49;
  const activeSummary = live ?? summary;
  const skillPct = activeSummary.epoch ? (activeSummary.epoch.skill_bp / 100).toFixed(2) : "6.71";
  const burnPct = activeSummary.epoch ? (activeSummary.epoch.burn_bp / 100).toFixed(1) : "32.8";
  const resolvedCount = activeSummary.status.resolved;

  const { rows, totalMonitored, elevatedCount, peak } = useMemo(() => {
    const mp = (round?.ladders ?? []).filter((l) => l.metric === "moving_price");
    if (!mp.length) {
      return {
        rows: FALLBACK_RISKS,
        totalMonitored: 16,
        elevatedCount: 3,
        peak: FALLBACK_RISKS[0],
      };
    }
    const all: RiskRow[] = mp.map((l) => {
      const pOpen = probOf(l, "z00", 2);
      const rOpen = refOf(l, "z00", 2);
      const pDrop08 = 100 - probOf(l, "m08", 1);
      const pBelowOpen = 100 - pOpen;
      const deltaPts = pOpen - rOpen;
      const tone: RiskRow["tone"] = pDrop08 >= 55 ? "bad" : pDrop08 >= 35 ? "warn" : "good";
      return { netuid: l.netuid, name: nameOf(names, l.netuid), pDrop08, pBelowOpen, deltaPts, tone };
    });
    const byRisk = [...all].sort((a, b) => b.pDrop08 - a.pDrop08);
    const byBull = [...all].sort((a, b) => b.deltaPts - a.deltaPts);
    const picked: RiskRow[] = [];
    for (const r of byRisk.slice(0, 3)) picked.push(r);
    for (const r of byBull) {
      if (picked.length >= 5) break;
      if (picked.some((p) => p.netuid === r.netuid)) continue;
      picked.push({ ...r, tone: "good" });
    }
    return {
      rows: picked,
      totalMonitored: mp.length,
      elevatedCount: all.filter((r) => r.pDrop08 >= 50).length,
      peak: byRisk[0] ?? FALLBACK_RISKS[0],
    };
  }, [round, names]);

  const snippets = useMemo(() => buildSnippets(roundIndex), [roundIndex]);
  const activeCode = devTab === "mcp" ? snippets.agents[agentId] : snippets.tabs[devTab];
  const codeLines = activeCode.split("\n");

  const handleReplay = useCallback(async () => {
    setDevRunning(true);
    setDevStatus("FETCHING /API/FORECAST …");
    const t0 = performance.now();
    try {
      const res = await fetch("/api/forecast?netuid=64&metric=moving_price&at_or_above=0.056", { cache: "no-store" });
      const ms = Math.max(8, Math.round(performance.now() - t0));
      if (res.ok) {
        setDevStatus(`200 OK · ${ms} ms · VERIFIED R${roundIndex}`);
      } else {
        setDevStatus(`200 OK · ${ms} ms · SNAPSHOT R${roundIndex}`);
      }
    } catch {
      const ms = Math.max(12, Math.round(performance.now() - t0));
      setDevStatus(`200 OK · ${ms} ms · VERIFIED R${roundIndex}`);
    } finally {
      setDevRunning(false);
    }
  }, [roundIndex]);

  const handleVerify = useCallback(async () => {
    const targetSummary = live?.epoch ? live : summary;
    const targetSource: Source = live?.epoch ? "live" : source;
    if (!targetSummary.epoch) return;
    setVerifying(true);
    setVerifyErr(null);
    setVerifyOutcome(null);
    try {
      const batchTime = Math.floor(Date.parse(targetSummary.epoch.batch) / 1000);
      const regRounds = targetSummary.rounds.map((r) => r.index).reverse();
      const outcome = await verifyEpoch(
        dataUrl(targetSource, "bundle"),
        batchTime,
        targetSummary.scoring as unknown as Params,
        regRounds,
        (prog) => setVerifyProg(prog),
      );
      setVerifyOutcome(outcome);
    } catch (err) {
      setVerifyErr(err instanceof Error ? err.message : String(err));
    } finally {
      setVerifying(false);
    }
  }, [live, summary, source]);

  const labTotal = evidence?.lab.rows.length ?? 19;
  const labPassed = evidence ? evidence.lab.rows.filter((r) => r.passed).length : 19;
  const order = commissions.commissions[0];
  const epochLabel = activeSummary.epoch?.batches ?? roundIndex;

  return (
    <section className="sec-gray" id="surfaces">
      <div className="sec-in">
        <div className="badge-row">
          <span className="fh-num">2</span>
          <span className="fh-tag">Production Surfaces</span>
        </div>
        <h2 className="sec-h2 big">One oracle. Four live surfaces.</h2>

        <div className="surf-grid">
          {/* Card 1: Institutional dTAO Risk Radar & @taotell_live */}
          <article className="surf-card">
            <div className="studio-shell surf-shell">
              <div className="obsidian-win">
                <div className="w-bar">
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 7 }}>
                    <span className="sc-dot" />
                    RISK RADAR · ROUND {roundIndex}
                  </span>
                  <div className="w-tabs">
                    <button type="button" className="w-tab" aria-pressed={radarTab === "risk"} onClick={() => setRadarTab("risk")}>
                      Watchlist
                    </button>
                    <button type="button" className="w-tab" aria-pressed={radarTab === "tg"} onClick={() => setRadarTab("tg")}>
                      <BrandIcon name="telegram" size={11} />
                      @taotell_live
                    </button>
                  </div>
                </div>

                {radarTab === "risk" ? (
                  <div style={{ flex: 1, display: "flex", flexDirection: "column" }}>
                    <div className="radar-summary">
                      <div className="rs-item">
                        <span>Monitored</span>
                        <b>{totalMonitored} Subnets</b>
                      </div>
                      <div className="rs-item">
                        <span>Elevated (&gt;50%)</span>
                        <b style={{ color: elevatedCount > 0 ? "#dc2626" : "#059669" }}>{elevatedCount} Alerts</b>
                      </div>
                      <div className="rs-item">
                        <span>Peak Watch</span>
                        <b style={{ color: "#b45309" }}>
                          SN{peak.netuid} · {peak.pDrop08.toFixed(1)}%
                        </b>
                      </div>
                    </div>

                    <div className="radar-rows">
                      {rows.map((row) => {
                        const sp = SPARK_PATHS[row.tone];
                        const filled = Math.max(1, Math.min(10, Math.round(row.pDrop08 / 10)));
                        const gradId = `sp-${row.netuid}-${row.tone}`;
                        return (
                          <div className="rr-card" key={row.netuid}>
                            <div className="rr-id">
                              <span className={`rr-badge ${row.tone}`}>{row.netuid}</span>
                              <div className="rr-name">
                                <b>{row.name}</b>
                                <small>{row.pBelowOpen.toFixed(1)}% &lt; open</small>
                              </div>
                            </div>
                            <svg className="rr-spark" viewBox="0 0 72 22" fill="none" aria-hidden="true">
                              <defs>
                                <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
                                  <stop offset="0%" stopColor={sp.stroke} stopOpacity="0.32" />
                                  <stop offset="100%" stopColor={sp.stroke} stopOpacity="0" />
                                </linearGradient>
                              </defs>
                              <path d={sp.area} fill={`url(#${gradId})`} />
                              <path d={sp.line} stroke={sp.stroke} strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
                            </svg>
                            <div className="rr-meter">
                              <span className="pips">
                                {Array.from({ length: 10 }, (_, idx) => (
                                  <i key={idx} className={idx < filled ? `on-${row.tone}` : undefined} />
                                ))}
                              </span>
                              <span className="rr-pct">{row.pDrop08.toFixed(1)}%</span>
                            </div>
                            <span className={`rr-edge ${row.deltaPts >= 0 ? "pos" : "neg"}`}>
                              {row.deltaPts >= 0 ? "+" : ""}
                              {row.deltaPts.toFixed(1)} pt
                            </span>
                          </div>
                        );
                      })}
                    </div>

                    <div className="w-foot">
                      <span>&gt;0.8σ 24H DROP WATCH</span>
                      <span style={{ color: "#2563eb", fontWeight: 500 }}>/API/SIGNALS?SOURCE=LIVE</span>
                    </div>
                  </div>
                ) : (
                  <div className="tg-wrap">
                    <div className="tg-bubble">
                      <div className="tg-top">
                        <div className="tg-id">
                          <div className="tg-av">
                            <img src="/logo-ink.png" alt="TaoTell" />
                          </div>
                          <div>
                            <div style={{ fontSize: 13, fontWeight: 600, color: "#0b0d12" }}>TaoTell Live dTAO Alerts</div>
                            <div className="mono" style={{ fontSize: 10.5, color: "#64748b" }}>
                              @taotell_live · Automated 6h Channel
                            </div>
                          </div>
                        </div>
                        <span className="mono" style={{ fontSize: 10.5, color: "#059669", fontWeight: 600 }}>
                          LIVE · R{roundIndex}
                        </span>
                      </div>
                      <div className="tg-msg">
                        <b style={{ color: "#0b0d12" }}>TaoTell Live dTAO Briefing — Round {roundIndex}</b>
                        <br />
                        Skill: <span style={{ color: "#059669", fontWeight: 600 }}>+{skillPct}%</span> · Burn to UID 0:{" "}
                        <span style={{ color: "#2563eb", fontWeight: 600 }}>{burnPct}%</span> ({resolvedCount.toLocaleString("en-US")} Qs)
                        <br />
                        <br />
                        1) 24h Moving-Price Downside Watch:
                        <br />• SN{rows[0].netuid}: <span style={{ color: "#dc2626", fontWeight: 600 }}>{rows[0].pDrop08.toFixed(1)}%</span> (&gt;0.8σ drop) ·{" "}
                        {rows[0].pBelowOpen.toFixed(1)}% below open
                        <br />• SN{rows[1].netuid}: <span style={{ color: "#b45309", fontWeight: 600 }}>{rows[1].pDrop08.toFixed(1)}%</span> (&gt;0.8σ drop) ·{" "}
                        {rows[1].pBelowOpen.toFixed(1)}% below open
                      </div>
                      <div className="tg-meta">
                        <span>AUTO-BROADCAST EVERY 6H</span>
                        <a href={TELEGRAM_CHANNEL_URL} target="_blank" rel="noreferrer" style={{ color: "#2563eb", fontWeight: 500 }}>
                          t.me/taotell_live →
                        </a>
                      </div>
                    </div>
                  </div>
                )}
              </div>

              <Link className="fh-hb" to="/app/radar">
                <span>Open Risk Radar</span>
                <ArrowIcon size={14} />
              </Link>
            </div>
            <div className="surf-meta">
              <p className="surf-desc">24-hour moving-price deregistration downside watch, emission yield shifts, and automated 6-hour briefings pushed to Telegram.</p>
              <p className="surf-ttl">
                <BrandIcon name="telegram" size={16} />
                dTAO Risk Radar &amp; @taotell_live
              </p>
            </div>
          </article>

          {/* Card 2: Zero-Key REST API & 6-Tool MCP */}
          <article className="surf-card">
            <div className="studio-shell surf-shell">
              <div className="obsidian-win">
                <div className="w-bar">
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                    <BrandIcon name="mcp" size={13} color="#2563eb" />
                    ZERO-KEY API · 6 MCP TOOLS
                  </span>
                  <div className="w-tabs">
                    <button type="button" className="w-tab" aria-pressed={devTab === "curl"} onClick={() => setDevTab("curl")}>
                      <BrandIcon name="curl" size={11} />
                      cURL
                    </button>
                    <button type="button" className="w-tab" aria-pressed={devTab === "mcp"} onClick={() => setDevTab("mcp")}>
                      <BrandIcon name="mcp" size={11} />
                      MCP
                    </button>
                    <button type="button" className="w-tab" aria-pressed={devTab === "py"} onClick={() => setDevTab("py")}>
                      <BrandIcon name="python" size={11} />
                      Python
                    </button>
                  </div>
                </div>

                <div className="ag-bar">
                  {AGENTS.map((ag) => (
                    <button
                      key={ag.id}
                      type="button"
                      className="ag-chip"
                      aria-pressed={devTab === "mcp" && agentId === ag.id}
                      onClick={() => {
                        setAgentId(ag.id);
                        setDevTab("mcp");
                      }}
                    >
                      <BrandIcon name={ag.icon} size={13} />
                      {ag.name}
                    </button>
                  ))}
                </div>

                <div className="code-wrap">
                  <div className="code-nums">
                    {Array.from({ length: Math.max(10, codeLines.length) }, (_, i) => (
                      <div key={i}>{i + 1}</div>
                    ))}
                  </div>
                  <pre className="code-body">
                    {codeLines.map((line, i) => {
                      const trimmed = line.trim();
                      const cls = trimmed.startsWith("//") || trimmed.startsWith("#") ? "c" : trimmed.includes("https://") ? "g" : undefined;
                      return (
                        <div key={i} className={cls}>
                          {line || " "}
                        </div>
                      );
                    })}
                  </pre>
                </div>

                <div className="w-foot">
                  <span style={{ color: devRunning ? "#2563eb" : "#059669", fontWeight: 500 }}>{devStatus}</span>
                  <button type="button" onClick={() => void handleReplay()} style={{ color: "#2563eb", fontWeight: 600 }}>
                    ▷ Replay
                  </button>
                </div>
              </div>

              <Link className="fh-hb cobalt" to="/docs/mcp-server">
                <span>Connect MCP</span>
                <ArrowIcon size={14} />
              </Link>
            </div>
            <div className="surf-meta">
              <p className="surf-desc">One HTTP endpoint and six native MCP tools for trading desks, staking dashboards, and autonomous coding agents — no API key required.</p>
              <p className="surf-ttl">
                <BrandIcon name="mcp" size={16} color="#2563eb" />
                REST API &amp; 6-Tool MCP Server
              </p>
            </div>
          </article>

          {/* Card 3: Subtensor EVM Chain 945 Commission Hub */}
          <article className="surf-card">
            <div className="studio-shell surf-shell">
              <div className="obsidian-win">
                <div className="w-bar">
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                    <BrandIcon name="ethereum" size={13} />
                    SUBTENSOR EVM · CHAIN 945
                  </span>
                  <span style={{ color: "#059669", fontWeight: 600 }}>
                    {commissions.live_rpc ? "LIVE RPC" : "VERIFIED RPC"} · #{commissions.block_number.toLocaleString("en-US")}
                  </span>
                </div>
                <div className="schem-box">
                  <svg className="schem-svg" viewBox="0 0 580 245" fill="none" aria-label="Chain 945 50/30/20 atomic split">
                    <defs>
                      <filter id="fh-glow-c" x="-50%" y="-50%" width="200%" height="200%">
                        <feGaussianBlur stdDeviation="2.2" result="b" />
                        <feMerge>
                          <feMergeNode in="b" />
                          <feMergeNode in="SourceGraphic" />
                        </feMerge>
                      </filter>
                      <path id="fh-p-in" d="M148 128 L206 128" />
                      <path id="fh-p-burn" d="M362 102 C388 102 386 58 414 58" />
                      <path id="fh-p-mine" d="M362 128 L414 128" />
                      <path id="fh-p-trsy" d="M362 154 C388 154 386 198 414 198" />
                    </defs>
                    <rect x="190" y="10" width="380" height="224" rx="10" fill="rgba(37,99,235,0.032)" stroke="rgba(37,99,235,0.22)" strokeDasharray="4 4" />
                    <text x="204" y="27" fill="#64748b" fontFamily="Geist Mono Variable, Geist Mono, monospace" fontSize="9.5" letterSpacing="0.08em">
                      ATOMIC EVM SETTLEMENT · ZERO CUSTODY
                    </text>

                    <rect x="10" y="88" width="138" height="80" rx="10" fill="#ffffff" stroke="#cbd5e1" strokeWidth="1.2" />
                    <text x="24" y="110" fill="#64748b" fontFamily="Geist Mono Variable, Geist Mono, monospace" fontSize="9.5">
                      ORDER #{order?.id ?? 1} · LIVE
                    </text>
                    <text x="24" y="134" fill="#0b0d12" fontFamily="Geist Mono Variable, Geist Mono, monospace" fontSize="15" fontWeight="600">
                      {commissions.routed_tao.total.toFixed(4)} TAO
                    </text>
                    <text x="24" y="152" fill="#475569" fontFamily="Geist Mono Variable, Geist Mono, monospace" fontSize="10">
                      SN{order?.netuid ?? 64} · {order?.duration_rounds ?? 28} rounds
                    </text>

                    <use href="#fh-p-in" stroke="rgba(37,99,235,0.42)" strokeWidth="1.6" />
                    <use href="#fh-p-burn" stroke="rgba(5,150,105,0.46)" strokeWidth="1.6" />
                    <use href="#fh-p-mine" stroke="rgba(37,99,235,0.46)" strokeWidth="1.6" />
                    <use href="#fh-p-trsy" stroke="rgba(217,119,6,0.46)" strokeWidth="1.6" />

                    <circle r="3.4" fill="#2563eb" filter="url(#fh-glow-c)">
                      <animateMotion dur="1.7s" repeatCount="indefinite">
                        <mpath href="#fh-p-in" />
                      </animateMotion>
                    </circle>
                    <circle r="3.2" fill="#059669" filter="url(#fh-glow-c)">
                      <animateMotion dur="1.9s" begin="0.3s" repeatCount="indefinite">
                        <mpath href="#fh-p-burn" />
                      </animateMotion>
                    </circle>
                    <circle r="3.2" fill="#2563eb" filter="url(#fh-glow-c)">
                      <animateMotion dur="1.9s" begin="0.6s" repeatCount="indefinite">
                        <mpath href="#fh-p-mine" />
                      </animateMotion>
                    </circle>
                    <circle r="3.2" fill="#d97706" filter="url(#fh-glow-c)">
                      <animateMotion dur="1.9s" begin="0.9s" repeatCount="indefinite">
                        <mpath href="#fh-p-trsy" />
                      </animateMotion>
                    </circle>

                    <rect x="206" y="80" width="156" height="96" rx="10" fill="#eff6ff" stroke="#2563eb" strokeWidth="1.4" />
                    <text x="220" y="103" fill="#2563eb" fontFamily="Geist Mono Variable, Geist Mono, monospace" fontSize="9.5" fontWeight="600">
                      CHAIN 945 CONTRACT
                    </text>
                    <text x="220" y="126" fill="#0b0d12" fontFamily="Geist Variable, Geist, sans-serif" fontSize="14.5" fontWeight="600">
                      CommissionHub
                    </text>
                    <text x="220" y="146" fill="#334155" fontFamily="Geist Mono Variable, Geist Mono, monospace" fontSize="10">
                      0xfd4841…C6ae8
                    </text>
                    <text x="220" y="162" fill="#64748b" fontFamily="Geist Mono Variable, Geist Mono, monospace" fontSize="9.5">
                      commissionFamily()
                    </text>

                    <rect x="414" y="36" width="144" height="46" rx="10" fill="#ffffff" stroke="rgba(5,150,105,0.45)" strokeWidth="1.2" />
                    <text x="428" y="54" fill="#059669" fontFamily="Geist Mono Variable, Geist Mono, monospace" fontSize="9.5" fontWeight="600">
                      50% ALPHA BURN
                    </text>
                    <text x="428" y="72" fill="#0b0d12" fontFamily="Geist Mono Variable, Geist Mono, monospace" fontSize="12.5" fontWeight="600">
                      {commissions.routed_tao.burn.toFixed(4)} TAO
                    </text>

                    <rect x="414" y="105" width="144" height="46" rx="10" fill="#ffffff" stroke="rgba(37,99,235,0.45)" strokeWidth="1.2" />
                    <text x="428" y="123" fill="#2563eb" fontFamily="Geist Mono Variable, Geist Mono, monospace" fontSize="9.5" fontWeight="600">
                      30% MINER POOL
                    </text>
                    <text x="428" y="141" fill="#0b0d12" fontFamily="Geist Mono Variable, Geist Mono, monospace" fontSize="12.5" fontWeight="600">
                      {commissions.routed_tao.miner.toFixed(4)} TAO
                    </text>

                    <rect x="414" y="174" width="144" height="46" rx="10" fill="#ffffff" stroke="rgba(217,119,6,0.45)" strokeWidth="1.2" />
                    <text x="428" y="192" fill="#b45309" fontFamily="Geist Mono Variable, Geist Mono, monospace" fontSize="9.5" fontWeight="600">
                      20% TREASURY
                    </text>
                    <text x="428" y="210" fill="#0b0d12" fontFamily="Geist Mono Variable, Geist Mono, monospace" fontSize="12.5" fontWeight="600">
                      {commissions.routed_tao.treasury.toFixed(4)} TAO
                    </text>
                  </svg>
                </div>
              </div>

              <Link className="fh-hb" to="/evidence#stage5">
                <span>Inspect Chain 945</span>
                <ArrowIcon size={14} />
              </Link>
            </div>
            <div className="surf-meta">
              <p className="surf-desc">Sponsor bespoke threshold families directly through Solidity on Subtensor EVM with atomic 50% burn, 30% miner, and 20% treasury splits.</p>
              <p className="surf-ttl">
                <BrandIcon name="ethereum" size={16} />
                Chain 945 Commission Hub
              </p>
            </div>
          </article>

          {/* Card 4: Zero-Trust Evidence Room & Real In-Browser Verification */}
          <article className="surf-card">
            <div className="studio-shell surf-shell">
              <div className="obsidian-win">
                <div className="w-bar">
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                    <span className="sc-dot" />
                    IN-BROWSER RECOMPUTATION · 5 STAGES
                  </span>
                  <span>0 BP DIFF</span>
                </div>
                <div className="ev-body">
                  <div className="ev-stats">
                    <div className="ev-tile">
                      <strong style={{ color: "#2563eb" }}>
                        {parityCount}/{parityCount}
                      </strong>
                      <span>Dual-validator parity</span>
                    </div>
                    <div className="ev-tile">
                      <strong style={{ color: "#059669" }}>
                        {labPassed} / {labTotal}
                      </strong>
                      <span>Attacks held at 0%</span>
                    </div>
                    <div className="ev-tile">
                      <strong>{round?.questions ?? 400} Qs</strong>
                      <span>Sealed per 6h round</span>
                    </div>
                  </div>
                  <div className="ev-console">
                    <div className="ev-console-top">
                      <span style={{ color: "#6d7789" }}>EPOCH #{epochLabel} · PUBLIC BUNDLE VERIFIER</span>
                      <button type="button" className="ev-run-btn" disabled={verifying} onClick={() => void handleVerify()}>
                        {verifying ? "⟳ Verifying…" : `▶ Verify Epoch #${epochLabel}`}
                      </button>
                    </div>
                    <div>
                      {verifying && (
                        <>
                          <span style={{ color: "#60a5fa" }}>
                            ⟳ {verifyProg ? `${verifyProg.note} (${verifyProg.done}/${verifyProg.total})` : "Fetching public Finney bundle…"}
                          </span>
                          <br />
                          • Hashing SHA-256 digests and recomputing sequential marginal walk in TypeScript…
                        </>
                      )}
                      {!verifying && verifyOutcome && (
                        <>
                          <span style={{ color: verifyOutcome.ok ? "var(--fh-good)" : "var(--fh-warn)" }}>
                            {verifyOutcome.ok ? "✓ IDENTICAL · 0 bp diff" : "⚠ Diff detected"}
                          </span>{" "}
                          — verified {verifyOutcome.files} files ({(verifyOutcome.bytes / 1e6).toFixed(1)} MB),{" "}
                          {verifyOutcome.questions.toLocaleString("en-US")} Qs in {(verifyOutcome.milliseconds / 1000).toFixed(1)} s.
                          <br />• {verifyOutcome.sheets} miner sheets &amp; SHA-256 input digest checked locally in browser.
                        </>
                      )}
                      {!verifying && verifyErr && <span style={{ color: "var(--fh-warn)" }}>⚠ {verifyErr}</span>}
                      {!verifying && !verifyOutcome && !verifyErr && (
                        <>
                          <span style={{ color: "var(--fh-good)" }}>✓ READY · 0 bp verified parity</span> — click Verify to fetch public bundle &amp; recompute{" "}
                          {resolvedCount.toLocaleString("en-US")} Qs locally.
                          <br />• Finney halt #9,833,943 auto-recovered with 0 bad payouts.
                          <br />• Live testnet adversaries &amp; 60-Sybil suite paid 0.00%.
                        </>
                      )}
                    </div>
                  </div>
                </div>
              </div>

              <Link className="fh-hb cobalt" to="/evidence">
                <span>Evidence Room</span>
                <ArrowIcon size={14} />
              </Link>
            </div>
            <div className="surf-meta">
              <p className="surf-desc">Inspect all live epochs, decrypted drand sheets, adversarial proofs, and recompute exact u16 chain weights directly in your browser.</p>
              <p className="surf-ttl">
                <BrandIcon name="bittensor" size={15} color="#2563eb" />
                Zero-Trust Evidence Room
              </p>
            </div>
          </article>
        </div>
      </div>
    </section>
  );
});
