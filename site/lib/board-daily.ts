/** Which daily round the board shows inline.
 *
 * The exporter lists one board group per daily round, so by January the board
 * would carry thirty question tables before the tournament waves. The board
 * keeps one daily round in place and puts the rest behind a single collapsed
 * row, so these helpers decide which round is "current" and which rounds the
 * disclosure hides.
 *
 * A question is in flight while it is `open`, `locked` (closing), `resolving`
 * or `awaiting` its resolution. A `resolved` or `void` question is settled, and
 * a `scheduled` round is upcoming. The current round is therefore:
 *
 *   1. the earliest daily round with a question in flight;
 *   2. otherwise the next upcoming daily round;
 *   3. otherwise the most recent daily round.
 *
 * A round with a settled question beside an open one is current, because the
 * in-flight question is what keeps it live. Tournament questions never take
 * part in this decision.
 */

export type DailyRound = {
  kind: "tournament" | "daily";
  label: string;
  opens_at: string | null;
  questions: { status: string }[];
};

const IN_FLIGHT = new Set(["open", "locked", "resolving", "awaiting"]);
const UPCOMING = "scheduled";

function openingInstant(round: DailyRound): string {
  return round.opens_at ?? "";
}

/** Chronological order, oldest first; a round without an open time sorts last. */
export function orderDailyRounds<T extends DailyRound>(rounds: T[]): T[] {
  return [...rounds].sort((left, right) => {
    const a = openingInstant(left);
    const b = openingInstant(right);
    if (a === b) return left.label.localeCompare(right.label);
    if (a === "") return 1;
    if (b === "") return -1;
    return a < b ? -1 : 1;
  });
}

export function pickCurrentDaily<T extends DailyRound>(rounds: T[]): T | null {
  const ordered = orderDailyRounds(rounds);
  if (ordered.length === 0) return null;

  const inFlight = ordered.find((round) =>
    round.questions.some((question) => IN_FLIGHT.has(question.status)),
  );
  if (inFlight) return inFlight;

  const upcoming = ordered.find((round) =>
    round.questions.some((question) => question.status === UPCOMING),
  );
  if (upcoming) return upcoming;

  return ordered[ordered.length - 1];
}

/** The inline round plus the rounds the collapsed row hides, in board order. */
export function splitDailyRounds<T extends DailyRound>(rounds: T[]): {
  current: T | null;
  rest: T[];
} {
  const current = pickCurrentDaily(rounds);
  return {
    current,
    rest: rounds.filter((round) => round !== current),
  };
}
