import { useState } from "react";

import { brier, familyLabel, pct, signedPct } from "../lib/format";
import type { Metric } from "../lib/data";

interface LabRow {
  key: string;
  title: string;
  defense: string;
  kind: "identity" | "noskill";
  bound: number;
  attacker_share: number;
  gain: number | null;
  best_honest_share: number;
  passed: boolean;
}

export interface Evidence {
  lab: {
    seeds: number[];
    questions: number;
    batches: number;
    passed: boolean;
    single_identity_share: number;
    honest_only: { shares: Record<string, number>; burn: number; oracle_skill_bp: number };
    rows: LabRow[];
  };
  comparison: {
    single: Record<string, number>;
    rows: Record<string, Record<string, number>>;
    titles: Record<string, string>;
  };
  backtest: {
    sections: number;
    first_block: number;
    last_block: number;
    rounds: number;
    resolved: number;
    voided: number;
    window_questions: number;
    window_batches: number;
    families: Record<string, { questions: number; reference_brier: number; miners: Record<string, { answered: number; brier: number }> }>;
    skill_bp: number;
    burn_bp: number;
    ranking: string[];
    miners: Record<string, { answered: number; skill: number; reason: string; rank: number; coefficient: number; weight_bp: number }>;
  };
}

const RULES: [string, string, string][] = [
  ["brier-floor", "Score above 0.75", "What this subnet deployed before: no reference, no gate."],
  ["proportional", "Gate, then share by skill", "Significant skill over the reference, weight in proportion to it."],
  ["contribution", "Rank, then pay for error removed", "The deployed rule."],
];

const share = (value: number) => `${(value * 100).toFixed(1)}%`;

export function Attacks({ evidence }: { evidence: Evidence }) {
  const { lab, comparison } = evidence;
  const comparable = Object.keys(comparison.rows);
  const [chosen, setChosen] = useState(comparable[2] ?? comparable[0]);
  const row = comparison.rows[chosen];
  return (
    <section id="attacks">
      <div className="section-head">
        <div>
          <h2>Try to game it</h2>
          <p>
            The deployed scoring function — not a model of it — is run against a fixed honest population plus an
            attacker, on {lab.seeds.length} synthetic worlds of {lab.questions.toLocaleString()} questions in{" "}
            {lab.batches} batches. Pick an attack and compare three ways of dividing emission.
          </p>
        </div>
        <span className={`pill ${lab.passed ? "good" : "bad"}`}>{lab.passed ? "✓ all attacks within bounds" : "✕ a bound is exceeded"}</span>
      </div>

      <div className="card card-pad">
        <div className="tabs" role="tablist" aria-label="Attack">
          {comparable.map((key) => (
            <button key={key} type="button" role="tab" className="tab" aria-selected={chosen === key} onClick={() => setChosen(key)}>
              {comparison.titles[key]}
            </button>
          ))}
        </div>
        <div style={{ marginTop: 18, display: "grid", gap: 14 }}>
          {RULES.map(([key, name, note]) => {
            const value = row[key];
            const honest = comparison.single[key];
            const deployed = key === "contribution";
            return (
              <div key={key}>
                <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "baseline" }}>
                  <div>
                    <b>{name}</b> <span className="small muted">— {note}</span>
                  </div>
                  <div className="num" style={{ fontWeight: 650, fontSize: 18 }}>
                    {share(value)}
                  </div>
                </div>
                <div className="meter" style={{ height: 10, marginTop: 6 }}>
                  <span
                    style={{
                      width: `${Math.max(0.6, value * 100)}%`,
                      background: deployed ? "var(--series-1)" : "var(--muted-mark)",
                      transition: "width 0.35s ease",
                    }}
                  />
                </div>
                <div className="small faint num" style={{ marginTop: 3 }}>
                  attacker's share of emission · with one honest identity the same attacker earns {share(honest)}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      <div className="card table-wrap" style={{ marginTop: 16 }}>
        <table>
          <thead>
            <tr>
              <th>#</th>
              <th>Attack</th>
              <th className="r">Attacker's share</th>
              <th className="r">vs one identity</th>
              <th className="r">Bound</th>
              <th>Why it fails</th>
            </tr>
          </thead>
          <tbody>
            {lab.rows.map((item, index) => (
              <tr key={item.key}>
                <td className="num faint">{index + 1}</td>
                <td>{item.title}</td>
                <td className="r num" style={{ fontWeight: 650 }}>
                  {share(item.attacker_share)}
                </td>
                <td className="r num">{item.gain === null ? "–" : `${item.gain.toFixed(2)}×`}</td>
                <td className="r num muted">{item.kind === "identity" ? `${item.bound.toFixed(2)}×` : share(item.bound)}</td>
                <td className="muted small">{item.defense}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small faint" style={{ marginTop: 8 }}>
        An identity attack is compared with the same attacker running one identity; a no-skill attack with zero. A
        row over its bound fails the test suite. Reproduce: <code>uv run taotell prove-mechanism --compare</code>
      </p>
    </section>
  );
}

export function Backtest({ evidence }: { evidence: Evidence }) {
  const { backtest } = evidence;
  const miners = Object.entries(backtest.miners).sort((a, b) => (a[1].rank || 99) - (b[1].rank || 99));
  return (
    <section id="backtest">
      <div className="section-head">
        <div>
          <h2>On real mainnet history</h2>
          <p>
            {backtest.sections} recorded sections of mainnet state, six hours apart (blocks{" "}
            {backtest.first_block.toLocaleString()} to {backtest.last_block.toLocaleString()}), replayed through the
            live question factory and scoring code: {backtest.rounds} rounds, {backtest.resolved.toLocaleString()}{" "}
            resolved questions. Nothing is fitted on the future.
          </p>
        </div>
      </div>
      <div className="grid grid-2">
        <div className="card table-wrap">
          <table>
            <thead>
              <tr>
                <th>Family</th>
                <th className="r">Reference Brier</th>
                <th className="r">Best miner</th>
                <th className="r">Change</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(backtest.families).map(([family, row]) => {
                const [metric, horizon] = family.split(":");
                const answered = Object.values(row.miners).filter((miner) => miner.answered > 0);
                const best = Math.min(...answered.map((miner) => miner.brier));
                return (
                  <tr key={family}>
                    <td>{familyLabel(metric as Metric, Number(horizon))}</td>
                    <td className="r num muted">{brier(row.reference_brier)}</td>
                    <td className="r num" style={{ fontWeight: 650 }}>
                      {brier(best)}
                    </td>
                    <td className="r num">{signedPct(best / row.reference_brier - 1)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p className="small faint card-pad" style={{ borderTop: "1px solid var(--rule)" }}>
            The spot price is the honest hard case: nothing built from past prices beats its base rate, as an
            efficient market predicts. A miner with no private information should abstain there, and abstaining costs
            nothing.
          </p>
        </div>
        <div className="card table-wrap">
          <table>
            <thead>
              <tr>
                <th>Rank</th>
                <th>Reference miner</th>
                <th className="r">Own skill</th>
                <th className="r">Coefficient</th>
                <th className="r">Weight</th>
              </tr>
            </thead>
            <tbody>
              {miners.map(([name, miner]) => (
                <tr key={name}>
                  <td className="num faint">{miner.rank || "–"}</td>
                  <td>
                    <b>{name}</b>
                  </td>
                  <td className="r num">{signedPct(miner.skill)}</td>
                  <td className="r num">{miner.coefficient.toFixed(3)}</td>
                  <td className="r num" style={{ fontWeight: 650 }}>
                    {pct(miner.weight_bp, 1)}
                  </td>
                </tr>
              ))}
              <tr>
                <td />
                <td className="muted">burned</td>
                <td />
                <td />
                <td className="r num">{pct(backtest.burn_bp, 1)}</td>
              </tr>
            </tbody>
          </table>
          <p className="small faint card-pad" style={{ borderTop: "1px solid var(--rule)" }}>
            All four beat the reference. Momentum is a weaker version of trend: eligible on its own, ranked below it,
            and left with nothing to add. The oracle removes {pct(backtest.skill_bp, 2)} of the reference's error;
            full payout is at 10%.
          </p>
        </div>
      </div>
      <p className="small faint" style={{ marginTop: 8 }}>
        Reproduce: <code>uv run --extra miner taotell oracle backtest</code>. The "Mainnet replay" switch at the top
        of the site shows the same history round by round.
      </p>
    </section>
  );
}
