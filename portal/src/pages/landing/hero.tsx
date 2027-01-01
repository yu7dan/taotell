import { memo, useState } from "react";

import { Ask, defaultSelection, type AskSelection } from "../../ask/Ask";
import { Link, REPO } from "../../lib/app";
import type { Loaded, RoundView, Source, SubnetRow, Summary } from "../../lib/data";
import { FAMILIES, RUNG_MULTIPLES, thousands } from "../../lib/format";
import { tip } from "../../ui/feedback";
import { BrandIcon } from "../../ui/brandIcons";
import { Icon } from "../../ui/icons";
import { delay, stamp, word } from "./shared";

export const Hero = memo(function Hero({
  source,
  summary,
  live,
  round,
  liveBlock,
  names,
  skill,
  days,
}: {
  source: Source;
  summary: Summary;
  live: Summary | null;
  /** the round the console reads */
  round: Loaded<RoundView>;
  /** mainnet block the latest live round took its questions from */
  liveBlock: number | null;
  names: Record<string, string>;
  skill: SubnetRow[] | undefined;
  days: number | null;
}) {
  const [selection, setSelection] = useState<AskSelection | null>(null);
  const view = round.data;
  const latest = summary.rounds[summary.rounds.length - 1];
  const questions = view?.questions ?? latest?.questions ?? null;
  const perSubnet = FAMILIES.length * RUNG_MULTIPLES.length;
  const subnets = view ? new Set(view.ladders.map((ladder) => ladder.netuid)).size : questions !== null ? Math.ceil(questions / perSubnet) : null;

  const what =
    view &&
    (source === "replay"
      ? tip(
          "What you are looking at.",
          [],
          `Round ${view.index} of a ${days !== null ? `${days}-day ` : ""}replay: real mainnet state, run through the engine that is deployed on testnet. The live season switches in as its rounds resolve.`,
        )
      : tip("What you are looking at.", [], `Round ${view.index} of the live season on testnet NetUID ${summary.netuid}: questions read from mainnet state, sheets sealed and opened on testnet.`));

  return (
    <section className="hero">
      <div className="hero-bg" />
      <div className="wrap-wide" style={{ position: "relative" }}>
        <div className="hero-chips rv">
          {live && (
            <span
              className="chip"
              data-tip={tip("The live season.", [], `Sheets are sealed, opened and scored on Bittensor testnet. Round 0 opened on ${stamp(live.schedule.genesis)}.`)}
            >
              <span className="dot live" />
              <BrandIcon name="bittensor" size={12} />
              Live on testnet <b>NetUID {live.netuid}</b>
            </span>
          )}
          {liveBlock !== null && (
            <span className="chip" data-tip={tip("Real questions.", [], "Every question and every outcome is read from mainnet state at a pinned block.")}>
              <BrandIcon name="bittensor" size={12} color="var(--accent-ink)" />
              Questions from mainnet <b>#{thousands(liveBlock)}</b>
            </span>
          )}
          <a
            className="chip"
            href="https://t.me/taotell_live"
            target="_blank"
            rel="noreferrer"
            data-tip="<b>Public Telegram Live Alerts Channel.</b><br>Automated 6-hour dTAO briefings posted on every revealed NetUID 674 round (plus @taotell_radar_bot for on-demand queries)."
          >
            <BrandIcon name="telegram" size={13} />
            Live alerts <b>@taotell_live</b>
          </a>
          <a
            className="chip"
            href={`${REPO}/blob/main/contracts/deployment-chain945.json`}
            target="_blank"
            rel="noreferrer"
            data-tip="<b>Live Subtensor EVM Testnet (Chain 945).</b><br>TaoTellCommissionHub deployed at 0xfd4841…C6ae8 with verified 50/30/20 fee routing."
          >
            <BrandIcon name="ethereum" size={13} />
            Chain 945 <b>0xfd4841…C6ae8</b>
          </a>
          <a className="chip" href={REPO} target="_blank" rel="noreferrer">
            <BrandIcon name="github" size={13} />
            Open source · Apache-2.0
          </a>
        </div>
        <h1 className="display rv" style={delay(60)}>
          Tomorrow’s Bittensor,
          <br />
          <span className="tone">
            priced in <em>probabilities</em>.
          </span>
        </h1>
        <div className="hero-row rv" style={delay(120)}>
          <p className="lead">
            Every {word(summary.schedule.period_hours)} hours, miners seal forecasts on {questions !== null ? thousands(questions) : "hundreds of"} questions about the{" "}
            {subnets !== null ? `${subnets} ` : ""}largest subnets. The chain resolves every one. What comes out is a calibrated probability anyone can call.
          </p>
          <div className="hero-cta">
            <Link className="btn btn-lg btn-primary" to="/app/ask">
              Ask the oracle <Icon name="arrow" />
            </Link>
            <Link className="btn btn-lg" to="/#round">
              How a round works
            </Link>
            <span className="hero-note">Free to read · no wallet</span>
          </div>
        </div>
        <div className="panel hero-panel rv" style={delay(180)}>
          <div className="panel-bar">
            <span className="lights">
              <i />
              <i />
              <i />
            </span>
            <span className="path">
              app / <b>Ask</b>
            </span>
            <span className="sp" />
            {view && what && (
              <span className="chip is-acc" data-tip={what}>
                <span className="dot" />
                {source === "replay" ? "mainnet replay" : "live"} · round {view.index}
              </span>
            )}
            <Link className="btn btn-sm" to="/app/ask">
              Open in app <Icon name="arrow" />
            </Link>
          </div>
          {view ? (
            <Ask round={view} source={source} names={names} skill={skill} selection={selection ?? defaultSelection(view)} onSelect={setSelection} />
          ) : round.error ? (
            <div className="empty" style={{ margin: 18 }}>
              <b>The latest round could not be loaded</b>
              {round.error}. The console returns when the read model does.
            </div>
          ) : (
            <div className="skel land-skel-console" aria-hidden="true" />
          )}
        </div>
      </div>
    </section>
  );
});
