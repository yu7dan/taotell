// GET /api/badge?netuid=64&metric=moving_price   an SVG badge for a README
import { METRICS, forecast, sourceOf } from "./_lib.js";

const SHORT = { moving_price: "moving price", tao_in_emission: "emission", tao_reserve: "pool depth", pool_price: "spot price" };

export default async function handler(req, res) {
  const query = req.query || Object.fromEntries(new URL(req.url, "http://x").searchParams);
  const metric = String(query.metric || "moving_price");
  let left = `SN${query.netuid} ${SHORT[metric] || metric}`;
  let right = "n/a";
  let color = "#6d7582";
  try {
    if (!METRICS[metric]) throw new Error("metric");
    const answer = await forecast(req, { source: sourceOf(query), netuid: Number(query.netuid), metric, horizon: query.horizon, level: undefined });
    left = `SN${answer.netuid} ${SHORT[metric]} · ${answer.horizon_hours}h`;
    right = `${answer.sealed ? "sealed " : ""}${Math.round(answer.probability * 100)}% ↑`;
    color = answer.sealed ? "#6d7582" : "#257de0";
  } catch {
    // an unknown subnet or metric still renders a badge, greyed out
  }
  const lw = 12 + left.length * 6.3;
  const rw = 14 + right.length * 6.6;
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${lw + rw}" height="22" role="img" aria-label="${left}: ${right}">
<rect width="${lw + rw}" height="22" rx="5" fill="#15181d"/><rect x="${lw}" width="${rw}" height="22" rx="5" fill="${color}"/><rect x="${lw}" width="6" height="22" fill="${color}"/>
<g fill="#fff" font-family="ui-monospace,Menlo,monospace" font-size="11"><text x="8" y="15" fill="#edeff2">${left}</text><text x="${lw + 7}" y="15" font-weight="600">${right}</text></g></svg>`;
  res.statusCode = 200;
  res.setHeader("content-type", "image/svg+xml; charset=utf-8");
  res.setHeader("cache-control", "public, max-age=0, s-maxage=120, stale-while-revalidate=600");
  res.setHeader("access-control-allow-origin", "*");
  res.end(svg);
}
