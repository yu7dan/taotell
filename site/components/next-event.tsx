import type { NextEvent } from "@/lib/types";
import { plural, stamp } from "@/lib/format";
import { Callout } from "./callout";

/** The pre-open / open / settled sentence on the first screen. Never a countdown. */
export function NextEventCallout({ event }: { event: NextEvent | null }) {
  if (!event) return null;
  if (event.kind === "upcoming") {
    return (
      <Callout tone="info" title={`Pre-open · ${event.label ?? "next wave"}`}>
        <p>
          Nothing has been forecast or settled yet. {event.label ?? "The next wave"} opens{" "}
          {stamp(event.opens_at)} with {plural(event.questions, "question")}; the earliest
          settlement is {event.settles ?? "not scheduled"}.
        </p>
      </Callout>
    );
  }
  if (event.kind === "open") {
    return (
      <Callout tone="info" title={`Open now · ${event.label ?? "current wave"}`}>
        <p>
          {plural(event.questions, "question")} are taking commits; the wave settles{" "}
          {event.settles ?? "soon"}. Each row carries its own close time.
        </p>
      </Callout>
    );
  }
  return (
    <Callout tone="plain" title="All waves settled">
      <p>{event.text}</p>
    </Callout>
  );
}
