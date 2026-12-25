import assert from "node:assert/strict";
import test from "node:test";

import { answerOracleQuery, buildSuggestions, interpolateLadder } from "../src/ask/queryParser.ts";
import type { Ladder, RoundView } from "../src/lib/data.ts";

function makeLadder(netuid: number, metric: string, horizon: number, base: number, oracleBps: number[], refBps: number[]): Ladder {
  const mults = [0.92, 0.96, 1.0, 1.04, 1.08];
  const codes = ["m25", "m08", "z00", "p08", "p25"];
  return {
    netuid,
    metric,
    horizon,
    base_value: String(Math.round(base * 1e9)),
    resolves_at: "2026-12-26T03:00:00Z",
    rungs: codes.map((rung, i) => ({
      rung,
      threshold: String(Math.round(base * mults[i] * 1e9)),
      oracle_bp: oracleBps[i],
      reference_bp: refBps[i],
    })),
  };
}

const SAMPLE_ROUND: RoundView = {
  index: 21,
  open_anchor: { block: 9796629, timestamp: "2026-12-25T03:00:00Z" },
  questions: 400,
  ladders: [
    makeLadder(64, "moving_price", 86400, 0.08, [9200, 7400, 6200, 4100, 1800], [9000, 7000, 5000, 3500, 1500]),
    makeLadder(64, "tao_in_emission", 21600, 12.0, [9000, 7600, 5800, 3900, 1600], [8800, 7200, 5000, 3400, 1400]),
    makeLadder(64, "tao_reserve", 86400, 50000, [9100, 7500, 6100, 4000, 1900], [8900, 7100, 5200, 3600, 1700]),
    makeLadder(51, "moving_price", 86400, 0.04, [7500, 5500, 4200, 2600, 1100], [8200, 6600, 5100, 3300, 1500]),
    makeLadder(51, "tao_in_emission", 21600, 9.0, [8200, 6400, 4600, 2900, 1200], [8400, 6800, 5000, 3200, 1400]),
  ],
};

const NAMES: Record<string, string> = { "64": "Chutes", "51": "lium.io" };

test("parses specific subnet forecast with explicit interpolated threshold", () => {
  const ans = answerOracleQuery("Will Chutes moving price stay above 0.0816 in 24h?", SAMPLE_ROUND, NAMES);
  assert.equal(ans.kind, "forecast");
  assert.equal(ans.netuid, 64);
  assert.equal(ans.family, "moving_price:86400");
  assert.equal(ans.interpolated, true);
  // 0.0816 is halfway between 0.08 (62%) and 0.0832 (41%) => 51.5%
  assert.ok(Math.abs(ans.oraclePct - 51.5) < 0.2, `expected ~51.5, got ${ans.oraclePct}`);
});

test("parses relative drop percentage in English and Chinese", () => {
  const ans = answerOracleQuery("SN 64 均价会跌 4% 吗", SAMPLE_ROUND, NAMES);
  assert.equal(ans.kind, "forecast");
  assert.equal(ans.netuid, 64);
  assert.equal(ans.direction, "below");
  // At -4% (m08 rung): P(>= m08) = 74%, so P(< m08) = 26%
  assert.ok(Math.abs(ans.oraclePct - 26.0) < 0.2, `expected ~26.0, got ${ans.oraclePct}`);
});

test("parses comparison between two subnets", () => {
  const ans = answerOracleQuery("Compare Chutes vs lium.io", SAMPLE_ROUND, NAMES);
  assert.equal(ans.kind, "compare");
  assert.equal(ans.sides[0].netuid, 64);
  assert.equal(ans.sides[1].netuid, 51);
});

test("parses highest deregistration risk ranking", () => {
  const ans = answerOracleQuery("Highest deregistration risk subnets", SAMPLE_ROUND, NAMES);
  assert.equal(ans.kind, "risks");
  assert.equal(ans.items[0].netuid, 51);
});

test("builds live round suggestions and handles unknown queries gracefully", () => {
  const suggs = buildSuggestions(SAMPLE_ROUND, NAMES);
  assert.ok(suggs.length >= 3);
  const unknown = answerOracleQuery("what is the weather on mars", SAMPLE_ROUND, NAMES);
  assert.equal(unknown.kind, "unknown");
});

test("interpolateLadder returns exact rung without interpolation flag", () => {
  const res = interpolateLadder(SAMPLE_ROUND.ladders[0], 0.08 * 1e9);
  assert.equal(res.interpolated, false);
  assert.equal(res.oraclePct, 62);
});
