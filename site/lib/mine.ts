/** Pure console logic: which question is in which window, and whether the
 * selected hotkey may sign for it. Kept free of React and of `fs` so the page
 * can pass build-time data in and the tests can call it directly.
 *
 * Two networks are never merged: the scoring subnet (testnet NetUID 674) scores
 * forecasts, and the question's own `chain_id` (mainnet for official questions)
 * is what the commit/reveal signature is bound to. A hotkey pinned to the wrong
 * genesis hash is refused, with both hashes named.
 */

import { humanTime } from "./format";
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
  if (!actual) {
    return {
      ok: true,
      tone: "warn",
      headline: "This account is not pinned to one genesis hash",
      detail: `The extension accepts it on any network, so it can sign for ${question.chainLabel}. Check that the extension is connected to ${question.chainLabel} before approving, and compare genesis ${expected ?? "—"} with what the extension shows.`,
    };
  }
  return {
    ok: true,
    tone: "ok",
    headline: `Hotkey matches ${question.chainLabel}`,
    detail: `Genesis ${actual} equals the question's genesis hash. Signatures are made for chain_id ${question.chainId}; the scoring subnet (testnet NetUID ${scoring.netuid ?? "674"}) is shown separately.`,
  };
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
