import { memo, useMemo } from "react";

import { subnetsOf } from "../../ask/Ask";
import { Link } from "../../lib/app";
import type { RoundView } from "../../lib/data";
import { FAMILIES, RUNG_MULTIPLES } from "../../lib/format";
import { Icon } from "../../ui/icons";
import { delay, published } from "./shared";

/* Closing: the call to action over a field of ladder curves, one per ladder of the round the hero shows. */

const WIDTH = 1600;
const HEIGHT = 300;

function curvesOf(round: RoundView | null): string[] {
  if (!round) return [];
  const low = Math.min(...RUNG_MULTIPLES);
  const high = Math.max(...RUNG_MULTIPLES);
  const xs = RUNG_MULTIPLES.map((multiple) => ((multiple - low) / (high - low)) * WIDTH);
  const paths: string[] = [];
  for (const subnet of subnetsOf(round))
    for (const family of FAMILIES) {
      const ladder = subnet.ladders[family.key];
      if (!ladder || ladder.rungs.length !== xs.length) continue;
      const points = ladder.rungs.map((_, index) => [xs[index], 16 + (1 - published(ladder, index) / 10000) * (HEIGHT - 32)] as const);
      let d = `M${points[0][0]} ${points[0][1].toFixed(1)}`;
      for (let index = 0; index < points.length - 1; index += 1) {
        const [x0, y0] = points[index];
        const [x1, y1] = points[index + 1];
        const middle = (x0 + x1) / 2;
        d += ` C${middle} ${y0.toFixed(1)} ${middle} ${y1.toFixed(1)} ${x1} ${y1.toFixed(1)}`;
      }
      paths.push(d);
    }
  return paths;
}

export const Closing = memo(function Closing({ round }: { round: RoundView | null }) {
  const curves = useMemo(() => curvesOf(round), [round]);
  return (
    <section className="closing">
      <div className="wrap">
        <h2 className="display rv">
          Ask it <em>something</em>.
        </h2>
        <p className="lead rv" style={delay(70)}>
          Pick a subnet. Pick a level. See what the best forecasters on the network think happens by this time tomorrow.
        </p>
        <div className="closing-cta rv" style={delay(140)}>
          <Link className="btn btn-lg btn-primary" to="/app/ask">
            Launch the app <Icon name="arrow" />
          </Link>
          <Link className="btn btn-lg" to="/docs/quickstart-mine">
            Run a miner
          </Link>
        </div>
      </div>
      <div className="field-art">
        <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} preserveAspectRatio="none" aria-hidden="true">
          {curves.map((d, index) => (
            <path
              key={index}
              d={d}
              fill="none"
              stroke={index % 9 === 0 ? "rgba(143,193,255,.75)" : "rgba(79,157,255,.2)"}
              strokeWidth={index % 9 === 0 ? 1.4 : 1}
              vectorEffect="non-scaling-stroke"
            />
          ))}
        </svg>
      </div>
      <p className="closing-cap">{curves.length > 0 ? `${curves.length} real ladders from the latest round, one line each` : " "}</p>
    </section>
  );
});
