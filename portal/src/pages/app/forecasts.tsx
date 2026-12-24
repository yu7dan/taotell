import { Fragment, memo, useMemo, useState, type ReactNode } from "react";

import { subnetsOf } from "../../ask/Ask";
import { nameOf, type Ladder } from "../../lib/data";
import { FAMILIES, FAMILY, RUNG_MULTIPLES, signed, thousands, val, when } from "../../lib/format";
import { Scale, Seg, tip } from "../../ui/feedback";
import { Icon } from "../../ui/icons";
import { AdmitList, LiveNote, MiniLadder, OutcomeLegend, Timeline, type Shared } from "./shared";

type Sort = "emission" | "move" | "name";

const published = (ladder: Ladder, index: number) => ladder.rungs[index].oracle_bp ?? ladder.rungs[index].reference_bp;
const percent = (bp: number, digits = 1) => (bp / 100).toFixed(digits);

interface Mover {
  netuid: number;
  family: string;
  rung: number;
  ladder: Ladder;
  gap: number;
}

export const Forecasts = memo(function Forecasts({ app, now }: { app: Shared; now: number }) {
  const { source, summary, names, round, index, latest, readable, season } = app;
  const [filter, setFilter] = useState("");
  const [sort, setSort] = useState<Sort>("emission");
  const [open, setOpen] = useState<number | null>(null);
  // a row keeps its charts once opened, so closing animates as well as opening
  const [drawn, setDrawn] = useState<number[]>([]);
  const toggle = (netuid: number) => {
    setOpen((current) => (current === netuid ? null : netuid));
    setDrawn((current) => (current.includes(netuid) ? current : [...current, netuid]));
  };

  const shown = round && round.index === index ? round : app.pending ? round : null;
  const subnets = useMemo(() => (shown ? subnetsOf(shown) : []), [shown]);
  const count = subnets.length;
  const isLatest = index === latest;

  const movers = useMemo(() => {
    const all: Mover[] = [];
    for (const subnet of subnets)
      for (const family of FAMILIES) {
        const ladder = subnet.ladders[family.key];
        if (!ladder) continue;
        ladder.rungs.forEach((rung, position) => {
          if (rung.oracle_bp !== null) all.push({ netuid: subnet.netuid, family: family.key, rung: position, ladder, gap: rung.oracle_bp - rung.reference_bp });
        });
      }
    all.sort((a, b) => Math.abs(b.gap) - Math.abs(a.gap));
    const top: Mover[] = [];
    for (const mover of all) {
      if (top.length === 3) break;
      if (mover.gap !== 0 && !top.some((item) => item.netuid === mover.netuid)) top.push(mover);
    }
    return top;
  }, [subnets]);

  const header = (chips: ReactNode, past = false) => (
    <header className="vh">
      <div>
        <h1>Forecasts</h1>
        <p>
          {past
            ? `What the oracle published for the ${count ? `${count} ` : ""}largest subnets in round ${index}${shown && shown.index === index ? `, which closed ${when(shown.closes_at)}` : ""}. Open a row for its five ladders.`
            : `What the oracle thinks happens to the ${count ? `${count} ` : ""}largest subnets by this time tomorrow. Open a row for its five ladders.`}
        </p>
      </div>
      <div className="vh-r">{chips}</div>
    </header>
  );

  /* the live season before its first scored epoch */
  if (season) {
    const row = summary.rounds[summary.rounds.length - 1];
    const resolvedAny = summary.rounds.some((item) => item.resolved_horizons.length > 0);
    const batches = summary.epoch?.batches ?? 0;
    return (
      <>
        {header(
          <span className="chip is-warn">
            <span className="dot" />
            {!row
              ? "waiting for the first round"
              : !resolvedAny
                ? `round ${row.index} · waiting for its first resolution`
                : `round ${row.index} · ${batches} of ${summary.scoring.min_batches} batches before the first scored epoch`}
          </span>,
        )}
        <div className="livegrid">
          <Timeline summary={summary} season={season} now={now} />
          <AdmitList summary={summary} season={season} />
        </div>
        <LiveNote summary={summary} replayDays={app.replayDays} onReplay={app.toReplay} />
      </>
    );
  }

  const at = index === null ? -1 : readable.indexOf(index);
  const previous = at > 0 ? readable[at - 1] : null;
  const next = at >= 0 && at < readable.length - 1 ? readable[at + 1] : null;
  const resolves = shown ? shown.ladders.reduce((last, ladder) => (ladder.resolves_at > last ? ladder.resolves_at : last), "") : "";
  const resolvedAll = !!shown && shown.ladders.length > 0 && shown.ladders.every((ladder) => ladder.rungs.every((rung) => rung.resolved));
  const chips = (
    <>
      <span
        className="chip rstep"
        data-tip={tip("The round on screen", [], `Step through the ${thousands(readable.length)} rounds whose sheets have been opened. The latest is round ${latest ?? "–"}.`)}
      >
        <button type="button" className="prev" aria-label="Previous round" disabled={previous === null} onClick={() => previous !== null && app.setRound(previous)}>
          <Icon name="chevron" />
        </button>
        <span>
          round <b>{index ?? "–"}</b>
        </span>
        <button type="button" className="next" aria-label="Next round" disabled={next === null} onClick={() => next !== null && app.setRound(next)}>
          <Icon name="chevron" />
        </button>
      </span>
      {resolves && (
        <span className="chip">
          {resolvedAll ? "resolved" : "resolves"} <b>{when(resolves)}</b>
        </span>
      )}
      {shown && <span className="chip">{thousands(shown.questions)} questions</span>}
    </>
  );

  if (!shown) {
    return (
      <>
        {header(chips, !isLatest)}
        {app.roundError ? (
          <div className="empty">
            <b>Round {index} could not be loaded</b>
            {app.roundError}.{" "}
            <button type="button" className="acc" style={{ borderBottom: "1px solid var(--accent-line)" }} onClick={() => window.location.reload()}>
              Reload
            </button>
          </div>
        ) : index === null ? (
          <div className="empty">
            <b>No round has opened yet</b>
            Forecasts appear when the first round’s sheets are unlocked.
          </div>
        ) : (
          <div className="panel" aria-busy="true" aria-label="Loading the round">
            <div className="board-tools" style={{ minHeight: 59 }} />
            <div style={{ padding: "18px 16px 4px" }}>
              {Array.from({ length: 8 }, (_, line) => (
                <div key={line} className="skel" style={{ height: 30, width: `${[96, 92, 97, 90, 95, 93, 98, 91][line]}%` }} />
              ))}
            </div>
          </div>
        )}
      </>
    );
  }

  const record = (netuid: number) => app.subnets?.find((item) => item.netuid === netuid);
  const disagreement = (ladders: Record<string, Ladder>) =>
    Math.max(0, ...FAMILIES.map((family) => (ladders[family.key] ? Math.abs(published(ladders[family.key], 2) - ladders[family.key].rungs[2].reference_bp) : 0)));
  const query = filter.trim().toLowerCase();
  let list = subnets.filter((item) => !query || nameOf(names, item.netuid).toLowerCase().includes(query) || String(item.netuid).includes(query));
  if (sort === "move") list = [...list].sort((a, b) => disagreement(b.ladders) - disagreement(a.ladders));
  if (sort === "name") list = [...list].sort((a, b) => nameOf(names, a.netuid).localeCompare(nameOf(names, b.netuid)));
  const anchor = isLatest ? "today’s value" : "the value at the open";

  return (
    <>
      {header(chips, !isLatest)}
      <div className={app.pending ? "is-busy" : undefined}>
        {movers.length > 0 && (
          <>
            <div className="micro" style={{ marginBottom: 12 }}>
              Where the miners moved the oracle furthest from the base rate
            </div>
            <div className="movers">
              {movers.map((mover) => {
                const rung = mover.ladder.rungs[mover.rung];
                const oracle = rung.oracle_bp ?? rung.reference_bp;
                return (
                  <button
                    key={`${mover.netuid}:${mover.family}:${mover.rung}`}
                    type="button"
                    className="card mover"
                    onClick={() => app.ask({ netuid: mover.netuid, family: mover.family, rung: mover.rung })}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                      <span className="tag">{FAMILY[mover.family].short}</span>
                      <span className="tag is-acc">{signed(mover.gap / 100)} pts</span>
                    </div>
                    <p className="q">
                      Will <b>{nameOf(names, mover.netuid)}</b>’s {FAMILY[mover.family].noun} be at or above{" "}
                      <b className="mono" style={{ fontSize: ".92em" }}>
                        {val(rung.threshold, mover.family)}
                      </b>
                      ?
                    </p>
                    <div className="nums">
                      <b>{percent(oracle)}%</b>
                      <span>reference {percent(rung.reference_bp)}%</span>
                    </div>
                    <Scale oracle={oracle / 100} reference={rung.reference_bp / 100} />
                  </button>
                );
              })}
            </div>
          </>
        )}

        <div className="panel">
          <div className="board-tools">
            <label className="field">
              <Icon name="search" />
              <input placeholder="Filter subnets" aria-label="Filter subnets" value={filter} onChange={(event) => setFilter(event.target.value)} />
            </label>
            <span className="micro" style={{ marginLeft: 6 }}>
              Sort
            </span>
            <Seg<Sort>
              label="Sort"
              value={sort}
              options={[
                { value: "emission", label: "Emission" },
                { value: "move", label: "Disagreement" },
                { value: "name", label: "A–Z" },
              ]}
              onChange={setSort}
            />
            <span style={{ flex: 1 }} />
            <span className="legend">
              <span>
                <i />
                oracle
              </span>
              <span>
                <i className="ref" />
                reference
              </span>
            </span>
          </div>
          <div className="brow bhead">
            <span>SN</span>
            <span>Subnet</span>
            {FAMILIES.map((family) => (
              <span key={family.key} data-tip={tip(family.short, [], `Five bars: the probability at each of the five levels. The number: at or above ${anchor}. Then the difference from the public reference, in points.`)}>
                {family.short}
              </span>
            ))}
            <span
              style={{ textAlign: "right" }}
              data-tip={`Share of the reference’s error the oracle removed on this subnet across post-gate rounds in the ${source === "replay" ? "replay" : "live season"}. Warm-up rounds before the gate opened are excluded.`}
            >
              Skill
            </span>
            <span />
          </div>
          <div>
            {list.map((subnet) => {
              const name = nameOf(names, subnet.netuid);
              const own = record(subnet.netuid);
              const skill =
                own && own.oracle_brier !== null && own.reference_brier !== null && own.reference_brier > 0
                  ? (1 - own.oracle_brier / own.reference_brier) * 100
                  : null;
              const warmupOnly = skill === null && source === "live" && Boolean(summary.epoch && summary.epoch.skill_bp > 0);
              const isOpen = open === subnet.netuid;
              const marked = FAMILIES.some((family) => subnet.ladders[family.key]?.rungs.some((rung) => rung.outcome !== null));
              return (
                <Fragment key={subnet.netuid}>
                  <button type="button" className="brow bline" aria-expanded={isOpen} onClick={() => toggle(subnet.netuid)}>
                    <span className="id">{subnet.netuid}</span>
                    <span className="nm">{name}</span>
                    {FAMILIES.map((family) => {
                      const ladder = subnet.ladders[family.key];
                      if (!ladder)
                        return (
                          <span key={family.key} className="fc">
                            <span>–</span>
                          </span>
                        );
                      const oracle = published(ladder, 2);
                      const reference = ladder.rungs[2].reference_bp;
                      const gap = (oracle - reference) / 100;
                      return (
                        <span
                          key={family.key}
                          className="fc"
                          data-tip={tip(`${family.short}: at or above ${anchor}`, [
                            ["oracle", ladder.rungs[2].oracle_bp === null ? "sealed" : `${percent(oracle)}%`],
                            ["reference", `${percent(reference)}%`],
                          ])}
                        >
                          <span className="mini">
                            {ladder.rungs.map((rung, position) => (
                              <i key={rung.id} style={{ height: Math.max(2, (published(ladder, position) / 10000) * 22) }} />
                            ))}
                          </span>
                          <b>{percent(oracle, 0)}%</b>
                          <span className={Math.abs(gap) >= 5 ? "up" : undefined}>{Math.abs(gap) < 0.5 ? "" : signed(gap, 0)}</span>
                        </span>
                      );
                    })}
                    <span
                      className="sk"
                      data-tip={
                        warmupOnly && summary.epoch
                          ? tip("Awaiting first post-gate resolution", [], `The live season passed the 20-batch gate (current window skill +${(summary.epoch.skill_bp / 100).toFixed(2)}%). Earlier resolved rounds were during warm-up when oracle coefficients were zero; per-subnet skill appears once post-gate rounds resolve.`)
                          : undefined
                      }
                    >
                      {skill === null ? "–" : `${signed(skill)}%`}
                    </span>
                    <span className="ch">
                      <Icon name="chevron" />
                    </span>
                  </button>
                  <div className={`bdetail${isOpen ? " is-open" : ""}`} inert={!isOpen}>
                    <div>
                      {(isOpen || drawn.includes(subnet.netuid)) && (
                        <div className="bd-in">
                          <div className="bd-charts">
                            {FAMILIES.filter((family) => subnet.ladders[family.key]).map((family) => (
                              <div key={family.key} className="card bd-chart">
                                <h5>
                                  <span>{family.short}</span>
                                  <span>{family.unit}</span>
                                </h5>
                                <MiniLadder ladder={subnet.ladders[family.key]} family={family.key} />
                              </div>
                            ))}
                          </div>
                          <div className="bd-foot">
                            <span className="small dim">
                              Each curve is the probability that the value ends at or above five levels, from {signed(RUNG_MULTIPLES[0])}σ to {signed(RUNG_MULTIPLES[RUNG_MULTIPLES.length - 1])}σ of this
                              subnet’s own volatility.
                              {own ? ` ${thousands(own.resolved)} questions about ${name} have resolved.` : ""}
                              {marked && <OutcomeLegend />}
                            </span>
                            <button type="button" className="btn btn-sm btn-primary" onClick={() => app.ask({ netuid: subnet.netuid })}>
                              Ask about {name} <Icon name="arrow" />
                            </button>
                          </div>
                        </div>
                      )}
                    </div>
                  </div>
                </Fragment>
              );
            })}
            {list.length === 0 && (
              <div className="empty" style={{ margin: 16 }}>
                <b>No subnet matches “{filter}”</b>
                Rounds cover the {count ? `${count} ` : ""}subnets with the most emission. Try a name or a netuid.
              </div>
            )}
          </div>
        </div>
      </div>
    </>
  );
});
