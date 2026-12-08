import type { Metadata } from "next";
import Link from "next/link";

import { Callout } from "@/components/callout";
import { Card } from "@/components/card";
import { Code } from "@/components/code";
import { getStatus } from "@/lib/data";
import { REPO_URL } from "@/lib/routes";
import { pageMetadata } from "@/lib/seo";

export const metadata: Metadata = pageMetadata({
  title: "Legal and licence",
  description:
    "TaoTell risk and no-funds statement, testnet disclaimer, data honesty rules, privacy notes and the Apache-2.0 licence with its warranty and liability terms.",
  path: "/legal",
});

export default function LegalPage() {
  const status = getStatus();
  return (
    <div className="stack-lg" data-page="legal">
      <section className="stack">
        <span className="eyebrow">Legal</span>
        <h1>Risk, no funds, testnet, licence</h1>
        <p className="lede">
          The short version: this is testnet software, it holds no user funds, it is not a betting
          service or investment advice, and it is provided under Apache-2.0 without warranty. The
          rest of this page is the detail behind those four statements.
        </p>
        <div className="cluster">
          <span className="pill pill--warn">Testnet · no funds</span>
          <span className="pill">No custody</span>
          <span className="pill pill--accent">Apache-2.0</span>
        </div>
      </section>

      <section className="section" aria-labelledby="funds">
        <div className="section__head">
          <h2 id="funds">Risk and no-funds statement</h2>
        </div>
        <div className="grid grid-2">
          <Card title="No user funds" meta="nothing to deposit">
            <p>
              TaoTell does not accept deposits, hold balances, custody keys or settle payments. There
              is no order book, no outcome token and no wager. The mechanism rewards forecasts with
              subnet weights and emissions, not with a payout from other users.
            </p>
            <p>
              The only spend in the documented miner path is a <strong>testnet</strong> UID
              registration burn that the user initiates from their own wallet. Testnet TAO has no
              market value.
            </p>
          </Card>
          <Card title="Not financial advice" meta="and not a security">
            <p>
              Nothing on this site is investment, legal, tax or trading advice. A forecast score is a
              measure of calibration, not an investment return or a promise of future performance.
              Emissions on testnet are not income.
            </p>
            <p>
              If you are unsure whether any activity is lawful or suitable where you live, do not
              participate.
            </p>
          </Card>
        </div>
        <Callout tone="warn" title="Testnet can change or disappear">
          <p>
            The scoring subnet is Bittensor testnet NetUID {status.network.netuid ?? "674"}. Testnet
            state can be reset, an endpoint can be pruned or unreachable, and a registration burn is
            not recoverable in the way a mainnet transfer is. No availability, continuity or data
            retention is promised for testnet.
          </p>
        </Callout>
      </section>

      <section className="section" aria-labelledby="testnet">
        <div className="section__head">
          <h2 id="testnet">Two networks, one disclaimer</h2>
          <span className="section__note">
            A question may read mainnet chain state while scoring runs on testnet. That does not make
            the product mainnet.
          </span>
        </div>
        <div className="grid grid-2">
          <Card title="Question data" meta="real chain state, read-only">
            <p>
              The twenty tournament questions read mainnet finney at a pinned block or a closed
              Gate.io candle; the four daily questions read testnet netuid 674 at a block anchor.
              Reading public chain state is not a transaction and does not move funds. The
              values are recorded in signed snapshots so they can be re-checked offline.
            </p>
          </Card>
          <Card title="Scoring" meta="testnet only">
            <p>
              Commits, reveals, scores, weights and emissions run on testnet NetUID{" "}
              {status.network.netuid ?? "674"}. No mainnet subnet is registered. The weight row and
              emission figures on this site are testnet values.
            </p>
          </Card>
        </div>
      </section>

      <section className="section" aria-labelledby="data">
        <div className="section__head">
          <h2 id="data">Data honesty</h2>
        </div>
        <div className="grid grid-3">
          <Card title="Synthetic is labelled">
            <p>
              Attack checks are simulated and say so. Demo and fixture stores live outside the
              official registry. No synthetic number is presented as an official settlement.
            </p>
          </Card>
          <Card title="Empty states are real">
            <p>
              Zero settled questions means zero settled questions. A page does not fill the gap with a
              guessed value; it shows an empty state and the command to check.
            </p>
          </Card>
          <Card title="No third-party script">
            <p>
              The static site loads no external script, font or analytics. The build check fails if a
              third-party script tag appears. The page sets no cookie.
            </p>
          </Card>
        </div>
      </section>

      <section className="section" aria-labelledby="licence">
        <div className="section__head">
          <h2 id="licence">Licence</h2>
          <span className="section__note">
            Apache License 2.0. Copyright 2026 TaoTell contributors.
          </span>
        </div>
        <div className="grid grid-2">
          <Card title="The licence" meta="LICENSE, NOTICE">
            <p>
              The work is licensed under the Apache License, Version 2.0. The full text is in{" "}
              <span className="mono">LICENSE</span>; the project notice and third-party notices are in{" "}
              <span className="mono">NOTICE</span>. You may obtain a copy of the licence at{" "}
              <a href="https://www.apache.org/licenses/LICENSE-2.0">
                apache.org/licenses/LICENSE-2.0
              </a>
              .
            </p>
            <p className="small muted">
              The licence does not grant permission to use the licensor&apos;s trade names or
              trademarks beyond reasonable and customary use in describing the origin of the work
              (Apache-2.0 §6).
            </p>
          </Card>
          <Card title="Runtime dependencies" meta="their own notices">
            <dl className="facts">
              <dt>bittensor 11.3.8</dt>
              <dd>Apache-2.0</dd>
              <dt>python-socks 3.2.2</dt>
              <dd>Apache-2.0</dd>
              <dt>Notice</dt>
              <dd>
                Third-party components keep their own licences and notices; the source distributions
                remain authoritative for those notices.
              </dd>
            </dl>
          </Card>
        </div>
        <Card title="Warranty and liability" meta="Apache-2.0 §7–§8, quoted">
          <p>
            The work is provided on an &quot;AS IS&quot; BASIS, WITHOUT WARRANTIES OR CONDITIONS OF
            ANY KIND, either express or implied, including, without limitation, any warranties or
            conditions of TITLE, NON-INFRINGEMENT, MERCHANTABILITY, or FITNESS FOR A PARTICULAR
            PURPOSE. You are solely responsible for determining the appropriateness of using or
            redistributing the work and assume any risks associated with your exercise of permissions
            under the licence.
          </p>
          <p className="small muted">
            In no event and under no legal theory shall any contributor be liable for damages,
            including direct, indirect, special, incidental or consequential damages, arising as a
            result of the licence or the use or inability to use the work. This page quotes the
            licence; the licence text controls.
          </p>
        </Card>
      </section>

      <section className="section" aria-labelledby="privacy">
        <div className="section__head">
          <h2 id="privacy">Privacy and hosting</h2>
        </div>
        <div className="grid grid-2">
          <Card title="The site" meta="static, no account, no cookie">
            <p>
              This is a static build. It has no account, no login, no cookie and no analytics tag. It
              loads no third-party script or font; the build check fails if one appears. Pages are
              generated at build time from the exported JSON, not fetched from a service in your
              browser.
            </p>
          </Card>
          <Card title="The host" meta="outside this repository">
            <p>
              The site is deployed to a hosting provider, which may keep standard request logs under
              its own policy. This repository does not configure analytics or tracking. The
              repository itself is public at <a href={REPO_URL}>{REPO_URL}</a>.
            </p>
          </Card>
        </div>
      </section>

      <Card title="This page is a statement, not legal advice" meta={`build ${status.generated_at}`}>
        <p>
          It describes what the repository does and quotes its licence. It is not a legal opinion and
          does not create a contract with a reader. If the code and this page disagree, the code and
          the licence text control.
        </p>
        <Code
          label="Check the source"
          blocks={[
            "sed -n '1,20p' NOTICE\nsed -n '130,205p' LICENSE",
          ]}
        />
        <p>
          <Link href="/security">Security and limits</Link> ·{" "}
          <Link href="/evidence">Evidence</Link> · <Link href="/about">About</Link>
        </p>
      </Card>
    </div>
  );
}
