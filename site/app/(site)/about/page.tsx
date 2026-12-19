import type { Metadata } from "next";
import Link from "next/link";

import { Callout } from "@/components/callout";
import { Card } from "@/components/card";
import { Pill } from "@/components/pill";
import { Table } from "@/components/table";
import { getStatus } from "@/lib/data";
import { REPO_URL } from "@/lib/routes";
import { pageMetadata } from "@/lib/seo";

export const metadata: Metadata = pageMetadata({
  title: "About",
  description:
    "Why TaoTell is a prediction subnet on Bittensor, why forecasts need a scored public record, the conditional path to mainnet, and the confirmed commercial model: free public board, paid API and reports, sponsored questions.",
  path: "/about",
});

export default function AboutPage() {
  const status = getStatus();
  return (
    <div className="stack-lg" data-page="about">
      <section className="stack">
        <span className="eyebrow">About</span>
        <h1>Why a forecast record on Bittensor</h1>
        <p className="lede">
          Bittensor subnets already emit measurable structure — registered UIDs, validator permits,
          emission, incentive shares and the prices around them. TaoTell adds the missing part: a
          public, scored record of who predicted the next value well.
        </p>
        <div className="cluster">
          <Pill tone="accent">Testnet NetUID {status.network.netuid ?? "674"}</Pill>
          <Pill tone="warn">No funds · no betting</Pill>
          <Pill tone="quiet">Apache-2.0 · evidence first</Pill>
        </div>
      </section>

      <section className="section" aria-labelledby="why-bittensor">
        <div className="section__head">
          <h2 id="why-bittensor">Why Bittensor</h2>
          <span className="section__note">
            The commodity is a forecast, and the subnet already has the machinery to reward one.
          </span>
        </div>
        <div className="grid grid-2">
          <Card title="The data is already on chain" meta="one pinned block">
            <p>
              Registered UIDs, validator permits, emission and incentive vectors are readable at a
              pinned Subtensor block. The sixteen chain questions read{" "}
              <span className="mono">SubnetworkN</span>,{" "}
              <span className="mono">ValidatorPermit</span>, <span className="mono">Emission</span>{" "}
              and <span className="mono">Incentive</span> at block 9659014, and the four price
              questions read a closed Gate.io candle.
            </p>
          </Card>
          <Card title="The incentive is already there" meta="weights and emissions">
            <p>
              Bittensor gives a subnet miners, validators, weights and emissions. TaoTell uses those
              primitives as they are: no self-built wallet, no staking product, no order book. The
              forecast is the digital commodity; the board is the track record.
            </p>
          </Card>
        </div>
      </section>

      <section className="section" aria-labelledby="why-predictions">
        <div className="section__head">
          <h2 id="why-predictions">Why predictions</h2>
          <span className="section__note">
            A dashboard shows today&apos;s number. It does not create an incentive to be calibrated
            about tomorrow&apos;s.
          </span>
        </div>
        <div className="grid grid-3">
          <Card title="State is visible; skill is not">
            <p>
              Anyone can read the current UID count or emission share. What is missing is a public
              record of who called the next one accurately, before the answer existed.
            </p>
          </Card>
          <Card title="A score beats a claim">
            <p>
              Brier scoring turns a forecast into an integer that can be recomputed. The board shows
              the score, the inputs and the resolution, not a narrative.
            </p>
          </Card>
          <Card title="Questions can be audited first">
            <p>
              A question fixes its source, anchor, threshold and window before it opens. A reader can
              reject a badly written question before any miner spends time on it.
            </p>
          </Card>
        </div>
      </section>

      <section className="section" aria-labelledby="roadmap">
        <div className="section__head">
          <h2 id="roadmap">The path to mainnet, as conditions</h2>
          <span className="section__note">
            No dates and no cost figures: neither is fixed in the repository. Each step lists what
            has to be true before the next one starts.
          </span>
        </div>
        <ol className="timeline" aria-label="Path to mainnet">
          <li className="timeline__item timeline__item--active">
            <div className="timeline__body">
              <span className="timeline__when">Now · testnet</span>
              <span className="timeline__what">
                Stabilise testnet NetUID {status.network.netuid ?? "674"}{" "}
                <Pill tone="warn">in progress</Pill>
              </span>
              <span className="timeline__detail">
                Two waves of twenty tournament questions run on public testnet, with a four-question
                daily round that settles the same day. The exit condition is mechanical:
                both waves settled through the runtime, <span className="mono">taotell verify</span>{" "}
                reporting no failing check after each settlement, and the weight vector revealed on
                chain. The current build has {status.counts.questions} questions and{" "}
                {status.counts.settled} official settlements.
              </span>
            </div>
          </li>
          <li className="timeline__item timeline__item--pending">
            <div className="timeline__body">
              <span className="timeline__when">Next · conditional</span>
              <span className="timeline__what">
                Apply to Bitstarter <Pill tone="quiet">not started</Pill>
              </span>
              <span className="timeline__detail">
                Only after the testnet run is stable: a finished runbook, the evidence sets published,
                and a clean verifier. Acceptance is not assumed here.
              </span>
            </div>
          </li>
          <li className="timeline__item timeline__item--pending">
            <div className="timeline__body">
              <span className="timeline__when">Later · conditional</span>
              <span className="timeline__what">
                Register a mainnet subnet <Pill tone="quiet">not started</Pill>
              </span>
              <span className="timeline__detail">
                Only after incubation, and only once the registration cost, the subnet identity and
                the operating budget are known and recorded. No mainnet launch date is claimed on
                this page.
              </span>
            </div>
          </li>
        </ol>
      </section>

      <section className="section" aria-labelledby="commercial">
        <div className="section__head">
          <h2 id="commercial">Commercial model</h2>
          <span className="section__note">
            Confirmed by the owner as the intended model. Only the free layer exists today: the paid
            and sponsored layers are planned, not live. No price list or contract terms are
            published because none are recorded in the repository.
          </span>
        </div>
        <Table
          head={["Layer", "State", "Who will pay", "What is planned"]}
          rows={[
            {
              key: "free",
              cells: [
                <strong key="l">Free</strong>,
                <Pill key="s" tone="accent">Exists today</Pill>,
                "No one",
                "The public board, question history, the public scoreboard and the frozen JSON are the public layer. Anyone can read and verify them without an account.",
              ],
            },
            {
              key: "paid",
              cells: [
                <strong key="l">Paid</strong>,
                <Pill key="s" tone="warn">Planned, not live</Pill>,
                "API and report subscribers",
                "A future API subscription would cover history, live consensus and settlement records; a future weekly report would summarise the same public record. No auth, billing, subscriber account or report generator exists in this repository yet.",
              ],
            },
            {
              key: "sponsored",
              cells: [
                <strong key="l">Sponsored questions</strong>,
                <Pill key="s" tone="warn">Planned, schema extension needed</Pill>,
                "A project that commissions a question",
                "A sponsored question would name the sponsor and state its disclosure rule before it opens. The v1 schema in docs/interfaces.md §1 has no sponsor or disclosure field, so this needs a schema extension; the flow is not implemented.",
              ],
            },
          ]}
        />
        <Callout tone="warn" title="Planned is not the same as sold">
          <p>
            The paid API, weekly reports and sponsored questions are not available today. The live
            artefacts are the free static board, the public record store and the frozen JSON. When a
            paid or sponsored layer ships, it keeps the boundary below: the records stay public and a
            sponsor gets no early access, no different rule and no hidden question.
          </p>
        </Callout>
        <div className="grid grid-2">
          <Card title="What is explicitly not offered" meta="the boundary">
            <ul className="link-list">
              <li>Readers betting on outcomes.</li>
              <li>Custody of anyone&apos;s funds.</li>
              <li>A self-built exchange or order book.</li>
            </ul>
            <p className="small muted">
              The mechanism has no outcome token and the site has no write path. See{" "}
              <Link href="/security">Security and limits</Link>.
            </p>
          </Card>
          <Card title="What sponsorship would have to show" meta="planned rules">
            <ul className="link-list">
              <li>The sponsor would be named on the question and in the question history.</li>
              <li>The disclosure rule would be part of the question text before it opens.</li>
              <li>
                The question would use the same source, anchor, rule and VOID conditions as any
                other question, plus the sponsor/disclosure fields a schema extension would add.
              </li>
              <li>
                Sponsorship would not buy early access to the question, the forecasts or the answer.
              </li>
            </ul>
          </Card>
        </div>
      </section>

      <section className="section" aria-labelledby="who">
        <div className="section__head">
          <h2 id="who">Who is behind it</h2>
        </div>
        <div className="grid grid-2">
          <Card title="The repository is the record" meta="no roster published">
            <p>
              This project does not publish a team roster or adviser list. The public record is the
              code, the commits and the evidence files, each with a date and a command. Where a claim
              matters, the page links to those instead of asking for trust.
            </p>
          </Card>
          <Card title="Where to look" meta="three links">
            <ul className="link-list">
              <li>
                <Link href="/evidence">Evidence</Link> — G1, G2, attacks and price settlement.
              </li>
              <li>
                <Link href="/docs/changelog">Changelog</Link> — what changed, with the file or commit.
              </li>
              <li>
                <a href={REPO_URL}>Repository</a> — the source and the history.
              </li>
            </ul>
          </Card>
        </div>
      </section>

      <Callout tone="plain" title="The honest version">
        <p>
          TaoTell is a testnet subnet with twenty tournament questions and a daily round, a committed
          evidence set and a working verifier. It is not on mainnet, has no external miners yet, and
          has only a minimal exact-vector clone-cluster collusion cap (no statistical near-clone detection).
          The commercial model above is confirmed; the revenue and the mainnet registration are not.
        </p>
        <p>
          <Link href="/legal">Legal and licence</Link> · <Link href="/faq">FAQ</Link> ·{" "}
          <Link href="/glossary">Glossary</Link>
        </p>
      </Callout>
    </div>
  );
}
