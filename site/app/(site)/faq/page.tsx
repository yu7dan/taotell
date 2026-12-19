import type { Metadata } from "next";
import Link from "next/link";

import { Card } from "@/components/card";
import { getStatus } from "@/lib/data";
import { pageMetadata } from "@/lib/seo";

export const metadata: Metadata = pageMetadata({
  title: "FAQ",
  description:
    "Ten questions a TaoTell miner, validator or reader actually asks: funds, testnet TAO, rewards, missed reveals, settlement, decentralization, collusion, verification and mainnet.",
  path: "/faq",
});

export default function FaqPage() {
  const status = getStatus();
  return (
    <div className="stack-lg" data-page="faq">
      <section className="stack">
        <span className="eyebrow">FAQ</span>
        <h1>Questions a miner or judge actually asks</h1>
        <p className="lede">
          Short answers with the page that carries the detail. Where the project does not have an
          answer, the response says so instead of filling the gap.
        </p>
        <div className="cluster">
          <span className="pill pill--accent">Testnet</span>
          <span className="pill pill--warn">No funds</span>
          <span className="pill">Collusion: exact-vector cap only</span>
        </div>
      </section>

      <section className="section" aria-labelledby="questions">
        <div className="section__head">
          <h2 id="questions">Ten questions</h2>
        </div>
        <div className="stack">
          <Card title="What is TaoTell, in one paragraph?">
            <p>
              A prediction subnet on Bittensor. Miners submit one probability per question about a
              concrete, dated fact — a UID count, a validator permit count, an emission share, the
              TAO price — and validators score the forecast after the fact against a pinned block or
              a closed exchange candle. Weights and emissions reward calibration, and every record is
              signed.
            </p>
          </Card>

          <Card title="Is this betting, or does it involve real money?">
            <p>
              No. There are no user funds, no outcome tokens, no order book and no custody. The
              scoring subnet is Bittensor testnet NetUID {status.network.netuid ?? "674"}, and
              testnet TAO has no market value. The only spend in the miner path is a testnet UID
              registration burn the user initiates.
            </p>
            <p>
              <Link href="/legal">Legal and licence</Link> ·{" "}
              <Link href="/security">Security and limits</Link>
            </p>
          </Card>

          <Card title="Do I need testnet TAO to submit a forecast?">
            <p>
              Not for the forecast itself: a zero-stake hotkey can commit and reveal, it just earns no
              weight. You do need testnet TAO to register a UID, because registration is a burn. There
              is no working public faucet; the recorded route is a transfer from an account that
              already holds testnet TAO.
            </p>
            <p>
              <Link href="/docs/quickstart">Quickstart</Link> has the exact steps and the preflight
              that checks the burn before anything is submitted.
            </p>
          </Card>

          <Card title="Can I earn money doing this?">
            <p>
              Not on testnet. Emissions have no market value and the site does not present them as
              income. Weights are relative, eligibility starts at five finalized questions and a
              score strictly above the 7500 bp 50/50 baseline; linear uncapped stake prevents
              splitting amplification and exact-vector clones share a cluster cap. The mechanism is
              real; the money is not.
            </p>
            <p>
              <Link href="/docs/miner">Miner guide</Link> ·{" "}
              <Link href="/docs/settlement">Settlement and scoring</Link>
            </p>
          </Card>

          <Card title="What happens if I commit and forget to reveal?">
            <p>
              The submission scores nothing, and the hotkey is ineligible for every question in the
              next round. The round after that is clean again. The rule is recomputed from signed
              records, so it does not depend on a local timer.
            </p>
            <p>
              <Link href="/docs/miner">Miner guide · the cooldown</Link>
            </p>
          </Card>

          <Card title="How is a question settled?">
            <p>
              A chain question pins the first finalized block at or after a UTC time and reads one
              Subtensor item; a price question pins a closed Gate.io daily candle. The resolution is
              proposed, waits out a dispute window (24 hours by default, 2 hours in the planned wave
              run), then finalizes. Scores are written only after finalization.
            </p>
            <p>
              <Link href="/docs/settlement">Settlement and scoring</Link> ·{" "}
              <Link href="/docs/questions">Question schema</Link>
            </p>
          </Card>

          <Card title="Is TaoTell decentralized?">
            <p>
              No, not in v1. It is operator-validator authoritative: independent validators can
              reproduce scores from the records, but the operator&apos;s attestation is the one used
              for weights. The project states this as a limitation, not as a fully decentralized
              validator set.
            </p>
            <p>
              <Link href="/security">Security and limits</Link>
            </p>
          </Card>

          <Card title="What happens if miners collude?">
            <p>
              Miners with identical finalized score vectors are grouped and their combined raw
              weight is capped at the strongest member&apos;s raw weight, so a ring of exact clones
              cannot multiply one copy&apos;s weight. Statistical near-clone or correlated-strategy
              detection is not implemented and is disclosed as a boundary.
            </p>
            <p>
              <Link href="/evidence">Evidence · attack checks</Link> ·{" "}
              <Link href="/security">Security and limits</Link>
            </p>
          </Card>

          <Card title="How do I check a published number?">
            <p>
              Run the verifier from the repository. It re-reads the signed records, checks the
              journal and the signatures, recomputes the outcome from the pinned snapshot, and exits
              non-zero if anything disagrees.
            </p>
            <p className="mono small">uv run python -m taotell.cli verify --all --data docs/evidence/g1/data</p>
            <p>
              <Link href="/docs/verify">Verify a score</Link> has one command per claim.
            </p>
          </Card>

          <Card title="Is it on mainnet yet?">
            <p>
              No. The path is conditional: stabilise testnet 674 with the two waves, then apply to
              Bitstarter, then register a mainnet subnet once the cost and identity are known and
              recorded. No mainnet date is claimed.
            </p>
            <p>
              <Link href="/about">About · the path to mainnet</Link>
            </p>
          </Card>
        </div>
      </section>
    </div>
  );
}
