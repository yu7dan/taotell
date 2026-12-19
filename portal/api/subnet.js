// GET /api/subnet?netuid=64   every family's forecast for one subnet, and its record
// GET /api/subnet             the subnets in the latest round
import { METRICS, fail, load, send, sourceOf } from "./_lib.js";

export default async function handler(req, res) {
  try {
    const query = req.query || Object.fromEntries(new URL(req.url, "http://x").searchParams);
    const source = sourceOf(query);
    if (query.netuid === undefined) {
      const list = await load(req, source, "subnets.json");
      return send(res, 200, { ok: true, source, updated_at: list.updated_at, subnets: list.subnets.map(shape) });
    }
    const detail = await load(req, source, `subnets/${Number(query.netuid)}.json`);
    send(res, 200, { ok: true, source, ...shape(detail) });
  } catch (error) {
    fail(res, error);
  }
}

function shape(row) {
  const families = {};
  for (const [key, value] of Object.entries(row.families)) {
    const [metric, horizon] = key.split(":");
    families[`${metric}_${Number(horizon) / 3600}h`] = {
      metric,
      label: METRICS[metric].label,
      unit: METRICS[metric].unit,
      horizon_hours: Number(horizon) / 3600,
      value_at_open: Number(value.base_value) / 1e9,
      p_at_or_above_open: value.oracle_bp === null ? null : value.oracle_bp / 10000,
      reference: value.reference_bp / 10000,
      sealed: value.oracle_bp === null,
    };
  }
  return {
    netuid: row.netuid,
    round: row.round,
    rounds: row.rounds,
    resolved_questions: row.resolved,
    oracle_brier: row.oracle_brier,
    reference_brier: row.reference_brier,
    families,
  };
}
