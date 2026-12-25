import { memo, useState, type ReactNode } from "react";

import { Link } from "../../lib/app";
import { dataUrl, minerName, useJson, type MinerRow, type Summary } from "../../lib/data";
import { shortKey, signed, thousands, when } from "../../lib/format";
import { escapeHtml, tip } from "../../ui/feedback";
import { BrandIcon } from "../../ui/brandIcons";
import { Icon } from "../../ui/icons";
import { admissionOf, isAdversary, isValidator, LiveNote, Meter, ordinal, plural, registered, Timeline, type Shared } from "./shared";

interface MinerFile {
  hotkey: string;
  role: string | null;
  rounds: { index: number; sealed: boolean; admitted: boolean; rejection: string | null }[];
}

interface Gate {
  tone: "is-good" | "is-warn" | "is-bad" | "";
  text: string;
}

function gateOf(miner: MinerRow): Gate {
  const gate = miner.gate ?? "";
  if (gate === "eligible" || miner.rank > 0) return { tone: "is-good", text: "passes" };
  if (gate.startsWith("duplicate of")) return { tone: "is-warn", text: "duplicate" };
  if (gate === "skill not significant") return { tone: "is-bad", text: "not significant" };
  if (gate.startsWith("window has")) return { tone: "", text: "window too short" };
  if (gate.startsWith("answered")) return { tone: "", text: "too few answers" };
  if (!gate) return { tone: "", text: "unscored" };
  return { tone: "is-bad", text: "no skill" };
}

const adopted = (miner: MinerRow): string => (miner.coefficient ? `${Math.round((miner.coefficient / 1e9) * 100)}%` : "–");
const skillText = (miner: MinerRow, digits = 1): string => (miner.epoch_skill === null ? "–" : `${signed(miner.epoch_skill * 100, digits)}%`);

/** The reason for a miner's weight, in sentences computed from its own numbers. */
function why(miner: MinerRow, summary: Summary): ReactNode {
  const epoch = summary.epoch;
  const name = <b>{minerName(miner)}</b>;
  const skill = skillText(miner);
  const gate = miner.gate ?? "";
  const nameFor = (hotkey: string) => {
    const other = summary.miners.find((item) => item.hotkey === hotkey);
    return other ? minerName(other) : shortKey(hotkey);
  };
  if (!epoch)
    return (
      <>
        {name} has not been scored. No epoch has been written yet.
      </>
    );
  const removed = epoch.skill_bp / 100;
  const share = miner.pay_bp / 10000;
  const weight = miner.weight_bp / 100;
  const target = summary.scoring.full_payout_skill_bp / 100;

  if (miner.rank > 0 && (miner.weight_bp > 0 || miner.pay_bp > 0))
    return (
      <>
        {name} beats the public reference by <b>{skill}</b> on {thousands(miner.epoch_answered)} answers, and the gap holds across {epoch.batches} batches. It ranks <b>{ordinal(miner.rank)}</b>. The
        oracle adopts <b>{adopted(miner)}</b> of its deviation, which removes <b>{(share * removed).toFixed(2)} points</b> of error: {(share * 100).toFixed(1)}% of everything the miners removed.{" "}
        {epoch.skill_bp >= summary.scoring.full_payout_skill_bp ? (
          <>
            The oracle is past its {target}% target, so nothing burns and that pays <b>{weight.toFixed(1)}% of emission</b>.
          </>
        ) : (
          <>
            With the oracle at {removed.toFixed(2)}% of a {target}% target, that pays <b>{weight.toFixed(1)}% of emission</b>.
          </>
        )}
      </>
    );

  if (miner.rank > 0) {
    // "adversary: trend's sheet with ±1% noise": the remark applies only to a declared jittered copy that ranks behind its original
    const copy = /^adversary: (.+?)[’']s sheet with (\S+) noise/.exec(miner.role ?? "");
    const original = copy ? summary.miners.find((item) => minerName(item) === copy[1]) : undefined;
    return (
      <>
        {name} passes the gate at {skill} and ranks <b>{ordinal(miner.rank)}</b>.{" "}
        {copy && original && original.rank > 0 && original.rank < miner.rank && (
          <>
            Its sheet is {copy[1]}’s with {copy[2]} noise, and seniority keeps it behind {copy[1]}.{" "}
          </>
        )}
        By its turn, the miners ahead have already moved the oracle where its forecasts point, and adopting its sheet would not lower the error any further. It is paid <b>nothing</b>.
      </>
    );
  }

  if (gate.startsWith("duplicate of"))
    return (
      <>
        {name}’s sheet is identical to {nameFor(gate.slice("duplicate of ".length))}’s on every question. The older hotkey keeps the credit. A duplicate is never ranked, so splitting one model across
        hotkeys earns <b>nothing extra</b>.
      </>
    );

  if (gate === "skill not significant") {
    const errors = Math.sqrt(summary.scoring.z2_num / summary.scoring.z2_den).toFixed(1);
    const copiesReference = /reference/.test(miner.role ?? "");
    return (
      <>
        {name} is within noise of the public reference ({skill}). The gate asks for {errors} standard errors across batches.{" "}
        {copiesReference ? (
          <>
            Copying the base rate earns <b>nothing</b>.
          </>
        ) : (
          <>
            It is paid <b>nothing</b>.
          </>
        )}
      </>
    );
  }

  if (gate === "no skill over the reference")
    return (
      <>
        {name} is {miner.epoch_skill !== null && miner.epoch_skill < 0 ? "worse than" : "no better than"} the public reference ({skill}). It never reaches the ranking and is paid <b>nothing</b>.
      </>
    );

  return (
    <>
      {name} has {thousands(miner.epoch_answered)} {plural(miner.epoch_answered, "answer", "answers")} in the scoring window. The gate needs {summary.scoring.min_answered} answers across{" "}
      {summary.scoring.min_batches} batches{gate ? ` (${gate})` : ""}. It is paid <b>nothing</b> yet.
    </>
  );
}

function Detail({ app, miner }: { app: Shared; miner: MinerRow }) {
  const { source, summary } = app;
  const file = useJson<MinerFile>(dataUrl(source, `miners/${miner.hotkey}.json`), source === "live");
  const epoch = summary.epoch;
  const rounds = file.data?.hotkey === miner.hotkey ? file.data.rounds : null;
  const admitted = rounds ? rounds.filter((item) => item.admitted).length : miner.admitted;
  const total = rounds ? rounds.length : summary.rounds.length;
  const from = rounds?.[0]?.index ?? summary.rounds[0]?.index ?? 0;
  const to = rounds?.[rounds.length - 1]?.index ?? summary.rounds[summary.rounds.length - 1]?.index ?? 0;
  const removed = epoch ? ((miner.pay_bp / 10000) * epoch.skill_bp) / 100 : 0;
  const adversary = isAdversary(miner);
  const validator = isValidator(miner);
  const outside = /^outside/i.test(miner.role ?? "");
  const badge = validator
    ? { cls: "", text: "validator" }
    : adversary
      ? { cls: "is-warn", text: "adversary" }
      : outside
        ? { cls: "is-good", text: "bundle-sync" }
        : { cls: "is-acc", text: "honest model" };

  return (
    <aside className="panel md">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
        <h3>{minerName(miner)}</h3>
        {miner.role && <span className={`tag ${badge.cls}`}>{badge.text}</span>}
      </div>
      <p className="small dim" style={{ marginTop: 6 }}>
        {miner.role ?? "No declared role."}
      </p>
      <div className="micro" style={{ marginTop: 20 }}>
        Why this weight
      </div>
      <p className="why">{why(miner, summary)}</p>
      <div className="kv">
        <div>
          <span>Weight</span>
          <b>{(miner.weight_bp / 100).toFixed(2)}%</b>
        </div>
        <div>
          <span>Rank</span>
          <b>{miner.rank || "–"}</b>
        </div>
        <div>
          <span>Skill</span>
          <b>{skillText(miner, 2)}</b>
        </div>
        <div>
          <span>Adopted</span>
          <b>{adopted(miner)}</b>
        </div>
        <div>
          <span>Error removed</span>
          <b>{removed.toFixed(2)} pts</b>
        </div>
        <div>
          <span>Answers</span>
          <b>{thousands(miner.epoch_answered)}</b>
        </div>
      </div>
      <div style={{ display: "flex", justifyContent: "space-between", marginTop: 20, gap: 10 }}>
        <span className="micro">
          Sheets, round {from} → {to}
        </span>
        <span className={`mono small${admitted === total ? " good" : ""}`}>
          {admitted} of {total} admitted
        </span>
      </div>
      <div className="strip" aria-busy={!rounds}>
        {rounds
          ? rounds.map((item) =>
              item.admitted ? (
                <i key={item.index} data-tip={tip(`Round ${item.index}`, [], "Sheet admitted")} />
              ) : item.rejection ? (
                <i key={item.index} className="x" data-tip={`<b>Round ${item.index}</b><br><span class='bad'>Rejected: ${escapeHtml(item.rejection)}</span>`} />
              ) : (
                <i key={item.index} className="n" data-tip={tip(`Round ${item.index}`, [], item.sealed ? "Sealed, not opened yet" : "No sheet in the close state")} />
              ),
            )
          : Array.from({ length: total }, (_, position) => <i key={position} className="n" />)}
      </div>
      {file.error && !rounds && <p className="small faint" style={{ marginTop: 8 }}>The round-by-round record could not be loaded ({file.error}).</p>}
      <Link className="btn btn-sm" style={{ marginTop: 18, width: "100%" }} to="/docs/scoring">
        How scoring works <Icon name="arrow" />
      </Link>
    </aside>
  );
}

export const Miners = memo(function Miners({ app, now }: { app: Shared; now: number }) {
  const { summary, season } = app;
  const [pick, setPick] = useState<string | null>(null);
  const header = (chips: ReactNode) => (
    <>
      <header className="vh">
        <div>
          <h1>Miners</h1>
          <p>Who is paid, who is not, and the reason in one line. Select a miner to see how its weight was reached.</p>
        </div>
        <div className="vh-r">{chips}</div>
      </header>
      <div
        className="panel"
        style={{
          padding: "14px 18px",
          marginBottom: 18,
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 16,
          flexWrap: "wrap",
        }}
      >
        <div style={{ minWidth: 0 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
            <span className="micro">How mining works</span>
            <span className="chip" style={{ height: 24, padding: "0 9px", fontSize: 11.5 }}>
              <BrandIcon name="bittensor" size={12} />
              NetUID {summary.netuid}
            </span>
            <span className="chip" style={{ height: 24, padding: "0 9px", fontSize: 11.5 }}>
              <BrandIcon name="python" size={12} />
              Python 3.11+
            </span>
            <span className="chip" style={{ height: 24, padding: "0 9px", fontSize: 11.5 }}>
              <BrandIcon name="uv" size={12} />
              uv sync
            </span>
            <span className="tag is-good">0 stake at risk</span>
            <span className="tag">0 GPU</span>
            <span className="tag">0 open ports</span>
          </div>
          <p className="small dim" style={{ marginTop: 6 }}>
            Not a betting market: miners never wager TAO on outcomes. <b>1.</b> Register a hotkey on NetUID {summary.netuid} · <b>2.</b> Sync the public bundle · <b>3.</b> Score 400 questions locally ·{" "}
            <b>4.</b> Seal your sheet hash on chain &amp; open before close.
          </p>
        </div>
        <Link className="btn btn-sm" to="/docs/quickstart-mine" style={{ flex: "none" }}>
          Miner quickstart <Icon name="arrow" />
        </Link>
      </div>
    </>
  );

  /* the live season before its first scored epoch: who sealed, and what happened to each sheet */
  if (season) {
    const miners = registered(summary);
    const shownRound = season.latest?.index ?? summary.rounds[summary.rounds.length - 1]?.index ?? 0;
    return (
      <>
        {header(
          <>
            <span className="chip">
              <span className="dot live" />
              {miners.length} registered
            </span>
            <span className="chip is-warn">
              <span className="dot" />
              unscored until batch {summary.scoring.min_batches}
            </span>
          </>,
        )}
        <div className="livegrid">
          <div className="panel">
            <div className="mt-row mt-head mt-live">
              <span>UID</span>
              <span>Miner</span>
              <span data-tip="The block in which the miner’s sealed sheet was committed on chain.">Sealed at</span>
              <span>Round {shownRound}</span>
            </div>
            {miners.map((miner) => {
              const state = admissionOf(miner, season);
              const commit = season.commits[miner.hotkey];
              const lateBlock = season.late[miner.hotkey];
              return (
                <div key={miner.hotkey} className="mt-row mt-line mt-live" data-tip={state?.reason ? escapeHtml(state.reason) : escapeHtml(shortKey(miner.hotkey))}>
                  <span className="rk">{miner.uid ?? "–"}</span>
                  <span className={`who${isAdversary(miner) ? " adv" : ""}`}>
                    <b>{minerName(miner)}</b>
                    <span>{miner.role ?? shortKey(miner.hotkey)}</span>
                  </span>
                  <span className="nm">{commit ? `#${thousands(commit)}` : lateBlock !== undefined ? "after the close" : "–"}</span>
                  <span>{state ? <span className={`tag ${state.tone}`}>{state.text}</span> : <span className="skel" style={{ display: "block", width: 64, height: 20, margin: 0 }} />}</span>
                </div>
              );
            })}
            {miners.length === 0 && (
              <div className="empty" style={{ margin: 16 }}>
                <b>No miner is registered yet</b>
                Registered hotkeys appear here with the block their sheet was sealed in.
              </div>
            )}
          </div>
          <Timeline summary={summary} season={season} now={now} />
        </div>
        <LiveNote summary={summary} replayDays={app.replayDays} onReplay={app.toReplay} />
      </>
    );
  }

  const epoch = summary.epoch;
  const miners = summary.miners
    .filter((miner) => !isValidator(miner))
    .sort((a, b) => (a.rank || 1e9) - (b.rank || 1e9) || (b.epoch_skill ?? -Infinity) - (a.epoch_skill ?? -Infinity) || minerName(a).localeCompare(minerName(b)));
  const selected = miners.find((miner) => miner.hotkey === pick) ?? miners[0];
  const best = Math.max(0, ...miners.map((miner) => (miner.epoch_skill ?? 0) * 100));
  const ceiling = Math.max(10, Math.ceil(best / 10) * 10);

  return (
    <>
      {header(
        epoch ? (
          <>
            <span className="chip">
              epoch <b>{when(epoch.batch)}</b>
            </span>
            <span className="chip">{thousands(epoch.questions)} questions</span>
            <span className="chip is-warn">
              <span className="dot" />
              {(epoch.burn_bp / 100).toFixed(1)}% burned
            </span>
          </>
        ) : (
          <span className="chip is-warn">
            <span className="dot" />
            no epoch yet
          </span>
        ),
      )}
      {miners.length === 0 ? (
        <div className="empty">
          <b>No miner is registered yet</b>
          Miners appear here once they have a hotkey on the subnet.
        </div>
      ) : (
        <div className="mgrid">
          <div className="panel">
            <div className="mt-row mt-head">
              <span data-tip="Order in which the oracle adopts the sheets. Only miners that pass the gate are ranked.">Rank</span>
              <span>Miner</span>
              <span data-tip="Resolved questions the miner answered inside the scoring window.">Answered</span>
              <span data-tip="1 − the miner’s Brier score ÷ the public reference’s, on the questions it answered in the window.">Skill vs reference</span>
              <span data-tip={`Skill has to be significant across batches, with at least ${summary.scoring.min_answered} answers in ${summary.scoring.min_batches} batches.`}>Gate</span>
              <span data-tip="Share of the miner’s deviation from the reference that the oracle takes on.">Adopted</span>
              <span data-tip="Share of the subnet’s emission in this epoch.">Weight</span>
            </div>
            <div role="listbox" aria-label="Miners">
              {miners.map((miner) => {
                const gate = gateOf(miner);
                const ranked = miner.rank > 0;
                const skill = (miner.epoch_skill ?? 0) * 100;
                const weight = miner.weight_bp / 100;
                return (
                  <button key={miner.hotkey} type="button" role="option" className="mt-row mt-line" aria-selected={miner.hotkey === selected.hotkey} onClick={() => setPick(miner.hotkey)}>
                    <span className="rk">{ranked ? miner.rank : "–"}</span>
                    <span className={`who${isAdversary(miner) ? " adv" : ""}`}>
                      <b>{minerName(miner)}</b>
                      <span>{miner.role ?? shortKey(miner.hotkey)}</span>
                    </span>
                    <span className="nm">{thousands(miner.epoch_answered)}</span>
                    <Meter
                      value={(skill / ceiling) * 100}
                      label={skillText(miner)}
                      color={ranked ? undefined : "var(--ink-4)"}
                      labelColor={skill < 0 ? "var(--bad)" : undefined}
                      tipHtml={tip("Skill vs the public reference", [
                        ["in the window", skillText(miner, 2)],
                        ["whole record", miner.skill === null ? "–" : `${signed(miner.skill * 100, 2)}%`],
                        ["Brier", miner.brier === null ? "–" : miner.brier.toFixed(4)],
                        ["reference", miner.reference_brier === null ? "–" : miner.reference_brier.toFixed(4)],
                      ])}
                    />
                    <span>
                      <span className={`tag ${gate.tone}`} data-tip={miner.gate ? escapeHtml(miner.gate) : "Not scored yet"}>
                        {gate.text}
                      </span>
                    </span>
                    <span className="nm">{adopted(miner)}</span>
                    <Meter value={weight} label={`${weight.toFixed(1)}%`} tipHtml={tip("Weight", [["basis points", String(miner.weight_bp)], ["share of the pay", `${(miner.pay_bp / 100).toFixed(1)}%`]])} />
                  </button>
                );
              })}
            </div>
          </div>
          <Detail key={`${app.source}:${selected.hotkey}`} app={app} miner={selected} />
        </div>
      )}
    </>
  );
});
