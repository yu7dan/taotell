// Shared helpers for the public API. The functions hold no data of their own:
// they read the same static read model the site reads (/data/<source>/...),
// so an API answer can always be checked against the published files.

export const RAO = 1e9;

export const METRICS = {
  moving_price: { label: "moving (EMA) price", unit: "TAO per alpha", horizons: [24] },
  tao_in_emission: { label: "TAO emission into the pool", unit: "TAO per block", horizons: [6, 24] },
  tao_reserve: { label: "pool TAO reserve", unit: "TAO", horizons: [24] },
  pool_price: { label: "pool (spot) price", unit: "TAO per alpha", horizons: [24] },
};

export function origin(req) {
  const host = req.headers["x-forwarded-host"] || req.headers.host;
  const proto = req.headers["x-forwarded-proto"] || "https";
  return `${proto}://${host}`;
}

export async function load(req, source, path) {
  const response = await fetch(`${origin(req)}/data/${source}/${path}`, { headers: { accept: "application/json" } });
  if (!response.ok) {
    const error = new Error(`${path} is not published (${response.status})`);
    error.status = response.status === 404 ? 404 : 502;
    throw error;
  }
  return response.json();
}

export function send(res, status, body) {
  res.statusCode = status;
  res.setHeader("content-type", "application/json; charset=utf-8");
  res.setHeader("access-control-allow-origin", "*");
  res.setHeader("cache-control", "public, max-age=0, s-maxage=30, stale-while-revalidate=120");
  res.end(JSON.stringify(body, null, 1));
}

export function fail(res, error) {
  send(res, error.status || 500, { ok: false, error: error.message });
}

export function bad(message) {
  const error = new Error(message);
  error.status = 400;
  return error;
}

export function sourceOf(query) {
  return query.source === "replay" ? "replay" : "live";
}

export function parseHorizon(value, metric) {
  const allowed = METRICS[metric].horizons;
  if (value === undefined || value === "") return allowed[allowed.length - 1];
  const hours = Number(String(value).replace(/h$/i, ""));
  if (!allowed.includes(hours)) throw bad(`horizon for ${metric} must be one of ${allowed.map((h) => `${h}h`).join(", ")}`);
  return hours;
}

/** P(value >= level) on a ladder: exact at a rung, linear between rungs, tails closed at +-5 scales. */
export function interpolate(rungs, key, base, scale, level) {
  const points = [[base * (1 - 5 * scale), 9950]];
  let ceiling = 9950;
  for (const rung of rungs) {
    const value = rung[key] ?? rung.reference_bp;
    ceiling = Math.min(ceiling, value);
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

export function latestEntry(detail, metric, horizonHours) {
  const entries = detail.history.filter((item) => item.metric === metric && item.horizon === horizonHours * 3600);
  return entries[entries.length - 1] || null;
}

/** One forecast, with everything needed to check it against the bundle. */
export async function forecast(req, { source, netuid, metric, horizon, level }) {
  if (!METRICS[metric]) throw bad(`metric must be one of ${Object.keys(METRICS).join(", ")}`);
  if (!Number.isInteger(netuid) || netuid <= 0) throw bad("netuid must be a positive integer");
  const hours = parseHorizon(horizon, metric);
  let detail;
  try {
    detail = await load(req, source, `subnets/${netuid}.json`);
  } catch (error) {
    if (error.status === 404) throw Object.assign(new Error(`subnet ${netuid} has not been in a round; rounds cover the 16 subnets with the most emission`), { status: 404 });
    throw error;
  }
  const entry = latestEntry(detail, metric, hours);
  if (!entry) throw Object.assign(new Error(`no ${metric} ${hours}h ladder for subnet ${netuid} in its latest round`), { status: 404 });
  const base = Number(entry.base_value);
  const scale = entry.scale_ppm / 1e6;
  const raw = level === undefined || level === null || level === "" ? base : Number(level) * RAO;
  if (!Number.isFinite(raw) || raw <= 0) throw bad("at_or_above must be a positive number in TAO (or TAO per block for emission)");
  const sealed = entry.rungs.some((rung) => rung.oracle_bp === null);
  const oracle = interpolate(entry.rungs, "oracle_bp", base, scale, raw);
  const reference = interpolate(entry.rungs, "reference_bp", base, scale, raw);
  const exact = entry.rungs.find((rung) => Number(rung.threshold) === Math.round(raw));
  const index = String(entry.round).padStart(5, "0");
  return {
    ok: true,
    question: `Will the ${METRICS[metric].label} of subnet ${netuid} be at or above ${raw / RAO} ${METRICS[metric].unit} at ${entry.resolves_at}?`,
    probability: Math.round(oracle) / 10000,
    reference: Math.round(reference) / 10000,
    sealed,
    note: sealed
      ? "The round's sheets are still timelocked; probability is the public reference."
      : exact
        ? "Exact: the level is one of the round's five thresholds."
        : "Interpolated linearly between the round's thresholds.",
    netuid,
    metric,
    unit: METRICS[metric].unit,
    horizon_hours: hours,
    at_or_above: raw / RAO,
    value_at_open: base / RAO,
    volatility_scale: scale,
    round: entry.round,
    opens_at: entry.opens_at,
    resolves_at: entry.resolves_at,
    source,
    ladder: entry.rungs.map((rung) => ({
      at_or_above: Number(rung.threshold) / RAO,
      probability: rung.oracle_bp === null ? null : rung.oracle_bp / 10000,
      reference: rung.reference_bp / 10000,
      outcome: rung.outcome,
    })),
    verify: {
      round_file: `${origin(req)}/data/${source}/rounds/${index}.json`,
      bundle: source === "live" ? `${origin(req)}/data/live/bundle/rounds/${index}/` : null,
      how: `${origin(req)}/app/verify`,
    },
  };
}

/** Actionable dTAO risk & flow signals derived from the latest revealed round. */
export async function signals(req, { source, limit = 5 }) {
  const summary = await load(req, source, "summary.json");
  const readable = (summary.rounds || []).filter((r) => r.phase === "revealed" || r.phase === "resolved");
  const latestRow = readable[readable.length - 1];
  if (!latestRow) {
    return { ok: true, source, round: null, deregistration_watch: [], emission_shifts: [], reserve_flows: [] };
  }
  const index = String(latestRow.index).padStart(5, "0");
  const round = await load(req, source, `rounds/${index}.json`);
  const pickRung = (ladder, code, fallbackIdx) => ladder.rungs.find((r) => r.rung === code) || ladder.rungs[fallbackIdx];
  const prob = (rung) => (rung.oracle_bp ?? rung.reference_bp) / 10000;
  const ref = (rung) => rung.reference_bp / 10000;

  const deregistration = [];
  const emission = [];
  const reserve = [];
  for (const ladder of round.ladders || []) {
    const z00 = pickRung(ladder, "z00", 2);
    const m08 = pickRung(ladder, "m08", 1);
    const m25 = pickRung(ladder, "m25", 0);
    if (!z00) continue;
    const pOpen = prob(z00);
    const rOpen = ref(z00);
    const deltaPts = Math.round((pOpen - rOpen) * 1000) / 10;
    const baseItem = {
      netuid: ladder.netuid,
      metric: ladder.metric,
      horizon_hours: Math.round(ladder.horizon / 3600),
      value_at_open: Number(ladder.base_value) / RAO,
      volatility_scale: ladder.scale_ppm / 1e6,
      p_at_or_above_open: Math.round(pOpen * 10000) / 10000,
      reference_p: Math.round(rOpen * 10000) / 10000,
      delta_pts: deltaPts,
      resolves_at: ladder.resolves_at,
    };
    if (ladder.metric === "moving_price") {
      const pBelowOpen = Math.round((1 - pOpen) * 10000) / 10000;
      const pBelowM08 = m08 ? Math.round((1 - prob(m08)) * 10000) / 10000 : null;
      const pBelowM25 = m25 ? Math.round((1 - prob(m25)) * 10000) / 10000 : null;
      deregistration.push({ ...baseItem, p_below_open: pBelowOpen, p_drop_08sigma: pBelowM08, p_drop_25sigma: pBelowM25 });
    } else if (ladder.metric === "tao_in_emission") {
      emission.push({ ...baseItem, direction: deltaPts >= 0 ? "rising" : "falling" });
    } else if (ladder.metric === "tao_reserve") {
      reserve.push({ ...baseItem, direction: deltaPts >= 0 ? "inflow" : "outflow" });
    }
  }
  deregistration.sort((a, b) => (b.p_drop_08sigma ?? 0) - (a.p_drop_08sigma ?? 0) || b.p_below_open - a.p_below_open);
  emission.sort((a, b) => Math.abs(b.delta_pts) - Math.abs(a.delta_pts));
  reserve.sort((a, b) => Math.abs(b.delta_pts) - Math.abs(a.delta_pts));
  const cap = Math.max(1, Math.min(16, Number(limit) || 5));
  return {
    ok: true,
    source,
    round: round.index,
    opens_at: round.opens_at,
    closes_at: round.closes_at,
    oracle_active: Boolean(round.oracle_active ?? true),
    deregistration_watch: deregistration.slice(0, cap),
    emission_shifts: emission.slice(0, cap),
    reserve_flows: reserve.slice(0, cap),
    verify: { round_file: `${origin(req)}/data/${source}/rounds/${index}.json`, how: `${origin(req)}/app/verify` },
  };
}
