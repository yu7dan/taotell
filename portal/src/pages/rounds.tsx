import { useMemo, useState } from "react";

import { Distribution } from "../components/charts";
import { Loading } from "../components/shell";
import { Link, useApp } from "../lib/app";
import { useRound, type Anchor, type Ladder, type Metric, type RoundView, type Summary } from "../lib/data";
import { familyLabel, landedBin, metricValue, pct, shortKey, utc } from "../lib/format";

const PHASE_TONE: Record<string, string> = { open: "live", sealed: "warn", revealed: "", resolved: "good", scheduled: "" };

export function Rounds({ summary }: { summary: Summary }) {
  const { navigate } = useApp();
  const rows = [...summary.rounds].reverse();
  return (
    <div className="wrap">
      <div className="section-head" style={{ marginTop: 10 }}>
        <div>
          <h2>Rounds</h2>
          <p>
            A round opens every {summary.schedule.period_hours} hours. Its questions are fixed from chain state at the
            open, sheets are sealed until {summary.schedule.commit_window_minutes} minutes later, and it resolves in
            batches {summary.schedule.horizons_hours.join(" and ")} hours after the close.
          </p>
        </div>
      </div>
      {rows.length === 0 ? (
        <div className="card empty">
          <b>No round yet</b>The first round opens {utc(summary.status.next_round_opens_at)}.
        </div>
      ) : (
        <div className="card table-wrap">
          <table>
            <thead>
              <tr>
                <th>Round</th>
                <th>Opened</th>
                <th>Phase</th>
                <th className="r">Questions</th>
                <th className="r">Sealed</th>
                <th className="r">Admitted</th>
                <th className="r">Rejected</th>
                <th>Resolved</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.index} className="row-link" onClick={() => navigate(`/app/round/${row.index}${window.location.search}`)}>
                  <td>
                    <Link to={`/app/round/${row.index}`}>
                      <b>#{row.index}</b>
                    </Link>
                  </td>
                  <td className="num">{utc(row.opens_at)}</td>
                  <td>
                    <span className={`pill ${PHASE_TONE[row.phase] ?? ""}`}>
                      <span className="dot" />
                      {row.phase}
                    </span>
                  </td>
                  <td className="r num">{row.questions}</td>
                  <td className="r num">{row.sealed ?? "–"}</td>
                  <td className="r num">{row.admitted ?? "–"}</td>
                  <td className="r num">{row.rejected ? Object.keys(row.rejected).length : "–"}</td>
                  <td className="num muted">{row.resolved_horizons.length ? row.resolved_horizons.map((h) => `${h}h`).join(" · ") : "–"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function explorer(anchor: Anchor): string | null {
  if (anchor.chain === "finney") return `https://taostats.io/block/${anchor.block}`;
  if (anchor.chain === "test")
    return `https://polkadot.js.org/apps/?rpc=wss%3A%2F%2Ftest.finney.opentensor.ai%3A443#/explorer/query/${anchor.block}`;
  return null;
}

function AnchorCell({ label, when, anchor, note }: { label: string; when: string; anchor: Anchor | null | undefined; note: string }) {
  const url = anchor ? explorer(anchor) : null;
  return (
    <div className="card card-pad">
      <div className="eyebrow">{label}</div>
      <div style={{ fontWeight: 650, marginTop: 4 }} className="num">
        {utc(when)}
      </div>
      <div className="small muted" style={{ marginTop: 6 }}>
        {anchor && anchor.block > 0 ? (
          <>
            {anchor.chain} block{" "}
            {url ? (
              <a href={url} className="num">
                {anchor.block.toLocaleString()}
              </a>
            ) : (
              <span className="num">{anchor.block.toLocaleString()}</span>
            )}
            <div className="mono faint" style={{ overflow: "hidden", textOverflow: "ellipsis" }} title={anchor.hash}>
              {anchor.hash.slice(0, 18)}…
            </div>
          </>
        ) : (
          <span className="faint">not reached yet</span>
        )}
      </div>
      <div className="small faint" style={{ marginTop: 6 }}>
        {note}
      </div>
    </div>
  );
}

export function Round({ summary, index }: { summary: Summary; index: number }) {
  const { source } = useApp();
  const round = useRound(source, index);
  const roles = useMemo(() => Object.fromEntries(summary.miners.map((miner) => [miner.hotkey, miner.role])), [summary.miners]);
  if (!round.data) {
    return (
      <div className="wrap" style={{ marginTop: 10 }}>
        {round.error ? (
          <div className="card empty">
            <b>Round {index} is not published</b>
            {round.error}. <Link to="/app/rounds">All rounds</Link>
          </div>
        ) : (
          <Loading lines={6} />
        )}
      </div>
    );
  }
  const view = round.data;
  const horizons = summary.schedule.horizons_hours;
  const closes = Date.parse(view.closes_at);
  return (
    <div className={`wrap ${round.stale ? "stale" : ""}`}>
      <div className="section-head" style={{ marginTop: 10 }}>
        <div>
          <div className="small">
            <Link to="/app/rounds">Rounds</Link> <span className="faint">/</span>
          </div>
          <h2 style={{ marginTop: 4 }}>
            Round #{view.index}{" "}
            <span className={`pill ${PHASE_TONE[view.phase] ?? ""}`} style={{ verticalAlign: 3 }}>
              <span className="dot" />
              {view.phase}
            </span>
          </h2>
          <p>
            {view.questions} questions, fixed from mainnet state at the open anchor. Every time below is pinned to the
            first block at or after it.
          </p>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          {index > 0 && (
            <Link className="btn" to={`/app/round/${index - 1}`}>
              ← #{index - 1}
            </Link>
          )}
          {index + 1 < summary.status.rounds && (
            <Link className="btn" to={`/app/round/${index + 1}`}>
              #{index + 1} →
            </Link>
          )}
        </div>
      </div>

      <div className="grid grid-4">
        <AnchorCell label="Open" when={view.opens_at} anchor={view.open_anchor} note="Questions and thresholds are computed from this block." />
        <AnchorCell label="Close" when={view.closes_at} anchor={view.close_anchor} note="A sheet counts only if it is sealed in the state of this block." />
        {horizons.map((hours) => (
          <AnchorCell
            key={hours}
            label={`Resolve +${hours} h`}
            when={new Date(closes + hours * 3600_000).toISOString()}
            anchor={view.resolve_anchors[String(hours * 3600)]}
            note="Outcomes are storage reads at this block."
          />
        ))}
      </div>

      <Sheets view={view} roles={roles} />
      <Questions view={view} />
    </div>
  );
}

function Sheets({ view, roles }: { view: RoundView; roles: Record<string, string | null> }) {
  const sealed = view.sealed ?? [];
  const admitted = new Set(view.admitted ?? []);
  const rejected = view.rejected ?? {};
  return (
    <section className="section">
      <div className="section-head">
        <div>
          <h2>Sheets</h2>
          <p>
            Each miner answers the round with one timelocked commitment. The validator reads them from chain state at
            the close block and opens them with drand round <span className="num">{view.reveal_round.toLocaleString()}</span>.
          </p>
        </div>
      </div>
      {view.sealed === null ? (
        <div className="card empty">
          <b>The round has not closed</b>Sealed sheets are read at {utc(view.closes_at)}.
        </div>
      ) : sealed.length === 0 ? (
        <div className="card empty">
          <b>No sheet was sealed for this round</b>
        </div>
      ) : (
        <div className="card table-wrap">
          <table>
            <thead>
              <tr>
                <th>Hotkey</th>
                <th>Declared role</th>
                <th>Result</th>
              </tr>
            </thead>
            <tbody>
              {sealed.map((hotkey) => (
                <tr key={hotkey}>
                  <td>
                    <Link to={`/app/miner/${hotkey}`} className="mono">
                      {shortKey(hotkey)}
                    </Link>
                  </td>
                  <td className="muted">{roles[hotkey] ?? "–"}</td>
                  <td>
                    {view.admitted === null ? (
                      <span className="pill warn">sealed — unlocks {utc(view.reveals_at, false)}</span>
                    ) : admitted.has(hotkey) ? (
                      <span className="pill good">✓ admitted</span>
                    ) : (
                      <span className="pill bad">✕ rejected: {rejected[hotkey] ?? "not opened"}</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {view.drand_signature && (
        <p className="small faint" style={{ marginTop: 8, overflowWrap: "anywhere" }}>
          drand signature <span className="mono">{view.drand_signature.slice(0, 48)}…</span> — with it, the stored
          ciphertexts reopen offline.
        </p>
      )}
    </section>
  );
}

function Questions({ view }: { view: RoundView }) {
  const families = useMemo(() => {
    const seen: [Metric, number][] = [];
    for (const ladder of view.ladders)
      if (!seen.some(([metric, horizon]) => metric === ladder.metric && horizon === ladder.horizon)) seen.push([ladder.metric, ladder.horizon]);
    return seen;
  }, [view.ladders]);
  const [family, setFamily] = useState(0);
  const [metric, horizon] = families[family] ?? families[0] ?? ["moving_price", 86400];
  const ladders = view.ladders.filter((ladder) => ladder.metric === metric && ladder.horizon === horizon);
  return (
    <section className="section">
      <div className="section-head">
        <div>
          <h2>Questions</h2>
          <p>
            Five thresholds per subnet, at −2.5, −0.8, 0, +0.8 and +2.5 times the metric's own recent volatility on
            that subnet. YES means the value at the resolve block is at or above the threshold.
          </p>
        </div>
      </div>
      <div className="tabs" role="tablist" style={{ marginBottom: 12 }}>
        {families.map(([m, h], position) => (
          <button key={`${m}:${h}`} type="button" role="tab" className="tab" aria-selected={family === position} onClick={() => setFamily(position)}>
            {familyLabel(m, h)}
          </button>
        ))}
      </div>
      <div className="grid grid-2">
        {ladders.map((ladder) => (
          <LadderCard key={ladder.netuid} ladder={ladder} />
        ))}
      </div>
    </section>
  );
}

function LadderCard({ ladder }: { ladder: Ladder }) {
  const landed = landedBin(ladder.rungs.map((rung) => rung.outcome));
  return (
    <div className="card">
      <div className="card-pad" style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "center" }}>
        <div>
          <h3>Subnet {ladder.netuid}</h3>
          <div className="small muted num">
            {metricValue(ladder.metric, ladder.base_value)} at open · volatility {(ladder.scale_ppm / 10000).toFixed(2)}%
            {landed !== null && " · resolved"}
          </div>
        </div>
        <Distribution ladder={ladder} />
      </div>
      <div className="table-wrap" style={{ borderTop: "1px solid var(--rule)" }}>
        <table>
          <thead>
            <tr>
              <th>At or above</th>
              <th className="r">Reference</th>
              <th className="r">Oracle</th>
              <th className="r">Answers</th>
              <th>Outcome</th>
            </tr>
          </thead>
          <tbody>
            {ladder.rungs.map((rung) => (
              <tr key={rung.id} title={rung.title}>
                <td className="num">{metricValue(ladder.metric, rung.threshold)}</td>
                <td className="r num muted">{pct(rung.reference_bp)}</td>
                <td className="r num" style={{ fontWeight: 650 }}>
                  {rung.oracle_bp === null ? <span className="faint">sealed</span> : pct(rung.oracle_bp)}
                </td>
                <td className="r num muted">{rung.answers}</td>
                <td>
                  {rung.outcome === null ? (
                    <span className="faint small">{rung.resolved ? "void" : "pending"}</span>
                  ) : rung.outcome === 1 ? (
                    <span className="pill good">✓ yes</span>
                  ) : (
                    <span className="pill">✕ no</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
