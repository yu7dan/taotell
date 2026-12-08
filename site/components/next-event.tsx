import type { NextEvent } from "@/lib/types";
import { humanDate, plural } from "@/lib/format";
import { Callout } from "./callout";
import { Day, Time } from "./time";

/** The pre-open / open / settled sentence on the first screen. Never a countdown. */
export function NextEventCallout({ event }: { event: NextEvent | null }) {
  if (!event) return null;
  if (event.kind === "upcoming") {
    const title =
      event.kind_label === "daily"
        ? `Pre-open · ${event.label ?? "daily round"}`
        : `Pre-open · ${event.label ?? "next wave"} opens ${humanDate(event.opens_at)}`;
    return (
      <Callout tone="info" title={title}>
        {event.kind_label === "daily" ? (
          <p>
            Nothing has been forecast or settled yet. The daily round opens{" "}
            <Time value={event.opens_at} /> with {plural(event.questions, "question")} and
            settles <Day value={event.settles} /> the same day.
          </p>
        ) : (
          <p>
            Nothing has been forecast or settled yet. {event.label ?? "The next wave"} opens{" "}
            <Time value={event.opens_at} /> with {plural(event.questions, "question")}; the
            earliest settlement is <Day value={event.settles} />.
          </p>
        )}
      </Callout>
    );
  }
  if (event.kind === "open") {
    return (
      <Callout tone="info" title={`Open now · ${event.label ?? "current round"}`}>
        <p>
          {plural(event.questions, "question")} are taking commits; the round settles{" "}
          <Day value={event.settles} />. Each row carries its own close time.
        </p>
      </Callout>
    );
  }
  return (
    <Callout tone="plain" title="All rounds settled">
      <p>{event.text}</p>
    </Callout>
  );
}
