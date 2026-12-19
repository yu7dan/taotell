import { useEffect, useRef, useState } from "react";

import { useTip } from "../lib/app";
import type { EpochPoint, FamilyRow, Ladder, Summary } from "../lib/data";
import { bins, brier, familyLabel, landedBin, metricValue, pct, signedPct, utc } from "../lib/format";

/* Every chart here is hand-drawn SVG against the roles in styles.css.
   Blue is the oracle, grey is the public reference, ink marks what happened.
   Each has a hover layer and a text equivalent next to it (the tables). */

/** Width of a container in CSS pixels, so a chart is drawn at its real size
 * (text stays 11px instead of scaling with a viewBox). */
function useWidth<T extends HTMLElement>(fallback: number): [React.RefObject<T | null>, number] {
  const ref = useRef<T | null>(null);
  const [width, setWidth] = useState(fallback);
  useEffect(() => {
    const node = ref.current;
    if (!node) return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(240, Math.floor(entry.contentRect.width))));
    observer.observe(node);
    return () => observer.disconnect();
  }, []);
  return [ref, width];
}

const BIN_LABELS = ["far below", "below", "just below", "just above", "above", "far above"];

/** The implied distribution of one ladder: six intervals, one bar each. */
export function Distribution({ ladder, width = 168, height = 46 }: { ladder: Ladder; width?: number; height?: number }) {
  const tip = useTip();
  const reference = bins(ladder.rungs.map((rung) => rung.reference_bp));
  const published = ladder.rungs.every((rung) => rung.oracle_bp !== null);
  const oracle = published ? bins(ladder.rungs.map((rung) => rung.oracle_bp as number)) : reference;
  const landed = landedBin(ladder.rungs.map((rung) => rung.outcome));
  const gap = 2;
  const floor = height - 8;
  const barWidth = (width - gap * 5) / 6;
  const ceiling = Math.max(4000, ...oracle, ...reference);
  const scale = (bp: number) => Math.max(1.5, (bp / ceiling) * (floor - 3));
  const edges = ladder.rungs.map((rung) => metricValue(ladder.metric, rung.threshold));
  const range = (index: number) =>
    index === 0 ? `below ${edges[0]}` : index === 5 ? `at or above ${edges[4]}` : `${edges[index - 1]} to ${edges[index]}`;

  return (
    <svg
      className="viz"
      width={width}
      height={height}
      viewBox={`0 0 ${width} ${height}`}
      role="img"
      aria-label={`Forecast distribution for subnet ${ladder.netuid}: ${BIN_LABELS.map((label, index) => `${label} ${pct(oracle[index])}`).join(", ")}`}
      onMouseLeave={tip.hide}
    >
      <line className="axis" x1={0} x2={width} y1={floor + 0.5} y2={floor + 0.5} />
      {/* "now": the open-anchor value sits between the third and fourth interval */}
      <line className="axis" x1={width / 2} x2={width / 2} y1={floor} y2={floor + 5} style={{ stroke: "var(--ink-3)" }} />
      {oracle.map((bp, index) => {
        const x = index * (barWidth + gap);
        const h = scale(bp);
        const ref = scale(reference[index]);
        return (
          <g key={index}>
            <path
              className={published ? "oracle" : "ref"}
              d={`M${x},${floor} v${-(h - 3)} q0,-3 3,-3 h${barWidth - 6} q3,0 3,3 v${h - 3} z`}
              opacity={landed === null || landed === index ? 1 : 0.45}
            />
            {published && (
              <rect x={x + barWidth / 2 - 5} y={floor - ref - 1} width={10} height={2} rx={1} fill="var(--ink)" opacity={0.7} />
            )}
            {landed === index && <circle className="landed" cx={x + barWidth / 2} cy={floor + 5} r={2.5} />}
            <rect
              x={x - gap / 2}
              y={0}
              width={barWidth + gap}
              height={height}
              fill="transparent"
              onMouseMove={(event) =>
                tip.show(
                  event,
                  <>
                    <b>{range(index)}</b>
                    <br />
                    {published ? (
                      <>
                        oracle {pct(bp)} <span className="faint">· reference {pct(reference[index])}</span>
                      </>
                    ) : (
                      <>reference {pct(reference[index])} <span className="faint">· sheets still sealed</span></>
                    )}
                    {landed === index && (
                      <>
                        <br />
                        landed here
                      </>
                    )}
                  </>,
                )
              }
            />
          </g>
        );
      })}
    </svg>
  );
}

/** Reference vs oracle Brier per family: a dumbbell, lower is better. */
export function FamilySkill({ families }: { families: FamilyRow[] }) {
  const tip = useTip();
  const rows = families.filter((row) => row.reference_brier !== null && row.oracle_brier !== null);
  if (!rows.length) return null;
  const values = rows.flatMap((row) => [row.reference_brier as number, row.oracle_brier as number]);
  const low = Math.min(...values) - 0.004;
  const high = Math.max(...values) + 0.004;
  const [ref, width] = useWidth<HTMLDivElement>(560);
  const labelWidth = 150;
  const valueWidth = 70;
  const rowHeight = 34;
  const plot = width - labelWidth - valueWidth;
  const x = (value: number) => labelWidth + ((value - low) / (high - low)) * plot;
  const ticks = [low + 0.004, (low + high) / 2, high - 0.004];
  const height = rows.length * rowHeight + 26;
  return (
    <div ref={ref}>
    <svg className="viz" width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Brier score by question family, reference and oracle" onMouseLeave={tip.hide}>
      {ticks.map((tick) => (
        <g key={tick}>
          <line className="axis" x1={x(tick)} x2={x(tick)} y1={0} y2={height - 22} />
          <text x={x(tick)} y={height - 6} textAnchor="middle">
            {tick.toFixed(3)}
          </text>
        </g>
      ))}
      {rows.map((row, index) => {
        const y = index * rowHeight + rowHeight / 2;
        const reference = row.reference_brier as number;
        const oracle = row.oracle_brier as number;
        const change = oracle / reference - 1;
        return (
          <g key={row.family}>
            <text x={0} y={y + 4} style={{ fill: "var(--ink)", fontSize: 12.5 }}>
              {familyLabel(row.metric, row.horizon)}
            </text>
            <line x1={x(oracle)} x2={x(reference)} y1={y} y2={y} stroke="var(--rule-strong)" strokeWidth={2} />
            <circle cx={x(reference)} cy={y} r={5} className="ref" stroke="var(--surface)" strokeWidth={2} />
            <circle cx={x(oracle)} cy={y} r={5} className="oracle" stroke="var(--surface)" strokeWidth={2} />
            <text x={width} y={y + 4} textAnchor="end" style={{ fill: "var(--ink)", fontSize: 12.5 }} className="num">
              {signedPct(change)}
            </text>
            <rect
              x={0}
              y={index * rowHeight}
              width={width}
              height={rowHeight}
              fill="transparent"
              onMouseMove={(event) =>
                tip.show(
                  event,
                  <>
                    <b>{familyLabel(row.metric, row.horizon)}</b>
                    <br />
                    oracle {brier(oracle)} <span className="faint">· reference {brier(reference)}</span>
                    <br />
                    <span className="faint">{row.questions.toLocaleString()} resolved questions</span>
                  </>,
                )
              }
            />
          </g>
        );
      })}
    </svg>
    </div>
  );
}

/** Published probability vs what happened, in ten bins. */
export function Calibration({ calibration }: { calibration: Summary["calibration"] }) {
  const tip = useTip();
  const points = calibration.filter((bucket) => bucket.n > 0 && bucket.mean_forecast_bp !== null);
  const size = 280;
  const pad = 38;
  const plot = size - pad - 24;
  const x = (bp: number) => pad + (bp / 10000) * plot;
  const y = (bp: number) => 12 + plot - (bp / 10000) * plot;
  const most = Math.max(1, ...points.map((bucket) => bucket.n));
  return (
    <svg className="viz" width={size} height={size} viewBox={`0 0 ${size} ${size}`} style={{ maxWidth: "100%" }} role="img" aria-label="Calibration of published forecasts" onMouseLeave={tip.hide}>
      {[0, 2500, 5000, 7500, 10000].map((tick) => (
        <g key={tick}>
          <line className="axis" x1={x(tick)} x2={x(tick)} y1={y(0)} y2={y(10000)} />
          <line className="axis" x1={x(0)} x2={x(10000)} y1={y(tick)} y2={y(tick)} />
          <text x={x(tick)} y={size - 8} textAnchor="middle">
            {tick / 100}%
          </text>
          <text x={pad - 8} y={y(tick) + 4} textAnchor="end">
            {tick / 100}%
          </text>
        </g>
      ))}
      <line x1={x(0)} y1={y(0)} x2={x(10000)} y2={y(10000)} stroke="var(--rule-strong)" strokeWidth={1} />
      {points.map((bucket) => {
        const cx = x(bucket.mean_forecast_bp as number);
        const cy = y(bucket.observed_bp as number);
        return (
          <g key={bucket.from_bp}>
            <circle
              cx={cx}
              cy={cy}
              r={4 + 5 * Math.sqrt(bucket.n / most)}
              className="oracle"
              stroke="var(--surface)"
              strokeWidth={2}
              opacity={0.9}
            />
            <circle
              cx={cx}
              cy={cy}
              r={14}
              fill="transparent"
              onMouseMove={(event) =>
                tip.show(
                  event,
                  <>
                    <b>
                      Forecast {pct(bucket.mean_forecast_bp, 1)} → happened {pct(bucket.observed_bp, 1)}
                    </b>
                    <br />
                    <span className="faint">{bucket.n.toLocaleString()} questions in this bin</span>
                  </>,
                )
              }
            />
          </g>
        );
      })}
    </svg>
  );
}

/** Oracle skill over the reference, one point per scored batch. */
export function SkillHistory({ history, fullPayoutBp }: { history: EpochPoint[]; fullPayoutBp: number }) {
  const tip = useTip();
  const [ref, width] = useWidth<HTMLDivElement>(640);
  if (history.length < 2) return null;
  const height = 200;
  const pad = { left: 38, right: 12, top: 12, bottom: 24 };
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;
  const top = Math.max(fullPayoutBp * 1.2, ...history.map((point) => point.skill_bp)) || 1;
  const x = (index: number) => pad.left + (index / (history.length - 1)) * plotW;
  const y = (bp: number) => pad.top + plotH - (bp / top) * plotH;
  const path = history.map((point, index) => `${index ? "L" : "M"}${x(index).toFixed(1)},${y(point.skill_bp).toFixed(1)}`).join(" ");
  const ticks = [0, Math.round(top / 2 / 100) * 100, Math.round(top / 100) * 100].filter((value, index, all) => all.indexOf(value) === index);
  const last = history[history.length - 1];
  return (
    <div ref={ref}>
    <svg
      className="viz"
      width={width}
      height={height}
      viewBox={`0 0 ${width} ${height}`}
      role="img"
      aria-label="Oracle skill over the reference by scoring epoch"
      onMouseLeave={tip.hide}
      onMouseMove={(event) => {
        const box = event.currentTarget.getBoundingClientRect();
        const ratio = event.clientX - box.left;
        const index = Math.max(0, Math.min(history.length - 1, Math.round(((ratio - pad.left) / plotW) * (history.length - 1))));
        const point = history[index];
        tip.show(
          event,
          <>
            <b>{utc(point.batch)}</b>
            <br />
            oracle removes {pct(point.skill_bp, 2)} of the reference error
            <br />
            <span className="faint">
              {pct(10000 - point.burn_bp)} paid to {Object.keys(point.weights_bp).length} miners · {pct(point.burn_bp)} burned
            </span>
          </>,
        );
      }}
    >
      {ticks.map((tick) => (
        <g key={tick}>
          <line className="axis" x1={pad.left} x2={width - pad.right} y1={y(tick)} y2={y(tick)} />
          <text x={pad.left - 6} y={y(tick) + 4} textAnchor="end">
            {tick / 100}%
          </text>
        </g>
      ))}
      <line x1={pad.left} x2={width - pad.right} y1={y(fullPayoutBp)} y2={y(fullPayoutBp)} stroke="var(--ink-3)" strokeWidth={1} />
      <text x={width - pad.right} y={y(fullPayoutBp) - 5} textAnchor="end">
        full payout at {fullPayoutBp / 100}%
      </text>
      <path className="oracle-line" d={path} strokeLinejoin="round" />
      <circle cx={x(history.length - 1)} cy={y(last.skill_bp)} r={4} className="oracle" stroke="var(--surface)" strokeWidth={2} />
      <text x={pad.left} y={height - 6}>
        {utc(history[0].batch)}
      </text>
      <text x={width - pad.right} y={height - 6} textAnchor="end">
        {utc(last.batch)}
      </text>
    </svg>
    </div>
  );
}
