/**
 * The board keeps unsettled daily rounds inline and collapses settled history.
 *
 * These tests pin all three states the live board can be in, with fixtures:
 *
 *   - all unsettled (today's build: 9 Dec and 10 Dec are both scheduled) ->
 *     both inline, no disclosure rows;
 *   - mixed (a settled round, an open round, and scheduled rounds) -> the two
 *     earliest unsettled inline, settled under "Earlier", overflow under
 *     "Upcoming";
 *   - all settled -> nothing inline, every round under "Earlier".
 *
 * A wrong split is visible on the live board (tomorrow hidden as "earlier", or
 * a scored round called "upcoming") and only appears when a round changes
 * state, so the rule is exercised here instead.
 *
 * Run: npm test (or: node --test tests/board-daily.test.ts)
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  INLINE_DAILY_LIMIT,
  isSettledDaily,
  orderDailyRounds,
  splitDailyRounds,
  type DailyRound,
} from "../lib/board-daily.ts";

function round(label: string, opens: string, statuses: string[]): DailyRound {
  return {
    kind: "daily",
    label,
    opens_at: opens,
    questions: statuses.map((status) => ({ status })),
  };
}

const DEC_9 = "Daily · 9 Dec 2026";
const DEC_10 = "Daily · 10 Dec 2026";
const DEC_11 = "Daily · 11 Dec 2026";
const DEC_12 = "Daily · 12 Dec 2026";

const ALL_UNSETTLED = [
  round(DEC_9, "2026-12-09T00:05Z", ["scheduled", "scheduled"]),
  round(DEC_10, "2026-12-10T00:05Z", ["scheduled", "scheduled"]),
];

const MIXED = [
  round(DEC_9, "2026-12-09T00:05Z", ["resolved", "void"]),
  round(DEC_10, "2026-12-10T00:05Z", ["open", "resolved"]),
  round(DEC_11, "2026-12-11T00:05Z", ["scheduled", "scheduled"]),
  round(DEC_12, "2026-12-12T00:05Z", ["scheduled", "scheduled"]),
];

const ALL_SETTLED = [
  round(DEC_9, "2026-12-09T00:05Z", ["resolved", "void"]),
  round(DEC_10, "2026-12-10T00:05Z", ["resolved", "resolved"]),
];

test("all unsettled: both rounds inline, no disclosure rows", () => {
  const { inline, earlier, upcoming } = splitDailyRounds(ALL_UNSETTLED);
  assert.deepEqual(
    inline.map((day) => day.label),
    [DEC_9, DEC_10],
  );
  assert.deepEqual(earlier, []);
  assert.deepEqual(upcoming, []);
});

test("all unsettled: only the two earliest stay inline, the rest are upcoming", () => {
  const days = [
    ...ALL_UNSETTLED,
    round(DEC_11, "2026-12-11T00:05Z", ["scheduled", "scheduled"]),
    round(DEC_12, "2026-12-12T00:05Z", ["scheduled", "scheduled"]),
  ];
  const { inline, earlier, upcoming } = splitDailyRounds(days);
  assert.equal(INLINE_DAILY_LIMIT, 2);
  assert.deepEqual(
    inline.map((day) => day.label),
    [DEC_9, DEC_10],
  );
  assert.deepEqual(earlier, []);
  assert.deepEqual(
    upcoming.map((day) => day.label),
    [DEC_11, DEC_12],
  );
});

test("mixed: settled history, the two earliest unsettled inline, the rest upcoming", () => {
  const { inline, earlier, upcoming } = splitDailyRounds(MIXED);
  assert.deepEqual(
    earlier.map((day) => day.label),
    [DEC_9],
  );
  assert.deepEqual(
    inline.map((day) => day.label),
    [DEC_10, DEC_11],
  );
  assert.deepEqual(
    upcoming.map((day) => day.label),
    [DEC_12],
  );
});

test("a round with a settled question beside an unsettled one stays inline", () => {
  const days = [
    round(DEC_9, "2026-12-09T00:05Z", ["resolved", "void"]),
    round(DEC_10, "2026-12-10T00:05Z", ["resolved", "open"]),
  ];
  assert.equal(isSettledDaily(days[0]), true);
  assert.equal(isSettledDaily(days[1]), false);
  const { inline, earlier } = splitDailyRounds(days);
  assert.deepEqual(
    inline.map((day) => day.label),
    [DEC_10],
  );
  assert.deepEqual(
    earlier.map((day) => day.label),
    [DEC_9],
  );
});

test("all settled: nothing inline, every round under Earlier", () => {
  const { inline, earlier, upcoming } = splitDailyRounds(ALL_SETTLED);
  assert.deepEqual(inline, []);
  assert.deepEqual(
    earlier.map((day) => day.label),
    [DEC_9, DEC_10],
  );
  assert.deepEqual(upcoming, []);
});

test("the split follows opening dates, not array order", () => {
  const dec9 = round(DEC_9, "2026-12-09T00:05Z", ["resolved", "void"]);
  const dec10 = round(DEC_10, "2026-12-10T00:05Z", ["open"]);
  const dec11 = round(DEC_11, "2026-12-11T00:05Z", ["scheduled"]);
  const { inline, earlier } = splitDailyRounds([dec11, dec10, dec9]);
  assert.deepEqual(
    earlier.map((day) => day.label),
    [DEC_9],
  );
  assert.deepEqual(
    inline.map((day) => day.label),
    [DEC_10, DEC_11],
  );
  assert.deepEqual(
    orderDailyRounds([dec11, dec9, dec10]).map((day) => day.label),
    [DEC_9, DEC_10, DEC_11],
  );
});
