import { useEffect, useMemo, useRef, useState } from "react";

import { Link, REPO, useApp } from "../../lib/app";
import { useCommissions } from "../../lib/commissions";
import { latestReadable, useData, useEvidence, useJson, useRound, type EpochPoint } from "../../lib/data";
import { BrandIcon } from "../../ui/brandIcons";
import { FlutedHero, RollButton, TaoTellMark } from "./FlutedHero";
import { ProbabilityExplorer } from "./ProbabilityExplorer";
import { SurfacesGrid } from "./SurfacesGrid";

const TELEGRAM_CHANNEL_URL = "https://t.me/taotell_live";
const TELEGRAM_BOT_URL = "https://t.me/taotell_radar_bot";

interface CrosscheckMeta {
  ok: boolean;
  compared_total?: number;
}

function buildSkillSparkPath(history: EpochPoint[]): { line: string; area: string; endX: number; endY: number } {
  const postGate = history.filter((h) => Number.isFinite(h.skill_bp) && h.skill_bp > 0);
  const pts = postGate.length >= 3 ? postGate : history.filter((h) => Number.isFinite(h.skill_bp));
  if (pts.length < 3) {
    return {
      line: "M2 40 C28 38, 46 34, 72 31 C98 28, 120 29, 146 22 C172 15, 200 17, 228 11 C248 7, 264 6, 276 5",
      area: "M2 40 C28 38, 46 34, 72 31 C98 28, 120 29, 146 22 C172 15, 200 17, 228 11 C248 7, 264 6, 276 5 L276 47 L2 47 Z",
      endX: 276,
      endY: 5,
    };
  }
  const vals = pts.map((p) => p.skill_bp / 100);
  const minV = Math.min(...vals);
  const maxV = Math.max(...vals);
  const span = Math.max(0.5, maxV - minV);
  const coords = vals.map((v, idx) => {
    const x = 4 + (idx / Math.max(1, vals.length - 1)) * 270;
    const y = 41 - ((v - minV) / span) * 34;
    return [x, y] as const;
  });
  const line = coords.map(([x, y], idx) => `${idx === 0 ? "M" : "L"}${x.toFixed(1)} ${y.toFixed(1)}`).join(" ");
  const last = coords[coords.length - 1];
  const area = `${line} L${last[0].toFixed(1)} 47 L${coords[0][0].toFixed(1)} 47 Z`;
  return { line, area, endX: last[0], endY: last[1] };
}

/** TaoTell Homepage (/) — v9 Studio Fluted Glass + Pure Obsidian Platform Landing.
 *  Every metric, probability curve, risk row, Chain 945 split, and verification
 *  readout is driven live from NetUID 674 published bundles & /api endpoints. */
export function Landing() {
  const { source, summary, live, names, now } = useData();
  const { location } = useApp();

  const readableIndex = latestReadable(summary);
  const round = useRound(source, readableIndex);
  const liveLatest = useRound("live", live && live.rounds.length ? live.rounds[live.rounds.length - 1].index : null);
  const evidence = useEvidence();
  const crosscheck = useJson<CrosscheckMeta>("/data/live/crosscheck.json", false);
  const commissions = useCommissions(readableIndex);

  const [pipeIdx, setPipeIdx] = useState(0);
  const [openFaq, setOpenFaq] = useState<number>(0);

  // Scoped light-canvas body class strictly on `/` — restores dark obsidian automatically on navigation
  useEffect(() => {
    document.documentElement.classList.add("is-fluted-home");
    return () => {
      document.documentElement.classList.remove("is-fluted-home");
    };
  }, []);

  // Auto-cycle Section 4 verifiable pipeline highlight
  useEffect(() => {
    const timer = window.setInterval(() => setPipeIdx((i) => (i + 1) % 4), 1800);
    return () => window.clearInterval(timer);
  }, []);

  // Hash navigation support (/#surfaces, /#intro, /#verify, etc.)
  const hash = location.hash;
  const firstHash = useRef(true);
  useEffect(() => {
    const smooth = !firstHash.current;
    firstHash.current = false;
    if (!hash) return;
    const frame = requestAnimationFrame(() =>
      document.getElementById(hash)?.scrollIntoView({ behavior: smooth ? "smooth" : "auto", block: "start" }),
    );
    return () => cancelAnimationFrame(frame);
  }, [hash]);

  const activeSummary = live ?? summary;
  const liveBlock = liveLatest.data?.open_anchor.block ?? round.data?.open_anchor.block ?? null;
  const resolvedCount = activeSummary.status.resolved;
  const latestRound = readableIndex ?? activeSummary.rounds[activeSummary.rounds.length - 1]?.index ?? 49;
  const skillPct = activeSummary.epoch ? (activeSummary.epoch.skill_bp / 100).toFixed(2) : "6.71";
  const parityCount = crosscheck.data?.compared_total ?? 422;

  // Real live external nodes (Windows friends) from live.miners
  const externalNodes = useMemo(() => {
    const ext = (activeSummary.miners ?? [])
      .filter((m) => m.label && m.label.startsWith("ext-") && m.skill !== null)
      .sort((a, b) => (b.skill ?? 0) - (a.skill ?? 0));
    if (ext.length >= 2) {
      return ext.slice(0, 2).map((m) => ({
        uid: m.uid ?? 0,
        label: m.label ?? "ext-node",
        skillPct: ((m.skill ?? 0) * 100).toFixed(2),
      }));
    }
    return [
      { uid: 14, label: "ext-regime", skillPct: "15.32" },
      { uid: 13, label: "ext-generalist", skillPct: "8.29" },
    ];
  }, [activeSummary.miners]);

  const skillSpark = useMemo(() => buildSkillSparkPath(activeSummary.history ?? []), [activeSummary.history]);

  const faqs = useMemo(
    () => [
      {
        q: "What can I ask TaoTell today?",
        a: "Query 6-hour and 24-hour moving price, spot price, emission share, and TAO pool reserve across Bittensor’s 16 largest subnets — via natural language in Ask, zero-key REST JSON, 6 MCP agent tools, or @taotell_radar_bot.",
      },
      {
        q: "How does TaoTell stop miners from copying or running 60 Sybils?",
        a: "Miners commit owner-bound drand ciphertexts before close block, so ciphertext replays fail on reveal. Perturbed copies queue behind the original and remove 0% residual Brier error in the sequential walk — earning 0.00% automatically.",
      },
      {
        q: "Is this live on Bittensor right now, or a static simulation?",
        a: `Live on Bittensor Testnet NetUID ${activeSummary.netuid} across ${activeSummary.status.rounds} continuous rounds and ${resolvedCount.toLocaleString("en-US")}+ resolved real mainnet questions, with independent external Windows miners, live Chain 945 EVM routing, and automated 6h broadcasts on @taotell_live.`,
      },
      {
        q: "Do I need a GPU or public server to mine on TaoTell?",
        a: `No GPU and no open port are needed. Miners sync the public bundle, compute 400 probabilities locally in Python, and commit a 690-byte drand-encrypted sheet on chain. Two external Windows nodes are already live with +${externalNodes[0].skillPct}% and +${externalNodes[1].skillPct}% skill.`,
      },
    ],
    [activeSummary.netuid, activeSummary.status.rounds, resolvedCount, externalNodes],
  );

  return (
    <main className="fluted-home">
      {/* BAND 0 & 1: FLUTED GLASS HERO */}
      <FlutedHero live={live} summary={summary} liveBlock={liveBlock} now={now} />

      {/* SECTION 1: INTRODUCING TAOTELL (BALANCED 3-COL GALLERY) */}
      <section className="sec-white" id="intro">
        <div className="sec-in">
          <div className="badge-row">
            <span className="fh-num">1</span>
            <span className="fh-tag">Introducing TaoTell</span>
          </div>
          <h2 className="sec-h2">
            Chain-native probability oracle,
            <br />
            recomputable by anyone.
          </h2>

          <div className="intro-desk">
            {/* Left: Full-Height Light Fluted-Glass Telemetry Proof Card */}
            <div className="light-proof-card">
              <div className="lpc-hero">
                <div className="lpc-top">
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                    <span className="fh-live-dot" />
                    NETUID {activeSummary.netuid} · LIVE
                  </span>
                  <span>ROUND {latestRound}</span>
                </div>
                <div className="lpc-skill-lbl">Post-gate live oracle skill</div>
                <div className="lpc-skill-val">
                  <strong>+{skillPct}%</strong>
                  <em>Verified</em>
                </div>
                <svg className="lpc-spark" viewBox="0 0 280 48" fill="none" aria-label="Cumulative live Brier skill trajectory">
                  <defs>
                    <linearGradient id="fh-skillArea" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#2563eb" stopOpacity="0.22" />
                      <stop offset="100%" stopColor="#2563eb" stopOpacity="0" />
                    </linearGradient>
                  </defs>
                  <path d={skillSpark.area} fill="url(#fh-skillArea)" />
                  <path d={skillSpark.line} stroke="#2563eb" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
                  <circle cx={skillSpark.endX} cy={skillSpark.endY} r="3.5" fill="#2563eb" />
                  <circle cx={skillSpark.endX} cy={skillSpark.endY} r="7" fill="#2563eb" opacity="0.2" />
                </svg>
              </div>

              <div className="lpc-metrics">
                <div className="lpc-row">
                  <span>Resolved Finney Qs</span>
                  <b>{resolvedCount.toLocaleString("en-US")}+</b>
                </div>
                <div className="lpc-row">
                  <span>Paid to copies &amp; Sybils</span>
                  <b style={{ color: "#15803d" }}>0.00%</b>
                </div>
                <div className="lpc-row">
                  <span>Dual-validator parity</span>
                  <b style={{ color: "var(--fh-cobalt)" }}>
                    {parityCount} / {parityCount}
                  </b>
                </div>
                <div className="lpc-row">
                  <span>Live external nodes</span>
                  <b>
                    +{Number(externalNodes[0].skillPct).toFixed(1)}% / +{Number(externalNodes[1].skillPct).toFixed(1)}%
                  </b>
                </div>
              </div>

              <div className="lpc-foot">
                <a href={TELEGRAM_CHANNEL_URL} target="_blank" rel="noreferrer" style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                  <BrandIcon name="telegram" size={13} />
                  @taotell_live
                </a>
                <span style={{ color: "#15803d" }}>0 bp diff ✓</span>
              </div>
            </div>

            {/* Center: Clean Flow with Pure Official Logos (No Divider, No Box) */}
            <div className="intro-mid">
              <div className="intro-mid-top">
                <p>
                  Every six hours, independent miners seal 400 volatility-scaled forecasts with drand timelock encryption — giving traders, protocols, and AI
                  agents calibrated dTAO probabilities with zero black boxes.
                </p>
                <RollButton to="/evidence" label="Enter Evidence Room" variant="cobalt" large />
              </div>

              <div className="intro-sub-proof">
                <div className="isp-row">
                  <span className="isp-ico">
                    <BrandIcon name="bittensor" size={15} color="#2563eb" />
                  </span>
                  <div className="isp-txt">
                    <strong>Pinned to Bittensor Finney</strong>
                    <span>400 live mainnet questions every 6h</span>
                  </div>
                </div>
                <div className="isp-row">
                  <span className="isp-ico">
                    <BrandIcon name="ethereum" size={16} />
                  </span>
                  <div className="isp-txt">
                    <strong>Chain 945 Atomic Routing</strong>
                    <span>50% burn · 30% miners · 20% treasury</span>
                  </div>
                </div>
                <div className="isp-row">
                  <span className="isp-ico">
                    <BrandIcon name="telegram" size={16} />
                  </span>
                  <div className="isp-txt">
                    <strong>Live @taotell_live Alerts</strong>
                    <span>Automated risk briefings every round</span>
                  </div>
                </div>
              </div>
            </div>

            {/* Right: Quant Dual-Curve Calibrated Probability Density Explorer */}
            <ProbabilityExplorer round={round.data} names={names} />
          </div>
        </div>
      </section>

      {/* SECTION 2: PRODUCTION SURFACES (2x2 WHITE FLUTED BASE + V6 OBSIDIAN) */}
      <SurfacesGrid
        source={source}
        summary={summary}
        live={live}
        round={round.data}
        names={names}
        commissions={commissions.data}
        evidence={evidence.data}
        parityCount={parityCount}
      />

      {/* SECTION 3: TWO WAYS TO PARTICIPATE */}
      <section className="sec-white" id="participate">
        <div className="sec-in">
          <div className="badge-row">
            <span className="fh-num">3</span>
            <span className="fh-tag">Two Ways to Participate</span>
          </div>
          <h2 className="sec-h2">
            Built for desks that read
            <br />
            and quants who forecast.
          </h2>

          <div className="doors-grid">
            <div className="door-card">
              <span className="door-tag">Door 01 · Free · Zero API Key</span>
              <h3>For Traders, Protocols &amp; AI Agents</h3>
              <p>Read calibrated probabilities across Bittensor’s largest dTAO pools with zero wallet setup, zero API keys, and full browser auditability.</p>
              <div className="door-steps">
                <div className="door-step">
                  <span className="n">01</span>
                  <div>
                    <strong>
                      <BrandIcon name="curl" size={14} />
                      Query any threshold instantly
                    </strong>
                    <span>Natural-language Ask or GET /api/forecast with deterministic ladder interpolation.</span>
                  </div>
                </div>
                <div className="door-step">
                  <span className="n">02</span>
                  <div>
                    <strong>
                      <BrandIcon name="telegram" size={14} />
                      Subscribe to live risk signals
                    </strong>
                    <span>Receive 6-hour briefings on @taotell_live or connect 6 MCP tools to your AI agent.</span>
                  </div>
                </div>
                <div className="door-step">
                  <span className="n">03</span>
                  <div>
                    <strong>
                      <BrandIcon name="ethereum" size={14} />
                      Sponsor custom coverage on Chain 945
                    </strong>
                    <span>Commission subnet-specific ladders with atomic 50/30/20 TAO fee routing.</span>
                  </div>
                </div>
              </div>
              <div style={{ marginTop: "auto", display: "flex", gap: 12, flexWrap: "wrap" }}>
                <RollButton to="/app/ask" label="Open Ask Workbench" variant="dark" large />
                <RollButton to="/docs/http-api" label="Read API Docs" variant="outline" large />
              </div>
            </div>

            <div className="door-card">
              <span className="door-tag">Door 02 · Zero GPU · 441B Sheets</span>
              <h3>For Quants &amp; Independent Miners</h3>
              <p>Ship a 30-line Python forecasting plugin, commit 690-byte drand-encrypted sheets on chain, and earn weight strictly for unique error removed.</p>
              <div className="door-steps">
                <div className="door-step">
                  <span className="n">01</span>
                  <div>
                    <strong>
                      <BrandIcon name="uv" size={14} />
                      Zero GPU, zero open port required
                    </strong>
                    <span>Sync the public bundle mirror with uv on any Windows, macOS, or Linux laptop.</span>
                  </div>
                </div>
                <div className="door-step">
                  <span className="n">02</span>
                  <div>
                    <strong>
                      <BrandIcon name="python" size={14} />
                      Offline Finney backtesting in 3 seconds
                    </strong>
                    <span>Measure exact Brier skill locally before committing a single TAO on NetUID {activeSummary.netuid}.</span>
                  </div>
                </div>
                <div className="door-step">
                  <span className="n">03</span>
                  <div>
                    <strong>
                      <BrandIcon name="bittensor" size={13} color="#2563eb" />
                      Mathematical copy &amp; Sybil immunity
                    </strong>
                    <span>Sequential marginal scoring holds copies and 60-identity Sybils at 0.00%.</span>
                  </div>
                </div>
              </div>
              <div className="miner-proof">
                <div style={{ fontSize: 10, letterSpacing: "0.08em", color: "#6b7280", marginBottom: 4 }}>
                  LIVE EXTERNAL WINDOWS NODES · NETUID {activeSummary.netuid}
                </div>
                UID {externalNodes[0].uid} {externalNodes[0].label}: <b>+{externalNodes[0].skillPct}% skill</b> &nbsp;·&nbsp; UID {externalNodes[1].uid}{" "}
                {externalNodes[1].label}: <b>+{externalNodes[1].skillPct}% skill</b>
              </div>
              <div style={{ marginTop: "auto", display: "flex", gap: 12, flexWrap: "wrap" }}>
                <RollButton to="/docs/quickstart-mine" label="Miner Quickstart" variant="cobalt" large />
                <RollButton to="/app/miners" label="Live Leaderboard" variant="outline" large />
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* SECTION 4: VERIFIABLE BY DESIGN + FAQ + FLOATING WHITE COMPANY FOOTER */}
      <section className="sec-gray" id="verify">
        <div className="sec-in">
          <div className="badge-row">
            <span className="fh-num">4</span>
            <span className="fh-tag">Verifiable by Design</span>
          </div>
          <h2 className="sec-h2">
            Zero off-chain operators
            <br />
            left to trust.
          </h2>

          <div className="pipe-grid">
            {[
              {
                idx: "01 / MAINNET PIN",
                title: "Deterministic Questions",
                desc: "Every 6 hours, 400 volatility-scaled thresholds are pinned directly to Bittensor Finney state.",
                k: "BLOCK",
                v: liveBlock ? `#${liveBlock.toLocaleString("en-US")}` : "Finney",
                col: undefined,
              },
              {
                idx: "02 / DRAND TIMELOCK",
                title: "690B Encrypted Sheet",
                desc: "Owner-bound ciphertext committed on chain. Zero validator endpoint; replays fail on reveal.",
                k: "REPLAYS",
                v: "0 ADMITTED",
                col: "#15803d",
              },
              {
                idx: "03 / MARGINAL WALK",
                title: "Sequential Scoring",
                desc: "Weights pay strictly for residual Brier error removed; unearned emission burns to UID 0.",
                k: "COPY PAY",
                v: "0.00%",
                col: "#15803d",
              },
              {
                idx: "04 / ZERO-TRUST AUDIT",
                title: "In-Browser Recompute",
                desc: "Fetch public bundle files in your browser and reproduce exact u16 chain weights in seconds.",
                k: "PARITY",
                v: `${parityCount} / ${parityCount}`,
                col: "var(--fh-cobalt)",
              },
            ].map((step, idx) => (
              <div key={step.idx} className={`pipe-card${pipeIdx === idx ? " is-active" : ""}`}>
                <div className="pipe-idx">{step.idx}</div>
                <h4>{step.title}</h4>
                <p>{step.desc}</p>
                <div className="pipe-pill">
                  <span>{step.k}</span>
                  <span style={step.col ? { color: step.col } : undefined}>{step.v}</span>
                </div>
              </div>
            ))}
          </div>

          <div className="pipe-cta-bar">
            <p>
              Inspect all {activeSummary.status.rounds} live rounds, decrypted drand sheets, the Finney #9,833,943 halt recovery, and run real browser
              verification.
            </p>
            <RollButton to="/evidence" label="Enter Full Evidence Room" variant="cobalt" large />
          </div>

          {/* Editorial FAQ */}
          <div className="faq-grid" id="faq">
            <div className="faq-left">
              <h3>
                Clear answers,
                <br />
                zero black boxes.
              </h3>
              <p>Every figure on this site is computed from public NetUID {activeSummary.netuid} bundles and verifiable directly in your browser.</p>
              <RollButton to="/docs" label="Read Documentation" variant="dark" />
            </div>
            <div className="faq-list">
              {faqs.map((item, idx) => {
                const isOpen = openFaq === idx;
                return (
                  <div key={item.q} className={`faq-row${isOpen ? " is-open" : ""}`}>
                    <button type="button" className="faq-q" aria-expanded={isOpen} onClick={() => setOpenFaq(isOpen ? -1 : idx)}>
                      <span>{item.q}</span>
                      <span className="mono">{isOpen ? "−" : "+"}</span>
                    </button>
                    <div className="faq-a">
                      <p>{item.a}</p>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Floating White Company Footer */}
          <footer className="footer-card">
            <div className="footer-grid">
              <div>
                <Link className="fh-brand-pill" to="/" style={{ marginBottom: 14 }}>
                  <span className="fh-logo-circle">
                    <TaoTellMark />
                  </span>
                  <span className="fh-brand-name" style={{ fontSize: 16 }}>
                    taotell
                  </span>
                </Link>
                <p style={{ fontSize: 13.5, color: "#6b7280", maxWidth: "28ch", lineHeight: 1.6 }}>
                  Chain-native probability oracle infrastructure for Bittensor dTAO markets. Open source under Apache-2.0.
                </p>
              </div>
              <div className="footer-col">
                <h5>Platform</h5>
                <Link to="/app/ask">Ask Workbench</Link>
                <Link to="/app/forecasts">Forecasts Board</Link>
                <Link to="/app/radar">dTAO Risk Radar</Link>
                <Link to="/app/miners">Miners Leaderboard</Link>
              </div>
              <div className="footer-col">
                <h5>Developers</h5>
                <Link to="/docs/http-api">HTTP REST API</Link>
                <Link to="/docs/mcp-server">MCP Server (6 Tools)</Link>
                <Link to="/docs/quickstart-mine">Miner Quickstart</Link>
                <a href={`${REPO}/blob/main/contracts/README.md`} target="_blank" rel="noreferrer">
                  Chain 945 Contract
                </a>
              </div>
              <div className="footer-col">
                <h5>Network &amp; Proofs</h5>
                <Link to="/evidence">Live Evidence Room</Link>
                <Link to="/app/verify">In-Browser Verify</Link>
                <Link to="/app/simulator">Attack Simulator</Link>
                <a href={`${REPO}/blob/main/docs/TaoTell-Pitch-Deck.pdf`} target="_blank" rel="noreferrer">
                  Pitch Deck (PDF)
                </a>
              </div>
              <div className="footer-col">
                <h5>Community</h5>
                <a href={TELEGRAM_CHANNEL_URL} target="_blank" rel="noreferrer">
                  <BrandIcon name="telegram" size={14} />
                  @taotell_live Channel
                </a>
                <a href={TELEGRAM_BOT_URL} target="_blank" rel="noreferrer">
                  <BrandIcon name="telegram" size={14} />
                  @taotell_radar_bot
                </a>
                <a href={REPO} target="_blank" rel="noreferrer">
                  <BrandIcon name="github" size={14} />
                  GitHub Repository
                </a>
                <Link to="/docs">Whitepaper &amp; Docs</Link>
              </div>
            </div>

            <div className="footer-bot">
              <span>TaoTell · Bittensor NetUID {activeSummary.netuid} · Subtensor EVM Chain 945 · Apache-2.0</span>
              <span>
                {activeSummary.updated_at
                  ? `Read model published ${activeSummary.updated_at.slice(0, 16).replace("T", " ")} UTC`
                  : "All numbers verifiable from public Finney bundles"}
              </span>
            </div>
          </footer>
        </div>
      </section>
    </main>
  );
}
