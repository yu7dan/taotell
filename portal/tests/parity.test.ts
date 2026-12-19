/**
 * The TypeScript scoring core against vectors written by the Python one.
 * Every field of every miner report must match exactly.
 */
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";

import { computeEpoch, floorDiv, oracleForecastBp, toU16, type Params, type Resolved } from "../src/engine/contribution.ts";

const dir = join(import.meta.dirname, "vectors");

interface Vector {
  name: string;
  params: Params;
  resolved: Resolved[];
  sheets: Record<string, Record<string, number>>;
  seniority: Record<string, number>;
  expected: {
    questions: number;
    batches: number;
    reference_loss: string;
    oracle_loss: string;
    skill_bp: number;
    miners_total_bp: number;
    burn_bp: number;
    weights_bp: Record<string, number>;
    ranking: string[];
    miners: Record<string, Record<string, string | number | boolean>>;
    forecasts: Record<string, number>;
    u16: Record<string, number>;
    burn_hotkey: string;
  };
}

const files = readdirSync(dir).filter((name) => name.startsWith("epoch-")).sort();
assert.ok(files.length >= 5, "parity vectors are missing; run scripts/portal-vectors.py");

for (const file of files) {
  test(`parity: ${file}`, () => {
    const vector = JSON.parse(readFileSync(join(dir, file), "utf8")) as Vector;
    const result = computeEpoch(vector.resolved, vector.sheets, vector.seniority, vector.params);
    const expected = vector.expected;
    assert.equal(result.questions, expected.questions);
    assert.equal(result.batches, expected.batches);
    assert.equal(result.reference_loss.toString(), expected.reference_loss);
    assert.equal(result.oracle_loss.toString(), expected.oracle_loss);
    assert.equal(result.skill_bp, expected.skill_bp);
    assert.equal(result.miners_total_bp, expected.miners_total_bp);
    assert.equal(result.burn_bp, expected.burn_bp);
    assert.deepEqual(result.ranking, expected.ranking);
    assert.deepEqual(result.weights_bp, expected.weights_bp);
    assert.deepEqual(Object.keys(result.miners).sort(), Object.keys(expected.miners).sort());
    for (const [hotkey, want] of Object.entries(expected.miners)) {
      const got = result.miners[hotkey];
      for (const [field, value] of Object.entries(want)) {
        const actual = (got as unknown as Record<string, unknown>)[field];
        const shown = typeof actual === "bigint" ? actual.toString() : actual;
        assert.equal(shown, value, `${file} ${hotkey}.${field}`);
      }
    }
    const coefficients: Record<string, bigint> = {};
    for (const [hotkey, report] of Object.entries(result.miners)) if (report.coefficient > 0n) coefficients[hotkey] = report.coefficient;
    const reference = Object.fromEntries(vector.resolved.map((item) => [item.question_id, item.reference_bp]));
    for (const [questionId, want] of Object.entries(expected.forecasts)) {
      const values: Record<string, number> = {};
      for (const [hotkey, sheet] of Object.entries(vector.sheets)) if (questionId in sheet) values[hotkey] = sheet[questionId];
      assert.equal(oracleForecastBp(reference[questionId], values, coefficients), want, `${file} forecast ${questionId}`);
    }
    assert.deepEqual(toU16(result.weights_bp, expected.burn_hotkey, result.burn_bp), expected.u16);
  });
}

test("parity: floored division", () => {
  const primitives = JSON.parse(readFileSync(join(dir, "primitives.json"), "utf8")) as { floor_div: [string, string, string][] };
  for (const [numerator, denominator, want] of primitives.floor_div)
    assert.equal(floorDiv(BigInt(numerator), BigInt(denominator)).toString(), want);
});
