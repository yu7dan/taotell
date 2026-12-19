import { useState } from "react";

import { Loading } from "../components/shell";
import { useJson } from "../lib/data";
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

interface Evidence {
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

export function Mechanism() {
  const evidence = useJson<Evidence>("/data/evidence.json", false);
  return (
    <div className="wrap">
      <div className="section-head" style={{ marginTop: 10 }}>
        <div>
          <span className="eyebrow">Mechanism</span>
          <h1 style={{ fontSize: "clamp(28px, 3.6vw, 40px)", marginTop: 8 }}>
            Pay for the error a miner removes. Nothing else.
          </h1>
          <p className="lede" style={{ marginTop: 12 }}>
            A public reference forecast exists for every question. Miners are ranked by proven skill over it, and each
            is paid for the squared error it removes from what the miners ranked above it left. Whatever nobody
            earned is burned.
          </p>
        </div>
      </div>

      <div className="grid grid-4">
        <Step n="1" title="Gate">
          A miner counts only if its Brier skill over the reference is positive beyond 3.54 standard errors, clustered
          by resolution batch. That is the 5% level across 256 UID slots: an army of no-skill identities does not get
          through by luck.
        </Step>
        <Step n="2" title="Rank">
          Seniority first. A miner overtakes a more senior one only when its skill is 5% higher <em>and</em> the
          paired difference is significant. Among miners the data cannot tell apart, whoever was there first.
        </Step>
        <Step n="3" title="Pay">
          Walk the ranking once. Each miner's deviation from the reference is fitted against the error still
          unexplained; its pay is exactly the squared error that removes. The pays sum to the oracle's improvement.
        </Step>
        <Step n="4" title="Burn">
          Miners together receive min(1, skill ÷ 10%) of the emission, where skill is the share of the reference's
          error the oracle removes. The rest goes to UID 0.
        </Step>
      </div>

      <div className="card card-pad" style={{ marginTop: 16 }}>
        <pre aria-label="The walk">{`d_i = sheet_i − reference          r = outcome − reference

res = r
for i in ranking:
    c_i   = clamp( ⟨d_i, res⟩ / ⟨d_i, d_i⟩ , 0, 1 )
    pay_i = |res|² − |res − c_i·d_i|²
    res   = res − c_i·d_i

published forecast = reference + Σ c_i · d_i`}</pre>
        <div className="grid grid-2" style={{ marginTop: 14 }}>
          <p className="muted">
            <b style={{ color: "var(--ink)" }}>A miner's pay depends only on itself and the miners ranked above it.</b>{" "}
            Nothing a lower-ranked identity submits can reduce it.
          </p>
          <p className="muted">
            <b style={{ color: "var(--ink)" }}>A copy finds nothing left.</b> Exact, jittered or re-derived, a copy
            ranks below its original unless it is significantly better, and the original has already explained what
            it knows.
          </p>
        </div>
        <p className="small faint" style={{ marginTop: 12 }}>
          All of it is integer arithmetic on basis points, in{" "}
          <a href="https://github.com/yu7dan/taotell/blob/main/src/taotell/oracle/contribution.py">one function</a>.
        </p>
      </div>

      {!evidence.data ? (
        <div style={{ marginTop: 24 }}>
          <Loading lines={5} />
        </div>
      ) : (
        <>
          <Attacks evidence={evidence.data} />
          <Backtest evidence={evidence.data} />
        </>
      )}
      <Unsolved />
    </div>
  );
}

function Step({ n, title, children }: { n: string; title: string; children: React.ReactNode }) {
  return (
    <div className="card card-pad">
      <div className="eyebrow">Step {n}</div>
      <h3 style={{ margin: "4px 0 6px", fontSize: 17 }}>{title}</h3>
      <p className="muted small">{children}</p>
    </div>
  );
}

function Attacks({ evidence }: { evidence: Evidence }) {
  const { lab, comparison } = evidence;
  const comparable = Object.keys(comparison.rows);
  const [chosen, setChosen] = useState(comparable[2] ?? comparable[0]);
  const row = comparison.rows[chosen];
  return (
    <section className="section" id="attacks">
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

function Backtest({ evidence }: { evidence: Evidence }) {
  const { backtest } = evidence;
  const miners = Object.entries(backtest.miners).sort((a, b) => (a[1].rank || 99) - (b[1].rank || 99));
  return (
    <section className="section" id="backtest">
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

const UNSOLVED: [string, string][] = [
  [
    "The reference is weak on purpose",
    "A base rate is easy to beat on the moving price. The plan is a ratchet — each season the best published miner model becomes the next reference — and it is only a plan.",
  ],
  [
    "Winner-take-most",
    "Shared information is credited to whoever ranks first. A specialist whose knowledge a generalist also has is paid only for the difference, which can be nothing.",
  ],
  [
    "Incumbents are sticky",
    "A newcomer overtakes only with a 5% margin and a significant difference. One that is better by less is paid only for what it adds.",
  ],
  ["The first days pay nobody", "Twenty resolved batches are required before any weight: about two and a half days of rounds."],
  ["No stake at risk", "A miner cannot lose anything but its registration fee. The gate keeps noise out; it does not punish it."],
  [
    "One operator today",
    "Every miner and the validator on NetUID 674 are run by the author. An independent validator needs only the chain; proving that on a second machine is in progress.",
  ],
  ["On-chain metrics only", "Every question resolves from Subtensor storage. That makes resolution trustless, and it limits what can be asked."],
  ["Dependencies", "drand quicknet and the commitments pallet. If drand stalls, sheets do not open."],
];

function Unsolved() {
  return (
    <section className="section" id="limits">
      <div className="section-head">
        <div>
          <h2>What is not solved</h2>
          <p>Stated here so nobody has to find it.</p>
        </div>
        <a className="small" href="https://github.com/yu7dan/taotell/blob/main/docs/oracle.md#6-what-is-not-solved">
          The full list, with numbers →
        </a>
      </div>
      <div className="grid grid-2">
        {UNSOLVED.map(([title, text]) => (
          <div key={title} className="card card-pad">
            <h3>{title}</h3>
            <p className="muted small" style={{ marginTop: 4 }}>
              {text}
            </p>
          </div>
        ))}
      </div>
    </section>
  );
}
