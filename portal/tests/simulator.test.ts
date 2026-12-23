/**
 * The mechanism simulator runs the deployed scoring core on a synthetic world:
 * every attack kind must score without throwing, and its batch ids must be the
 * ISO resolve times the ranking rule reads.
 */
import assert from "node:assert/strict";
import { test } from "node:test";

import { DEFAULT_PARAMS } from "../src/engine/contribution.ts";
import { ATTACKS, makeWorld, simulate } from "../src/engine/world.ts";

test("simulator worlds carry ISO batch ids six hours apart", () => {
  const world = makeWorld(2, 24, 20);
  const batches = [...new Set(world.resolved.map((item) => item.batch))].sort();
  assert.equal(batches.length, 24);
  assert.equal(batches[0], "2026-01-01T00:00:00Z");
  assert.equal(batches[1], "2026-01-01T06:00:00Z");
  assert.equal(batches[23], "2026-01-06T18:00:00Z");
});

test("every attack kind simulates and splits the emission without NaN", () => {
  for (const attack of ATTACKS) {
    const sim = simulate(2, { kind: attack.kind, identities: 10, jitter: 0.03, scale: 0.8 }, DEFAULT_PARAMS);
    for (const value of Object.values(sim.attackerShare)) {
      assert.ok(Number.isFinite(value) && value >= 0 && value <= 1, attack.kind);
    }
    const paid = Object.values(sim.result.weights_bp).reduce((sum, value) => sum + value, 0);
    assert.ok(paid > 0 && paid <= 10000, `${attack.kind}: paid ${paid}`);
    assert.ok(sim.result.ranking.length > 0, attack.kind);
  }
});
