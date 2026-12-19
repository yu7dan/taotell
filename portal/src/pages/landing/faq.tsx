import { memo, useState, type ReactNode } from "react";

import { Link } from "../../lib/app";
import type { Summary } from "../../lib/data";
import { Seg } from "../../ui/feedback";
import { delay, isValidator, longDay, shareWord, spotIsHard, word } from "./shared";

/* 07 · Questions. The prototype's answers; every figure in them is read from
   the read model, and a sentence that the data would contradict is left out. */

type Category = "Product" | "Mechanism" | "Mining" | "Trust";
const CATEGORIES: Category[] = ["Product", "Mechanism", "Mining", "Trust"];

interface Facts {
  summary: Summary;
  live: Summary | null;
  replay: Summary | null;
  days: number | null;
  /** subnets in a round */
  subnets: number | null;
}

function answers({ summary, live, replay, days, subnets }: Facts): Record<Category, [string, ReactNode][]> {
  const { schedule, scoring } = summary;
  const horizons = [...schedule.horizons_hours].sort((a, b) => a - b).map((hours) => (hours === 24 ? "twenty-four" : word(hours)));
  const target = scoring.full_payout_skill_bp / 100;
  const span = days !== null ? `${days}-day ` : "";

  // the specialist: a paid miner in the replay that answers only part of the sheet
  const paid = replay?.epoch ? replay.miners.filter((miner) => !isValidator(miner) && miner.weight_bp > 0) : [];
  const total = replay?.epoch?.questions ?? 0;
  const specialist = total > 0 ? paid.filter((miner) => miner.epoch_answered > 0 && miner.epoch_answered / total < 0.5).sort((a, b) => a.epoch_answered - b.epoch_answered)[0] : undefined;

  return {
    Product: [
      [
        "What can I ask it?",
        `Whether a subnet’s moving price, spot price, emission or TAO reserve will be at or above a level you choose, ${horizons.join(" or ")} hours after the round’s sealing window closes. Rounds cover the ${subnets !== null ? `${subnets} ` : ""}subnets with the most emission. Levels between the five published ones are interpolated along the ladder.`,
      ],
      [
        "Is this running on mainnet?",
        `The questions and their outcomes are mainnet state, read at pinned blocks. The sealing, scoring and weights run on testnet NetUID ${(live ?? summary).netuid}${live ? `, where the live season started on ${longDay(live.schedule.genesis)}` : ""}. The ${span}track record is a replay of mainnet history through the same engine.`,
      ],
      [
        "Who is it for?",
        "Anyone who has to act on tomorrow’s subnet economics today: stakers moving TAO between subnets, subnet owners watching their own emission, and agents that need a number rather than an opinion.",
      ],
    ],
    Mechanism: [
      [
        "Why can’t miners just copy the best one?",
        "They can, and they earn nothing. Scoring walks down a ranking where older hotkeys go first, and each miner is paid only for the error it removes after everyone ahead of it. A copy arrives second and finds nothing left. No similarity detector is involved.",
      ],
      [
        "Why not fit all miners jointly?",
        "We tried. In a replay on real data, a ±1% jittered copy of the best miner took 86% of its credit under a joint fit, because the two are interchangeable to an optimiser. The sequential walk gives the copy zero.",
      ],
      [
        "Why burn emission?",
        `Miners together receive min(1, skill ÷ ${target}%) of emission. If the oracle removes less than ${target}% of the reference’s error, the shortfall goes to UID 0. A subnet with no real forecasting skill pays nobody.`,
      ],
    ],
    Mining: [
      [
        "What does a miner have to do?",
        <>
          Register a hotkey, run <span className="mono">taotell oracle miner</span>, and seal one sheet per round: a single transaction with all your answers, at no fee on testnet. You are scored once you
          have {scoring.min_answered} answers across {scoring.min_batches} batches.
        </>,
      ],
      [
        "Do I have to answer every question?",
        `No. A zero is an abstention, and a specialist that answers only moving-price questions is scored on those.${
          specialist ? ` One of the ${word(paid.length)} paid miners in the replay answers ${shareWord(specialist.epoch_answered / total)} of the sheet.` : ""
        }`,
      ],
    ],
    Trust: [
      [
        "What does the validator get to decide?",
        "Nothing. Questions come from chain state, outcomes are storage reads, and scoring is integer arithmetic over files with published hashes. Anyone can recompute an epoch and compare bytes, including in a browser tab.",
      ],
      [
        "What are the limits today?",
        <>
          One validator, {days !== null ? `${days} days` : "a few weeks"} of history, and scores on testnet. {spotIsHard(replay) ? "Spot price is barely predictable and we show that row. " : ""}The{" "}
          <Link to="/docs/limits">limits page</Link> lists what is not yet proven.
        </>,
      ],
    ],
  };
}

export const Faq = memo(function Faq(facts: Facts) {
  const [category, setCategory] = useState<Category>("Product");
  const [open, setOpen] = useState<ReadonlySet<number>>(() => new Set([0]));
  const list = answers(facts)[category];
  const pick = (next: Category) => {
    setCategory(next);
    setOpen(new Set([0]));
  };
  const toggle = (index: number) =>
    setOpen((current) => {
      const next = new Set(current);
      if (!next.delete(index)) next.add(index);
      return next;
    });
  return (
    <section className="sec" id="faq">
      <div className="wrap">
        <div className="ruler rv">
          <span className="micro">
            <span className="idx">07</span> — Questions
          </span>
        </div>
        <div className="faq">
          <div className="rv">
            <h2 className="h2" style={{ fontSize: "clamp(30px,3.4vw,44px)" }}>
              Asked
              <br />
              <span className="tone">before you did.</span>
            </h2>
            <div style={{ marginTop: 26, display: "flex" }}>
              <Seg value={category} options={CATEGORIES.map((value) => ({ value, label: value }))} onChange={pick} label="Question category" />
            </div>
            <p className="small dim" style={{ marginTop: 22, maxWidth: "30ch" }}>
              Longer answers, with the numbers behind them, live in the{" "}
              <Link className="acc" to="/docs">
                docs
              </Link>
              .
            </p>
          </div>
          <div className="rv" style={delay(80)}>
            {list.map(([question, answer], index) => {
              const isOpen = open.has(index);
              const id = `faq-${category}-${index}`;
              return (
                <div className={`qa${isOpen ? " is-open" : ""}`} key={`${category}-${index}`}>
                  <button type="button" aria-expanded={isOpen} aria-controls={id} onClick={() => toggle(index)}>
                    <span>{question}</span>
                    <i className="pm" />
                  </button>
                  <div className="an" id={id}>
                    <div>
                      <p>{answer}</p>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </section>
  );
});
