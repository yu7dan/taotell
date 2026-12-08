/** Which daily rounds the board renders inline and which go behind a summary.
 *
 * The exporter lists one board group per daily round, so by January the board
 * would carry thirty question tables before the tournament waves. The rule is
 * "inline = not yet settled, collapsed = settled history":
 *
 *   - every daily round with at least one unsettled question renders inline,
 *     in date order, capped at the two earliest (a reader should see today's
 *     and tomorrow's rounds without opening anything);
 *   - unsettled rounds beyond that cap go behind one `Upcoming daily rounds`
 *     disclosure;
 *   - rounds whose questions are all settled go behind one
 *     `Earlier daily rounds` disclosure.
 *
 * `resolved` and `void` are settled; `scheduled`, `open`, `locked`,
 * `resolving` and `awaiting` are not. A round with a settled question beside
 * an unsettled one stays inline: the unsettled question still decides it.
 * Tournament questions never take part in this decision.
 */

export type DailyRound = {
  kind: "tournament" | "daily";
  label: string;
  opens_at: string | null;
  questions: { status: string }[];
};

/** Inline is capped at today and tomorrow; everything else is a disclosure. */
export const INLINE_DAILY_LIMIT = 2;

const SETTLED = new Set(["resolved", "void"]);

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

/** A round is settled history only when every question in it is settled. */
export function isSettledDaily<T extends DailyRound>(round: T): boolean {
  return round.questions.every((question) => SETTLED.has(question.status));
}

/** Inline rounds, settled history, and the unsettled overflow beyond the cap. */
export function splitDailyRounds<T extends DailyRound>(rounds: T[]): {
  inline: T[];
  earlier: T[];
  upcoming: T[];
} {
  const ordered = orderDailyRounds(rounds);
  const unsettled = ordered.filter((round) => !isSettledDaily(round));
  return {
    inline: unsettled.slice(0, INLINE_DAILY_LIMIT),
    earlier: ordered.filter((round) => isSettledDaily(round)),
    upcoming: unsettled.slice(INLINE_DAILY_LIMIT),
  };
}
