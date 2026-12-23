import { memo, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import { minerName, type MinerRow, type Summary } from "../../lib/data";
import { thousands } from "../../lib/format";
import { clamp, tip } from "../../ui/feedback";
import { delay, isValidator, SecHead, shortStamp, word } from "./shared";

/* 02 · Scoring. Four steps of one real epoch: the gate, the ranking, the walk
   that pays each miner for the error it removes, and the burn. */

const COLOURS = ["#338ced", "#b07cf7", "#00a888"];
const ROW = 46;
const DURATION = 7000;

const signedSkill = (percent: number) => `${percent >= 0 ? "+" : "−"}${Math.abs(percent).toFixed(1)}% skill`;

function gateWord(gate: string | null): string {
  if (!gate) return "not scored";
  if (gate.startsWith("duplicate")) return "duplicate";
  if (gate === "skill not significant") return "not significant";
  if (gate === "eligible") return "passes";
  if (gate.startsWith("answered")) return "too few answers";
  if (gate.startsWith("window")) return "window too short";
  return "no skill";
}

interface Walk {
  epoch: NonNullable<Summary["epoch"]>;
  replay: boolean;
  netuid: number;
  /** oldest hotkey first */
  seniority: MinerRow[];
  ranked: MinerRow[];
  paid: MinerRow[];
  tint: Map<string, { colour: string; opacity: number }>;
  /** percent of the reference's error the oracle removed */
  skill: number;
}

function walkOf(scored: Summary | null): Walk | null {
  if (!scored?.epoch) return null;
  const rows = scored.miners.filter((miner) => !isValidator(miner));
  const seniority = [...rows].sort((a, b) => (a.registered_at ?? Infinity) - (b.registered_at ?? Infinity) || a.hotkey.localeCompare(b.hotkey));
  const place = (miner: MinerRow) => (miner.rank > 0 ? miner.rank : Infinity);
  const ranked = [...seniority].sort((a, b) => (place(a) === place(b) ? 0 : place(a) - place(b)));
  const paid = ranked.filter((miner) => miner.rank > 0 && miner.pay_bp > 0);
  const tint = new Map(paid.map((miner, index) => [miner.hotkey, { colour: COLOURS[index % COLOURS.length], opacity: index < COLOURS.length ? 1 : 0.6 }]));
  return { epoch: scored.epoch, replay: scored.replay, netuid: scored.netuid, seniority, ranked, paid, tint, skill: scored.epoch.skill_bp / 100 };
}

/** The sentence under the walk at each step. The ones that name a miner are kept only while the data says so. */
function notesOf(walk: Walk | null, gainPercent: number): ReactNode[] {
  const last = "No skill, no emission: an empty or lazy subnet burns everything rather than paying for participation.";
  if (!walk)
    return [
      "A hotkey has to beat the public reference before anything else is looked at.",
      "Registration order decides who goes first, unless a newcomer clears both tests.",
      "A miner that adds nothing to those ahead of it is paid nothing.",
      last,
    ];
  const rows = walk.seniority;
  const named = new Map(rows.map((miner) => [minerName(miner), miner]));
  const trend = named.get("trend");
  const clone = named.get("clone");
  const jitter = named.get("jitter");
  const passing = rows.filter((miner) => miner.rank > 0).length;
  const count = passing === 0 ? `None of ${word(rows.length)} pass.` : passing === rows.length ? `All ${word(rows.length)} pass.` : `${word(passing, true)} of ${word(rows.length)} pass.`;

  const cloneHolds =
    clone && trend && clone.gate === `duplicate of ${trend.hotkey}` && clone.epoch_skill !== null && clone.epoch_skill === trend.epoch_skill && (trend.registered_at ?? Infinity) < (clone.registered_at ?? Infinity);
  const queued = jitter && trend && trend.rank > 0 && jitter.rank > trend.rank && jitter.epoch_skill !== null && trend.epoch_skill !== null && trend.epoch_skill > 0;
  const relative = queued ? (jitter.epoch_skill! / trend.epoch_skill! - 1) * 100 : 0;
  const jitterHolds = queued && relative < gainPercent;
  const noisy = jitter?.role?.includes("trend's sheet with ±1% noise") ?? false;
  const difference = Math.abs(relative) < 0.05 ? "the same skill as trend" : `${Math.abs(relative).toFixed(1)}% ${relative < 0 ? "less" : "more"} skill than trend`;

  return [
    cloneHolds ? (
      <>
        {count} <b>clone</b> is trend’s sheet under a second hotkey: same skill, but the older identity keeps it.
      </>
    ) : (
      `${count} Each of the others stops here, with its reason on record.`
    ),
    jitterHolds ? (
      <>
        <b>jitter</b> {noisy ? "is trend’s sheet with ±1% noise. It has" : "has"} {difference}, not {gainPercent}% more, so it queues behind.
      </>
    ) : (
      "Registration order decides who goes first, unless a newcomer clears both tests."
    ),
    jitterHolds && jitter!.pay_bp === 0 && trend!.pay_bp > 0 ? (
      <>
        <b>jitter</b> arrives after trend and finds nothing left to remove. A copy earns zero without anyone having to detect it.
      </>
    ) : (
      "A miner that adds nothing to those ahead of it is paid nothing, without anyone having to detect a copy."
    ),
    last,
  ];
}

export const Scoring = memo(function Scoring({ scored, scoring, failed }: { scored: Summary | null; scoring: Summary["scoring"]; failed: boolean }) {
  const panel = useRef<HTMLDivElement>(null);
  const steps = useRef<HTMLDivElement>(null);
  const [step, setStep] = useState(-1);
  const auto = useRef({ step: -1, since: 0, hold: false, seen: false });

  const select = (index: number) => {
    auto.current.step = index;
    auto.current.since = performance.now();
    steps.current?.querySelectorAll<HTMLElement>(".pg").forEach((bar) => (bar.style.width = "0"));
    setStep(index);
  };
  const selectRef = useRef(select);
  selectRef.current = select;

  useEffect(() => {
    const node = panel.current;
    if (!node) return;
    const state = auto.current;
    const observer = new IntersectionObserver(
      (entries) =>
        entries.forEach((entry) => {
          state.seen = entry.isIntersecting;
          if (state.seen && state.step < 0) selectRef.current(0);
          state.since = performance.now();
        }),
      { threshold: 0.35 },
    );
    observer.observe(node);
    let frame = 0;
    const loop = (time: number) => {
      if (state.seen && state.step >= 0 && !state.hold) {
        const k = (time - state.since) / DURATION;
        const bar = steps.current?.querySelector<HTMLElement>(`[data-i="${state.step}"] .pg`);
        if (bar) bar.style.width = `${clamp(k * 100, 0, 100)}%`;
        if (k >= 1) selectRef.current((state.step + 1) % 4);
      }
      frame = requestAnimationFrame(loop);
    };
    frame = requestAnimationFrame(loop);
    return () => {
      observer.disconnect();
      cancelAnimationFrame(frame);
    };
  }, []);

  const walk = useMemo(() => walkOf(scored), [scored]);
  const target = scoring.full_payout_skill_bp / 100;
  const gain = scoring.rank_min_gain_bp / 100;
  const sigmas = Math.sqrt(scoring.z2_num / scoring.z2_den).toFixed(1);
  const notes = useMemo(() => notesOf(walk, gain), [walk, gain]);
  const view = Math.max(step, 0);

  const STEPS: { title: string; body: string }[] = [
    {
      title: "Beat the reference, significantly",
      body: `A miner’s Brier skill over the public reference has to be positive at ${sigmas} standard errors, clustered by batch, on ${scoring.min_answered} answers in ${scoring.min_batches} batches. Coin flips, copies of the reference and noise stop here. An exact duplicate is credited to the older hotkey.`,
    },
    {
      title: "Seniority first",
      body: `Older hotkeys go first. A newcomer moves up only with ${gain}% higher skill per question over the batches since it registered, and a significant paired difference. That one rule is the defence against copying.`,
    },
    {
      title: "Each miner gets what is left",
      body: "Going down the ranking, the oracle adopts as much of each miner’s deviation as lowers its own error, and pays for exactly that drop.",
    },
    {
      title: "Short of the target, the rest burns",
      body: `Full payout needs the oracle to remove ${target}% of the reference’s error. ${
        !walk
          ? "Whatever is short of that goes to UID 0 instead of being shared out."
          : walk.skill < target
            ? `It removed ${walk.skill.toFixed(2)}%, so the shortfall goes to UID 0 instead of being shared out.`
            : `It removed ${walk.skill.toFixed(2)}%, so nothing burns this epoch.`
      }`,
    },
  ];

  const points = (miner: MinerRow) => (walk ? (miner.pay_bp / 10000) * walk.skill : 0);
  const paidTotal = walk ? walk.epoch.miners_total_bp / 100 : 0;
  const burned = walk ? walk.epoch.burn_bp / 100 : 0;
  const order = walk ? (view === 0 ? walk.seniority : walk.ranked) : [];
  const windowDays = walk ? Math.round((Date.parse(walk.epoch.batch) - Date.parse(walk.epoch.window_from)) / 86_400_000) : 0;

  return (
    <section
      className="sec"
      id="scoring"
      onPointerEnter={() => (auto.current.hold = true)}
      onPointerLeave={() => {
        auto.current.hold = false;
        auto.current.since = performance.now();
      }}
    >
      <div className="wrap">
        <SecHead
          index="02"
          label="Scoring"
          title={
            <>
              Paid for the error
              <br />
              <span className="tone">
                you <em>remove</em>.
              </span>
            </>
          }
        >
          Not for being close. Not for showing up. A miner earns what its forecasts take off the oracle’s error after everyone ranked ahead of it has had their turn.
        </SecHead>
        <div className="score">
          <div className="steps rv" ref={steps}>
            {STEPS.map((item, index) => (
              <button
                key={item.title}
                type="button"
                className="step"
                data-i={index}
                aria-pressed={index === step}
                onClick={() => {
                  select(index);
                  auto.current.hold = true;
                }}
              >
                <div className="top">
                  <span className="n">0{index + 1}</span>
                  <span className="tt">{item.title}</span>
                </div>
                <p className="bd">{item.body}</p>
                <i className="pg" />
              </button>
            ))}
          </div>
          <div className="panel rv" style={delay(100)} ref={panel}>
            <div className="panel-bar">
              <span className="path">
                {walk ? (
                  <>
                    epoch {shortStamp(walk.epoch.batch)} /{" "}
                    <b>
                      {windowDays}-day window · {thousands(walk.epoch.questions)} questions
                    </b>
                  </>
                ) : (
                  <b>the latest epoch</b>
                )}
              </span>
              <span className="sp" />
              {walk && (
                <span className="chip is-acc">
                  <span className="dot" />
                  {walk.replay ? "mainnet replay" : `live · testnet ${walk.netuid}`}
                </span>
              )}
            </div>
            <div className="walk">
              <div className="budget">
                <div className="budget-h">
                  <span className="micro">{step < 0 ? `The ${target}% target` : view === 3 ? "Emission this epoch" : `Error removed, against the ${target}% target`}</span>
                  <span className="v">
                    {!walk || step < 0
                      ? ""
                      : view < 2
                        ? `0.00 of ${target.toFixed(2)} pts`
                        : view === 2
                          ? `${walk.skill.toFixed(2)} of ${target.toFixed(2)} pts`
                          : `${paidTotal.toFixed(1)}% paid · ${burned.toFixed(1)}% burned`}
                  </span>
                </div>
                <div className="bar">
                  {walk?.paid.map((miner) => {
                    const weight = miner.weight_bp / 100;
                    const name = minerName(miner);
                    const tint = walk.tint.get(miner.hotkey);
                    return (
                      <i
                        key={miner.hotkey}
                        style={{ flexBasis: `${step < 2 ? 0 : weight}%`, background: tint?.colour, opacity: tint?.opacity }}
                        data-tip={tip(name, [
                          ["error removed", `${points(miner).toFixed(2)} pts`],
                          ["emission", `${weight.toFixed(1)}%`],
                        ])}
                      >
                        {weight < 8 ? "" : view === 2 ? `${name} −${points(miner).toFixed(2)}` : `${name} ${weight.toFixed(1)}%`}
                      </i>
                    );
                  })}
                  {walk && (
                    <i className={view === 3 ? "burn" : "rest"} style={{ flexBasis: `${step < 0 ? 0 : view < 2 ? 100 : 100 - paidTotal}%` }}>
                      {view < 2 ? "nothing counted yet" : view === 2 ? (walk.skill < target ? `${(target - walk.skill).toFixed(2)} short` : "") : burned > 0 ? `burned ${burned.toFixed(1)}%` : ""}
                    </i>
                  )}
                </div>
              </div>
              {walk ? (
                <div className="mrows" style={{ height: walk.seniority.length * ROW }}>
                  {walk.seniority.map((miner) => {
                    const ok = miner.rank > 0;
                    const paid = ok && miner.pay_bp > 0;
                    const tint = walk.tint.get(miner.hotkey);
                    const skill = (miner.epoch_skill ?? 0) * 100;
                    const width = (clamp(Math.abs(skill), 0.6, 30) / 30) * (skill >= 0 ? 68 : 29);
                    const weight = miner.weight_bp / 100;
                    const ahead = walk.ranked.find((other) => other.rank > 0 && other.rank < miner.rank && (miner.role ?? "").includes(`${minerName(other)}'s`));
                    let value = "";
                    let state: ReactNode = null;
                    if (view < 2) value = miner.epoch_skill === null ? "" : signedSkill(skill);
                    if (view === 0) state = <span className={`tag ${ok ? "is-good" : "is-bad"}`}>{gateWord(miner.gate)}</span>;
                    else if (!ok) state = <span className="tag">out</span>;
                    else if (view === 1) state = ahead ? <span className="tag is-warn">held behind {minerName(ahead)}</span> : <span className="tag">rank {miner.rank}</span>;
                    else if (view === 2) {
                      value = paid ? `removes ${points(miner).toFixed(2)} pts` : "removes 0";
                      state = paid ? <span className="tag is-acc">{Math.round(miner.coefficient / 1e7)}% adopted</span> : <span className="tag">nothing left</span>;
                    } else {
                      value = `${weight.toFixed(1)}% of emission`;
                      state = paid ? <span className="tag is-good">paid</span> : <span className="tag">0</span>;
                    }
                    return (
                      <div
                        key={miner.hotkey}
                        className={`mrow${view > 0 && !ok ? " is-out" : ""}${view >= 2 && paid ? " is-paid" : ""}`}
                        style={{ transform: `translateY(${step < 0 ? 0 : order.indexOf(miner) * ROW}px)` }}
                        data-tip={miner.role ? tip(minerName(miner), [], miner.role) : undefined}
                      >
                        <span className="rk">{view === 0 ? "" : ok ? miner.rank : "–"}</span>
                        <span className="nm">
                          <i className="sw" style={{ background: tint?.colour ?? "var(--s5)", opacity: tint?.opacity }} />
                          {minerName(miner)}
                        </span>
                        <span className="sk">
                          <i
                            style={{
                              width: `${width}%`,
                              left: `${skill >= 0 ? 30 : 30 - width}%`,
                              background: view >= 2 && !paid ? "var(--s5)" : skill < 0 ? "var(--bad)" : ok ? (tint?.colour ?? "var(--ink-3)") : "var(--ink-4)",
                            }}
                          />
                        </span>
                        <span className="sv">{value}</span>
                        <span className="st">{state}</span>
                      </div>
                    );
                  })}
                </div>
              ) : failed ? (
                <div className="mrows land-mrows-empty">
                  <div className="empty">
                    <b>No scored epoch to walk through</b>
                    The first epoch is written when the first batch of questions resolves.
                  </div>
                </div>
              ) : (
                <div className="mrows" aria-hidden="true">
                  <div className="skel" style={{ height: "100%", margin: 0 }} />
                </div>
              )}
              <p className="walk-note">{notes[view]}</p>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
});
