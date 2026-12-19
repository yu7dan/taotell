import { useEffect, useRef } from "react";

import { useApp } from "../../lib/app";
import { latestReadable, useData, useEvidence, useRound, useSubnets } from "../../lib/data";
import { useReveal } from "../../ui/feedback";
import { Attacks } from "./attacks";
import { Build } from "./build";
import { Closing } from "./closing";
import { EvidenceSection } from "./evidence";
import { Faq } from "./faq";
import { Hero } from "./hero";
import { TrackRecord } from "./record";
import { RoundSection } from "./round";
import { Scoring } from "./scoring";
import { useReplayDays } from "./shared";

/** The product page: one idea per screen, every figure read from the published read model. */
export function Landing() {
  const { source, summary, live, replay, names, now } = useData();
  const { location } = useApp();

  // the round the console, the sheet, the badges and the closing field all read
  const round = useRound(source, latestReadable(summary));
  const subnets = useSubnets(source);
  const evidence = useEvidence();
  const days = useReplayDays(replay);
  // the live season's latest round: where its questions were pinned, and what was sealed
  const liveLatest = useRound("live", live && live.rounds.length ? live.rounds[live.rounds.length - 1].index : null);
  // scoring is shown on whichever read model has a scored epoch
  const scored = summary.epoch ? summary : replay;
  const subnetCount = round.data ? new Set(round.data.ladders.map((ladder) => ladder.netuid)).size : null;

  useReveal(`${round.data ? 1 : 0}${live ? 1 : 0}${replay ? 1 : 0}${evidence.data ? 1 : 0}`);

  // `/#round` and friends: the router scrolls on a click, but not on a fresh load,
  // and the page grows once the console has its round
  const hash = location.hash;
  const ready = round.data !== null;
  const first = useRef(true);
  useEffect(() => {
    const smooth = !first.current;
    first.current = false;
    if (!hash) return;
    const frame = requestAnimationFrame(() => document.getElementById(hash)?.scrollIntoView({ behavior: smooth ? "smooth" : "auto", block: "start" }));
    return () => cancelAnimationFrame(frame);
  }, [hash, ready]);

  return (
    <main>
      <Hero source={source} summary={summary} live={live} round={round} liveBlock={liveLatest.data?.open_anchor.block ?? null} names={names} skill={subnets.data?.subnets} days={days} />
      <RoundSection summary={summary} live={live} replay={replay} heroRound={round} liveLatest={liveLatest} names={names} minute={Math.floor(now / 60_000)} />
      <Scoring scored={scored} scoring={summary.scoring} failed={scored !== null && !scored.epoch} />
      <Attacks evidence={evidence} />
      <TrackRecord replay={replay} days={days} />
      <EvidenceSection scored={scored} />
      <Build round={round.data} names={names} />
      <Faq summary={summary} live={live} replay={replay} days={days} subnets={subnetCount} />
      <Closing round={round.data} />
    </main>
  );
}
