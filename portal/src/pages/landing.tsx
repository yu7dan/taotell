import { useEffect, useMemo, useState } from "react";

import { Distribution } from "../components/charts";
import { Code, Icon, REPO, Reveal } from "../components/shell";
import { Link, useApp, useTip } from "../lib/app";
import { useJson, useRound, type Ladder, type RoundView, type Summary } from "../lib/data";
import { countdown, metricValue, pct, shortKey, utc } from "../lib/format";

interface Evidence {
  lab: { rows: { key: string; title: string; attacker_share: number; gain: number | null; passed: boolean }[]; passed: boolean };
  comparison: { rows: Record<string, Record<string, number>>; titles: Record<string, string> };
  backtest: {
    rounds: number;
    resolved: number;
    skill_bp: number;
    burn_bp: number;
    ranking: string[];
    miners: Record<string, { skill: number; rank: number; coefficient: number; weight_bp: number; reason: string }>;
  };
}

export function Landing({ summary, now }: { summary: Summary; now: number }) {
  const { source } = useApp();
  const latest = summary.rounds[summary.rounds.length - 1];
  const round = useRound(source, latest ? latest.index : null);
  const evidence = useJson<Evidence>("/data/evidence.json", false);
  const open = summary.status.open_round !== null;
  return (
    <>
      <section className="wrap hero">
        <div className="hero-chips">
          <Link to="/app" className="chip">
            <span className={`dot ${summary.replay ? "" : "live"}`} />
            {summary.replay ? "Mainnet replay" : "Live on testnet"} <b>NetUID {summary.netuid}</b>
            <span className="faint">·</span>
            {open ? (
              <>
                round <b>{summary.status.open_round}</b> open
              </>
            ) : (
              <>
                round <b>{summary.status.next_round}</b> in <b className="num">{countdown(Date.parse(summary.status.next_round_opens_at) - now)}</b>
              </>
            )}
          </Link>
          <Link to="/app/verify" className="chip">
            <Icon name="verify" size={13} /> Every number recomputable
          </Link>
          <a href={REPO} className="chip">
            Open source · Apache-2.0
          </a>
        </div>
        <div className="hero-grid">
          <div>
            <h1>
              Tomorrow's Bittensor, priced as a <span className="serif">probability.</span>
            </h1>
            <p className="lede">
              TaoTell is a forecast oracle for Bittensor's own economy. Every six hours it asks 400 questions about
              the subnets that receive the most emission — moving price, emission, pool depth — and competing miners
              answer them. Forecasts are sealed on chain, outcomes are read from chain, and miners are paid only for
              the error they remove.
            </p>
            <div className="hero-actions">
              <Link to="/app" className="btn btn-primary">
                Launch app <Icon name="arrow" size={14} />
              </Link>
              <Link to="/docs/scoring" className="btn">
                How miners are paid
              </Link>
              <Link to="/app/simulator" className="btn btn-ghost">
                Try to game it →
              </Link>
            </div>
          </div>
          <SheetMatrix round={round.data} />
        </div>

        <Stage summary={summary} round={round.data} now={now} />
      </section>

      <section className="wrap section tight">
        <Reveal>
          <div className="stats">
            <Stat value={summary.status.rounds} label="rounds" />
            <Stat value={summary.status.questions} label="questions asked" />
            <Stat value={summary.status.resolved} label="resolved from chain state" />
            <Stat value={summary.status.sheets_admitted} label="sheets admitted" />
            <Stat value={summary.status.sheets_rejected} label="sheets rejected" />
          </div>
        </Reveal>
      </section>

      <section className="wrap section">
        <Reveal>
          <div className="section-head">
            <div>
              <span className="eyebrow brand">The product</span>
              <h2 style={{ marginTop: 10 }}>
                The numbers a staker wants <span className="serif">a day early.</span>
              </h2>
              <p>
                A subnet's moving price decides whether it is deregistered. Its emission is your yield. Its pool depth
                is your slippage. Dashboards show where they are. TaoTell says where they will be, with a track
                record behind every number.
              </p>
            </div>
          </div>
        </Reveal>
        <div className="grid grid-3">
          <Reveal>
            <div className="card feature lift">
              <div className="card-pad">
                <span className="eyebrow">For stakers</span>
                <h3 style={{ marginTop: 8 }}>A forecast page for every subnet</h3>
                <p className="muted small" style={{ marginTop: 6 }}>
                  Where each metric lands in 24 hours, as a distribution — next to what the oracle said last time and
                  what happened.
                </p>
              </div>
              <div className="feature-art">
                <FeaturePreview round={round.data} />
              </div>
              <div className="card-pad" style={{ paddingTop: 0 }}>
                <Link to="/app/subnets" className="small">
                  Browse subnets →
                </Link>
              </div>
            </div>
          </Reveal>
          <Reveal delay={80}>
            <div className="card feature lift">
              <div className="card-pad">
                <span className="eyebrow">For analysts</span>
                <h3 style={{ marginTop: 8 }}>Ask the oracle</h3>
                <p className="muted small" style={{ marginTop: 6 }}>
                  Pick a subnet, a metric and a level. Get the probability, the reference it has to beat, and the
                  call that returns it.
                </p>
              </div>
              <div className="feature-art">
                <div className="codeblock">
                  <span className="c"># P(SN64 moving price ≥ 0.0535 τ)</span>
                  {"\n"}
                  <span className="k">GET</span> /api/forecast?netuid=<span className="v">64</span>
                  {"\n"}  &metric=<span className="v">moving_price</span>
                  {"\n"}  &at_or_above=<span className="v">0.0535</span>
                  {"\n\n"}
                  {"{ "}
                  <span className="s">"probability"</span>: <span className="v">0.68</span>,{"\n  "}
                  <span className="s">"reference"</span>: <span className="v">0.37</span>,{"\n  "}
                  <span className="s">"round"</span>: <span className="v">{summary.status.rounds ? summary.status.rounds - 1 : 0}</span>
                  {" }"}
                </div>
              </div>
              <div className="card-pad" style={{ paddingTop: 0 }}>
                <Link to="/app/ask" className="small">
                  Ask a question →
                </Link>
              </div>
            </div>
          </Reveal>
          <Reveal delay={160}>
            <div className="card feature lift">
              <div className="card-pad">
                <span className="eyebrow">For agents</span>
                <h3 style={{ marginTop: 8 }}>An MCP server, no key</h3>
                <p className="muted small" style={{ marginTop: 6 }}>
                  Point an agent at one URL. It can list the open round, read any forecast and check how the oracle
                  has done on that question family.
                </p>
              </div>
              <div className="feature-art">
                <div className="codeblock">
                  {"{ "}
                  <span className="s">"mcpServers"</span>: {"{\n    "}
                  <span className="s">"taotell"</span>: {"{\n      "}
                  <span className="s">"url"</span>: <span className="v">"…/api/mcp"</span>
                  {"\n    }\n  }\n}"}
                  {"\n"}
                  <span className="c"># tools: get_forecast · list_round</span>
                  {"\n"}
                  <span className="c">#        track_record · explain_weight</span>
                </div>
              </div>
              <div className="card-pad" style={{ paddingTop: 0 }}>
                <Link to="/docs/api" className="small">
                  API and MCP →
                </Link>
              </div>
            </div>
          </Reveal>
        </div>
      </section>

      <section className="wrap section">
        <div className="grid grid-2" style={{ alignItems: "center", gap: 48 }}>
          <Reveal>
            <span className="eyebrow brand">The mechanism</span>
            <h2 style={{ marginTop: 10 }}>
              Paid for the error you remove. <span className="serif">Nothing else.</span>
            </h2>
            <p className="lede" style={{ marginTop: 16 }}>
              A public reference forecast exists for every question. Miners are ranked by proven skill over it, and
              each is paid exactly the squared error it removes from what the miners above it left. A copy of a good
              model finds nothing left to remove. Whatever nobody earns is burned.
            </p>
            <div className="hero-actions">
              <Link to="/docs/scoring" className="btn">
                Read the mechanism
              </Link>
              <Link to="/docs/limits" className="btn btn-ghost">
                What is not solved →
              </Link>
            </div>
          </Reveal>
          <Reveal delay={100}>{evidence.data ? <Walk evidence={evidence.data} /> : <div className="card card-pad skeleton" style={{ height: 300 }} />}</Reveal>
        </div>
      </section>

      <section className="wrap section">
        <Reveal>
          <div className="section-head">
            <div>
              <span className="eyebrow brand">Adversaries</span>
              <h2 style={{ marginTop: 10 }}>
                Nineteen ways to cheat. <span className="serif">Measured.</span>
              </h2>
              <p>
                The deployed scoring function runs against clones, jittered clones, split forecasts, lottery armies
                and copycats in CI. Seven of those adversaries also run live on the testnet, next to the honest
                miners, sealing real transactions.
              </p>
            </div>
            <Link to="/app/simulator" className="btn">
              Open the simulator <Icon name="arrow" size={14} />
            </Link>
          </div>
        </Reveal>
        <Reveal>{evidence.data ? <Attacks evidence={evidence.data} /> : null}</Reveal>
      </section>

      <section className="wrap section">
        <div className="grid grid-2" style={{ gap: 48, alignItems: "center" }}>
          <Reveal>
            <div className="card">
              <div className="card-head">
                <span className="eyebrow">Recompute, offline</span>
                <span className="pill good">
                  <Icon name="verify" size={12} /> no chain, no network
                </span>
              </div>
              <div className="card-pad">
                <Code
                  text={`git clone ${REPO} && cd taotell\nuv sync --extra miner\nuv run taotell oracle recompute --data live`}
                />
                <p className="small muted" style={{ marginTop: 12 }}>
                  Rebuilds every question, opened sheet, outcome, score and weight from the stored chain reads and
                  compares bytes.
                </p>
              </div>
            </div>
          </Reveal>
          <Reveal delay={100}>
            <span className="eyebrow brand">Verification</span>
            <h2 style={{ marginTop: 10 }}>
              The chain is the <span className="serif">only channel.</span>
            </h2>
            <p className="lede" style={{ marginTop: 16 }}>
              A miner answers a round with one timelocked commitment on chain. The validator never hears from a
              miner: it reads the chain, opens the sheets with the public drand signature, and reads outcomes from a
              pinned block. Two validators that have never met compute the same weights, byte for byte.
            </p>
            <div className="hero-actions">
              <Link to="/app/verify" className="btn btn-primary">
                Verify in your browser <Icon name="arrow" size={14} />
              </Link>
            </div>
          </Reveal>
        </div>
      </section>

      <section className="wrap section">
        <Reveal>
          <div className="card" style={{ padding: "44px 36px", textAlign: "center", background: "linear-gradient(180deg, var(--panel-2), var(--panel))" }}>
            <h2>
              Mine it, query it, or <span className="serif">break it.</span>
            </h2>
            <p className="lede" style={{ margin: "14px auto 0" }}>
              One transaction per round to mine. One URL to query. One command to check us.
            </p>
            <div className="hero-actions" style={{ justifyContent: "center" }}>
              <Link to="/app" className="btn btn-primary">
                Launch app
              </Link>
              <Link to="/docs/mine" className="btn">
                Start mining
              </Link>
              <a href={REPO} className="btn">
                GitHub
              </a>
            </div>
          </div>
        </Reveal>
      </section>
    </>
  );
}

function Stat({ value, label }: { value: number; label: string }) {
  return (
    <div className="stat">
      <b className="num">{value.toLocaleString()}</b>
      <span>{label}</span>
    </div>
  );
}

/* --- the sheet: every question of the round as one cell ------------------- */

const FAMILY_COLUMNS: [string, number, string][] = [
  ["moving_price", 86400, "moving price"],
  ["tao_in_emission", 21600, "emission 6h"],
  ["tao_in_emission", 86400, "emission 24h"],
  ["tao_reserve", 86400, "pool depth"],
  ["pool_price", 86400, "spot price"],
];

function SheetMatrix({ round }: { round: RoundView | null }) {
  const tip = useTip();
  const { navigate } = useApp();
  const rows = useMemo(() => {
    const byNet = new Map<number, Map<string, Ladder>>();
    for (const ladder of round?.ladders ?? []) {
      if (!byNet.has(ladder.netuid)) byNet.set(ladder.netuid, new Map());
      byNet.get(ladder.netuid)!.set(`${ladder.metric}:${ladder.horizon}`, ladder);
    }
    return [...byNet.entries()].sort((a, b) => a[0] - b[0]);
  }, [round]);
  const cell = 13;
  const gap = 3;
  const groupGap = 9;
  const left = 44;
  const top = 26;
  const width = left + FAMILY_COLUMNS.length * (5 * (cell + gap) + groupGap);
  const height = top + Math.max(16, rows.length) * (cell + gap) + 4;
  const published = (round?.ladders ?? []).some((ladder) => ladder.rungs.some((rung) => rung.oracle_bp !== null));
  return (
    <div className="matrix card">
      <div className="card-head">
        <span className="eyebrow">{round ? `Round ${round.index} · ${round.questions} questions` : "The round"}</span>
        <span className="mono small faint">{published ? "oracle" : "reference · sealed"}</span>
      </div>
      <div style={{ padding: "14px 16px 12px" }}>
        {!round ? (
          <div className="skeleton" style={{ height: 300 }} />
        ) : (
          <svg className="viz" width="100%" viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Every question of the round: one cell per question, brighter means more likely" onMouseLeave={tip.hide}>
            {FAMILY_COLUMNS.map(([, , label], column) => (
              <text key={label} x={left + column * (5 * (cell + gap) + groupGap)} y={12} style={{ fontSize: 9.5 }}>
                {label}
              </text>
            ))}
            {rows.map(([netuid, ladders], row) => (
              <g key={netuid}>
                <text x={0} y={top + row * (cell + gap) + cell - 3} style={{ fontSize: 9.5 }}>
                  SN{netuid}
                </text>
                {FAMILY_COLUMNS.map(([metric, horizon], column) => {
                  const ladder = ladders.get(`${metric}:${horizon}`);
                  if (!ladder) return null;
                  return ladder.rungs.map((rung, position) => {
                    const value = rung.oracle_bp ?? rung.reference_bp;
                    const x = left + column * (5 * (cell + gap) + groupGap) + position * (cell + gap);
                    const y = top + row * (cell + gap);
                    return (
                      <rect
                        key={rung.id}
                        className="cell"
                        x={x}
                        y={y}
                        width={cell}
                        height={cell}
                        rx={3}
                        fill="var(--series-1)"
                        opacity={0.1 + (value / 10000) * 0.9}
                        stroke={rung.outcome === 1 ? "var(--ink)" : "none"}
                        strokeWidth={rung.outcome === 1 ? 1 : 0}
                        style={{ animationDelay: `${(row * 25 + column * 5 + position) * 4}ms`, cursor: "pointer" }}
                        onClick={() => navigate(`/app/subnet/${netuid}${window.location.search}`)}
                        onMouseMove={(event) =>
                          tip.show(
                            event,
                            <>
                              <b>{rung.title}</b>
                              <br />
                              {rung.oracle_bp === null ? "sealed" : `oracle ${pct(rung.oracle_bp)}`} <span className="faint">· reference {pct(rung.reference_bp)}</span>
                              {rung.outcome !== null && (
                                <>
                                  <br />
                                  resolved {rung.outcome === 1 ? "yes" : "no"}
                                </>
                              )}
                            </>,
                          )
                        }
                      />
                    );
                  });
                })}
              </g>
            ))}
          </svg>
        )}
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: 8 }} className="mono small faint">
          <span>one cell = one question</span>
          <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
            0%
            <span style={{ width: 70, height: 6, borderRadius: 3, background: "linear-gradient(90deg, var(--series-1-soft), var(--series-1))" }} />
            100%
          </span>
        </div>
      </div>
    </div>
  );
}

/* --- the lifecycle stage -------------------------------------------------- */

function Stage({ summary, round, now }: { summary: Summary; round: RoundView | null; now: number }) {
  const tip = useTip();
  const row = summary.rounds[summary.rounds.length - 1];
  const roles = useMemo(() => Object.fromEntries(summary.miners.map((miner) => [miner.hotkey, miner.role])), [summary.miners]);
  if (!row) {
    return (
      <div className="stage">
        <div className="stage-bar">
          <span className="eyebrow">Round 0</span>
          <span className="mono small muted">opens {utc(summary.status.next_round_opens_at)}</span>
        </div>
        <div className="empty">
          <b>The first round has not opened yet</b>
          It opens in {countdown(Date.parse(summary.status.next_round_opens_at) - now)}.
        </div>
      </div>
    );
  }
  const opens = Date.parse(row.opens_at);
  const closes = Date.parse(row.closes_at);
  const reveals = Date.parse(row.reveals_at);
  const horizons = summary.schedule.horizons_hours;
  const firstResolve = closes + horizons[0] * 3600_000;
  const lastResolve = closes + horizons[horizons.length - 1] * 3600_000;
  const active = now < closes ? 2 : now < reveals ? 3 : now < lastResolve && row.phase !== "resolved" ? 4 : 5;
  const progress = (from: number, to: number) => `${Math.max(0, Math.min(100, ((now - from) / (to - from)) * 100)).toFixed(1)}%`;
  const fill = (index: number): string => {
    if (index < active) return "100%";
    if (index > active) return "0%";
    if (active === 2) return progress(opens, closes);
    if (active === 3) return progress(closes, reveals);
    return progress(reveals, lastResolve);
  };
  const sealed = round?.sealed ?? null;
  const admitted = new Set(round?.admitted ?? []);
  const rejected = round?.rejected ?? {};
  const nodes: { step: string; title: string; body: React.ReactNode }[] = [
    {
      step: "01 · Read",
      title: "Pin the chain",
      body: (
        <>
          Mainnet state at block{" "}
          <span className="mono num">{round ? round.open_anchor.block.toLocaleString() : "…"}</span>
        </>
      ),
    },
    {
      step: "02 · Ask",
      title: `${row.questions} questions`,
      body: <>16 subnets × 5 families × 5 thresholds, generated from that state</>,
    },
    {
      step: "03 · Seal",
      title: sealed ? `${sealed.length} sheets on chain` : "Miners seal sheets",
      body:
        active === 2 ? (
          <>
            Timelocked commitments. Closes in <span className="mono num">{countdown(closes - now)}</span>
          </>
        ) : (
          <>One timelocked commitment per miner, read at the close block</>
        ),
    },
    {
      step: "04 · Unlock",
      title: round?.admitted ? `${round.admitted.length} admitted · ${Object.keys(rejected).length} rejected` : "drand opens them",
      body:
        active === 3 ? (
          <>
            Nobody can read a sheet for another <span className="mono num">{countdown(reveals - now)}</span>
          </>
        ) : (
          <>
            drand round <span className="mono num">{round ? round.reveal_round.toLocaleString() : "…"}</span>
          </>
        ),
    },
    {
      step: "05 · Resolve",
      title: row.resolved_horizons.length ? `Resolved +${row.resolved_horizons.join("h, +")}h` : "Outcomes from chain",
      body:
        active === 4 ? (
          <>
            Next batch in{" "}
            <span className="mono num">{countdown((now < firstResolve ? firstResolve : lastResolve) - now)}</span>, then
            weights
          </>
        ) : (
          <>Storage reads at a pinned block, then scores and weights</>
        ),
    },
  ];
  return (
    <div className="stage">
      <div className="stage-bar">
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <span className={`pill ${summary.replay ? "" : "live good"}`}>
            <span className="dot" />
            round {row.index}
          </span>
          <span className="mono small muted">opened {utc(row.opens_at)}</span>
        </div>
        <Link to={`/app/round/${row.index}`} className="small muted">
          Anchors, sheets and every question →
        </Link>
      </div>
      <div className="flow">
        {nodes.map((node, index) => {
          const position = index + 1;
          const state = position < active ? "done" : position === active ? "now" : "";
          return (
            <div key={node.step} className={`node ${state}`}>
              <div className="node-rail">
                <span className="node-dot" />
                {index < nodes.length - 1 && (
                  <span className="node-line">
                    <i style={{ width: fill(position) }} />
                  </span>
                )}
              </div>
              <div className="node-step">{node.step}</div>
              <h4>{node.title}</h4>
              <p>{node.body}</p>
            </div>
          );
        })}
      </div>
      <div className="stage-foot">
        <div>
          <span className="eyebrow">Sheets in this round</span>
          {sealed === null ? (
            <p className="small muted" style={{ marginTop: 10 }}>
              Sheets are being sealed on chain right now. They are counted at the close block and stay unreadable
              until drand unlocks them a minute later.
            </p>
          ) : sealed.length === 0 ? (
            <p className="small muted" style={{ marginTop: 10 }}>
              No sheet was sealed for this round.
            </p>
          ) : (
            <>
              <div className="sheets" onMouseLeave={tip.hide}>
                {sealed.map((hotkey, index) => {
                  const state = round?.admitted === null || round?.admitted === undefined ? "sealed" : admitted.has(hotkey) ? "admitted" : "rejected";
                  return (
                    <Link key={hotkey} to={`/app/miner/${hotkey}`}>
                      <span
                        className={`sheet ${state}`}
                        style={{ display: "block", animationDelay: `${index * 40}ms` }}
                        onMouseMove={(event) =>
                          tip.show(
                            event,
                            <>
                              <b className="mono">{shortKey(hotkey)}</b>
                              <br />
                              {roles[hotkey] ?? "undeclared"}
                              <br />
                              <span className="faint">{state === "rejected" ? `rejected: ${rejected[hotkey] ?? "not opened"}` : state}</span>
                            </>,
                          )
                        }
                      />
                    </Link>
                  );
                })}
              </div>
              <div className="legend" style={{ marginTop: 12 }}>
                <span>
                  <i style={{ background: "var(--good)" }} />
                  admitted
                </span>
                <span>
                  <i style={{ background: "var(--critical)" }} />
                  rejected
                </span>
                <span>
                  <i style={{ background: "var(--warning)" }} />
                  sealed
                </span>
              </div>
            </>
          )}
        </div>
        <div>
          <Featured round={round} />
        </div>
      </div>
    </div>
  );
}

function movingLadders(round: RoundView | null): Ladder[] {
  return (round?.ladders ?? []).filter((ladder) => ladder.metric === "moving_price");
}

function Featured({ round }: { round: RoundView | null }) {
  const ladders = movingLadders(round);
  const [index, setIndex] = useState(0);
  useEffect(() => {
    if (ladders.length < 2) return;
    const timer = window.setInterval(() => setIndex((value) => (value + 1) % ladders.length), 3600);
    return () => window.clearInterval(timer);
  }, [ladders.length]);
  if (!ladders.length) {
    return (
      <>
        <span className="eyebrow">Featured forecast</span>
        <p className="small muted" style={{ marginTop: 10 }}>
          Loading the round…
        </p>
      </>
    );
  }
  const ladder = ladders[index % ladders.length];
  const middle = ladder.rungs.find((rung) => rung.rung === "z00") ?? ladder.rungs[2];
  const shown = middle.oracle_bp ?? middle.reference_bp;
  return (
    <>
      <div style={{ display: "flex", justifyContent: "space-between", gap: 10 }}>
        <span className="eyebrow">Moving price · 24 h</span>
        <span className="mono small faint">
          {(index % ladders.length) + 1} / {ladders.length}
        </span>
      </div>
      <div style={{ display: "flex", alignItems: "flex-end", justifyContent: "space-between", gap: 16, marginTop: 10 }}>
        <div key={ladder.netuid} className="ticker">
          <div className="feature-num num">{pct(shown)}</div>
          <div className="small muted" style={{ marginTop: 6 }}>
            that <b style={{ color: "var(--ink)" }}>SN{ladder.netuid}</b> ends at or above{" "}
            <span className="mono">{metricValue(ladder.metric, ladder.base_value)}</span>
            <br />
            <span className="faint">
              {middle.oracle_bp === null ? "public reference — sheets are still sealed" : `public reference says ${pct(middle.reference_bp)}`}
            </span>
          </div>
        </div>
        <Distribution key={`d${ladder.netuid}`} ladder={ladder} width={190} height={74} />
      </div>
    </>
  );
}

function FeaturePreview({ round }: { round: RoundView | null }) {
  const ladders = movingLadders(round).slice(0, 3);
  if (!ladders.length) return <div className="skeleton" style={{ height: 120 }} />;
  return (
    <div style={{ display: "grid", gap: 8 }}>
      {ladders.map((ladder) => {
        const middle = ladder.rungs.find((rung) => rung.rung === "z00") ?? ladder.rungs[2];
        return (
          <div key={ladder.netuid} style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10, padding: "8px 10px", border: "1px solid var(--line)", borderRadius: 10, background: "var(--bg-2)" }}>
            <b className="mono small">SN{ladder.netuid}</b>
            <Distribution ladder={ladder} width={120} height={34} />
            <span className="num" style={{ fontWeight: 600, width: 44, textAlign: "right" }}>
              {pct(middle.oracle_bp ?? middle.reference_bp)}
            </span>
          </div>
        );
      })}
    </div>
  );
}

/* --- the walk: error left after each ranked miner -------------------------- */

function Walk({ evidence }: { evidence: Evidence }) {
  const { backtest } = evidence;
  const paid = backtest.ranking.map((name) => ({ name, ...backtest.miners[name] }));
  const total = paid.reduce((sum, miner) => sum + miner.weight_bp, 0) || 1;
  const [shown, setShown] = useState(0);
  useEffect(() => {
    const timer = window.setInterval(() => setShown((value) => (value >= paid.length ? 0 : value + 1)), 1500);
    return () => window.clearInterval(timer);
  }, [paid.length]);
  let remaining = 10000;
  const rows = paid.map((miner) => {
    const removed = Math.round((backtest.skill_bp * miner.weight_bp) / total);
    remaining -= removed;
    return { ...miner, removed, remaining };
  });
  return (
    <div className="card">
      <div className="card-head">
        <span className="eyebrow">The walk · 27 days of mainnet history</span>
        <span className="mono small faint">error left</span>
      </div>
      <div className="card-pad">
        <div className="walk-row">
          <span className="muted">public reference</span>
          <div className="walk-bar">
            <i style={{ width: "100%" }} />
          </div>
          <span className="num mono small" style={{ textAlign: "right" }}>
            100.0%
          </span>
        </div>
        {rows.map((miner, index) => {
          const on = index < shown;
          return (
            <div key={miner.name} className="walk-row" style={{ opacity: on ? 1 : 0.35, transition: "opacity .5s" }}>
              <span>
                <span className="faint mono small">{miner.rank}</span> <b>{miner.name}</b>
              </span>
              <div className="walk-bar">
                <i className="cut" style={{ width: `${on ? miner.remaining / 100 : (miner.remaining + miner.removed) / 100}%` }} />
              </div>
              <span className="num mono small" style={{ textAlign: "right" }}>
                {on ? (miner.removed ? `−${(miner.removed / 100).toFixed(2)}%` : "0.00%") : "…"}
              </span>
            </div>
          );
        })}
        <hr className="rule" style={{ margin: "12px 0" }} />
        <div className="grid grid-3" style={{ gap: 10 }}>
          <div>
            <div className="eyebrow">oracle removes</div>
            <b className="num" style={{ fontSize: 22 }}>
              {pct(backtest.skill_bp, 2)}
            </b>
          </div>
          <div>
            <div className="eyebrow">paid to miners</div>
            <b className="num" style={{ fontSize: 22 }}>
              {pct(10000 - backtest.burn_bp, 1)}
            </b>
          </div>
          <div>
            <div className="eyebrow">burned</div>
            <b className="num" style={{ fontSize: 22 }}>
              {pct(backtest.burn_bp, 1)}
            </b>
          </div>
        </div>
        <p className="small faint" style={{ marginTop: 12 }}>
          Each bar is what is left of the reference's squared error after that miner. Momentum beats the reference on
          its own, ranks below trend, and has nothing left to remove.
        </p>
      </div>
    </div>
  );
}

const RULE_LABEL: Record<string, string> = {
  "brier-floor": "score above a floor",
  proportional: "share by skill",
  contribution: "TaoTell",
};

function Attacks({ evidence }: { evidence: Evidence }) {
  const keys = Object.keys(evidence.comparison.rows);
  return (
    <div className="grid grid-3">
      {keys.slice(0, 6).map((key) => {
        const row = evidence.comparison.rows[key];
        return (
          <div key={key} className="card card-pad lift">
            <h3 style={{ fontSize: 15 }}>{evidence.comparison.titles[key]}</h3>
            <div style={{ display: "grid", gap: 10, marginTop: 14 }}>
              {(["brier-floor", "proportional", "contribution"] as const).map((rule) => (
                <div key={rule}>
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12.5 }}>
                    <span className={rule === "contribution" ? "" : "muted"} style={{ fontWeight: rule === "contribution" ? 600 : 400 }}>
                      {RULE_LABEL[rule]}
                    </span>
                    <span className="num mono">{(row[rule] * 100).toFixed(1)}%</span>
                  </div>
                  <div className="meter" style={{ marginTop: 4, height: 6 }}>
                    <span style={{ width: `${Math.max(0.8, row[rule] * 100)}%`, background: rule === "contribution" ? "var(--series-1)" : "var(--muted-mark)" }} />
                  </div>
                </div>
              ))}
            </div>
            <p className="small faint" style={{ marginTop: 12 }}>
              attacker's share of emission
            </p>
          </div>
        );
      })}
    </div>
  );
}
