import { memo, useMemo } from "react";

import { Ask, subnetsOf, type AskSelection } from "../../ask/Ask";
import { nameOf, type RoundView } from "../../lib/data";
import { FAMILIES } from "../../lib/format";
import { Hints, type Shared } from "./shared";

interface Sample {
  label: string;
  selection: AskSelection;
}

const NOUN: Record<string, string> = {
  moving_price: "price",
  pool_price: "spot price",
  tao_in_emission: "emission",
  tao_reserve: "reserve",
};

const amount = (percent: number): string => {
  const size = Math.abs(percent);
  const text = size >= 10 ? size.toFixed(0) : size.toFixed(1);
  return text.replace(/\.0$/, "");
};

/** Three ready questions: in each family the level where the oracle and the reference disagree most, then the three families with the largest such gap, in different subnets where the round allows. */
function samplesOf(round: RoundView, names: Record<string, string>, now: number): Sample[] {
  const subnets = subnetsOf(round);
  const candidates: { family: string; netuid: number; rung: number; gap: number }[] = [];
  for (const family of FAMILIES)
    for (const subnet of subnets) {
      const ladder = subnet.ladders[family.key];
      if (!ladder) continue;
      ladder.rungs.forEach((rung, position) => candidates.push({ family: family.key, netuid: subnet.netuid, rung: position, gap: Math.abs((rung.oracle_bp ?? rung.reference_bp) - rung.reference_bp) }));
    }
  // largest gap first; where the miners have not moved anything yet, the level at today's value reads best
  candidates.sort((a, b) => b.gap - a.gap || Math.abs(a.rung - 2) - Math.abs(b.rung - 2));
  const picked: typeof candidates = [];
  for (const distinctSubnets of [true, false])
    for (const candidate of candidates) {
      if (picked.length === 3) break;
      if (picked.some((item) => item.family === candidate.family)) continue;
      if (distinctSubnets && picked.some((item) => item.netuid === candidate.netuid)) continue;
      picked.push(candidate);
    }
  return picked.map((item) => {
    const ladder = subnets.find((subnet) => subnet.netuid === item.netuid)!.ladders[item.family];
    const base = Number(ladder.base_value);
    const move = base ? ((Number(ladder.rungs[item.rung].threshold) - base) / base) * 100 : 0;
    const hours = Math.round(ladder.horizon / 3600);
    const ahead = Date.parse(ladder.resolves_at) > now;
    const tail = hours === 24 && ahead ? "tomorrow" : `in ${hours}h`;
    const noun = NOUN[ladder.metric] ?? ladder.metric;
    const name = nameOf(names, item.netuid);
    const label = move > 0 ? `${name} ${noun} up ${amount(move)}% ${tail}?` : move < 0 ? `${name} ${noun} holds within ${amount(move)}% ${tail}?` : `${name} ${noun} higher ${tail}?`;
    return { label, selection: { netuid: item.netuid, family: item.family, rung: item.rung } };
  });
}

/** `hour` is the clock read to the hour: sample wording only depends on whether a question is still ahead. */
export const AskView = memo(function AskView({ app, hour, selection, onSelect }: { app: Shared; hour: number; selection: AskSelection | null; onSelect: (next: AskSelection) => void }) {
  const { index, latest, names, source } = app;
  // while another round loads the previous one stays; if it failed to load, nothing is passed off as it
  const round = app.round && (app.round.index === index || app.pending) ? app.round : null;
  const samples = useMemo(() => (round ? samplesOf(round, names, hour) : []), [round, names, hour]);
  const past = round !== null && latest !== null && round.index !== latest;

  return (
    <>
      <header className="vh">
        <div>
          <h1>Ask</h1>
          <p>
            The probability that a subnet’s metric ends at or above a level. Move the level with <span className="kbd">←</span> <span className="kbd">→</span>, change subnet with{" "}
            <span className="kbd">↑</span> <span className="kbd">↓</span>.
          </p>
        </div>
        <div className="vh-r">
          {past && latest !== null && (
            <span className="chip is-warn" data-tip={`<b>An earlier round is on screen.</b><br>Forecasts is stepped to round ${index}. The API answers for the latest round, ${latest}.`}>
              round {round.index} of {latest}
              <button type="button" className="chip-act" onClick={() => app.setRound(latest)}>
                show the latest
              </button>
            </span>
          )}
          <span className="tag is-good">no key</span>
          <span className="tag">free to read</span>
        </div>
      </header>
      <div className="panel">
        <div className="panel-bar" style={{ minHeight: 52 }}>
          <Hints steps={["Pick a subnet", "Pick a metric and a level", "Read it, or call it"]} />
          <span className="sp" />
          <div className="samples">
            <span className="micro">Try</span>
            {samples.map((sample) => (
              <button
                key={sample.label}
                type="button"
                className="sample"
                aria-pressed={!!selection && selection.netuid === sample.selection.netuid && selection.family === sample.selection.family && selection.rung === sample.selection.rung}
                onClick={() => onSelect(sample.selection)}
              >
                {sample.label}
              </button>
            ))}
          </div>
        </div>
        {round && selection ? (
          <div className={app.pending ? "is-busy" : undefined}>
            <Ask round={round} source={source} names={names} skill={app.subnets ?? undefined} selection={selection} onSelect={onSelect} />
          </div>
        ) : app.roundError ? (
          <div className="empty" style={{ margin: 18 }}>
            <b>Round {index} could not be loaded</b>
            {app.roundError}.
          </div>
        ) : index === null ? (
          <div className="empty" style={{ margin: 18 }}>
            <b>No round has opened yet</b>
            Questions appear when the first round opens.
          </div>
        ) : (
          <div style={{ minHeight: 520, padding: 18 }} aria-busy="true" aria-label="Loading the round">
            {[38, 72, 64, 80, 52, 68].map((width, line) => (
              <div key={line} className="skel" style={{ width: `${width}%`, height: line === 0 ? 44 : 18 }} />
            ))}
          </div>
        )}
      </div>
    </>
  );
});
