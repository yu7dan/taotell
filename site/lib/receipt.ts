/** Browser side of the commit/reveal contract: record bodies and receipts.
 *
 * The shapes here are the ones `taotell.subnet.protocol.build_commit` /
 * `build_reveal` produce and `taotell miner submit` verifies. Everything is
 * built from the canonical encoder, so the signed bytes are the mechanism's
 * bytes: `id = sha256(canonical(body))`, the signature covers the body with the
 * id included, and a commit receipt carries the preimage the reveal needs.
 */

import { canonicalBytes, canonicalJson, digest, sha256Tag } from "./canonical";

export const RECEIPT_KIND = "taotell.receipt.v1";
export const RECEIPT_SCHEMA = 1;
export const COMMIT_DOMAIN = "taotell.commit.v2";

export type Anchor = "validator_log" | "chain";

export type CommitPreimage = {
  domain: string;
  chain_id: string;
  question_id: string;
  miner_hotkey: string;
  probability_bp: number;
  reason: string;
  nonce: string;
};

export type CommitBody = {
  type: "commit";
  schema: 2;
  question_id: string;
  submission_id: string;
  version: number;
  replaces_id: string | null;
  miner_hotkey: string;
  commit: string;
  chain_id: string;
  tx_hash: string | null;
  anchor: Anchor;
  created_at: string;
};

export type RevealBody = {
  type: "reveal";
  schema: 2;
  question_id: string;
  submission_id: string;
  miner_hotkey: string;
  probability_bp: number;
  reason: string;
  nonce: string;
  created_at: string;
};

export type RecordBody = CommitBody | RevealBody;
export type UnsignedCommit = CommitBody & { id: string };
export type UnsignedReveal = RevealBody & { id: string };
export type UnsignedRecord = UnsignedCommit | UnsignedReveal;

export type Signature = {
  scheme: "sr25519";
  signer_hotkey: string;
  signature_hex: string;
  payload_sha256: string;
};

export type SignedCommit = UnsignedCommit & { signature: Signature };
export type SignedReveal = UnsignedReveal & { signature: Signature };
export type SignedRecord = SignedCommit | SignedReveal;

export type ReceiptNetwork = {
  question_chain_id: string;
  question_genesis_hash: string | null;
  question_label: string;
  scoring_chain_id: string;
  scoring_netuid: number | null;
  scoring_genesis_hash: string | null;
};

export type Receipt = {
  kind: string;
  schema: number;
  receipt_id: string;
  network: ReceiptNetwork;
  record: SignedRecord;
  preimage?: CommitPreimage;
};

export type CommitInput = {
  questionId: string;
  submissionId: string;
  version: number;
  replacesId: string | null;
  minerHotkey: string;
  chainId: string;
  txHash: string | null;
  anchor: Anchor;
  probabilityBp: number;
  reason: string;
  nonce: string;
  createdAt: string;
};

export type RevealInput = {
  questionId: string;
  submissionId: string;
  minerHotkey: string;
  probabilityBp: number;
  reason: string;
  nonce: string;
  createdAt: string;
};

export function commitPreimage(input: CommitInput): CommitPreimage {
  return {
    domain: COMMIT_DOMAIN,
    chain_id: input.chainId,
    question_id: input.questionId,
    miner_hotkey: input.minerHotkey,
    probability_bp: input.probabilityBp,
    reason: input.reason,
    nonce: input.nonce,
  };
}

/** `commit = sha256(canonical(preimage))`, the only value the commit record keeps. */
export function commitHash(
  input: Pick<
    CommitInput,
    "chainId" | "questionId" | "minerHotkey" | "probabilityBp" | "reason" | "nonce"
  >,
): string {
  return digest({
    domain: COMMIT_DOMAIN,
    chain_id: input.chainId,
    question_id: input.questionId,
    miner_hotkey: input.minerHotkey,
    probability_bp: input.probabilityBp,
    reason: input.reason,
    nonce: input.nonce,
  });
}

export function buildCommitBody(input: CommitInput): CommitBody {
  return {
    type: "commit",
    schema: 2,
    question_id: input.questionId,
    submission_id: input.submissionId,
    version: input.version,
    replaces_id: input.replacesId,
    miner_hotkey: input.minerHotkey,
    commit: commitHash(input),
    chain_id: input.chainId,
    tx_hash: input.txHash,
    anchor: input.anchor,
    created_at: input.createdAt,
  };
}

export function buildRevealBody(input: RevealInput): RevealBody {
  return {
    type: "reveal",
    schema: 2,
    question_id: input.questionId,
    submission_id: input.submissionId,
    miner_hotkey: input.minerHotkey,
    probability_bp: input.probabilityBp,
    reason: input.reason,
    nonce: input.nonce,
    created_at: input.createdAt,
  };
}

/** Add the content address: the browser never signs a body without its id. */
export function unsignedRecord<T extends RecordBody>(body: T): T & { id: string } {
  return { ...body, id: digest(body) };
}

export function payloadOf(record: UnsignedRecord): Uint8Array {
  return canonicalBytes(record);
}

export function payloadText(record: UnsignedRecord): string {
  return canonicalJson(record);
}

/** Attach the extension's signature block to the record it signed. */
export function attachSignature<T extends UnsignedRecord>(
  record: T,
  options: { signerHotkey: string; signatureHex: string },
): T & { signature: Signature } {
  const payload = payloadOf(record);
  return {
    ...record,
    signature: {
      scheme: "sr25519",
      signer_hotkey: options.signerHotkey,
      signature_hex: options.signatureHex,
      payload_sha256: sha256Tag(payload),
    },
  };
}

export function receiptId(record: SignedRecord): string {
  return digest(record);
}

export function buildReceipt(options: {
  record: SignedRecord;
  network: ReceiptNetwork;
  preimage?: CommitPreimage;
}): Receipt {
  const receipt: Receipt = {
    kind: RECEIPT_KIND,
    schema: RECEIPT_SCHEMA,
    receipt_id: receiptId(options.record),
    network: options.network,
    record: options.record,
  };
  if (options.preimage) receipt.preimage = options.preimage;
  return receipt;
}

/** Readable, collision-free file name; the CLI takes the path, not the name. */
export function receiptFileName(record: SignedRecord): string {
  const short = record.id.replace(/^sha256:/, "").slice(0, 12);
  return `taotell-${record.type}-${record.question_id}-${short}.json`;
}

export function receiptText(receipt: Receipt): string {
  return `${JSON.stringify(receipt, null, 2)}\n`;
}

export function submitCommand(fileName: string, storePath = "<path-to-store>"): string {
  return `uv run taotell miner submit --file ${fileName} --store ${storePath}`;
}

/** 32 random bytes, lowercase hex: the contract's commit nonce. */
export function newNonce(): string {
  const bytes = new Uint8Array(32);
  crypto.getRandomValues(bytes);
  return [...bytes].map((byte) => byte.toString(16).padStart(2, "0")).join("");
}

/** 16 random bytes, lowercase hex: the miner-chosen submission handle. */
export function newSubmissionId(): string {
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  return [...bytes].map((byte) => byte.toString(16).padStart(2, "0")).join("");
}

/** Seconds precision, `Z` suffix: what `format_utc` writes for whole seconds. */
export function utcSeconds(date: Date): string {
  return `${date.toISOString().slice(0, 19)}Z`;
}

/** `0x` + hex of raw bytes, the form the extension's signRaw takes. */
export function bytesToHex(bytes: Uint8Array): string {
  return `0x${[...bytes].map((byte) => byte.toString(16).padStart(2, "0")).join("")}`;
}

/** Accept "72", "72.5", "72.25" as a percentage and return basis points. */
export function percentToBp(text: string): number | null {
  const trimmed = text.trim();
  const match = /^(\d{1,3})(?:\.(\d{1,2}))?$/.exec(trimmed);
  if (!match) return null;
  const whole = Number(match[1]);
  const fraction = match[2] ?? "";
  const hundredths = Number(fraction.padEnd(2, "0"));
  if (whole > 100 || (whole === 100 && hundredths > 0)) return null;
  return whole * 100 + hundredths;
}

/** `7200` -> `"72.00"`, the form the probability input takes. */
export function bpToPercent(bp: number): string {
  return `${Math.floor(bp / 100)}.${String(bp % 100).padStart(2, "0")}`;
}

export function forecastProblem(options: {
  probabilityBp: number | null;
  reason: string;
  nonce?: string;
}): string | null {
  if (options.probabilityBp === null) {
    return "Enter a probability as a percentage between 0 and 100 (at most two decimals).";
  }
  if (!options.reason.trim()) return "Write one sentence of reasoning: it is part of the signed payload.";
  if (options.reason.length > 500) return "Keep the reason to 500 characters or fewer.";
  if (options.nonce !== undefined && !/^[0-9a-f]{64}$/.test(options.nonce)) {
    return "The nonce is the 64-character lowercase hex value printed on the commit receipt.";
  }
  return null;
}
