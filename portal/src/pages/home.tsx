import { useMemo, useState } from "react";

import { Calibration, Distribution, FamilySkill, SkillHistory } from "../components/charts";
import { Loading } from "../components/shell";
import { Link, useApp } from "../lib/app";
import { useRound, type Ladder, type Metric, type MinerRow, type RoundRow, type Summary } from "../lib/data";
import {
  METRIC_BLURB,
  countdown,
  familyLabel,
  landedBin,
  metricValue,
  pct,
  shortKey,
  signedPct,
  utc,
} from "../lib/format";

const FAMILY_ORDER: [Metric, number][] = [
  ["moving_price", 86400],
  ["tao_in_emission", 21600],
  ["tao_in_emission", 86400],
  ["tao_reserve", 86400],
  ["pool_price", 86400],
];

export function Home({ summary, now }: { summary: Summary; now: number }) {
  return (
    <div className="wrap">
      <section className="hero">
        <div>
          <span className="eyebrow">Bittensor testnet · NetUID {summary.netuid}</span>
          <h1 style={{ marginTop: 10 }}>
            Where Bittensor's economy will be <em>tomorrow</em>, as a probability.
          </h1>
          <p className="lede">
            Every six hours TaoTell asks 400 questions about the subnets that receive the most emission — moving
            price, emission, pool depth, spot price — and publishes one probability for each. Miners compete to move
            those probabilities toward the truth. Forecasts are sealed on chain, outcomes are read from chain, and
            anyone can recompute every number.
          </p>
          <div className="hero-actions">
            <a className="btn btn-primary" href="#board">
              See the forecasts
            </a>
            <Link className="btn" to="/verify">
              Recompute it yourself
            </Link>
            <Link className="btn" to="/mine">
              Mine
            </Link>
          </div>
          <div className="facts">
            <div className="fact">
              <b className="num">{summary.status.rounds.toLocaleString()}</b>
              <span>rounds</span>
            </div>
            <div className="fact">
              <b className="num">{summary.status.questions.toLocaleString()}</b>
              <span>questions asked</span>
            </div>
            <div className="fact">
              <b className="num">{summary.status.resolved.toLocaleString()}</b>
              <span>resolved from chain state</span>
            </div>
            <div className="fact">
              <b className="num">{summary.status.sheets_admitted.toLocaleString()}</b>
              <span>sheets admitted</span>
            </div>
            <div className="fact">
              <b className="num">{summary.status.sheets_rejected.toLocaleString()}</b>
              <span>sheets rejected</span>
            </div>
          </div>
        </div>
        <StatusCard summary={summary} now={now} />
      </section>

      <Board summary={summary} now={now} />
      <Record summary={summary} />
      <Paid summary={summary} />
      <Trust />
    </div>
  );
}

/* --- the live status card ------------------------------------------------- */

function StatusCard({ summary, now }: { summary: Summary; now: number }) {
  const { status, schedule } = summary;
  const latest = summary.rounds[summary.rounds.length - 1] as RoundRow | undefined;
  const open = status.open_round !== null && status.open_round_closes_at !== null;
  const target = open ? Date.parse(status.open_round_closes_at as string) : Date.parse(status.next_round_opens_at);
  const phase = open ? "open" : latest ? latest.phase : "scheduled";
  const steps: [string, string, boolean, boolean][] = [
    ["Open", "miners seal sheets", phase !== "scheduled", phase === "open"],
    ["Sealed", "nobody can read them", ["sealed", "revealed", "resolved"].includes(phase), phase === "sealed"],
    ["Revealed", "drand unlocks them", ["revealed", "resolved"].includes(phase), phase === "revealed"],
    ["Resolved", "outcomes from chain", phase === "resolved", phase === "resolved"],
  ];
  const epoch = summary.epoch;
  return (
    <aside className="card status" aria-label="Current round">
      <div className="status-head">
        <div>
          <div className="eyebrow">{open ? `Round ${status.open_round} is open` : `Next: round ${status.next_round}`}</div>
          <div className="small muted" style={{ marginTop: 2 }}>
            {open ? "Sheets can be sealed for another" : "Opens in"}
          </div>
        </div>
        <span className={`pill ${summary.replay ? "" : "live"}`}>
          <span className="dot" />
          {summary.replay ? "replay" : "live"}
        </span>
      </div>
      <div className="status-body">
        <div className="clock num">{countdown(target - now)}</div>
        <div className="small faint" style={{ marginTop: 6 }}>
          {open ? `closes ${utc(status.open_round_closes_at as string)}` : `opens ${utc(status.next_round_opens_at)}`} ·
          a round every {schedule.period_hours} h, {schedule.commit_window_minutes} min to answer
        </div>
        <div className="phase-track" aria-hidden="true">
          {steps.map(([name, detail, done, current]) => (
            <div key={name} className={`phase-step ${current ? "now" : done ? "done" : ""}`}>
              <b>{name}</b>
              {detail}
            </div>
          ))}
        </div>
        <dl className="kv" style={{ marginTop: 18 }}>
          <dt>Latest round</dt>
          <dd>
            {latest ? (
              <Link to={`/round/${latest.index}`}>
                #{latest.index} · {latest.phase}
                {latest.admitted !== null && ` · ${latest.admitted} sheets`}
              </Link>
            ) : (
              "none yet"
            )}
          </dd>
          <dt>Oracle vs reference</dt>
          <dd className="num">
            {epoch ? `${signedPct(-epoch.skill_bp / 10000, 2)} Brier` : "first score after the first resolution"}
          </dd>
          <dt>Paid to miners</dt>
          <dd className="num">
            {epoch
              ? `${pct(epoch.miners_total_bp, 1)} · ${pct(epoch.burn_bp, 1)} burned`
              : "nothing yet"}
          </dd>
          <dt>Scoring window</dt>
          <dd className="num">
            {epoch ? `${epoch.questions.toLocaleString()} questions · ${epoch.batches} batches` : "–"}
          </dd>
        </dl>
        {epoch && epoch.batches < (summary.scoring.min_batches ?? 20) && (
          <p className="small faint" style={{ marginTop: 12 }}>
            No miner is paid until the window holds {summary.scoring.min_batches} resolved batches ({epoch.batches}{" "}
            so far). Until then everything is burned.
          </p>
        )}
      </div>
    </aside>
  );
}

/* --- the board: latest round, one ladder per subnet ----------------------- */

function Board({ summary, now }: { summary: Summary; now: number }) {
  const { source } = useApp();
  const revealed = [...summary.rounds].reverse().find((row) => row.admitted !== null) ?? summary.rounds[summary.rounds.length - 1];
  const [chosen, setChosen] = useState<number | null>(null);
  const index = chosen ?? revealed?.index ?? null;
  const round = useRound(source, index);
  const [family, setFamily] = useState(0);
  const [metric, horizon] = FAMILY_ORDER[family];

  const ladders = useMemo(
    () => (round.data?.ladders ?? []).filter((ladder) => ladder.metric === metric && ladder.horizon === horizon),
    [round.data, metric, horizon],
  );
  const options = summary.rounds.slice(-8).reverse();

  return (
    <section className="section" id="board">
      <div className="section-head">
        <div>
          <h2>The board</h2>
          <p>
            One row per subnet. Five thresholds around today's value cut the future into six intervals; the bars are
            the probability the oracle puts on each. The thin line on each bar is the public reference every miner
            has to beat.
          </p>
        </div>
        <label className="small muted">
          Round{" "}
          <select
            value={index ?? ""}
            onChange={(event) => setChosen(Number(event.target.value))}
            style={{ font: "inherit", padding: "4px 6px", borderRadius: 7, border: "1px solid var(--rule)", background: "var(--surface)", color: "var(--ink)" }}
          >
            {options.map((row) => (
              <option key={row.index} value={row.index}>
                #{row.index} · {utc(row.opens_at)} · {row.phase}
              </option>
            ))}
          </select>
        </label>
      </div>

      <div className="tabs" role="tablist" aria-label="Question family" style={{ marginBottom: 12 }}>
        {FAMILY_ORDER.map(([m, h], position) => (
          <button key={`${m}:${h}`} type="button" role="tab" className="tab" aria-selected={family === position} onClick={() => setFamily(position)}>
            {familyLabel(m, h)}
          </button>
        ))}
      </div>
      <p className="small muted" style={{ marginBottom: 12 }}>
        {METRIC_BLURB[metric]}
      </p>

      {index === null ? (
        <div className="card empty">
          <b>No round yet</b>The first round opens {utc(summary.status.next_round_opens_at)}.
        </div>
      ) : !round.data ? (
        round.error ? (
          <div className="card empty">
            <b>Round {index} is not published yet</b>
            {round.error}
          </div>
        ) : (
          <Loading lines={5} />
        )
      ) : (
        <div className={`card ${round.stale ? "stale" : ""}`}>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Subnet</th>
                  <th className="r">At open</th>
                  <th>Where it lands in {horizon / 3600} h</th>
                  <th className="r">P(at or above today)</th>
                  <th className="r">Reference</th>
                  <th>Outcome</th>
                </tr>
              </thead>
              <tbody>
                {ladders.map((ladder) => (
                  <LadderRow key={`${ladder.netuid}`} ladder={ladder} now={now} />
                ))}
              </tbody>
            </table>
          </div>
          <div className="card-pad" style={{ borderTop: "1px solid var(--rule)", display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
            <div className="legend">
              <span>
                <i style={{ background: "var(--series-1)" }} />
                oracle
              </span>
              <span>
                <i style={{ background: "var(--ink-2)", height: 2, borderRadius: 0, verticalAlign: 3 }} />
                reference
              </span>
              <span>
                <i style={{ background: "var(--ink)", borderRadius: "50%", width: 6, height: 6, verticalAlign: 1 }} />
                where it landed
              </span>
            </div>
            <Link className="small" to={`/round/${index}`}>
              Round #{index}: anchors, sheets and every question →
            </Link>
          </div>
        </div>
      )}
    </section>
  );
}

function LadderRow({ ladder, now }: { ladder: Ladder; now: number }) {
  const middle = ladder.rungs.find((rung) => rung.rung === "z00") ?? ladder.rungs[Math.floor(ladder.rungs.length / 2)];
  const landed = landedBin(ladder.rungs.map((rung) => rung.outcome));
  const resolves = Date.parse(ladder.resolves_at);
  const words = ["far below", "below", "just below", "just above", "above", "far above"];
  return (
    <tr>
      <td>
        <b>SN{ladder.netuid}</b>
      </td>
      <td className="r num">{metricValue(ladder.metric, ladder.base_value)}</td>
      <td>
        <Distribution ladder={ladder} />
      </td>
      <td className="r num" style={{ fontWeight: 650 }}>
        {middle.oracle_bp === null ? <span className="faint">sealed</span> : pct(middle.oracle_bp)}
      </td>
      <td className="r num muted">{pct(middle.reference_bp)}</td>
      <td>
        {landed !== null ? (
          <span className="pill">
            {middle.outcome === 1 ? "▲" : "▼"} landed {words[landed]}
          </span>
        ) : (
          <span className="small faint num">resolves in {countdown(resolves - now)}</span>
        )}
      </td>
    </tr>
  );
}

/* --- the record ----------------------------------------------------------- */

function Record({ summary }: { summary: Summary }) {
  const scored = summary.families.some((row) => row.questions > 0);
  return (
    <section className="section" id="record">
      <div className="section-head">
        <div>
          <h2>The record</h2>
          <p>
            Brier score of the published forecast against the public reference, over every resolved question. Lower
            is better. The forecast shown for a question is the one that existed before its outcome did.
          </p>
        </div>
      </div>
      {!scored ? (
        <div className="card empty">
          <b>Nothing has resolved yet</b>
          The first batch resolves six hours after the first round closes.
        </div>
      ) : (
        <div className="grid grid-2">
          <div className="card card-pad">
            <h3>By question family</h3>
            <p className="small muted" style={{ margin: "4px 0 14px" }}>
              Grey is the reference, blue is the oracle. The spot price is the hard one, and stays that way.
            </p>
            <FamilySkill families={summary.families} />
          </div>
          <div className="card card-pad">
            <h3>Calibration</h3>
            <p className="small muted" style={{ margin: "4px 0 10px" }}>
              When the oracle said 30%, how often did it happen? On the diagonal is perfect.
            </p>
            <Calibration calibration={summary.calibration} />
          </div>
          <div className="card card-pad" style={{ gridColumn: "1 / -1" }}>
            <h3>Skill over time</h3>
            <p className="small muted" style={{ margin: "4px 0 10px" }}>
              Share of the reference's error the oracle removes, in each 14-day scoring window. Miners together are
              paid in proportion to it, up to the line; the rest is burned.
            </p>
            {summary.history.length >= 2 ? (
              <SkillHistory history={summary.history} fullPayoutBp={summary.scoring.full_payout_skill_bp ?? 1000} />
            ) : (
              <p className="small faint">One scored batch so far. The line starts with the second.</p>
            )}
          </div>
        </div>
      )}
    </section>
  );
}

/* --- who is paid ---------------------------------------------------------- */

function gateLabel(miner: MinerRow): { text: string; tone: "good" | "bad" | "warn" | "" } {
  if (miner.weight_bp > 0) return { text: "paid", tone: "good" };
  if (miner.last_rejection && miner.admitted === 0) return { text: "sheets rejected", tone: "bad" };
  if (miner.gate === null) return { text: miner.sealed ? "not scored yet" : "no sheets", tone: "" };
  if (miner.gate === "eligible") return { text: "eligible, nothing left to add", tone: "warn" };
  if (miner.gate.startsWith("duplicate of")) return { text: "duplicate sheet", tone: "bad" };
  if (miner.gate.startsWith("window has")) return { text: "window too short", tone: "" };
  return { text: miner.gate, tone: "bad" };
}

function Paid({ summary }: { summary: Summary }) {
  const miners = [...summary.miners]
    .filter((miner) => miner.uid !== 0)
    .sort((a, b) => b.weight_bp - a.weight_bp || (b.skill ?? -9) - (a.skill ?? -9));
  const burn = summary.epoch?.burn_bp ?? 10000;
  const top = Math.max(burn, ...miners.map((miner) => miner.weight_bp), 1);
  return (
    <section className="section" id="paid">
      <div className="section-head">
        <div>
          <h2>Who is paid</h2>
          <p>
            Miners are ranked by proven skill, and each is paid for the error it removes from what the miners above
            it left. A copy of a good model finds nothing left. The fleet on the testnet is the operator's own: four
            forecasters and seven adversaries, run side by side so the defences face real chain traffic.
          </p>
        </div>
        <Link className="small" to="/miners">
          All miners →
        </Link>
      </div>
      <div className="card">
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Miner</th>
                <th>What it does</th>
                <th className="r">Skill vs reference</th>
                <th>Status</th>
                <th style={{ width: "26%" }}>Weight</th>
              </tr>
            </thead>
            <tbody>
              {miners.map((miner) => {
                const gate = gateLabel(miner);
                return (
                  <tr key={miner.hotkey}>
                    <td>
                      <Link to={`/miner/${miner.hotkey}`} className="mono">
                        {shortKey(miner.hotkey)}
                      </Link>
                      {miner.uid !== null && <span className="faint small"> · uid {miner.uid}</span>}
                    </td>
                    <td className="muted">{miner.role ?? "–"}</td>
                    <td className="r num">{miner.scored_answers ? signedPct(miner.skill) : "–"}</td>
                    <td>
                      <span className={`pill ${gate.tone}`}>{gate.text}</span>
                    </td>
                    <td>
                      <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                        <div className="meter" style={{ flex: 1 }}>
                          <span style={{ width: `${(miner.weight_bp / top) * 100}%` }} />
                        </div>
                        <span className="num small" style={{ width: 52, textAlign: "right" }}>
                          {pct(miner.weight_bp, 1)}
                        </span>
                      </div>
                    </td>
                  </tr>
                );
              })}
              <tr>
                <td>
                  <b>Burned</b>
                </td>
                <td className="muted">emission nobody earned, sent to UID 0</td>
                <td />
                <td />
                <td>
                  <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                    <div className="meter" style={{ flex: 1 }}>
                      <span style={{ width: `${(burn / top) * 100}%`, background: "var(--muted-mark)" }} />
                    </div>
                    <span className="num small" style={{ width: 52, textAlign: "right" }}>
                      {pct(burn, 1)}
                    </span>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}

/* --- why believe it ------------------------------------------------------- */

function Trust() {
  return (
    <section className="section">
      <div className="section-head">
        <div>
          <h2>Why believe any of it</h2>
        </div>
      </div>
      <div className="grid grid-3">
        <div className="card card-pad">
          <h3>The chain is the only channel</h3>
          <p className="muted" style={{ marginTop: 6 }}>
            A miner answers a round with one timelocked commitment on chain. The validator never hears from a miner:
            it reads the chain, opens the sheets with the public drand signature, and reads outcomes from a pinned
            block. Two validators that have never met compute the same weights.
          </p>
        </div>
        <div className="card card-pad">
          <h3>Copies earn nothing</h3>
          <p className="muted" style={{ marginTop: 6 }}>
            Nineteen attacks run against the deployed scoring code in CI: clones, jittered clones, split forecasts,
            lottery armies, replayed ciphertexts. <Link to="/mechanism">The table, and what is still not solved →</Link>
          </p>
        </div>
        <div className="card card-pad">
          <h3>Recompute it</h3>
          <p className="muted" style={{ marginTop: 6 }}>
            Every input and output is a file of canonical JSON. One command rebuilds every question, opened sheet,
            outcome and weight from the stored chain reads and compares bytes. <Link to="/verify">How →</Link>
          </p>
        </div>
      </div>
    </section>
  );
}
