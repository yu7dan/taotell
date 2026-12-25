import { memo, useState, type ReactNode } from "react";

import { Link } from "../../lib/app";
import type { Summary } from "../../lib/data";
import { FooterPanel } from "../../site/chrome";
import { HalftoneDots } from "../../ui/HalftoneDots";
import { Icon } from "../../ui/icons";
import { isValidator, longDay, shareWord, spotIsHard, word } from "./shared";

/* 07 · Questions + CTA + Footer unified over the living halftone dot field.
   Every figure in the answers is read live from the published read model. */

type Category = "Product" | "Mechanism" | "Mining" | "Trust";
const CATEGORIES: Category[] = ["Product", "Mechanism", "Mining", "Trust"];

interface Facts {
  summary: Summary;
  live: Summary | null;
  replay: Summary | null;
  days: number | null;
  subnets: number | null;
  updated?: string;
}

function answers({ summary, live, replay, days, subnets }: Facts): Record<Category, [string, ReactNode][]> {
  const { schedule, scoring } = summary;
  const horizons = [...schedule.horizons_hours].sort((a, b) => a - b).map((hours) => (hours === 24 ? "twenty-four" : word(hours)));
  const target = scoring.full_payout_skill_bp / 100;
  const span = days !== null ? `${days}-day ` : "";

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
          Register a hotkey, run <code className="sf-code">taotell oracle miner</code>, and seal one sheet per round: a single transaction with all your answers, at no fee on testnet. You are scored once you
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
          One operator, {days !== null ? `${days} days` : "a few weeks"} of history, and scores on testnet. {spotIsHard(replay) ? "Spot price is barely predictable and we show that row. " : ""}The{" "}
          <Link to="/docs/limits">limits page</Link> lists what is not yet proven.
        </>,
      ],
    ],
  };
}

export const Faq = memo(function Faq(facts: Facts) {
  const [category, setCategory] = useState<Category>("Product");
  const [openIndex, setOpenIndex] = useState<number | null>(0);
  const list = answers(facts)[category];

  const pick = (next: Category) => {
    setCategory(next);
    setOpenIndex(0);
  };

  return (
    <section className="sf-stage" id="faq">
      <HalftoneDots />
      <div className="sf-content">
        <h2 className="sf-title">
          Asked <em>before you did</em>.
        </h2>
        <div className="sf-cta">
          <Link className="btn btn-primary" to="/app/ask">
            Launch the app <Icon name="arrow" />
          </Link>
          <Link className="btn" to="/docs/quickstart-mine">
            Run a miner
          </Link>
        </div>
        <div className="sf-cats" role="tablist" aria-label="Question category">
          {CATEGORIES.map((value) => (
            <button key={value} type="button" aria-pressed={category === value} onClick={() => pick(value)}>
              {value}
            </button>
          ))}
        </div>
        <div className="sf-faq">
          {list.map(([question, answer], index) => {
            const isOpen = openIndex === index;
            const id = `faq-${category}-${index}`;
            return (
              <div className="sf-q" data-open={isOpen ? "" : undefined} key={`${category}-${index}`}>
                <button
                  type="button"
                  aria-expanded={isOpen}
                  aria-controls={id}
                  onClick={() => setOpenIndex((cur) => (cur === index ? null : index))}
                >
                  <span>{question}</span>
                  <svg viewBox="0 0 14 14" aria-hidden="true">
                    <path d="M3 5l4 4 4-4" />
                  </svg>
                </button>
                <div className="sf-a" id={id}>
                  <div>
                    <p>{answer}</p>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
        <div className="sf-spacer" aria-hidden="true" />
        <FooterPanel updated={facts.updated} />
      </div>
    </section>
  );
});
