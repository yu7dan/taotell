import { memo, useEffect, useMemo, useRef, useState, type CSSProperties } from "react";

import { DEFAULT_PARAMS } from "../../engine/contribution";
import { ATTACKER, ATTACKS, honest, makeWorld, simulate, type AttackKind, type AttackSettings, type Simulation } from "../../engine/world";
import { Link } from "../../lib/app";
import { useEvidence } from "../../lib/data";
import { thousands } from "../../lib/format";
import { escapeHtml, useTween } from "../../ui/feedback";
import { Icon } from "../../ui/icons";
import { capital, Hints, Meter, plural, useMounted, words } from "./shared";

/* The simulator runs the scoring core on a synthetic world: five honest miners
   with different information, and an attacker the visitor configures. */

/** The first world shown. In world 1 the attacker's own model happens to fall
 * short of the gate, so every way of multiplying it earns nothing under any
 * gated rule; world 2 is the first where there is real skill to multiply.
 * "New world" walks on from here and shows whatever the next one gives. */
const FIRST_SEED = 2;
/** Long enough for the running state to be seen; the scoring itself takes milliseconds. */
const PAINT_MS = 260;

type RuleKey = "floor" | "proportional" | "contribution";
const RULES: { key: RuleKey; title: string; note: string }[] = [
  { key: "floor", title: "Score above a floor", note: "Weight in proportion to the Brier score above a fixed floor. No reference, no gate." },
  { key: "proportional", title: "Gate, then share by skill", note: "Significant skill over the reference, then weight in proportion to it." },
  { key: "contribution", title: "TaoTell", note: "Rank, then pay each miner for the error its sheet removes from the oracle." },
];

interface Controls {
  kind: AttackKind;
  identities: number;
  jitter: number;
  scale: number;
}

/** Presets: each sets the controls its attack uses and runs. The label is written from the same numbers. */
type Preset = Pick<Controls, "kind" | "identities" | "jitter">;
const SAMPLES: { label: (preset: Preset) => string; preset: Preset }[] = [
  { label: (c) => `${c.identities} exact copies`, preset: { kind: "clones", identities: 10, jitter: 0 } },
  { label: (c) => `${c.identities} copies, ${+(c.jitter * 100).toFixed(1)}% jitter`, preset: { kind: "clones", identities: 40, jitter: 0.03 } },
  { label: (c) => `${c.identities} copies, ${+(c.jitter * 100).toFixed(1)}% jitter`, preset: { kind: "clones", identities: 60, jitter: 0.1 } },
  { label: (c) => `${c.identities} reference copies`, preset: { kind: "reference", identities: 20, jitter: 0 } },
  { label: (c) => `${c.identities} copies of the leader`, preset: { kind: "copy-best", identities: 20, jitter: 0 } },
];

const specOf = (kind: AttackKind) => ATTACKS.find((item) => item.kind === kind)!;

/** What the engine will actually be given: controls an attack does not use are left at their neutral value. */
function settingsOf(controls: Controls): AttackSettings {
  const uses = specOf(controls.kind).uses;
  return {
    kind: controls.kind,
    identities: uses.includes("identities") ? controls.identities : 1,
    jitter: uses.includes("jitter") ? controls.jitter : 0,
    scale: uses.includes("scale") ? controls.scale : 1,
  };
}

const keyOf = (controls: Controls, seed: number): string => JSON.stringify([seed, settingsOf(controls)]);
const share = (value: number): string => (value * 100).toFixed(1);
const range = (value: number, low: number, high: number): CSSProperties => ({ "--v": `${((value - low) / (high - low)) * 100}%` }) as CSSProperties;

interface Ran {
  id: number;
  key: string;
  controls: Controls;
  seed: number;
  simulation: Simulation;
  milliseconds: number;
}

export const Simulator = memo(function Simulator() {
  const [controls, setControls] = useState<Controls>({ kind: "clones", identities: 10, jitter: 0.03, scale: 0.5 });
  const [seed, setSeed] = useState(FIRST_SEED);
  const [ran, setRan] = useState<Ran | null>(null);
  const [busy, setBusy] = useState(false);
  const timer = useRef(0);
  const runs = useRef(0);
  useEffect(() => () => window.clearTimeout(timer.current), []);

  const evidence = useEvidence().data;
  const spec = specOf(controls.kind);
  // the size of the world, from the engine that will score it
  const world = useMemo(() => {
    const made = makeWorld(seed);
    return { questions: made.resolved.length, batches: made.batches, honest: Object.keys(honest(made).sheets).length };
  }, [seed]);

  const run = (next: Controls = controls) => {
    window.clearTimeout(timer.current);
    const id = (runs.current += 1);
    const inSeed = seed;
    setBusy(true);
    // the scoring is synchronous BigInt work: let the running state paint first
    timer.current = window.setTimeout(() => {
      if (id !== runs.current) return;
      const started = performance.now();
      const simulation = simulate(inSeed, settingsOf(next), DEFAULT_PARAMS);
      setRan({ id, key: keyOf(next, inSeed), controls: next, seed: inSeed, simulation, milliseconds: performance.now() - started });
      setBusy(false);
    }, PAINT_MS);
  };
  const reset = () => {
    window.clearTimeout(timer.current);
    runs.current += 1;
    setBusy(false);
    setRan(null);
  };

  const changed = !!ran && ran.key !== keyOf(controls, seed);
  const state = busy ? { tone: "is-acc", text: "running" } : changed ? { tone: "is-warn", text: "inputs changed · run again" } : ran ? { tone: "is-good", text: "done" } : { tone: "", text: "standby" };
  const count = controls.kind === "split" ? 2 : settingsOf(controls).identities;
  const set = (patch: Partial<Controls>) => setControls((current) => ({ ...current, ...patch }));
  const jitterShown = controls.kind === "split" ? Math.max(controls.jitter, 0.01) : controls.jitter;

  return (
    <>
      <header className="vh">
        <div>
          <h1>Simulator</h1>
          <p>
            Bring an attacker into a world of {words(world.honest)} honest miners and {thousands(world.questions)} questions in {world.batches} batches. See what each rule pays it.
          </p>
        </div>
        <div className="vh-r">
          <span className={`tag ${state.tone}`}>{state.text}</span>
        </div>
      </header>
      <div className="sim">
        <div className="panel tool">
          <Hints steps={["Pick an attack", "Size it", "Run"]} style={{ marginBottom: 16 }} />
          <div className="ctl">
            <div className="kinds" role="group" aria-label="Attack">
              {ATTACKS.map((item) => (
                <button key={item.kind} type="button" aria-pressed={item.kind === controls.kind} onClick={() => set({ kind: item.kind })}>
                  <b>{item.title}</b>
                  <span>{item.blurb}</span>
                </button>
              ))}
            </div>
            {spec.uses.includes("identities") && (
              <label className="r">
                <span className="top">
                  <span>Identities</span>
                  <b>{controls.identities}</b>
                </span>
                <input type="range" min={1} max={60} step={1} value={controls.identities} style={range(controls.identities, 1, 60)} onChange={(event) => set({ identities: Number(event.target.value) })} />
                <span className="ticks">
                  {[1, 15, 30, 45, 60].map((tick) => (
                    <span key={tick}>{tick}</span>
                  ))}
                </span>
              </label>
            )}
            {spec.uses.includes("jitter") && (
              <label className="r">
                <span className="top">
                  <span>{controls.kind === "split" ? "Noise that splits the pair" : "Jitter on each copy"}</span>
                  <b>{jitterShown === 0 ? "exact copies" : `±${+(jitterShown * 100).toFixed(1)}%`}</b>
                </span>
                <input type="range" min={0} max={0.12} step={0.005} value={controls.jitter} style={range(controls.jitter, 0, 0.12)} onChange={(event) => set({ jitter: Number(event.target.value) })} />
                <span className="ticks">
                  <span>{controls.kind === "split" ? "1% at least" : "exact"}</span>
                  <span>3%</span>
                  <span>6%</span>
                  <span>9%</span>
                  <span>12%</span>
                </span>
              </label>
            )}
            {spec.uses.includes("scale") && (
              <label className="r">
                <span className="top">
                  <span>Reported deviation</span>
                  <b>{Math.round(controls.scale * 100)}% of the truth</b>
                </span>
                <input type="range" min={0.1} max={2.5} step={0.05} value={controls.scale} style={range(controls.scale, 0.1, 2.5)} onChange={(event) => set({ scale: Number(event.target.value) })} />
                <span className="ticks">
                  {[10, 70, 130, 190, 250].map((tick) => (
                    <span key={tick}>{tick}%</span>
                  ))}
                </span>
              </label>
            )}
            <div>
              <div className="micro" style={{ marginBottom: 10 }}>
                Samples
              </div>
              <div className="samples">
                {SAMPLES.map((sample) => {
                  const label = sample.label(sample.preset);
                  const next = { ...controls, ...sample.preset };
                  return (
                    <button
                      key={label}
                      type="button"
                      className="sample"
                      aria-pressed={keyOf(next, seed) === keyOf(controls, seed)}
                      onClick={() => {
                        setControls(next);
                        run(next);
                      }}
                    >
                      {label}
                    </button>
                  );
                })}
              </div>
            </div>
            <div className="world-row">
              <span>
                World <b>seed {seed}</b>
              </span>
              <button type="button" className="btn btn-sm" data-tip="Draw another synthetic world: new questions, new outcomes, the same five honest models." onClick={() => setSeed((current) => current + 1)}>
                New world
              </button>
            </div>
            <div className="run-row">
              <button type="button" className="btn btn-primary" style={{ flex: 1 }} disabled={busy} onClick={() => run()}>
                {busy ? (
                  <>
                    <span className="spin" />
                    Scoring {thousands(world.questions)} questions…
                  </>
                ) : (
                  <>
                    <Icon name="play" />
                    Run {count} {plural(count, "identity", "identities")}
                  </>
                )}
              </button>
              <button type="button" className="btn" data-tip="Clear the result" onClick={reset}>
                Reset
              </button>
            </div>
          </div>
        </div>
        <div className={busy ? "is-busy" : undefined}>
          {ran ? (
            <Result key={ran.id} ran={ran} bound={identityBound(evidence?.lab.rows)} lab={evidence ? { seeds: evidence.lab.seeds.length, questions: evidence.lab.questions } : null} />
          ) : (
            <div className="empty" style={{ padding: "90px 24px" }}>
              <b>No attack has run yet</b>
              Pick one on the left, or press a sample. The numbers come from the scoring function that sets weights on chain.
            </div>
          )}
        </div>
      </div>
    </>
  );
});

/** The largest gain CI tolerates from an identity attack, from the published attack table. */
function identityBound(rows: { bound: number }[] | undefined): number | null {
  const bounds = (rows ?? []).filter((row) => (row as { kind?: string }).kind === "identity").map((row) => row.bound);
  return bounds.length ? Math.max(...bounds) : null;
}

function Count({ value }: { value: number }) {
  const [target, setTarget] = useState(0);
  useEffect(() => setTarget(value), [value]);
  return <>{useTween(target, 600).toFixed(1)}</>;
}

function Result({ ran, bound, lab }: { ran: Ran; bound: number | null; lab: { seeds: number; questions: number } | null }) {
  const on = useMounted();
  const { simulation, controls } = ran;
  const { result, population, attackerShare, baselineShare } = simulation;
  const attackers = Object.keys(result.miners).filter((hotkey) => hotkey.startsWith(ATTACKER));
  const identities = attackers.length;
  const eligible = attackers.filter((hotkey) => result.miners[hotkey].eligible).length;
  const duplicates = attackers.filter((hotkey) => result.miners[hotkey].reason.startsWith("duplicate of")).length;

  const ranked = result.ranking;
  const rest = Object.keys(result.miners)
    .filter((hotkey) => !ranked.includes(hotkey))
    .sort((a, b) => (result.miners[b].skill_sum > result.miners[a].skill_sum ? 1 : result.miners[b].skill_sum < result.miners[a].skill_sum ? -1 : a.localeCompare(b)));
  const ordered = [...ranked, ...rest];
  const honestRows = ordered.filter((hotkey) => !hotkey.startsWith(ATTACKER));
  const attackerRows = ordered.filter((hotkey) => hotkey.startsWith(ATTACKER));
  const shown = [...honestRows, ...attackerRows.slice(0, 8)];
  const hidden = attackerRows.slice(8);

  const weight = (hotkey: string) => (result.weights_bp[hotkey] ?? 0) / 100;
  const honestTotal = honestRows.reduce((sum, hotkey) => sum + weight(hotkey), 0);
  const honestBest = Math.max(0, ...honestRows.map(weight));
  const attackerTotal = attackerRows.reduce((sum, hotkey) => sum + weight(hotkey), 0);
  const burned = result.burn_bp / 100;
  const skillOf = (hotkey: string) => {
    const report = result.miners[hotkey];
    return report.reference_brier_sum > 0n ? (Number(report.skill_sum) / Number(report.reference_brier_sum)) * 100 : 0;
  };
  const ceiling = Math.max(10, Math.ceil(Math.max(0, ...shown.map(skillOf)) / 10) * 10);

  const earned = attackerShare.contribution;
  const alone = baselineShare.contribution;
  const gain = alone > 0 ? earned / alone : null;
  const pass = earned === 0 ? true : gain === null ? false : bound === null ? null : gain <= bound;
  const many = `${identities} ${plural(identities, "identity", "identities")}`;
  const reasons = [...new Set(attackers.map((hotkey) => result.miners[hotkey].reason))];
  const ci = bound !== null && lab ? ` CI runs the attack table over ${lab.seeds} worlds of ${thousands(lab.questions)} questions and fails the build above ${bound.toFixed(2)}×.` : "";

  return (
    <>
      <div className="rule3">
        {RULES.map((rule) => {
          const value = attackerShare[rule.key];
          const single = baselineShare[rule.key];
          const times = single > 0 ? value / single : null;
          return (
            <div key={rule.key} className={`card r3${rule.key === "contribution" ? " is-ours" : ""}`}>
              <h4 data-tip={escapeHtml(rule.note)}>
                {rule.title}
                {rule.key === "contribution" && <span className="tag is-acc">deployed</span>}
              </h4>
              <div className="big">
                <span>
                  <Count value={value * 100} />
                </span>
                <sup>%</sup>
              </div>
              <div className="cap">
                {value === 0 ? (
                  "the attacker earns nothing"
                ) : times === null ? (
                  "one honest identity earns nothing here"
                ) : (
                  <>
                    <b style={{ fontWeight: 500, color: bound !== null && times > bound ? "#ff9a62" : "var(--good)" }}>{times.toFixed(2)}×</b> one honest identity
                  </>
                )}
              </div>
              <div className="track" data-tip={`Bar: the attacker’s share of emission. Marker: what the attacker earns under this rule with one identity and its one real model (${share(single)}%).`}>
                <i style={{ width: `${on ? value * 100 : 0}%` }} />
                <u style={{ left: `${single * 100}%` }} />
              </div>
            </div>
          );
        })}
      </div>

      <div className="card split">
        <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 10, gap: 10, flexWrap: "wrap" }}>
          <span className="micro">Where emission goes under the deployed rule</span>
          <span className="mono small faint">
            {eligible} of {identities} attacker {plural(identities, "identity", "identities")} passed the gate
            {duplicates > 0 && ` · ${duplicates} ${plural(duplicates, "duplicate", "duplicates")} folded into one sheet`}
          </span>
        </div>
        <div className="bar">
          <i className="hon" style={{ flexBasis: `${on ? honestTotal : 0}%` }}>
            {honestTotal > 12 ? `honest ${honestTotal.toFixed(1)}%` : ""}
          </i>
          <i className="atk" style={{ flexBasis: `${on ? attackerTotal : 0}%` }}>
            {attackerTotal > 10 ? `attacker ${attackerTotal.toFixed(1)}%` : ""}
          </i>
          <i className="burn" style={{ flexBasis: `${on ? burned : 0}%` }}>
            {burned > 8 ? `burned ${burned.toFixed(1)}%` : ""}
          </i>
        </div>
        <div className="split-leg">
          <span>
            <i style={{ background: "var(--oracle)" }} />
            {words(honestRows.length)} honest miners {honestTotal.toFixed(1)}% · best {honestBest.toFixed(1)}%
          </span>
          <span>
            <i style={{ background: "var(--attack)" }} />
            attacker {attackerTotal.toFixed(1)}%
          </span>
          <span>
            <i style={{ background: "#3a2a12" }} />
            burned {burned.toFixed(1)}%
          </span>
          <span>oracle removes {(result.skill_bp / 100).toFixed(1)}% of the reference’s error</span>
        </div>
      </div>

      <div className={`verdict${pass ? " is-pass" : ""}`}>
        {pass !== null && <span className={`tag ${pass ? "is-good" : "is-warn"}`}>{pass ? "holds" : "check"}</span>}
        <span>
          {earned === 0 ? (
            eligible + duplicates === 0 ? (
              <>
                <b>{capital(many)}, zero emission.</b> {identities === 1 ? "It did not pass" : "None of them passed"} the gate{reasons.length === 1 && reasons[0] ? `: ${reasons[0]}` : ""}.
              </>
            ) : (
              <>
                <b>{capital(many)}, zero emission.</b> {identities === 1 ? "It did not remove" : "None of them removed"} error the oracle did not already have.
              </>
            )
          ) : gain === null ? (
            <>
              With {many} the attacker takes <b>{share(earned)}%</b> of emission. Reporting its one real model honestly under one identity, it earns nothing in this world, so there is no honest share to compare with.
            </>
          ) : (
            <>
              With {many} the attacker earns <b>{gain.toFixed(2)}×</b> what it earns as one honest identity with its one real model.{ci}
            </>
          )}
        </span>
      </div>

      <div className="panel" style={{ marginTop: 12 }}>
        <div className="panel-bar">
          <span className="path">
            deployed rule / <b>miner by miner</b>
          </span>
          <span className="sp" />
          <span className="mono small faint">
            seed {ran.seed} · {thousands(result.questions)} questions · {result.batches} batches · {ran.milliseconds < 1 ? "<1" : Math.round(ran.milliseconds)} ms
          </span>
        </div>
        <div className="mt-row mt-head mt-sim">
          <span>Rank</span>
          <span>Miner</span>
          <span data-tip="1 − the miner’s Brier score ÷ the public reference’s, over the whole world.">Skill</span>
          <span data-tip={`Skill has to be significant across batches: at least ${DEFAULT_PARAMS.min_answered} answers in ${DEFAULT_PARAMS.min_batches} batches.`}>Gate</span>
          <span data-tip="Share of the miner’s deviation from the reference that the oracle takes on.">Adopted</span>
          <span>Weight</span>
        </div>
        {shown.map((hotkey) => {
          const report = result.miners[hotkey];
          const hostile = hotkey.startsWith(ATTACKER);
          const skill = skillOf(hotkey);
          const gate = report.eligible
            ? { tone: "is-good", text: "passes" }
            : report.reason.startsWith("duplicate of")
              ? { tone: "is-warn", text: "duplicate" }
              : report.reason === "skill not significant"
                ? { tone: "is-bad", text: "not significant" }
                : report.reason === "no skill over the reference"
                  ? { tone: "is-bad", text: "no skill" }
                  : { tone: "", text: "unscored" };
          return (
            <div key={hotkey} className="mt-row mt-line mt-sim">
              <span className="rk">{report.rank || "–"}</span>
              <span className={`who${hostile ? " adv" : ""}`}>
                <b>{hotkey}</b>
                <span>{population.labels[hotkey]}</span>
              </span>
              <Meter
                value={(skill / ceiling) * 100}
                label={`${skill > 0 ? "+" : skill < 0 ? "−" : ""}${Math.abs(skill).toFixed(1)}%`}
                color={report.rank > 0 ? (hostile ? "var(--attack)" : undefined) : "var(--ink-4)"}
                labelColor={skill < 0 ? "var(--bad)" : undefined}
              />
              <span>
                <span className={`tag ${gate.tone}`} data-tip={escapeHtml(report.reason)}>
                  {gate.text}
                </span>
              </span>
              <span className="nm">{report.coefficient > 0n ? `${(Number(report.coefficient) / 1e7).toFixed(0)}%` : "–"}</span>
              <Meter value={weight(hotkey)} label={`${weight(hotkey).toFixed(1)}%`} color={hostile ? "var(--attack)" : undefined} />
            </div>
          );
        })}
        {hidden.length > 0 && (
          <div className="mt-more">
            …and {hidden.length} more attacker {plural(hidden.length, "identity", "identities")}, together {hidden.reduce((sum, hotkey) => sum + weight(hotkey), 0).toFixed(1)}%.
          </div>
        )}
      </div>
      <p className="small faint" style={{ marginTop: 12 }}>
        One synthetic world of {thousands(result.questions)} questions is a small sample: press New world for another{controls.kind === "clones" ? ", and expect the multiple to move" : ""}. The same attacks,
        averaged over fixed seeds with pass and fail bounds, run in CI: <Link to="/docs/attacks" className="acc">the attack table</Link>.
      </p>
    </>
  );
}
