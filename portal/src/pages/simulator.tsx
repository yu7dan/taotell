import { useDeferredValue, useMemo, useState } from "react";

import { DEFAULT_PARAMS, type Params } from "../engine/contribution";
import { ATTACKER, ATTACKS, simulate, type AttackKind, type AttackSettings } from "../engine/world";
import { Link } from "../lib/app";

const share = (value: number, digits = 1) => `${(value * 100).toFixed(digits)}%`;

const RULES: { key: "floor" | "proportional" | "contribution"; name: string; note: string }[] = [
  { key: "floor", name: "Score above a floor", note: "Weight ∝ (Brier score − 0.75). No reference, no gate. What this subnet deployed before." },
  { key: "proportional", name: "Gate, then share by skill", note: "Significant skill over the reference, then weight in proportion to it." },
  { key: "contribution", name: "Rank, then pay for error removed", note: "The deployed rule." },
];

export function Simulator() {
  const [kind, setKind] = useState<AttackKind>("clones");
  const [identities, setIdentities] = useState(10);
  const [jitter, setJitter] = useState(0.03);
  const [scale, setScale] = useState(0.5);
  const [seed, setSeed] = useState(1);
  const [margin, setMargin] = useState(DEFAULT_PARAMS.rank_min_gain_bp);
  const spec = ATTACKS.find((item) => item.kind === kind)!;

  const settings: AttackSettings = useMemo(() => ({ kind, identities, jitter, scale }), [kind, identities, jitter, scale]);
  const params: Params = useMemo(() => ({ ...DEFAULT_PARAMS, rank_min_gain_bp: margin }), [margin]);
  const deferred = useDeferredValue(settings);
  const simulation = useMemo(() => simulate(seed, deferred, params), [seed, deferred, params]);
  const busy = deferred !== settings;

  const { result, population } = simulation;
  const ranked = result.ranking;
  const others = Object.keys(result.miners)
    .filter((hotkey) => !ranked.includes(hotkey))
    .sort((a, b) => Number(result.miners[b].skill_sum - result.miners[a].skill_sum));
  const attackerRows = [...ranked, ...others].filter((hotkey) => hotkey.startsWith(ATTACKER));
  const honestRows = [...ranked, ...others].filter((hotkey) => !hotkey.startsWith(ATTACKER));
  const shown = [...honestRows, ...attackerRows.slice(0, 8)];
  const hidden = attackerRows.length - Math.min(attackerRows.length, 8);
  const gain = simulation.baselineShare.contribution > 0 ? simulation.attackerShare.contribution / simulation.baselineShare.contribution : 0;
  const skill = (hotkey: string) => {
    const report = result.miners[hotkey];
    return report.reference_brier_sum > 0n ? Number(report.skill_sum) / Number(report.reference_brier_sum) : 0;
  };

  return (
    <>
      <div className="page-head">
        <div>
          <h2>Simulator</h2>
          <p>
            The scoring function that sets weights on chain, running in your browser. Five honest miners with
            different information, 480 questions in 24 batches, and an attacker you configure. The TypeScript here is
            checked bit for bit against the Python validator in CI.
          </p>
        </div>
        <button type="button" className="btn btn-sm" onClick={() => setSeed((value) => value + 1)}>
          New world · seed {seed}
        </button>
      </div>

      <div className="grid" style={{ gridTemplateColumns: "minmax(0, 0.8fr) minmax(0, 1.2fr)", alignItems: "start" }}>
        <div className="card">
          <div className="card-head">
            <span className="eyebrow">The attacker</span>
          </div>
          <div className="card-pad" style={{ display: "grid", gap: 18 }}>
            <div style={{ display: "grid", gap: 6 }}>
              {ATTACKS.map((item) => (
                <button
                  key={item.kind}
                  type="button"
                  onClick={() => setKind(item.kind)}
                  aria-pressed={kind === item.kind}
                  style={{
                    textAlign: "left",
                    padding: "10px 12px",
                    borderRadius: 10,
                    border: `1px solid ${kind === item.kind ? "var(--brand)" : "var(--line)"}`,
                    background: kind === item.kind ? "var(--brand-soft)" : "transparent",
                    color: "var(--ink)",
                    font: "inherit",
                    cursor: "pointer",
                    transition: "border-color .15s, background .15s",
                  }}
                >
                  <b style={{ fontWeight: 550 }}>{item.title}</b>
                  {kind === item.kind && <div className="small muted" style={{ marginTop: 3 }}>{item.blurb}</div>}
                </button>
              ))}
            </div>
            {spec.uses.includes("identities") && (
              <label className="field">
                <span className="row">
                  <span>Identities</span>
                  <b className="num">{identities}</b>
                </span>
                <input type="range" min={1} max={60} step={1} value={identities} onChange={(event) => setIdentities(Number(event.target.value))} />
              </label>
            )}
            {spec.uses.includes("jitter") && (
              <label className="field">
                <span className="row">
                  <span>Jitter on each copy</span>
                  <b className="num">±{(jitter * 100).toFixed(1)}%</b>
                </span>
                <input type="range" min={0} max={0.12} step={0.005} value={jitter} onChange={(event) => setJitter(Number(event.target.value))} />
              </label>
            )}
            {spec.uses.includes("scale") && (
              <label className="field">
                <span className="row">
                  <span>Reported deviation</span>
                  <b className="num">{Math.round(scale * 100)}% of the truth</b>
                </span>
                <input type="range" min={0.1} max={2.5} step={0.05} value={scale} onChange={(event) => setScale(Number(event.target.value))} />
              </label>
            )}
            <hr className="rule" />
            <label className="field">
              <span className="row">
                <span>Margin to overtake a senior miner</span>
                <b className="num">{(margin / 100).toFixed(0)}%</b>
              </span>
              <input type="range" min={0} max={2000} step={100} value={margin} onChange={(event) => setMargin(Number(event.target.value))} />
              <span className="faint">Deployed: 5%. Set it to 0 and copy the best miner with a little jitter to see why it exists.</span>
            </label>
          </div>
        </div>

        <div style={{ display: "grid", gap: 16, opacity: busy ? 0.6 : 1, transition: "opacity .15s" }}>
          <div className="card">
            <div className="card-head">
              <span className="eyebrow">Attacker's share of emission</span>
              <span className={`pill ${gain <= 1.15 ? "good" : "bad"}`}>
                {simulation.attackerShare.contribution === 0 ? "earns nothing" : `${gain.toFixed(2)}× one honest identity`}
              </span>
            </div>
            <div className="card-pad" style={{ display: "grid", gap: 16 }}>
              {RULES.map((rule) => {
                const value = simulation.attackerShare[rule.key];
                const deployed = rule.key === "contribution";
                return (
                  <div key={rule.key}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: 12 }}>
                      <div>
                        <b style={{ fontWeight: 550 }}>{rule.name}</b>
                        <div className="small faint">{rule.note}</div>
                      </div>
                      <div className="num" style={{ fontSize: 26, fontWeight: 600, letterSpacing: "-0.03em" }}>
                        {share(value)}
                      </div>
                    </div>
                    <div className="meter" style={{ height: 10, marginTop: 8 }}>
                      <span style={{ width: `${Math.max(0.5, value * 100)}%`, background: deployed ? "var(--series-1)" : "var(--muted-mark)" }} />
                    </div>
                    <div className="small faint num" style={{ marginTop: 4 }}>
                      with one identity and its one real model: {share(simulation.baselineShare[rule.key])}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          <div className="card table-wrap">
            <div className="card-head">
              <span className="eyebrow">The deployed rule, miner by miner</span>
              <span className="mono small faint">
                oracle removes {(result.skill_bp / 100).toFixed(2)}% · burned {(result.burn_bp / 100).toFixed(1)}%
              </span>
            </div>
            <table>
              <thead>
                <tr>
                  <th>Rank</th>
                  <th>Miner</th>
                  <th className="r">Skill</th>
                  <th>Gate</th>
                  <th className="r">Adopted</th>
                  <th style={{ width: "24%" }}>Weight</th>
                </tr>
              </thead>
              <tbody>
                {shown.map((hotkey) => {
                  const report = result.miners[hotkey];
                  const hostile = hotkey.startsWith(ATTACKER);
                  const weight = (result.weights_bp[hotkey] ?? 0) / 10000;
                  return (
                    <tr key={hotkey}>
                      <td className="num faint">{report.rank || "–"}</td>
                      <td>
                        <b style={{ fontWeight: 550, color: hostile ? "var(--brand)" : "var(--ink)" }}>{hotkey}</b>
                        <div className="small faint">{population.labels[hotkey]}</div>
                      </td>
                      <td className="r num">{(skill(hotkey) * 100).toFixed(1)}%</td>
                      <td>
                        <span className={`pill ${report.eligible ? (weight > 0 ? "good" : "warn") : "bad"}`}>
                          {report.eligible ? (weight > 0 ? "paid" : "nothing left") : report.reason.startsWith("duplicate") ? "duplicate" : report.reason.replace(" over the reference", "")}
                        </span>
                      </td>
                      <td className="r num">{report.coefficient > 0n ? `${(Number(report.coefficient) / 1e7).toFixed(0)}%` : "–"}</td>
                      <td>
                        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                          <div className="meter" style={{ flex: 1 }}>
                            <span style={{ width: `${weight * 100}%`, background: hostile ? "var(--series-2)" : "var(--series-1)" }} />
                          </div>
                          <span className="num small" style={{ width: 48, textAlign: "right" }}>
                            {share(weight)}
                          </span>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            {hidden > 0 && (
              <div className="card-pad small faint" style={{ borderTop: "1px solid var(--line)" }}>
                …and {hidden} more attacker identities, together{" "}
                {share(attackerRows.slice(8).reduce((sum, hotkey) => sum + (result.weights_bp[hotkey] ?? 0) / 10000, 0))}.
              </div>
            )}
          </div>
          <p className="small faint">
            "Adopted" is the share of a miner's deviation from the reference that the oracle takes on. The numbers
            come from one synthetic world; press "New world" for another. The same attacks, averaged over fixed seeds
            with pass/fail bounds, run in CI: <Link to="/mechanism#attacks">the attack table</Link>.
          </p>
        </div>
      </div>
    </>
  );
}
