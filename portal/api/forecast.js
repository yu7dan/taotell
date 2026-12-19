// GET /api/forecast?netuid=64&metric=moving_price&horizon=24h&at_or_above=0.0535
import { fail, forecast, send, sourceOf } from "./_lib.js";

export default async function handler(req, res) {
  try {
    const query = req.query || Object.fromEntries(new URL(req.url, "http://x").searchParams);
    const body = await forecast(req, {
      source: sourceOf(query),
      netuid: Number(query.netuid),
      metric: String(query.metric || "moving_price"),
      horizon: query.horizon,
      level: query.at_or_above,
    });
    send(res, 200, body);
  } catch (error) {
    fail(res, error);
  }
}
