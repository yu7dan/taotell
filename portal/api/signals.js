// GET /api/signals?source=live&limit=5
import { fail, send, signals, sourceOf } from "./_lib.js";

export default async function handler(req, res) {
  try {
    const query = req.query || Object.fromEntries(new URL(req.url, "http://x").searchParams);
    const body = await signals(req, { source: sourceOf(query), limit: query.limit });
    send(res, 200, body);
  } catch (error) {
    fail(res, error);
  }
}
