import { memo, useEffect, useRef, useState } from "react";

import { Link } from "../../lib/app";
import type { Evidence, Loaded, RuleKey } from "../../lib/data";
import { useInView, useTween } from "../../ui/feedback";
import { Icon } from "../../ui/icons";
import { delay, SecHead } from "./shared";

/* 03 · Adversaries. The same attackers under three payout rules; every share is
   read from the evidence file CI regenerates. */

/** `key: null` is the honest baseline every attack is compared with. */
const ATTACKS: { key: string | null; name: string; detail: string }[] = [
  { key: "sybil-exact-10", name: "10 exact copies of one model", detail: "The classic Sybil: one forecast, ten hotkeys." },
  { key: "sybil-jitter-40", name: "40 copies with 3% jitter", detail: "Enough noise that no two sheets match, so a duplicate check never fires." },
  { key: "copy-reference-20", name: "20 identities copying the reference", detail: "No model at all. Submit the public base rate and collect." },
  { key: "reference-noise-100", name: "100 identities of reference + noise", detail: "Lottery tickets: some of them beat the reference by luck." },
  { key: "copy-incumbent-exact-5", name: "5 newcomers with the best miner’s sheets", detail: "Wait for the leader’s forecast, copy it, split its reward." },
  { key: null, name: "One identity, one real model", detail: "The honest baseline: what the same skill earns without the tricks." },
];

const RULES: { key: RuleKey; title: string; sub: [string, string]; ours?: boolean }[] = [
  { key: "brier-floor", title: "Score above a floor", sub: ["weight ∝ Brier score − 0.75", "no reference, no gate"] },
  { key: "proportional", title: "Gate, then share by skill", sub: ["significance gate", "weight ∝ skill"] },
  { key: "contribution", title: "TaoTell", sub: ["gate → rank → pay for", "error removed"], ours: true },
];

const CELLS = Array.from({ length: 100 }, (_, index) => index);

function Rule({ rule, share, baseline, honest }: { rule: (typeof RULES)[number]; share: number | null; baseline: number | null; honest: boolean }) {
  const percent = share === null ? 0 : share * 100;
  const shown = useTween(percent, 500);
  const filled = Math.round(percent);
  const times = share !== null && baseline ? share / baseline : 0;
  return (
    <div className={`rule${rule.ours ? " is-ours" : ""}`}>
      <div style={{ display: "flex", justifyContent: "space-between", gap: 8, alignItems: "center" }}>
        <h4>{rule.title}</h4>
        {rule.ours && <span className="tag is-acc">deployed</span>}
      </div>
      <div className="sub">
        {rule.sub[0]}
        <br />
        {rule.sub[1]}
      </div>
      <div className="waffle" role={share === null ? undefined : "img"} aria-label={share === null ? undefined : `${percent.toFixed(1)}% of emission goes to ${honest ? "one honest identity" : "the attacker"}`}>
        {CELLS.map((index) => (
          <i key={index} className={index < filled ? "a" : undefined} style={delay(index * 5)} />
        ))}
      </div>
      <div className="big num">
        <span>{shown.toFixed(1)}</span>
        <sup>%</sup>
      </div>
      <div className="cap">
        {share === null ? (
          " "
        ) : honest ? (
          "one honest identity"
        ) : share === 0 ? (
          "the attacker earns nothing"
        ) : (
          <>
            <b style={{ color: times > 1.15 ? "#ff9a62" : "var(--good)", fontWeight: 500 }}>{times.toFixed(2)}×</b> what one honest identity earns
          </>
        )}
      </div>
    </div>
  );
}

export const Attacks = memo(function Attacks({ evidence }: { evidence: Loaded<Evidence> }) {
  const rules = useRef<HTMLDivElement>(null);
  const seen = useInView(rules, 0.3);
  const [picked, setPicked] = useState<number | null>(null);
  const data = evidence.data;

  // nothing is selected until the waffles are on screen; then the jittered Sybil fills in
  useEffect(() => {
    if (seen && data) setPicked((current) => current ?? 1);
  }, [seen, data]);

  const attack = picked === null ? null : ATTACKS[picked];
  const shares = !data || !attack ? null : attack.key === null ? data.comparison.single : (data.comparison.rows[attack.key] ?? null);
  const failing = data ? data.lab.rows.filter((row) => !row.passed).length : 0;

  return (
    <section className="sec" id="attacks">
      <div className="wrap">
        <SecHead
          index="03"
          label="Adversaries"
          title={
            <>
              Same attackers.
              <br />
              <span className="tone">Three rules.</span>
            </>
          }
        >
          Each square is one percent of emission. Orange is what the attacker walks away with, in the same simulated world, under the two rules most subnets use and the one deployed here.
        </SecHead>
        <div className="attacks">
          <div className="atk rv">
            {ATTACKS.map((item, index) => (
              <button key={item.name} type="button" aria-pressed={index === picked} onClick={() => setPicked(index)}>
                <b>{item.name}</b>
                <span>{item.detail}</span>
              </button>
            ))}
          </div>
          <div className="panel rv" style={delay(100)}>
            <div className="rules" ref={rules}>
              {RULES.map((rule) => (
                <Rule key={rule.key} rule={rule} share={shares ? (shares[rule.key] ?? null) : null} baseline={data ? data.comparison.single[rule.key] : null} honest={attack?.key === null} />
              ))}
            </div>
            <div className="rules-foot">
              {data ? (
                data.lab.passed && failing === 0 ? (
                  <span className="chip is-good">
                    <span className="dot" />
                    {data.lab.rows.length} attacks run in CI on every commit · all pass
                  </span>
                ) : (
                  <span className="chip is-warn">
                    <span className="dot" />
                    {data.lab.rows.length} attacks run in CI on every commit · {failing || "some"} not passing
                  </span>
                )
              ) : evidence.error ? (
                <span className="chip is-warn">
                  <span className="dot" />
                  the attack results could not be loaded ({evidence.error})
                </span>
              ) : (
                <span className="chip">
                  <span className="dot" />
                  loading the attack results
                </span>
              )}
              <span style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                <Link className="btn btn-sm" to="/docs/attacks">
                  The attack table
                </Link>
                <Link className="btn btn-sm btn-primary" to="/app/simulator">
                  Bring your own attack <Icon name="arrow" />
                </Link>
              </span>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
});
