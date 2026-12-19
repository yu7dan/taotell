import { useEffect, useMemo, useState } from "react";

import { Distribution } from "../components/charts";
import { Code, Loading } from "../components/shell";
import { Link, useApp, useTip } from "../lib/app";
import { dataUrl, useJson, type Ladder, type Metric, type Summary } from "../lib/data";
import { METRIC_BLURB, METRIC_LABEL, brier, familyLabel, metricValue, pct, signedPct, utc } from "../lib/format";

export const FAMILIES: [Metric, number][] = [
  ["moving_price", 86400],
  ["tao_in_emission", 21600],
  ["tao_in_emission", 86400],
  ["tao_reserve", 86400],
  ["pool_price", 86400],
];

interface FamilyNow {
  base_value: string;
  scale_ppm: number;
  oracle_bp: number | null;
  reference_bp: number;
}

interface SubnetRow {
  netuid: number;
  round: number;
  families: Record<string, FamilyNow>;
  rounds: number;
  resolved: number;
  oracle_brier: number | null;
  reference_brier: number | null;
}

interface HistoryEntry {
  round: number;
  opens_at: string;
  phase: string;
  metric: Metric;
  horizon: number;
  base_value: string;
  scale_ppm: number;
  resolves_at: string;
  rungs: { rung: string; threshold: string; reference_bp: number; oracle_bp: number | null; outcome: 0 | 1 | null }[];
}

interface SubnetDetail extends SubnetRow {
  history: HistoryEntry[];
}

function useSubnets(source: "live" | "replay") {
  return useJson<{ updated_at: string; subnets: SubnetRow[] }>(dataUrl(source, "subnets.json"), source === "live");
}

/* --- list ----------------------------------------------------------------- */

export function Subnets({ summary }: { summary: Summary }) {
  const { source, navigate } = useApp();
  const list = useSubnets(source);
  const latest = summary.rounds.length ? summary.rounds[summary.rounds.length - 1].index : null;
  const rows = (list.data?.subnets ?? []).sort((a, b) => Number(b.round === latest) - Number(a.round === latest) || a.netuid - b.netuid);
  return (
    <>
      <div className="page-head">
        <div>
          <h2>Subnets</h2>
          <p>
            The 16 subnets that receive the most emission are in every round. Each has a forecast for where its moving
            price, emission, pool depth and spot price will be, and a record of how those forecasts turned out.
          </p>
        </div>
      </div>
      {!list.data ? (
        <Loading lines={6} />
      ) : rows.length === 0 ? (
        <div className="card empty">
          <b>No round yet</b>The first round opens {utc(summary.status.next_round_opens_at)}.
        </div>
      ) : (
        <div className="card table-wrap">
          <table>
            <thead>
              <tr>
                <th>Subnet</th>
                {FAMILIES.map(([metric, horizon]) => (
                  <th key={`${metric}:${horizon}`} className="r">
                    {familyLabel(metric, horizon)}
                  </th>
                ))}
                <th className="r">Resolved</th>
                <th className="r">Oracle Brier</th>
                <th className="r">vs reference</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.netuid} className="row-link" onClick={() => navigate(`/app/subnet/${row.netuid}${window.location.search}`)}>
                  <td>
                    <Link to={`/app/subnet/${row.netuid}`}>
                      <b>SN{row.netuid}</b>
                    </Link>
                    {row.round !== latest && <span className="faint small"> · last in #{row.round}</span>}
                  </td>
                  {FAMILIES.map(([metric, horizon]) => {
                    const family = row.families[`${metric}:${horizon}`];
                    if (!family) return <td key={`${metric}:${horizon}`} className="r faint">–</td>;
                    const value = family.oracle_bp ?? family.reference_bp;
                    return (
                      <td key={`${metric}:${horizon}`} className="r">
                        <Up value={value} sealed={family.oracle_bp === null} />
                      </td>
                    );
                  })}
                  <td className="r num muted">{row.resolved.toLocaleString()}</td>
                  <td className="r num">{brier(row.oracle_brier)}</td>
                  <td className="r num">
                    {row.oracle_brier && row.reference_brier ? signedPct(row.oracle_brier / row.reference_brier - 1) : "–"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="small faint" style={{ marginTop: 10 }}>
        Each cell is the probability that the metric ends at or above its value at the open. Grey cells are the public
        reference: the round's sheets are still sealed.
      </p>
    </>
  );
}

function Up({ value, sealed }: { value: number; sealed: boolean }) {
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: 8, justifyContent: "flex-end" }}>
      <span className="meter" style={{ width: 44, height: 6 }}>
        <span style={{ width: `${value / 100}%`, background: sealed ? "var(--muted-mark)" : "var(--series-1)" }} />
      </span>
      <span className={`num ${sealed ? "muted" : ""}`} style={{ width: 34, fontWeight: sealed ? 400 : 600 }}>
        {pct(value)}
      </span>
    </span>
  );
}

/* --- one subnet ----------------------------------------------------------- */

function toLadder(netuid: number, entry: HistoryEntry): Ladder {
  return {
    netuid,
    metric: entry.metric,
    horizon: entry.horizon,
    base_value: entry.base_value,
    scale_ppm: entry.scale_ppm,
    resolves_at: entry.resolves_at,
    rungs: entry.rungs.map((rung) => ({
      id: `${entry.round}:${rung.rung}`,
      rung: rung.rung as Ladder["rungs"][number]["rung"],
      title: "",
      threshold: rung.threshold,
      reference_bp: rung.reference_bp,
      oracle_bp: rung.oracle_bp,
      answers: 0,
      outcome: rung.outcome,
      resolved: rung.outcome !== null,
    })),
  };
}

export function Subnet({ netuid }: { netuid: number }) {
  const { source } = useApp();
  const detail = useJson<SubnetDetail>(dataUrl(source, `subnets/${netuid}.json`), source === "live");
  const [family, setFamily] = useState(0);
  const [metric, horizon] = FAMILIES[family];
  const entries = useMemo(
    () => (detail.data?.history ?? []).filter((entry) => entry.metric === metric && entry.horizon === horizon),
    [detail.data, metric, horizon],
  );
  if (!detail.data) {
    return detail.error ? (
      <div className="card empty">
        <b>Subnet {netuid} has not been in a round</b>
        <Link to="/app/subnets">All subnets</Link>
      </div>
    ) : (
      <Loading lines={6} />
    );
  }
  const data = detail.data;
  const current = entries[entries.length - 1];
  const ladder = current ? toLadder(netuid, current) : null;
  const middle = current?.rungs.find((rung) => rung.rung === "z00") ?? current?.rungs[2];
  return (
    <>
      <div className="page-head">
        <div>
          <div className="small">
            <Link to="/app/subnets">Subnets</Link> <span className="faint">/</span>
          </div>
          <h2 style={{ marginTop: 4 }}>Subnet {netuid}</h2>
          <p>
            In {data.rounds} rounds · {data.resolved.toLocaleString()} resolved questions · oracle Brier{" "}
            <b className="num">{brier(data.oracle_brier)}</b> against a reference of{" "}
            <span className="num">{brier(data.reference_brier)}</span>
            {data.oracle_brier && data.reference_brier ? ` (${signedPct(data.oracle_brier / data.reference_brier - 1)})` : ""}.
          </p>
        </div>
        <Link to={`/app/ask?netuid=${netuid}`} className="btn btn-sm">
          Ask about SN{netuid} →
        </Link>
      </div>

      <div className="tabs" role="tablist" aria-label="Question family" style={{ marginBottom: 14 }}>
        {FAMILIES.map(([m, h], position) => (
          <button key={`${m}:${h}`} type="button" role="tab" className="tab" aria-selected={family === position} onClick={() => setFamily(position)}>
            {familyLabel(m, h)}
          </button>
        ))}
      </div>

      {!current || !ladder || !middle ? (
        <div className="card empty">
          <b>No {METRIC_LABEL[metric].toLowerCase()} questions for this subnet</b>
          The metric was undefined at the open, or there was too little history for a volatility scale.
        </div>
      ) : (
        <>
          <div className="grid" style={{ gridTemplateColumns: "minmax(0, 0.9fr) minmax(0, 1.1fr)" }}>
            <div className="card">
              <div className="card-head">
                <span className="eyebrow">
                  Round {current.round} · resolves {utc(current.resolves_at)}
                </span>
                <span className={`pill ${middle.oracle_bp === null ? "warn" : middle.outcome === null ? "brand" : ""}`}>
                  {middle.oracle_bp === null ? "sealed" : middle.outcome === null ? "open forecast" : "resolved"}
                </span>
              </div>
              <div className="card-pad">
                <div className="feature-num num">{pct(middle.oracle_bp ?? middle.reference_bp)}</div>
                <p className="muted" style={{ marginTop: 8 }}>
                  that the {METRIC_LABEL[metric].toLowerCase()} ends at or above{" "}
                  <span className="mono">{metricValue(metric, current.base_value)}</span>, its value at the open.
                </p>
                <p className="small faint" style={{ marginTop: 4 }}>
                  {middle.oracle_bp === null ? "This is the public reference; the sheets are still sealed." : `The public reference says ${pct(middle.reference_bp)}.`}
                </p>
                <div style={{ marginTop: 18 }}>
                  <Distribution ladder={ladder} width={360} height={110} />
                </div>
                <p className="small faint" style={{ marginTop: 8 }}>
                  {METRIC_BLURB[metric]}
                </p>
              </div>
            </div>
            <div className="card table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>At or above</th>
                    <th className="r">vs open</th>
                    <th className="r">Reference</th>
                    <th className="r">Oracle</th>
                    <th>Outcome</th>
                  </tr>
                </thead>
                <tbody>
                  {current.rungs.map((rung) => (
                    <tr key={rung.rung}>
                      <td className="num mono">{metricValue(metric, rung.threshold)}</td>
                      <td className="r num muted">{signedPct(Number(rung.threshold) / Number(current.base_value) - 1, 2)}</td>
                      <td className="r num muted">{pct(rung.reference_bp)}</td>
                      <td className="r num" style={{ fontWeight: 600 }}>
                        {rung.oracle_bp === null ? <span className="faint">sealed</span> : pct(rung.oracle_bp)}
                      </td>
                      <td>
                        {rung.outcome === null ? (
                          <span className="faint small">pending</span>
                        ) : rung.outcome === 1 ? (
                          <span className="pill good">✓ yes</span>
                        ) : (
                          <span className="pill">✕ no</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <div className="card-pad small faint" style={{ borderTop: "1px solid var(--line)" }}>
                Thresholds sit at −2.5, −0.8, 0, +0.8 and +2.5 times this subnet's own recent volatility for this metric
                ({(current.scale_ppm / 10000).toFixed(2)}% per {horizon / 3600} h).
              </div>
            </div>
          </div>

          <div className="card" style={{ marginTop: 16 }}>
            <div className="card-head">
              <span className="eyebrow">Forecast against outcome · {entries.length} rounds</span>
              <div className="legend">
                <span>
                  <i style={{ background: "var(--series-1)" }} />
                  oracle
                </span>
                <span>
                  <i style={{ background: "var(--muted-mark)" }} />
                  reference
                </span>
                <span>
                  <i style={{ background: "var(--ink)", borderRadius: "50%", width: 7, height: 7 }} />
                  what happened
                </span>
              </div>
            </div>
            <div className="card-pad">
              <History entries={entries} />
              <p className="small faint" style={{ marginTop: 8 }}>
                The line is the probability that the metric ends at or above its opening value. A dot at the top means
                it did, at the bottom that it did not.
              </p>
            </div>
          </div>
        </>
      )}
    </>
  );
}

function History({ entries }: { entries: HistoryEntry[] }) {
  const tip = useTip();
  const [node, setNode] = useState<HTMLDivElement | null>(null);
  const [width, setWidth] = useState(900);
  useEffect(() => {
    if (!node) return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(300, Math.floor(entry.contentRect.width))));
    observer.observe(node);
    return () => observer.disconnect();
  }, [node]);
  const points = entries.map((entry) => {
    const rung = entry.rungs.find((item) => item.rung === "z00") ?? entry.rungs[2];
    return { entry, oracle: rung.oracle_bp, reference: rung.reference_bp, outcome: rung.outcome };
  });
  if (points.length < 2) return <div ref={setNode} className="small faint">The chart starts with the second round.</div>;
  const height = 220;
  const pad = { left: 36, right: 10, top: 18, bottom: 26 };
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;
  const x = (index: number) => pad.left + (index / (points.length - 1)) * plotW;
  const y = (bp: number) => pad.top + plotH - (bp / 10000) * plotH;
  const line = (key: "oracle" | "reference") =>
    points
      .map((point, index) => ({ value: point[key], index }))
      .filter((item) => item.value !== null)
      .map((item, position) => `${position ? "L" : "M"}${x(item.index).toFixed(1)},${y(item.value as number).toFixed(1)}`)
      .join(" ");
  return (
    <div ref={setNode}>
      <svg
        className="viz"
        width={width}
        height={height}
        role="img"
        aria-label="Forecast history"
        onMouseLeave={tip.hide}
        onMouseMove={(event) => {
          const box = event.currentTarget.getBoundingClientRect();
          const index = Math.max(0, Math.min(points.length - 1, Math.round(((event.clientX - box.left - pad.left) / plotW) * (points.length - 1))));
          const point = points[index];
          tip.show(
            event,
            <>
              <b>
                Round {point.entry.round} · {utc(point.entry.opens_at)}
              </b>
              <br />
              oracle {point.oracle === null ? "sealed" : pct(point.oracle)} <span className="faint">· reference {pct(point.reference)}</span>
              <br />
              <span className="faint">{point.outcome === null ? "not resolved yet" : point.outcome === 1 ? "ended at or above the open" : "ended below the open"}</span>
            </>,
          );
        }}
      >
        {[0, 2500, 5000, 7500, 10000].map((tick) => (
          <g key={tick}>
            <line className="axis" x1={pad.left} x2={width - pad.right} y1={y(tick)} y2={y(tick)} />
            <text x={pad.left - 8} y={y(tick) + 3} textAnchor="end">
              {tick / 100}%
            </text>
          </g>
        ))}
        <path d={line("reference")} fill="none" stroke="var(--muted-mark)" strokeWidth={2} />
        <path className="oracle-line draw" d={line("oracle")} strokeLinejoin="round" />
        {points.map((point, index) =>
          point.outcome === null ? null : (
            <circle key={index} cx={x(index)} cy={point.outcome === 1 ? pad.top - 8 : height - pad.bottom + 9} r={2.6} className="landed" />
          ),
        )}
        <text x={pad.left} y={height - 4}>
          {utc(points[0].entry.opens_at)}
        </text>
        <text x={width - pad.right} y={height - 4} textAnchor="end">
          {utc(points[points.length - 1].entry.opens_at)}
        </text>
      </svg>
    </div>
  );
}

/* --- ask the oracle ------------------------------------------------------- */

/** P(value >= level) by linear interpolation between the ladder's rungs, with
 * the tails closed at +-5 volatility scales. */
export function interpolate(rungs: { threshold: string; bp: number }[], base: number, scale: number, level: number): number {
  const points: [number, number][] = [[base * (1 - 5 * scale), 9950]];
  let ceiling = 9950;
  for (const rung of rungs) {
    ceiling = Math.min(ceiling, rung.bp);
    points.push([Number(rung.threshold), ceiling]);
  }
  points.push([base * (1 + 5 * scale), Math.min(ceiling, 50)]);
  if (level <= points[0][0]) return points[0][1];
  for (let index = 1; index < points.length; index += 1) {
    const [x0, y0] = points[index - 1];
    const [x1, y1] = points[index];
    if (level <= x1) return x1 === x0 ? y1 : y0 + ((level - x0) / (x1 - x0)) * (y1 - y0);
  }
  return points[points.length - 1][1];
}

export function Ask({ summary }: { summary: Summary }) {
  const { source, location } = useApp();
  const list = useSubnets(source);
  const latest = summary.rounds.length ? summary.rounds[summary.rounds.length - 1].index : null;
  const current = (list.data?.subnets ?? []).filter((row) => row.round === latest).sort((a, b) => a.netuid - b.netuid);
  const wanted = Number(location.query.get("netuid"));
  const [netuid, setNetuid] = useState<number | null>(Number.isFinite(wanted) && wanted > 0 ? wanted : null);
  const [family, setFamily] = useState(0);
  const [offset, setOffset] = useState(0); // in volatility scales
  const chosen = netuid ?? current[0]?.netuid ?? null;
  const detail = useJson<SubnetDetail>(chosen === null ? null : dataUrl(source, `subnets/${chosen}.json`), false);
  const [metric, horizon] = FAMILIES[family];
  const entry = useMemo(() => {
    const entries = (detail.data?.history ?? []).filter((item) => item.metric === metric && item.horizon === horizon);
    return entries[entries.length - 1] ?? null;
  }, [detail.data, metric, horizon]);

  const base = entry ? Number(entry.base_value) : 0;
  const scale = entry ? entry.scale_ppm / 1e6 : 0;
  const level = base * (1 + offset * scale);
  const sealed = entry ? entry.rungs.some((rung) => rung.oracle_bp === null) : true;
  const oracle = entry ? interpolate(entry.rungs.map((rung) => ({ threshold: rung.threshold, bp: rung.oracle_bp ?? rung.reference_bp })), base, scale, level) : 0;
  const reference = entry ? interpolate(entry.rungs.map((rung) => ({ threshold: rung.threshold, bp: rung.reference_bp })), base, scale, level) : 0;
  const human = metric === "tao_in_emission" ? level / 1e9 : level / 1e9;
  const origin = typeof window === "undefined" ? "" : window.location.origin;
  const call = `${origin}/api/forecast?netuid=${chosen}&metric=${metric}&horizon=${horizon / 3600}h&at_or_above=${human.toPrecision(6)}`;

  return (
    <>
      <div className="page-head">
        <div>
          <h2>Ask the oracle</h2>
          <p>
            Pick a subnet, a metric and a level. The answer is read off the round's five-rung ladder, linearly between
            rungs, so it is exact at a rung and an interpolation between them.
          </p>
        </div>
      </div>
      {!list.data || chosen === null ? (
        <Loading lines={5} />
      ) : (
        <div className="grid" style={{ gridTemplateColumns: "minmax(0, 0.85fr) minmax(0, 1.15fr)", alignItems: "start" }}>
          <div className="card card-pad" style={{ display: "grid", gap: 18 }}>
            <label className="field">
              <span>Subnet</span>
              <select value={chosen} onChange={(event) => setNetuid(Number(event.target.value))}>
                {current.map((row) => (
                  <option key={row.netuid} value={row.netuid}>
                    Subnet {row.netuid}
                  </option>
                ))}
              </select>
            </label>
            <div className="field">
              <span className="small muted">Metric and horizon</span>
              <div className="tabs" style={{ marginTop: 6 }}>
                {FAMILIES.map(([m, h], position) => (
                  <button key={`${m}:${h}`} type="button" className="tab" aria-selected={family === position} onClick={() => setFamily(position)}>
                    {familyLabel(m, h)}
                  </button>
                ))}
              </div>
            </div>
            <label className="field">
              <span className="row">
                <span>Level</span>
                <b className="mono num">{entry ? metricValue(metric, level) : "–"}</b>
              </span>
              <input type="range" min={-4} max={4} step={0.05} value={offset} onChange={(event) => setOffset(Number(event.target.value))} />
              <span className="row faint">
                <span>−4 σ</span>
                <span>
                  {offset >= 0 ? "+" : "−"}
                  {Math.abs(offset * scale * 100).toFixed(2)}% from the open
                </span>
                <span>+4 σ</span>
              </span>
            </label>
            <p className="small faint">{METRIC_BLURB[metric]}</p>
          </div>

          <div style={{ display: "grid", gap: 16 }}>
            <div className="card">
              <div className="card-head">
                <span className="eyebrow">
                  {entry ? `Round ${entry.round} · resolves ${utc(entry.resolves_at)}` : "No ladder"}
                </span>
                <span className={`pill ${sealed ? "warn" : "brand"}`}>{sealed ? "reference · sealed" : "oracle"}</span>
              </div>
              {!entry ? (
                <div className="empty">
                  <b>No questions for this metric on this subnet</b>
                </div>
              ) : (
                <div className="card-pad">
                  <div style={{ display: "flex", alignItems: "flex-end", justifyContent: "space-between", gap: 16, flexWrap: "wrap" }}>
                    <div>
                      <div className="feature-num num">{pct(oracle, 1)}</div>
                      <p className="muted" style={{ marginTop: 8, maxWidth: "44ch" }}>
                        that the {METRIC_LABEL[metric].toLowerCase()} of subnet {chosen} is at or above{" "}
                        <span className="mono">{metricValue(metric, level)}</span> in {horizon / 3600} hours.
                      </p>
                    </div>
                    <dl className="kv" style={{ minWidth: 200 }}>
                      <dt>Public reference</dt>
                      <dd className="num">{pct(reference, 1)}</dd>
                      <dt>Oracle moved it</dt>
                      <dd className="num">{sealed ? "–" : signedPct((oracle - reference) / 10000, 1)}</dd>
                      <dt>At the open</dt>
                      <dd className="num mono">{metricValue(metric, base)}</dd>
                    </dl>
                  </div>
                  <Curve entry={entry} level={level} base={base} scale={scale} />
                </div>
              )}
            </div>
            <div className="card card-pad">
              <span className="eyebrow">The same question, as a call</span>
              <div style={{ marginTop: 10 }}>
                <Code text={`curl "${call}"`} />
              </div>
              <p className="small faint" style={{ marginTop: 10 }}>
                No key. The response carries the round, the anchors and the rungs it interpolated between, so the
                number can be checked against the bundle. <Link to="/developers">API and MCP →</Link>
              </p>
            </div>
          </div>
        </div>
      )}
    </>
  );
}

function Curve({ entry, level, base, scale }: { entry: HistoryEntry; level: number; base: number; scale: number }) {
  const width = 620;
  const height = 180;
  const pad = { left: 36, right: 12, top: 12, bottom: 24 };
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;
  const lo = base * (1 - 4 * scale);
  const hi = base * (1 + 4 * scale);
  const x = (value: number) => pad.left + ((value - lo) / (hi - lo)) * plotW;
  const y = (bp: number) => pad.top + plotH - (bp / 10000) * plotH;
  const sample = (key: "oracle" | "reference") => {
    const rungs = entry.rungs.map((rung) => ({ threshold: rung.threshold, bp: key === "oracle" ? (rung.oracle_bp ?? rung.reference_bp) : rung.reference_bp }));
    return Array.from({ length: 81 }, (_, index) => {
      const value = lo + ((hi - lo) * index) / 80;
      return `${index ? "L" : "M"}${x(value).toFixed(1)},${y(interpolate(rungs, base, scale, value)).toFixed(1)}`;
    }).join(" ");
  };
  const rungsOracle = entry.rungs.map((rung) => ({ threshold: rung.threshold, bp: rung.oracle_bp ?? rung.reference_bp }));
  const at = interpolate(rungsOracle, base, scale, level);
  return (
    <svg className="viz" viewBox={`0 0 ${width} ${height}`} width="100%" style={{ marginTop: 16 }} role="img" aria-label="Probability of ending at or above each level">
      {[0, 5000, 10000].map((tick) => (
        <g key={tick}>
          <line className="axis" x1={pad.left} x2={width - pad.right} y1={y(tick)} y2={y(tick)} />
          <text x={pad.left - 8} y={y(tick) + 3} textAnchor="end">
            {tick / 100}%
          </text>
        </g>
      ))}
      <line x1={x(base)} x2={x(base)} y1={pad.top} y2={height - pad.bottom} stroke="var(--line-2)" />
      <text x={x(base)} y={height - 6} textAnchor="middle">
        open
      </text>
      <path d={sample("reference")} fill="none" stroke="var(--muted-mark)" strokeWidth={2} />
      <path d={sample("oracle")} className="oracle-line" />
      {entry.rungs.map((rung) => (
        <circle key={rung.rung} cx={x(Number(rung.threshold))} cy={y(rung.oracle_bp ?? rung.reference_bp)} r={3.5} className="oracle" stroke="var(--panel)" strokeWidth={2} />
      ))}
      <line x1={x(level)} x2={x(level)} y1={pad.top} y2={height - pad.bottom} stroke="var(--brand)" strokeWidth={1.5} />
      <circle cx={x(level)} cy={y(at)} r={6} fill="var(--brand)" stroke="var(--panel)" strokeWidth={2} />
    </svg>
  );
}
