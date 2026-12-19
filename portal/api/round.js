// GET /api/round            the latest round: phase, times, counts, where to read it
// GET /api/round?index=3    a given round
import { fail, load, origin, send, sourceOf } from "./_lib.js";

export default async function handler(req, res) {
  try {
    const query = req.query || Object.fromEntries(new URL(req.url, "http://x").searchParams);
    const source = sourceOf(query);
    const summary = await load(req, source, "summary.json");
    const rows = summary.rounds;
    const wanted = query.index === undefined ? rows[rows.length - 1] : rows.find((row) => row.index === Number(query.index));
    if (!wanted) return send(res, 404, { ok: false, error: rows.length ? "no such round" : "no round has opened yet", next_round_opens_at: summary.status.next_round_opens_at });
    const index = String(wanted.index).padStart(5, "0");
    send(res, 200, {
      ok: true,
      ...wanted,
      open_round: summary.status.open_round,
      next_round_opens_at: summary.status.next_round_opens_at,
      schedule: summary.schedule,
      questions_file: source === "live" ? `${origin(req)}/data/live/bundle/rounds/${index}/round.json` : null,
      read_model: `${origin(req)}/data/${source}/rounds/${index}.json`,
      source,
    });
  } catch (error) {
    fail(res, error);
  }
}
