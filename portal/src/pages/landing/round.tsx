import { memo, useEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from "react";

import { subnetsOf } from "../../ask/Ask";
import { nameOf, useJson, useRound, type Anchor, type Ladder, type Loaded, type RoundView, type Summary } from "../../lib/data";
import { FAMILIES, RUNG_MULTIPLES, signed, thousands, utc, val } from "../../lib/format";
import { clamp, CopyButton, tip } from "../../ui/feedback";
import { delay, published, ramp, SecHead, word } from "./shared";
import { SealStage, UnlockStage, useSealData } from "./seal";

/* 01 · A round. A pinned timeline: the section is several screens tall, its content
   sticks, and scroll position picks one of four stages. Below 981px nothing is
   pinned and the four stages are simply stacked. */

const NAV = 60;
const WIDE = "(min-width: 981px)";
const pct1 = (bp: number) => `${(bp / 100).toFixed(1)}%`;
const sigma = (multiple: number) => (multiple === 0 ? "0" : `${multiple > 0 ? "+" : "−"}${Math.abs(multiple)}σ`);

function Stage({ number, on, title, body, facts, children }: { number: string; on: boolean; title: string; body: ReactNode; facts: ReactNode; children: ReactNode }) {
  return (
    <article className={`stage${on ? " is-on" : ""}`}>
      <div>
        <div className="stage-n">
          {number}
          <small>/ 04</small>
        </div>
        <h3>{title}</h3>
        <p>{body}</p>
        <div className="facts">{facts}</div>
      </div>
      <div className="stage-v panel">{children}</div>
    </article>
  );
}

/** The exam itself: one row per subnet, five families of five levels. */
const Sheet = memo(function Sheet({ round, names, shown }: { round: RoundView; names: Record<string, string>; shown: boolean }) {
  const subnets = useMemo(() => subnetsOf(round), [round]);
  return (
    <div className={`sheet dots${shown ? " is-in" : ""}`}>
      <div className="sheet-head">
        <span />
        {FAMILIES.map((family) => (
          <span key={family.key}>{family.short}</span>
        ))}
      </div>
      {subnets.map((subnet, row) => {
        const name = nameOf(names, subnet.netuid);
        return (
          <div className="sheet-row" key={subnet.netuid}>
            <span className="lbl">
              <i>{subnet.netuid}</i>
              <span>{name}</span>
            </span>
            {FAMILIES.map((family, column) => {
              const ladder: Ladder | undefined = subnet.ladders[family.key];
              return (
                <span className="cells" key={family.key}>
                  {ladder?.rungs.map((rung, j) => (
                    <i
                      key={rung.id}
                      className="cell"
                      style={{ "--c": ramp(published(ladder, j) / 10000), ...delay(row * 16 + (column * 5 + j) * 14) } as CSSProperties}
                      data-tip={tip(`${name} · ${family.noun} ≥ ${val(rung.threshold, family.key)}`, [
                        ["oracle", rung.oracle_bp === null ? "not scored yet" : pct1(rung.oracle_bp)],
                        ["reference", pct1(rung.reference_bp)],
                      ])}
                    />
                  ))}
                </span>
              );
            })}
          </div>
        );
      })}
    </div>
  );
});

/* --- 04 · resolve: one resolved question from the replay --------------------- */

interface ResolutionDoc {
  anchor: Anchor;
  values: Record<string, number | string>;
}

function useResolved(replay: Summary | null) {
  const hours = replay ? Math.max(...replay.schedule.horizons_hours) : null;
  let index: number | null = null;
  if (replay && hours !== null)
    for (let k = replay.rounds.length - 1; k >= 0; k -= 1)
      if (replay.rounds[k].resolved_horizons.includes(hours)) {
        index = replay.rounds[k].index;
        break;
      }
  const round = useRound("replay", index);
  const file = index === null || hours === null ? null : `/data/replay/bundle/rounds/${String(index).padStart(5, "0")}/resolution-${String(hours).padStart(2, "0")}h.json`;
  const resolution = useJson<ResolutionDoc>(file, false);
  return useMemo(() => {
    const missing = replay !== null && index === null;
    const error = round.error ?? resolution.error;
    if (!round.data || !resolution.data || hours === null) return { ready: null, loading: !missing && !error, error, missing };
    const family = `moving_price:${hours * 3600}`;
    const ladders = subnetsOf(round.data)
      .map((subnet) => subnet.ladders[family])
      .filter((ladder): ladder is Ladder => Boolean(ladder));
    const mixed = ladders.find((ladder) => ladder.rungs.every((rung) => rung.outcome !== null) && new Set(ladder.rungs.map((rung) => rung.outcome)).size > 1);
    const ladder = mixed ?? ladders[0];
    const raw = ladder ? resolution.data.values[`${ladder.netuid}:${ladder.metric}`] : undefined;
    if (!ladder || raw === undefined) return { ready: null, loading: false, error: null, missing: true };
    return { ready: { index: round.data.index, hours, family, ladder, value: Number(raw), anchor: resolution.data.anchor }, loading: false, error: null, missing: false };
  }, [replay, index, hours, round.data, round.error, resolution.data, resolution.error]);
}

const shortHash = (hash: string) => (hash.length > 17 ? `${hash.slice(0, 10)}…${hash.slice(-6)}` : hash);

/** When the live season's first question resolves: the close of its first round plus the shortest horizon. */
function firstResolution(live: Summary | null, minute: number): string {
  if (!live) return "–";
  const at = Date.parse(live.schedule.genesis) + live.schedule.commit_window_minutes * 60_000 + Math.min(...live.schedule.horizons_hours) * 3_600_000;
  const text = utc(new Date(at).toISOString());
  if (minute * 60_000 < at) return text;
  const happened = live.rounds.some((row) => row.resolved_horizons.length > 0) || live.status.resolved > 0;
  return happened ? `happened ${text}` : `scheduled ${text}`;
}

export const RoundSection = memo(function RoundSection({
  summary,
  live,
  replay,
  heroRound,
  liveLatest,
  names,
  minute,
}: {
  summary: Summary;
  live: Summary | null;
  replay: Summary | null;
  /** the round the hero console reads; the sheet of stage 01 is the same one */
  heroRound: Loaded<RoundView>;
  liveLatest: Loaded<RoundView>;
  names: Record<string, string>;
  /** the clock, in whole minutes */
  minute: number;
}) {
  const pin = useRef<HTMLDivElement>(null);
  const fill = useRef<HTMLDivElement>(null);
  const head = useRef<HTMLDivElement>(null);
  const [pinned, setPinned] = useState(() => window.matchMedia(WIDE).matches);
  const [stage, setStage] = useState(-1);
  const [sheetIn, setSheetIn] = useState(false);
  const [unlocked, setUnlocked] = useState(false);

  useEffect(() => {
    const query = window.matchMedia(WIDE);
    const onChange = () => setPinned(query.matches);
    query.addEventListener("change", onChange);
    return () => query.removeEventListener("change", onChange);
  }, []);

  useEffect(() => {
    if (!pinned) {
      setSheetIn(true);
      return;
    }
    const onPin = () => {
      const node = pin.current;
      if (!node) return;
      const box = node.getBoundingClientRect();
      const span = box.height - window.innerHeight + NAV;
      const progress = clamp((NAV - box.top) / span, 0, 1);
      const width = `${(progress * 100).toFixed(2)}%`;
      if (fill.current) fill.current.style.width = width;
      if (head.current) head.current.style.left = width;
      if (box.top < window.innerHeight * 0.7) setStage(Math.min(3, Math.floor(progress * 4)));
    };
    window.addEventListener("scroll", onPin, { passive: true });
    window.addEventListener("resize", onPin);
    onPin();
    return () => {
      window.removeEventListener("scroll", onPin);
      window.removeEventListener("resize", onPin);
    };
  }, [pinned]);

  useEffect(() => {
    if (stage === 0) setSheetIn(true);
    if (stage === 2) setUnlocked(true);
  }, [stage]);

  const goTo = (index: number) => {
    const node = pin.current;
    if (!node) return;
    const box = node.getBoundingClientRect();
    const span = box.height - window.innerHeight + NAV;
    window.scrollTo({ top: window.scrollY + box.top - NAV + span * ((index + 0.45) / 4), behavior: "smooth" });
  };

  const seal = useSealData(live, replay, liveLatest);
  const resolved = useResolved(replay);

  // the stations' offsets, from the schedule the selected source runs on
  const { schedule } = summary;
  const last = summary.rounds[summary.rounds.length - 1];
  const revealMinutes = last ? schedule.commit_window_minutes + (Date.parse(last.reveals_at) - Date.parse(last.closes_at)) / 60_000 : null;
  const offset = (minutes: number) => `T + ${Math.floor(minutes / 60)}:${String(Math.round(minutes % 60)).padStart(2, "0")}`;
  const stations = [
    { time: offset(0), name: "Open" },
    { time: offset(schedule.commit_window_minutes), name: "Seal" },
    { time: revealMinutes !== null ? offset(revealMinutes) : "", name: "Unlock" },
    { time: schedule.horizons_hours.map((hours) => `T + ${hours + schedule.commit_window_minutes / 60} h`).join(" · "), name: "Resolve" },
  ];

  const open = heroRound.data;
  const openSubnets = open ? new Set(open.ladders.map((ladder) => ladder.netuid)).size : null;
  const answer = resolved.ready;
  const answerName = answer ? nameOf(names, answer.ladder.netuid) : "";
  const answerCode = answer
    ? `# the whole resolution of one question\nSubtensorModule.SubnetMovingPrice[${answer.ladder.netuid}]\n  chain  ${answer.anchor.chain}\n  block  ${thousands(answer.anchor.block)}\n  hash   ${answer.anchor.hash}\n\n→ ${val(answer.value, answer.family)}`
    : "";

  return (
    <section className="sec" id="round">
      <div className="wrap">
        <SecHead
          index="01"
          label="A round"
          title={
            <>
              Every six hours,
              <br />
              <span className="tone">four hundred questions.</span>
            </>
          }
        >
          A round is one hour of sealing and one day of waiting. Nobody writes the questions, nobody can read the answers early, and nobody votes on the outcome.
        </SecHead>
      </div>
      <div className="pin" ref={pin}>
        <div className="pin-in wrap">
          <div className="rail">
            <div className="rail-fill" ref={fill} />
            <div className="rail-head" ref={head} />
            {stations.map((station, index) => (
              <button
                key={station.name}
                type="button"
                className={`station${index === stage ? " is-on" : ""}${index < stage ? " is-past" : ""}`}
                aria-current={index === stage ? "step" : undefined}
                onClick={() => goTo(index)}
              >
                <span className="t">{station.time}</span>
                <span className="nm">{station.name}</span>
              </button>
            ))}
          </div>
          <div className="stages">
            <Stage
              number="01"
              on={stage === 0}
              title="The chain writes the exam."
              body={
                <>
                  The {openSubnets !== null ? `${openSubnets} ` : ""}subnets with the most emission, {word(FAMILIES.length)} question families over {word(new Set(FAMILIES.map((family) => family.metric)).size)} on-chain metrics, {word(RUNG_MULTIPLES.length)} levels each. Every level is
                  scaled to that subnet’s own volatility, so no question is a giveaway.
                </>
              }
              facts={
                <>
                  <div>
                    <span>pinned block</span>
                    <b>{open ? `${open.open_anchor.chain} #${thousands(open.open_anchor.block)}` : "–"}</b>
                  </div>
                  <div>
                    <span>levels</span>
                    <b>{RUNG_MULTIPLES.map(sigma).join(" ")}</b>
                  </div>
                  <div>
                    <span>public reference</span>
                    <b>base rate per level</b>
                  </div>
                </>
              }
            >
              <div className="panel-bar">
                <span className="path">
                  {open ? (
                    <>
                      round {open.index} / <b>{thousands(open.questions)} questions</b>
                    </>
                  ) : (
                    <b>the latest round</b>
                  )}
                </span>
                <span className="sp" />
                <span className="ramp">
                  0%
                  <i />
                  100%
                </span>
              </div>
              {open ? (
                <Sheet round={open} names={names} shown={sheetIn} />
              ) : heroRound.error ? (
                <div className="empty" style={{ margin: 18 }}>
                  <b>The latest round could not be loaded</b>
                  {heroRound.error}
                </div>
              ) : (
                <div className="sheet">
                  <div className="skel land-skel-sheet" aria-hidden="true" />
                </div>
              )}
            </Stage>

            <SealStage data={seal} on={stage === 1} active={pinned && stage === 1} />
            <UnlockStage data={seal} on={stage === 2} entered={unlocked} pinned={pinned} />

            <Stage
              number="04"
              on={stage === 3}
              title="No committee. One storage read."
              body="Each question names a storage item and a block. When the time comes the validator reads the value, compares it with the level, and writes down yes or no. So can you."
              facts={
                <>
                  <div>
                    <span>disputes possible</span>
                    <b>none</b>
                  </div>
                  <div>
                    <span>horizons</span>
                    <b>{schedule.horizons_hours.map((hours) => `${hours} h`).join(" and ")}</b>
                  </div>
                  <div>
                    <span>first live resolution</span>
                    <b>{firstResolution(live, minute)}</b>
                  </div>
                </>
              }
            >
              <div className="panel-bar">
                <span className="path">
                  {answer ? (
                    <>
                      round {answer.index} / <b>{answerName} · moving price · {answer.hours} h</b>
                    </>
                  ) : (
                    <b>a resolved question</b>
                  )}
                </span>
                <span className="sp" />
                {answer && (
                  <span className="chip is-good">
                    <span className="dot" />
                    resolved
                  </span>
                )}
              </div>
              {answer ? (
                <div className="resolve">
                  <div>
                    <div className="code">
                      <CopyButton text={answerCode} />
                      <pre>
                        <span className="c"># the whole resolution of one question</span>
                        {"\n"}
                        <span className="k">SubtensorModule</span>.<span className="hl">SubnetMovingPrice</span>[<span className="n">{answer.ladder.netuid}</span>]{"\n"}
                        {"  chain  "}
                        <span className="s">{answer.anchor.chain}</span>
                        {"\n"}
                        {"  block  "}
                        <span className="n">{thousands(answer.anchor.block)}</span>
                        {"\n"}
                        {"  hash   "}
                        <span className="p">{shortHash(answer.anchor.hash)}</span>
                        {"\n\n"}
                        <span style={{ color: "var(--good)" }}>→ {val(answer.value, answer.family)}</span>
                      </pre>
                    </div>
                    <p className="small dim" style={{ marginTop: 12 }}>
                      The same read, from any archive node, returns the same number. The outcome is not an opinion.
                    </p>
                  </div>
                  <div>
                    <Rungs ladder={answer.ladder} value={answer.value} family={answer.family} />
                  </div>
                </div>
              ) : resolved.loading ? (
                <div className="resolve" aria-hidden="true">
                  <div className="skel land-skel-resolve" />
                  <div className="skel land-skel-resolve" />
                </div>
              ) : (
                <div className="empty" style={{ margin: 18 }}>
                  <b>{resolved.error ? "The resolved round could not be loaded" : "No question has resolved yet"}</b>
                  {resolved.error ?? "The first outcomes are read from chain state when the longest horizon of a round has passed."}
                </div>
              )}
            </Stage>
          </div>
        </div>
      </div>
    </section>
  );
});

/** The five levels of one ladder, highest first, with the value that was read slotted in where it falls. */
function Rungs({ ladder, value, family }: { ladder: Ladder; value: number; family: string }) {
  const base = Number(ladder.base_value);
  const sorted = [...ladder.rungs].sort((a, b) => Number(b.threshold) - Number(a.threshold));
  const read = (
    <div className="rung is-now" key="value">
      <span>value</span>
      <span>{val(value, family)}</span>
      <span>read</span>
    </div>
  );
  const rows: ReactNode[] = [];
  let placed = false;
  for (const rung of sorted) {
    const level = Number(rung.threshold);
    if (!placed && value >= level) {
      placed = true;
      rows.push(read);
    }
    const yes = rung.outcome === 1;
    rows.push(
      <div className={`rung${yes ? " is-yes" : ""}`} key={rung.id}>
        <span className="mv">{signed(((level - base) / base) * 100, 1)}%</span>
        <span>≥ {val(level, family)}</span>
        <span className={`tag${yes ? " is-good" : ""}`}>{rung.outcome === null ? "void" : yes ? "yes" : "no"}</span>
      </div>,
    );
  }
  if (!placed) rows.push(read);
  return <>{rows}</>;
}
