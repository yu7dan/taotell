/**
 * The board shows one daily round inline and hides the rest behind one row.
 *
 * These tests pin the "current daily round" rule: the earliest round with a
 * question in flight, else the next upcoming round, else the most recent. A
 * wrong pick is visible on the live board (the summary hides the round that
 * should be open) and only shows up when a round actually opens, so the rule is
 * exercised here with fixtures instead.
 *
 * Run: npm test (or: node --test tests/board-daily.test.ts)
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  orderDailyRounds,
  pickCurrentDaily,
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

const DAYS = [
  round("Daily · 9 Dec 2026", "2026-12-09T00:05Z", ["resolved", "void"]),
  round("Daily · 10 Dec 2026", "2026-12-10T00:05Z", ["resolved", "resolved"]),
  round("Daily · 11 Dec 2026", "2026-12-11T00:05Z", ["scheduled", "scheduled"]),
  round("Daily · 12 Dec 2026", "2026-12-12T00:05Z", ["scheduled", "scheduled"]),
];

test("one daily round renders inline with no collapsed row", () => {
  const single = [round("Daily · 9 Dec 2026", "2026-12-09T00:05Z", ["scheduled"])];
  const { current, rest } = splitDailyRounds(single);
  assert.equal(current?.label, "Daily · 9 Dec 2026");
  assert.deepEqual(rest, []);
});

test("the earliest round with a question in flight is current", () => {
  const days = [
    round("Daily · 9 Dec 2026", "2026-12-09T00:05Z", ["open", "scheduled"]),
    round("Daily · 10 Dec 2026", "2026-12-10T00:05Z", ["locked", "resolved"]),
  ];
  assert.equal(pickCurrentDaily(days)?.label, "Daily · 9 Dec 2026");
});

test("a mixed settled/open round counts as current", () => {
  const days = [
    round("Daily · 9 Dec 2026", "2026-12-09T00:05Z", ["void", "void"]),
    round("Daily · 10 Dec 2026", "2026-12-10T00:05Z", ["resolved", "open"]),
  ];
  assert.equal(pickCurrentDaily(days)?.label, "Daily · 10 Dec 2026");
});

test("a fully scored round is settled history, so tomorrow becomes current", () => {
  const days = [
    round("Daily · 9 Dec 2026", "2026-12-09T00:05Z", ["resolved", "resolved"]),
    round("Daily · 10 Dec 2026", "2026-12-10T00:05Z", ["scheduled", "scheduled"]),
  ];
  assert.equal(pickCurrentDaily(days)?.label, "Daily · 10 Dec 2026");
});

test("with nothing in flight the next upcoming round is current", () => {
  const days = [
    round("Daily · 9 Dec 2026", "2026-12-09T00:05Z", ["void", "void"]),
    round("Daily · 11 Dec 2026", "2026-12-11T00:05Z", ["scheduled", "scheduled"]),
    round("Daily · 12 Dec 2026", "2026-12-12T00:05Z", ["scheduled", "scheduled"]),
  ];
  assert.equal(pickCurrentDaily(days)?.label, "Daily · 11 Dec 2026");
});

test("with nothing in flight and nothing upcoming the most recent round is current", () => {
  const days = [
    round("Daily · 9 Dec 2026", "2026-12-09T00:05Z", ["void"]),
    round("Daily · 10 Dec 2026", "2026-12-10T00:05Z", ["void"]),
  ];
  assert.equal(pickCurrentDaily(days)?.label, "Daily · 10 Dec 2026");
});

test("the collapsed row hides every other daily round and counts their questions", () => {
  const { current, rest } = splitDailyRounds(DAYS);
  assert.equal(current?.label, "Daily · 11 Dec 2026");
  assert.deepEqual(
    rest.map((day) => day.label),
    ["Daily · 9 Dec 2026", "Daily · 10 Dec 2026", "Daily · 12 Dec 2026"],
  );
  assert.equal(
    rest.reduce((sum, day) => sum + day.questions.length, 0),
    6,
  );
  // The inline round is never in the hidden set.
  assert.ok(!rest.includes(current!));
});

test("rounds are ordered by opening instant, not by array order", () => {
  const shuffled = [DAYS[2], DAYS[0], DAYS[3], DAYS[1]];
  assert.deepEqual(
    orderDailyRounds(shuffled).map((day) => day.label),
    DAYS.map((day) => day.label),
  );
});
