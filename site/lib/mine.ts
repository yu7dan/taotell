/** Pure console logic: which question is in which window, and whether the
 * selected hotkey may sign for it. Kept free of React and of `fs` so the page
 * can pass build-time data in and the tests can call it directly.
 *
 * Two networks are never merged: the scoring subnet (testnet NetUID 674) scores
 * forecasts, and the question's own `chain_id` (mainnet for official questions)
 * is what the commit/reveal signature is bound to. A hotkey pinned to the wrong
 * genesis hash is refused, with both hashes named.
 */

import { sha256Tag } from "./canonical";
import { humanTime } from "./format";
import {
  buildCommitBody,
  buildRevealBody,
  commitHash,
  commitPreimage,
  payloadOf,
  payloadText,
  unsignedRecord,
  type CommitInput,
  type CommitPreimage,
  type RevealInput,
  type UnsignedCommit,
  type UnsignedReveal,
} from "./receipt";
import type { QuestionRow } from "./types";

export type ConsoleNetwork = {
  role: "scoring" | "data";
  chainId: string;
  label: string;
  genesisHash: string;
  rpc: string | null;
  netuid: number | null;
  note: string;
};

export type ConsoleQuestion = {
  id: string;
  title: string;
  signable: boolean;
  note: string;
  chainId: string | null;
  /** The network the signature names. Never the venue: a price question signs
   * for its declared chain and reads its value from the exchange. */
  chainLabel: string;
  /** Where the observed value comes from: a storage item, or a named candle. */
  sourceLabel: string;
  genesisHash: string | null;
  explorer: string | null;
  opensAt: string | null;
  closesAt: string | null;
  revealEndsAt: string | null;
  statusLabel: string;
};

/** The chain facts block for a ``chain_id``, if the export carries it. */
function chainFor(chainId: string | null, chains: { scoring: ConsoleNetwork; data: ConsoleNetwork }) {
  if (!chainId) return null;
  return (
    [chains.data, chains.scoring].find((chain) => chain.chainId === chainId) ?? null
  );
}

/** Build the console's view of one exported question.
 *
 * The export already resolved the record domain with the Python
 * ``protocol.question_domain`` rule; this function only decides how to *show*
 * it: the network label comes from the chain facts, the venue or storage item
 * is labelled as the value source, and a question the protocol refuses stays
 * unsignable with the protocol's own reason.
 */
export function toConsoleQuestion(
  row: QuestionRow,
  revealEndsAt: string | null,
  chains: { scoring: ConsoleNetwork; data: ConsoleNetwork },
): ConsoleQuestion {
  const chain = chainFor(row.network.chain_id, chains);
  const signable = row.network.signable && Boolean(row.network.chain_id);
  const sourceLabel =
    row.network.kind === "exchange"
      ? `${row.network.label} · ${row.network.source}`
      : row.network.source;
  return {
    id: row.id,
    title: row.title,
    signable,
    note: signable
      ? ""
      : (row.network.signable_note ??
        `This question declares no record domain, so there is no chain to sign for.`),
    chainId: row.network.chain_id,
    chainLabel: chain?.label ?? row.network.label,
    sourceLabel,
    genesisHash: row.network.genesis_hash,
    explorer: row.network.explorer,
    opensAt: row.opens_at,
    closesAt: row.closes_at,
    revealEndsAt,
    statusLabel: row.status_label,
  };
}

export type WindowPhase = "unsignable" | "unknown" | "waiting" | "commit" | "reveal" | "closed";

export type WindowState = {
  phase: WindowPhase;
  canCommit: boolean;
  canReveal: boolean;
  headline: string;
  detail: string;
};

/** ISO-8601 UTC strings from the exporter are fixed width, so string compare is
 * time compare; anything unparsable is treated as missing rather than guessed. */
function moment(value: string | null | undefined): string | null {
  if (!value) return null;
  return /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$/.test(value) ? value : null;
}

function before(now: string, value: string | null): boolean {
  return value !== null && now < value;
}

function atOrAfter(now: string, value: string | null): boolean {
  return value === null || now >= value;
}

export function windowState(question: ConsoleQuestion, now: string | null): WindowState {
  if (!question.signable || !question.chainId) {
    return {
      phase: "unsignable",
      canCommit: false,
      canReveal: false,
      headline: "This question cannot be signed",
      detail: question.note,
    };
  }
  const opens = moment(question.opensAt);
  const closes = moment(question.closesAt);
  const revealEnds = moment(question.revealEndsAt);
  if (now === null || closes === null) {
    return {
      phase: "unknown",
      canCommit: false,
      canReveal: false,
      headline: "Checking the clock against the window",
      detail: `Commits close ${humanTime(question.closesAt)}; reveals close ${humanTime(
        question.revealEndsAt,
      )}.`,
    };
  }
  if (before(now, opens)) {
    return {
      phase: "waiting",
      canCommit: false,
      canReveal: false,
      headline: "The commit window has not opened yet",
      detail: `Commits open ${humanTime(question.opensAt)}. The payload below is a preview only: signing is disabled until the window opens.`,
    };
  }
  if (!atOrAfter(now, closes)) {
    return {
      phase: "commit",
      canCommit: true,
      canReveal: false,
      headline: "Commit window open",
      detail: `Commits close ${humanTime(question.closesAt)}. Keep the receipt: the reveal needs its submission id and nonce.`,
    };
  }
  if (!atOrAfter(now, revealEnds)) {
    return {
      phase: "reveal",
      canCommit: false,
      canReveal: true,
      headline: "Reveal window open",
      detail: `Reveals close ${humanTime(question.revealEndsAt)}. Reveal the same probability, reason and nonce you committed.`,
    };
  }
  return {
    phase: "closed",
    canCommit: false,
    canReveal: false,
    headline: "Both windows have closed",
    detail: `Reveals closed ${humanTime(question.revealEndsAt)}. A submission that is not revealed by then scores nothing and triggers the next-round cooldown.`,
  };
}

export type AccountRef = {
  address: string;
  name?: string;
  genesisHash?: string | null;
  /** "sr25519" | "ed25519" | "ecdsa" | "ethereum"; records are sr25519 only. */
  type?: string;
};

export type NetworkVerdict = {
  ok: boolean;
  tone: "ok" | "warn" | "danger";
  headline: string;
  detail: string;
};

export function networkVerdict(
  account: AccountRef,
  question: ConsoleQuestion,
  scoring: ConsoleNetwork,
  data: ConsoleNetwork,
): NetworkVerdict {
  if (!question.signable || !question.chainId) {
    return {
      ok: false,
      tone: "danger",
      headline: "This question has no chain_id",
      detail: `${question.note} Contract 2 signs every commit and reveal with the question's chain, so there is nothing to sign here.`,
    };
  }
  const expected = question.genesisHash;
  const actual = account.genesisHash ?? null;
  if (actual && expected && actual.toLowerCase() !== expected.toLowerCase()) {
    const origin = [scoring, data].find(
      (chain) => chain.genesisHash.toLowerCase() === actual.toLowerCase(),
    );
    return {
      ok: false,
      tone: "danger",
      headline: `This hotkey is pinned to ${origin?.label ?? "another network"}`,
      detail:
        `The extension says the account is bound to genesis ${actual}` +
        (origin ? ` (${origin.label}, chain_id ${origin.chainId})` : "") +
        `, but this question signs for ${question.chainLabel} (chain_id ${question.chainId}) at genesis ${expected}. ` +
        `The scoring subnet on NetUID ${scoring.netuid ?? "674"} is a separate network and does not change what the signature is bound to. ` +
        "Pick a hotkey enabled for the question's chain, or import this account without a genesis binding.",
    };
  }
  if (!expected) {
    // Without an expected hash there is nothing to compare, so no claim of a
    // match. Today's exporter always carries a genesis hash for a signable
    // question; this branch refuses rather than guessing if that ever changes.
    return {
      ok: false,
      tone: "danger",
      headline: "The question's genesis hash is unknown",
      detail:
        `This question declares chain_id ${question.chainId}, but the build data carries no genesis ` +
        `hash for that chain, so the page cannot tell which network a signature would be for` +
        (actual ? ` (the account is pinned to ${actual})` : "") +
        ". Nothing is signed until the question's network can be verified.",
    };
  }
  if (!actual) {
    return {
      ok: true,
      tone: "warn",
      headline: "This account is not pinned to one genesis hash",
      detail: `The extension accepts it on any network, so it can sign for ${question.chainLabel}. Check that the extension is connected to ${question.chainLabel} before approving, and compare genesis ${expected} with what the extension shows.`,
    };
  }
  return {
    ok: true,
    tone: "ok",
    headline: `Account matches ${question.chainLabel}`,
    detail: `Genesis ${actual} equals the question's genesis hash. Signatures are made for chain_id ${question.chainId}; the scoring subnet (testnet NetUID ${scoring.netuid ?? "674"}) is shown separately.`,
  };
}

/** A human instruction for a failed ``enable()``/``accounts.get()``.
 *
 * A locked extension needs "unlock", a denied request needs "approve", and
 * anything else needs both possibilities named. The extension's raw message is
 * always kept so a reader can check what actually happened.
 */
export function connectErrorMessage(raw: string): string {
  const text = raw.toLowerCase();
  if (/lock|unlock|password/.test(text)) {
    return (
      `The extension is locked: open the Polkadot.js popup, enter its password to unlock it, ` +
      `then connect again. The page did not receive an account. (${raw})`
    );
  }
  // "refus" alone would also catch a transport error such as ECONNREFUSED, which
  // is not a denial; the extension's own denial text says "rejected" or "denied".
  if (/reject|denied|cancel|declined|not allowed|permission/.test(text)) {
    return (
      `The extension refused the connection: ${raw}. Open the Polkadot.js approval window and ` +
      "click Connect to allow this page, then try again."
    );
  }
  return (
    `The extension did not hand over an account: ${raw}. Unlock it if the popup asks for a ` +
    "password, approve the connection if it is waiting, then connect again."
  );
}

export type InjectedAccount = AccountRef;

export type InjectedExtension = {
  version?: string;
  accounts: { get(): Promise<InjectedAccount[]> };
  signer: {
    signRaw(input: { address: string; data: string; type: "bytes" | "payload" }): Promise<{
      signature: string;
    }>;
  };
};

export type InjectedWeb3 = {
  [name: string]: { version?: string; enable(appName: string): Promise<InjectedExtension> };
};

/** The Polkadot.js extension injects itself as `window.injectedWeb3["polkadot-js"]`. */
export function polkadotExtension(injected: InjectedWeb3 | undefined) {
  return injected?.["polkadot-js"];
}


/** One set of forecast inputs, frozen with the timestamp of the record.
 *
 * P0-1 of the review: the preview and the signature must be the same bytes.
 * ``createdAt`` is therefore part of the attempt and is frozen by the caller
 * (see :func:`signingKey`), never read from a ticking clock at signing time.
 */
export type SigningInput = {
  mode: "commit" | "reveal";
  questionId: string;
  chainId: string;
  hotkey: string;
  probabilityBp: number;
  reason: string;
  createdAt: string;
  commitNonce: string;
  commitSubmissionId: string;
  revealSubmissionId: string;
  revealNonce: string;
};

export type SigningAttempt =
  | {
      kind: "commit";
      input: CommitInput;
      unsigned: UnsignedCommit;
      canonical: string;
      bytes: number;
      sha: string;
      preimage: CommitPreimage;
    }
  | {
      kind: "reveal";
      input: RevealInput;
      unsigned: UnsignedReveal;
      canonical: string;
      bytes: number;
      sha: string;
      expectedCommit: string;
    };

/** What the console must build, show, sign and export — one value for all four.
 *
 * The returned ``unsigned`` record is exactly what goes to ``signRaw`` (via
 * ``payloadOf``), what the preview renders, and what the export seals by
 * attaching the signature, so the displayed record id and payload sha256 cannot
 * drift from the signed bytes.
 */
export function signingAttempt(input: SigningInput): SigningAttempt | { error: string } {
  if (!input.chainId) return { error: "This question declares no record domain." };
  if (!input.hotkey) return { error: "No account is selected, so there is nothing to sign with." };
  if (!input.createdAt) return { error: "The record timestamp has not been frozen yet." };
  if (
    !Number.isInteger(input.probabilityBp) ||
    input.probabilityBp < 0 ||
    input.probabilityBp > 10000
  ) {
    return { error: "The probability must be between 0 and 100 percent." };
  }
  try {
    if (input.mode === "commit") {
      if (!input.commitNonce || !input.commitSubmissionId) {
        return { error: "The commit nonce and submission id are not ready yet." };
      }
      const commit: CommitInput = {
        questionId: input.questionId,
        submissionId: input.commitSubmissionId,
        version: 1,
        replacesId: null,
        minerHotkey: input.hotkey,
        chainId: input.chainId,
        txHash: null,
        anchor: "validator_log",
        probabilityBp: input.probabilityBp,
        reason: input.reason,
        nonce: input.commitNonce,
        createdAt: input.createdAt,
      };
      const unsigned = unsignedRecord(buildCommitBody(commit));
      const payload = payloadOf(unsigned);
      return {
        kind: "commit",
        input: commit,
        unsigned,
        canonical: payloadText(unsigned),
        bytes: payload.length,
        sha: sha256Tag(payload),
        preimage: commitPreimage(commit),
      };
    }
    if (!input.revealNonce || !input.revealSubmissionId) {
      return { error: "The reveal needs the submission id and nonce from the commit receipt." };
    }
    const reveal: RevealInput = {
      questionId: input.questionId,
      submissionId: input.revealSubmissionId,
      minerHotkey: input.hotkey,
      probabilityBp: input.probabilityBp,
      reason: input.reason,
      nonce: input.revealNonce,
      createdAt: input.createdAt,
    };
    const unsigned = unsignedRecord(buildRevealBody(reveal));
    const payload = payloadOf(unsigned);
    return {
      kind: "reveal",
      input: reveal,
      unsigned,
      canonical: payloadText(unsigned),
      bytes: payload.length,
      sha: sha256Tag(payload),
      expectedCommit: commitHash({
        chainId: input.chainId,
        questionId: input.questionId,
        minerHotkey: input.hotkey,
        probabilityBp: input.probabilityBp,
        reason: input.reason,
        nonce: input.revealNonce,
      }),
    };
  } catch (error) {
    return { error: error instanceof Error ? error.message : String(error) };
  }
}

/** Identity of one forecast input set: when it changes, the record timestamp is
 * re-frozen. The timestamp itself is deliberately not part of the key. */
export function signingKey(
  input: Pick<
    SigningInput,
    | "mode"
    | "questionId"
    | "chainId"
    | "hotkey"
    | "probabilityBp"
    | "reason"
    | "commitNonce"
    | "commitSubmissionId"
    | "revealSubmissionId"
    | "revealNonce"
  >,
): string {
  return JSON.stringify([
    input.mode,
    input.questionId,
    input.chainId,
    input.hotkey,
    input.probabilityBp,
    input.reason,
    input.commitNonce,
    input.commitSubmissionId,
    input.revealSubmissionId,
    input.revealNonce,
  ]);
}

/** Why the console must not sign right now, or ``null`` when it may.
 *
 * Both clocks are checked: the arrival clock (``now``) must still be inside the
 * window, and the frozen ``createdAt`` inside the signed record must be too.
 * A preview rendered one second before ``closes_at`` therefore cannot be
 * signed one second after it — the click is refused instead of producing a
 * record the CLI would reject.
 */
export function signingTimeProblem(
  question: ConsoleQuestion,
  mode: "commit" | "reveal",
  now: string,
  createdAt: string,
): string | null {
  const arrival = windowState(question, now);
  if (mode === "commit" && arrival.phase !== "commit") {
    return `The commit window is not open at this moment (${arrival.headline.toLowerCase()}). Nothing was signed.`;
  }
  if (mode === "reveal" && arrival.phase !== "reveal") {
    return `The reveal window is not open at this moment (${arrival.headline.toLowerCase()}). Nothing was signed.`;
  }
  const stamped = windowState(question, createdAt);
  if (mode === "commit" && stamped.phase !== "commit") {
    return `The record is stamped ${humanTime(createdAt)}, outside the commit window. Nothing was signed; reload the page to freeze a fresh timestamp.`;
  }
  if (mode === "reveal" && stamped.phase !== "reveal") {
    return `The record is stamped ${humanTime(createdAt)}, outside the reveal window. Nothing was signed; reload the page to freeze a fresh timestamp.`;
  }
  return null;
}
