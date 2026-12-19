import type { Metadata } from "next";
import { Fragment } from "react";
import Link from "next/link";

import { Card } from "@/components/card";
import { pageMetadata } from "@/lib/seo";

export const metadata: Metadata = pageMetadata({
  title: "Glossary",
  description:
    "TaoTell terms in the code's own meaning: commit, reveal, submission_id, nonce, Brier, basis points, rao, UID, hotkey, coldkey, netuid, tempo, emission, attestation and pinned block.",
  path: "/glossary",
});

type Term = [string, string];

const MECHANISM: Term[] = [
  [
    "commit",
    "A signed record written before closes_at. It publishes a submission_id and the hash sha256(canonical_json(preimage)) where the preimage holds the probability, reason, nonce, chain id, question id and miner hotkey. The probability itself is not public until the reveal.",
  ],
  [
    "reveal",
    "A signed record written in [closes_at, reveal_ends_at). It carries the probability, reason and nonce; a validator recomputes the commit from them and checks it against the commit record.",
  ],
  [
    "submission_id",
    "A miner-chosen 32-hex handle, set on the first commit for a question and stable across versions. It is an opaque id, not a hash of the content. Losing it makes the reveal impossible.",
  ],
  [
    "nonce",
    "32 random bytes, lowercase hex, chosen by the miner. It goes into the commit preimage so two identical probabilities do not produce the same commit.",
  ],
  [
    "version",
    "Each commit for a question is a new immutable record with version = max + 1, linked by replaces_id. The latest version with created_at < closes_at is the one that can be revealed and scored.",
  ],
  [
    "round",
    "The set of questions that share one closes_at. The next round is the smallest closes_at strictly later than a missed one.",
  ],
  [
    "cooldown",
    "One-round ineligibility after a commit with no valid reveal. Every submission from that hotkey in the next round produces no score; the round after is clean.",
  ],
  [
    "resolution",
    "A signed record that pins the anchor, the source snapshot and its hashes, the observed value, the outcome and the status. States: proposed → finalized | disputed → finalized | void.",
  ],
  [
    "attestation",
    "A validator sr25519 signature over the canonical resolution without id, signature and attestations (with attestations set to an empty list). v1 requires at least one.",
  ],
  [
    "dispute window",
    "The time between proposed_at and finalization. Default 24 hours; the planned wave run uses 2 hours. Scores are written only after it ends.",
  ],
  [
    "void",
    "A structured missing-data outcome: outcome is null and a void_reason matches a declared condition. It is never scored as 0 and never guessed.",
  ],
  ["pinned block", "One block number and hash, chosen by a time anchor (first block at or after a UTC time) and recorded in the resolution."],
  ["candle_close", "The price-question anchor: one exchange pair and interval, a candle open time, and must_be_closed=true. An open candle is never a close."],
];

const CHAIN: Term[] = [
  ["UID", "A neuron slot in a subnet. The G1 miner is UID 1 on NetUID 674; a subnet has a UID cap."],
  ["NetUID", "The subnet id. The scoring subnet is testnet NetUID 674; the questions name mainnet netuids 11, 18, 22, 34, 42, 58, 64 and 129."],
  ["hotkey", "The ss58 key that signs commits and reveals. The browser console is designed to ask the extension for this key only."],
  ["coldkey", "The ss58 key that holds TAO and pays the registration burn. It is resolved from the metagraph for identity/audit; weight uses linear uncapped stake and does not have a per-coldkey cap. It never enters the browser page."],
  ["metagraph", "The chain's view of a subnet at a block: neurons, stake, permits. The hotkey → coldkey mapping is resolved here at the anchor block, not carried in a record."],
  ["genesis hash", "The identity of a chain. The site displays both the scoring chain and the question data chain with their genesis hashes because a signed payload can name only one."],
  ["SubtensorModule", "The Bittensor pallet whose storage items the questions read: SubnetworkN, ValidatorPermit, Emission and Incentive."],
  ["SubnetworkN", "Registered UID count for a netuid. Q1, Q2, Q3, Q11 and Q12 read it."],
  ["ValidatorPermit", "A Vec<bool> aligned with UIDs. The selected value is the count of true permits; Q7, Q13 and Q14 use it."],
  ["Emission", "A Vec<u64> of per-UID emission in rao at the pinned block. The sum and the top-1 share are both derived from this vector."],
  ["Incentive", "A Vec<u16> (0..65535) per UID. Q18 uses this vector explicitly; it is never mixed with an Emission threshold."],
  ["tempo", "The chain's weight-setting interval. The contract says a post-finalization weight correction lands in the next tempo; the repository does not pin a numeric tempo."],
  ["testnet", "Bittensor's test network. NetUID 674 runs here. Testnet TAO has no market value and the evidence is labelled testnet everywhere."],
];

const SCORING: Term[] = [
  ["basis point (bp)", "One hundredth of a percent. Probabilities and scores are stored as integers 0..10000, never floats."],
  ["rao", "The smallest TAO unit: 1e9 rao per TAO. Stakes and emission sums are stored in rao."],
  ["price_e8", "Price scaled by 1e8. A Gate.io close of 143.4 becomes 14,340,000,000."],
  ["canonical_json", "UTF-8, NFC-normalized strings, sorted keys, no insignificant whitespace, no floats. The only encoding used for hashing and signing."],
  ["sr25519", "The signature scheme used by Bittensor keys. Every signed record names the scheme and the payload hash."],
  ["Brier score", "Squared error of a probability against a 0/1 outcome. Lower is better. Stored as brier_bp."],
  ["score_bp", "10000 − brier_bp. Higher is better, and it is the value the weight formula consumes."],
  ["decayed score", "The weighted mean of score_bp where each question is weighted by 2^(−age_days/14). Age is measured from finalization."],
  ["eligible", "questions_finalized ≥ 5 and decayed_score_bp > 7500 (strictly better than a 50/50 forecast). Fewer than five finalized questions or a score at/below 7500 bp is not_ranked, not a zero score."],
  ["raw weight", "(decayed_score_bp − 7500) × (stake_rao // 1e9), linear uncapped stake (no per-hotkey or per-coldkey cap). Zero stake yields zero weight; 50/50 yields zero weight."],
  ["clone cluster", "Miners with identical finalized score vectors are grouped; the cluster's combined raw weight is scaled to at most its strongest member's raw weight."],
  ["burn target", "Weight not assignable to skill-qualified miners is assigned to UID 0, the validator burn target, so the vector sums to 10000 bp."],
  ["on-chain weight", "The on-chain u16 = round(weight_bp × 65535 / 10000). On a commit-reveal subnet the chain reveals it at the drand round."],
  ["top-1 emission share", "max(Emission) / sum(Emission) over the Emission vector only, rounded half up to bp. The frozen concentration metric; the Incentive vector is never substituted."],
];

function Terms({ terms }: { terms: Term[] }) {
  return (
    <dl className="deflist">
      {terms.map(([term, definition]) => (
        <Fragment key={term}>
          <dt>{term}</dt>
          <dd>{definition}</dd>
        </Fragment>
      ))}
    </dl>
  );
}

export default function GlossaryPage() {
  return (
    <div className="stack-lg" data-page="glossary">
      <section className="stack">
        <span className="eyebrow">Glossary</span>
        <h1>The words, in the code&apos;s own meaning</h1>
        <p className="lede">
          Definitions taken from the contract and the mechanism, not from a general crypto
          dictionary. Where the repository does not pin a value — such as a numeric tempo — the entry
          says so.
        </p>
      </section>

      <Card title="Records and windows" meta="docs/interfaces.md §2–§5">
        <Terms terms={MECHANISM} />
      </Card>
      <Card title="Chain and keys" meta="Bittensor primitives">
        <Terms terms={CHAIN} />
      </Card>
      <Card title="Scoring and weights" meta="docs/interfaces.md §6, docs/mechanism.md §5–§6">
        <Terms terms={SCORING} />
      </Card>

      <p className="small muted">
        The longer explanations are in <Link href="/docs/settlement">Settlement and scoring</Link>,{" "}
        <Link href="/docs/questions">Question schema</Link> and{" "}
        <Link href="/security">Security and limits</Link>.
      </p>
    </div>
  );
}
