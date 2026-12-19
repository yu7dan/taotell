import { memo, useRef } from "react";

import type { Summary } from "../../lib/data";
import { FAMILY, thousands } from "../../lib/format";
import { clamp, tip, useInView } from "../../ui/feedback";
import { delay, SecHead, spotIsHard } from "./shared";

/* 04 · Track record. Always the mainnet replay: it is the only place where
   enough questions have resolved to say anything about calibration. */

type Bin = Summary["calibration"][number] & { mean_forecast_bp: number; observed_bp: number };

const pct1 = (bp: number) => `${(bp / 100).toFixed(1)}%`;
const GRID = "rgba(255,255,255,.06)";

const Calibration = memo(function Calibration({ bins }: { bins: Summary["calibration"] }) {
  const S = 430;
  const P = 40;
  const x = (bp: number) => P + (bp / 10000) * (S - P - 12);
  const y = (bp: number) => S - P - (bp / 10000) * (S - P - 12);
  const points = bins.filter((bin): bin is Bin => bin.n > 0 && bin.mean_forecast_bp !== null && bin.observed_bp !== null);
  const most = Math.max(1, ...points.map((bin) => bin.n));
  return (
    <svg viewBox={`0 0 ${S} ${S}`} style={{ width: "100%", maxWidth: 480, margin: "0 auto" }} role="img" aria-label="Calibration: forecast probability against observed frequency">
      {[0, 2500, 5000, 7500, 10000].map((g) => (
        <g key={g}>
          <line x1={x(g)} x2={x(g)} y1={y(0)} y2={y(10000)} stroke={GRID} />
          <line x1={x(0)} x2={x(10000)} y1={y(g)} y2={y(g)} stroke={GRID} />
          <text x={x(g)} y={S - P + 18} textAnchor="middle" fontSize="10" fill="#535c69">
            {g / 100}
          </text>
          <text x={P - 9} y={y(g) + 3.5} textAnchor="end" fontSize="10" fill="#535c69">
            {g / 100}
          </text>
        </g>
      ))}
      <line x1={x(0)} y1={y(0)} x2={x(10000)} y2={y(10000)} stroke="#7b8696" strokeDasharray="4 5" />
      <text x={x(8300)} y={y(9000)} fontSize="10" fill="#7e8895" textAnchor="end">
        perfect
      </text>
      {points.length > 1 && <path d={points.map((bin, index) => `${index ? "L" : "M"}${x(bin.mean_forecast_bp)} ${y(bin.observed_bp)}`).join(" ")} fill="none" stroke="#338ced" strokeWidth="2" />}
      {points.map((bin) => (
        <circle
          key={bin.from_bp}
          cx={x(bin.mean_forecast_bp)}
          cy={y(bin.observed_bp)}
          r={4 + 6 * Math.sqrt(bin.n / most)}
          fill="#338ced"
          fillOpacity=".9"
          stroke="#0a0d12"
          strokeWidth="2"
          data-tip={tip(`Forecasts between ${bin.from_bp / 100}% and ${bin.to_bp / 100}%`, [
            ["said, on average", pct1(bin.mean_forecast_bp)],
            ["happened", pct1(bin.observed_bp)],
            ["questions", thousands(bin.n)],
          ])}
        />
      ))}
      <text x={(x(0) + x(10000)) / 2} y={S - 4} textAnchor="middle" fontSize="10.5" fill="#7e8895">
        the oracle said (%)
      </text>
      <text transform={`translate(11 ${(y(0) + y(10000)) / 2}) rotate(-90)`} textAnchor="middle" fontSize="10.5" fill="#7e8895">
        it happened (%)
      </text>
    </svg>
  );
});

function Families({ families }: { families: Summary["families"] }) {
  const root = useRef<HTMLDivElement>(null);
  const seen = useInView(root, 0.4);
  const rows = families
    .filter((row) => row.oracle_brier !== null && row.reference_brier)
    .map((row) => ({ key: row.family, skill: (1 - (row.oracle_brier as number) / (row.reference_brier as number)) * 100, questions: row.questions }))
    .sort((a, b) => b.skill - a.skill);
  const full = Math.max(20, ...rows.map((row) => Math.ceil(row.skill)));
  return (
    <div ref={root}>
      {rows.map((row) => {
        const name = FAMILY[row.key]?.short ?? row.key;
        return (
          <div className="fam" key={row.key} data-tip={tip(name, [], `${thousands(row.questions)} questions resolved`)}>
            <span>{name}</span>
            <span className="tr">
              <i style={{ width: seen ? `${clamp((row.skill / full) * 100, 1, 100)}%` : undefined }} />
            </span>
            <span className="v num">{row.skill.toFixed(1)}%</span>
          </div>
        );
      })}
      {rows.length === 0 && <p className="small faint">No family has resolved questions yet.</p>}
    </div>
  );
}

const History = memo(function History({ history, target }: { history: Summary["history"]; target: number }) {
  const W = 540;
  const H = 130;
  const top = Math.max(target * 1.2, ...history.map((epoch) => epoch.skill_bp));
  const hx = (index: number) => 30 + (history.length > 1 ? index / (history.length - 1) : 0) * (W - 36);
  const hy = (bp: number) => 8 + (1 - bp / top) * (H - 30);
  if (history.length === 0) return <p className="small faint">No epoch has been scored yet.</p>;
  const line = history.map((epoch, index) => `${index ? "L" : "M"}${hx(index).toFixed(1)} ${hy(epoch.skill_bp).toFixed(1)}`).join(" ");
  const last = history.length - 1;
  const allBurned = history[0].burn_bp === 10000 && history[0].skill_bp === 0;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Share of the reference's error removed by the oracle at each epoch">
      <defs>
        <linearGradient id="land-hist" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#338ced" stopOpacity=".28" />
          <stop offset="1" stopColor="#338ced" stopOpacity="0" />
        </linearGradient>
      </defs>
      {[0, target / 2, target].map((g) => (
        <g key={g}>
          <line x1="30" x2={W - 6} y1={hy(g)} y2={hy(g)} stroke={g === target ? "#7b8696" : "rgba(255,255,255,.07)"} strokeDasharray={g === target ? "4 5" : undefined} />
          <text x="22" y={hy(g) + 3.5} textAnchor="end" fontSize="10" fill="#535c69">
            {g / 100}
          </text>
        </g>
      ))}
      <path d={`${line} L${hx(last)} ${hy(0)} L${hx(0)} ${hy(0)} Z`} fill="url(#land-hist)" />
      <path d={line} fill="none" stroke="#338ced" strokeWidth="2" strokeLinejoin="round" />
      <circle cx={hx(last)} cy={hy(history[last].skill_bp)} r="4.5" fill="#338ced" stroke="#0a0d12" strokeWidth="2" />
      {allBurned && (
        <text x="36" y={hy(0) - 8} fontSize="10" fill="#7e8895">
          gate not passed: all burned
        </text>
      )}
      <text x="30" y={H - 2} fontSize="10" fill="#535c69">
        {history[0].batch.slice(5, 10)}
      </text>
      <text x={W - 6} y={H - 2} textAnchor="end" fontSize="10" fill="#535c69">
        {history[last].batch.slice(5, 10)}
      </text>
      {history.map((epoch, index) => (
        <rect
          key={epoch.batch}
          className="h"
          x={hx(index) - 3.2}
          y="0"
          width="6.4"
          height={H - 18}
          fill="transparent"
          data-tip={tip(`Epoch ${epoch.batch.slice(0, 16).replace("T", " ")} UTC`, [
            ["error removed", `${(epoch.skill_bp / 100).toFixed(2)}%`],
            ["burned", `${(epoch.burn_bp / 100).toFixed(1)}%`],
          ])}
        />
      ))}
    </svg>
  );
});

export const TrackRecord = memo(function TrackRecord({ replay, days }: { replay: Summary | null; days: number | null }) {
  const target = replay ? replay.scoring.full_payout_skill_bp : null;
  const epoch = replay?.epoch ?? null;
  return (
    <section className="sec" id="record">
      <div className="wrap">
        <SecHead
          index="04"
          label="Track record"
          title={
            <>
              When it says 70%,
              <br />
              <span className="tone">
                it happens <em>70%</em> of the time.
              </span>
            </>
          }
        >
          {days !== null ? `${days} days` : "Weeks"} of mainnet state, replayed through the engine that runs on testnet. Every forecast was made before its outcome existed in the replay.
        </SecHead>
        <div className="record">
          <div className="panel rv">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginBottom: 6 }}>
              <span className="micro">Calibration</span>
              <span className="mono small faint">{replay ? `${thousands(replay.status.resolved)} resolved questions` : ""}</span>
            </div>
            <div>{replay ? <Calibration bins={replay.calibration} /> : <div className="skel land-skel-calib" aria-hidden="true" />}</div>
            <p className="small dim" style={{ marginTop: 10 }}>
              Each dot is a tenth of the probability range. Its size is the number of questions that fell in it. On the dashed line, a forecast of p% comes true p% of the time.
            </p>
          </div>
          <div className="panel rv" style={delay(100)}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginBottom: 10 }}>
              <span className="micro">Error removed vs the public reference</span>
              <span className="mono small faint">Brier score</span>
            </div>
            {replay ? <Families families={replay.families} /> : <div className="skel land-skel-fams" aria-hidden="true" />}
            <p className="small dim" style={{ marginTop: 14 }}>
              {spotIsHard(replay) ? "Spot price is close to a coin flip, and the oracle says so. We publish that row too." : "Every family is published, including the one the oracle improves least."}
            </p>
            <div className="hist">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginBottom: 8 }}>
                <span className="micro">Error removed, epoch by epoch</span>
                <span className="mono small faint">{target !== null ? `target ${target / 100}%` : ""}</span>
              </div>
              <div>{replay && target !== null ? <History history={replay.history} target={target} /> : <div className="skel land-skel-hist" aria-hidden="true" />}</div>
            </div>
            <div className="statline">
              <div>
                <b>{replay ? thousands(replay.status.rounds) : "–"}</b>
                <span>rounds replayed</span>
              </div>
              <div>
                <b>{epoch ? `${(epoch.skill_bp / 100).toFixed(2)}%` : "–"}</b>
                <span>of the reference’s error removed</span>
              </div>
              <div>
                <b>{epoch ? `${(epoch.burn_bp / 100).toFixed(1)}%` : "–"}</b>
                <span>of emission burned, not paid</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
});
