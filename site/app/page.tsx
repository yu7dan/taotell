import type { Metadata } from "next";
import Link from "next/link";

import { Callout } from "@/components/callout";
import { Card } from "@/components/card";
import { CtaRow } from "@/components/ctas";
import { EmptyState } from "@/components/empty-state";
import { NextEventCallout } from "@/components/next-event";
import { Pill } from "@/components/pill";
import { Stat } from "@/components/stat";
import { Day, Time } from "@/components/time";
import { getStatus } from "@/lib/data";
import { count, fixed, plural, shortHash, stamp } from "@/lib/format";
import { HOME_CTAS, REPO_URL } from "@/lib/routes";
import { pageMetadata } from "@/lib/seo";

export const metadata: Metadata = pageMetadata({
  title: "A public forecast record for Bittensor",
  description:
    "TaoTell is a Bittensor subnet where miners forecast concrete, dated facts and every forecast is scored against a pinned block or a closed candle. Testnet NetUID 674, no funds.",
  path: "/",
});

export default function HomePage() {
  const status = getStatus();
  const { counts, network, sample_settlement, last_settlement, attacks } = status;
  const passing = attacks.checks.filter((check) => check.status === "pass").length;
  const notImplemented = attacks.checks.filter((check) => check.status === "not_implemented");
  const g2 = status.evidence.find((item) => item.kind === "g2");
  const settlement = last_settlement ?? sample_settlement?.settlement ?? null;

  return (
    <div className="stack-lg" data-page="home">
      <section className="hero">
        <span className="eyebrow">
          Bittensor testnet · NetUID {network.netuid ?? "—"}
        </span>
        <h1>A forecast record anyone can check.</h1>
        <p className="lede">
          TaoTell is a subnet where miners put a probability on concrete, dated facts about
          Bittensor — registered UIDs, validator counts, emissions, the TAO price — and every
          forecast is scored after the fact against a pinned block or a closed exchange candle.
          That makes the record checkable instead of rhetorical: you can see who was calibrated,
          not who sounded sure. It runs on Bittensor testnet today, with no funds, no betting and
          no order book.
        </p>
        <div className="cluster">
          <Pill tone="accent">Testnet · NetUID {network.netuid ?? "—"}</Pill>
          <Pill tone="warn">No funds · no custody</Pill>
          <Pill tone="quiet">
            {plural(counts.questions, "question")} · {plural(counts.settled, "settlement")}
          </Pill>
        </div>
        <NextEventCallout event={status.next_event} />
        <CtaRow items={HOME_CTAS} />
      </section>

      <section className="section" aria-labelledby="state">
        <div className="section__head">
          <h2 id="state">Live state</h2>
          <span className="section__note">
            Read from the signed record store at build time ({status.generated_at}); nothing on
            this page is fetched in your browser.
          </span>
        </div>

        <div className="grid grid-2">
          <Card title="Next wave" meta={status.next_event?.label ?? "no wave scheduled"}>
            {status.next_event ? (
              <div className="stack">
                <Stat
                  label="Opens"
                  value={<Time value={status.next_event.opens_at} />}
                  detail={
                    <>
                      {plural(status.next_event.questions, "question")} · earliest settlement{" "}
                      <Day value={status.next_event.settles} />
                    </>
                  }
                />
                <p className="small muted">
                  Waves open on a fixed date and close before the anchor. A pre-open question has
                  no forecasts yet — the board says so instead of showing a zero consensus.
                </p>
                <Link href="/board">See the wave on the board</Link>
              </div>
            ) : (
              <EmptyState title="No wave is scheduled">
                <p>The record store has no question with an opening date.</p>
              </EmptyState>
            )}
          </Card>

          <Card
            title="Last settlement"
            meta={
              last_settlement
                ? last_settlement.outcome_label
                : sample_settlement
                  ? "published sample"
                  : "none yet"
            }
          >
            {settlement ? (
              <div className="stack">
                <Stat
                  label={last_settlement ? "Settled" : "Most recent published settlement"}
                  value={settlement.outcome_label}
                  detail={
                    <>
                      Observed {settlement.observed ?? "—"} at anchor block{" "}
                      {count(settlement.anchor_block)} · score{" "}
                      {fixed(settlement.mean_score, 2)} ·{" "}
                      {stamp(settlement.finalized_at ?? settlement.proposed_at)}
                    </>
                  }
                />
                <p className="small muted">
                  {last_settlement
                    ? "This settlement is in the public record store."
                    : `The public record store holds no finalized settlement yet. The number above is the G1 evidence run on testnet (${sample_settlement?.source}), labelled as a sample — not an official wave.`}
                </p>
                <Link href="/how-it-works#settlement-sample">
                  Walk through this settlement line by line
                </Link>
              </div>
            ) : (
              <EmptyState title="Nothing has settled yet">
                <p>
                  The first official settlement is due {status.scoreboard.first_settlement ?? "once a wave closes"}.
                  Until a resolution record is final, this page shows no number.
                </p>
              </EmptyState>
            )}
          </Card>
        </div>

        <Card tone="surface">
          <div className="grid grid-4">
            <Stat label="Questions" value={count(counts.questions)} detail="frozen before they open" />
            <Stat
              label="Open now"
              value={count(counts.open)}
              detail={`${count(counts.scheduled)} scheduled · ${count(counts.locked)} locked`}
            />
            <Stat
              label="Forecasts"
              value={count(counts.forecasts)}
              detail={`${count(counts.miners)} miner hotkey${counts.miners === 1 ? "" : "s"} in the store`}
            />
            <Stat
              label="Settled"
              value={count(counts.settled)}
              detail={
                counts.settled === 0
                  ? `first settlement ${status.scoreboard.first_settlement ?? "TBD"}`
                  : `${count(status.scoreboard.scores)} scored forecasts`
              }
            />
          </div>
        </Card>
      </section>

      <section className="section" aria-labelledby="proofs">
        <div className="section__head">
          <h2 id="proofs">Three things you can check yourself</h2>
          <span className="section__note">
            Each card names the command that reproduces it. No screenshot required.
          </span>
        </div>

        <div className="grid grid-3">
          <Card title="The subnet exists on chain" meta="G1 · testnet">
            <p>
              NetUID {network.netuid ?? "—"} was registered at block{" "}
              {count(network.registered_block)} (extrinsic{" "}
              <span className="mono">{network.registration_extrinsic ?? "—"}</span>). The first
              weights set was revealed at block {count(network.weights_reveal_block)}:{" "}
              {network.weights_revealed_row ?? "see evidence"}.
            </p>
            <p className="small muted">
              Source: docs/evidence/g1.md · genesis hash{" "}
              <span className="mono">{shortHash(status.chains.scoring.genesis_hash)}</span>
            </p>
            <Link href={`${REPO_URL}/blob/main/docs/evidence/g1.md`}>Read the G1 transcript</Link>
          </Card>

          <Card title="Scores are reproducible" meta={g2?.label ?? "G2"}>
            <p>
              {g2?.label ?? "The G2 run"} — five testnet threshold questions plus one mainnet
              formula question, three bootstrap miners each — every signed score recomputes from
              the records.
            </p>
            <p className="small muted">{g2?.detail ?? ""}</p>
            <span className="mono small">{status.verify.record_store}</span>
            <Link href={`${REPO_URL}/blob/main/docs/evidence/g2.md`}>Read the G2 transcript</Link>
          </Card>

          <Card title="The limits are published" meta="attack checks · simulated">
            <p>
              {count(passing)} of {count(attacks.checks.length)} attack checks pass in the harness;
              {notImplemented.length > 0
                ? ` ${notImplemented.map((check) => check.name).join(", ")} is not implemented and is published as a gap.`
                : " every check has a recorded result."}{" "}
              v1 is operator-validator authoritative: validators can reproduce scores, the
              operator attestation is what sets weights.
            </p>
            <p className="small muted">
              Checks marked simulated use synthetic keys ({attacks.source ?? "no results file"}).
            </p>
            <Link href={`${REPO_URL}/blob/main/docs/evidence/attacks.md`}>
              Read the attack results
            </Link>
          </Card>
        </div>
      </section>

      <section className="section" aria-labelledby="numbers">
        <div className="section__head">
          <h2 id="numbers">Where the numbers come from</h2>
        </div>
        <div className="grid grid-2">
          <Card title="Boundaries" meta="on every page">
            <ul className="link-list">
              {status.evidence.map((item) => (
                <li key={item.kind}>
                  {item.href ? (
                    <a href={item.href}>{item.label}</a>
                  ) : (
                    <span>{item.label}</span>
                  )}
                  <span className="small muted"> — {item.detail}</span>
                </li>
              ))}
            </ul>
          </Card>
          <Card title="Two networks, never merged" meta="testnet scores, mainnet data">
            <dl className="deflist">
              <dt>Scoring subnet</dt>
              <dd>
                {status.chains.scoring.label} · NetUID {network.netuid ?? "—"} · genesis{" "}
                <span className="mono">{shortHash(status.chains.scoring.genesis_hash)}</span>
              </dd>
              <dt>Question data</dt>
              <dd>
                {status.chains.data.label} · genesis{" "}
                <span className="mono">{shortHash(status.chains.data.genesis_hash)}</span>
              </dd>
            </dl>
            <p className="small muted">
              A signed commit names the chain it is about, so the two are shown separately. Chain
              hashes were read from each chain on {stamp(status.chains.checked_at)}.
            </p>
            <Callout tone="plain">
              <p>
                Weights are relative, not money: emissions on testnet have no market value, and a
                zero-stake hotkey can submit but earns no weight.
              </p>
            </Callout>
          </Card>
        </div>
      </section>
    </div>
  );
}
