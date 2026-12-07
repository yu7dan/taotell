/**
 * P0-1: the preview is the payload.
 *
 * These tests pin the console's one invariant: the record built for the preview
 * is the record handed to `signRaw` and the record the receipt seals, so the
 * record id and payload sha256 on screen are the signed ones. They also pin the
 * click-time gate: a preview frozen before `closes_at` cannot be signed after
 * it, and a frozen stamp outside the window is refused outright.
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import { sha256Tag } from "../lib/canonical.ts";
import { signingAttempt, signingKey, signingTimeProblem, type ConsoleQuestion } from "../lib/mine.ts";
import {
  attachSignature,
  payloadOf,
  payloadText,
  type SignedRecord,
  type UnsignedRecord,
} from "../lib/receipt.ts";

const HOTKEY = "5GrwvaEF5zXb26Fz9rcQpDWS57CtERHpNehXCPcNoHGKutQY";
const NONCE = "3b7e1c9a5d2f8b4e6a0c1d3f5b7e9a2c4d6f8b0e2a4c6d8f0b2e4a6c8d0f2b4e";
const SUBMISSION = "2f8c1d4a6b9e03f27c5a8d1e4b6f902c";
const STAMP = "2026-12-05T22:10:00Z";

const question: ConsoleQuestion = {
  id: "sn64-uids-250-20261205",
  title: "Will netuid 64 still have at least 250 registered UIDs?",
  signable: true,
  note: "",
  chainId: "mainnet",
  chainLabel: "Bittensor mainnet (finney)",
  sourceLabel: "SubtensorModule.SubnetworkN · netuid 64",
  genesisHash: "0x2f0555cc76fc2840a25a6ea3b9637146806f1f44b090c175ffde2a7e5ab36c03",
  explorer: null,
  opensAt: "2026-12-05T21:00:00Z",
  closesAt: "2026-12-05T22:40:00Z",
  revealEndsAt: "2026-12-05T22:44:00Z",
  statusLabel: "Open",
};

const commitInput = {
  mode: "commit" as const,
  questionId: question.id,
  chainId: "mainnet",
  hotkey: HOTKEY,
  probabilityBp: 7200,
  reason: "netuid 64 growth looks steady",
  createdAt: STAMP,
  commitNonce: NONCE,
  commitSubmissionId: SUBMISSION,
  revealSubmissionId: "",
  revealNonce: "",
};

function stripSignature(record: SignedRecord): UnsignedRecord {
  const { signature: _signature, ...unsigned } = record;
  return unsigned as UnsignedRecord;
}

test("the preview bytes are the signRaw bytes and the exported record bytes", () => {
  const attempt = signingAttempt(commitInput);
  assert.ok(!("error" in attempt), "the attempt builds");
  if ("error" in attempt) return;

  // What the preview renders.
  const displayed = attempt.canonical;
  // What the component hands to signRaw.
  const signRawBytes = payloadOf(attempt.unsigned);
  // What the receipt seals, reduced back to the bytes that were signed.
  const record = attachSignature(attempt.unsigned, {
    signerHotkey: HOTKEY,
    signatureHex: `0x${"ab".repeat(64)}`,
  });
  const exportedBytes = payloadOf(stripSignature(record));

  assert.equal(displayed, new TextDecoder().decode(signRawBytes));
  assert.equal(displayed, new TextDecoder().decode(exportedBytes));
  assert.equal(attempt.sha, sha256Tag(signRawBytes));
  assert.equal(record.signature.payload_sha256, attempt.sha);
  assert.equal(record.id, attempt.unsigned.id);
  assert.equal(attempt.unsigned.created_at, STAMP);
  assert.equal(attempt.bytes, signRawBytes.length);
  assert.equal(attempt.bytes, new TextEncoder().encode(displayed).length);
});

test("a UTF-8 reason reports bytes, not JavaScript string length", () => {
  // A reveal carries the reason in the payload; a commit only carries its hash.
  const attempt = signingAttempt({
    ...commitInput,
    mode: "reveal",
    commitNonce: "",
    createdAt: "2026-12-05T22:41:00Z",
    revealSubmissionId: SUBMISSION,
    revealNonce: NONCE,
    reason: "café — 72 % 📈",
  });
  assert.ok(!("error" in attempt));
  if ("error" in attempt) return;
  const utf8 = new TextEncoder().encode(attempt.canonical).length;
  assert.equal(attempt.bytes, utf8);
  assert.ok(utf8 > attempt.canonical.length, "the em dash and the emoji take more bytes than units");
});

test("the same inputs and stamp build the same bytes twice", () => {
  const first = signingAttempt(commitInput);
  const second = signingAttempt({ ...commitInput });
  assert.ok(!("error" in first) && !("error" in second));
  if ("error" in first || "error" in second) return;
  assert.equal(first.canonical, second.canonical);
  assert.equal(first.unsigned.id, second.unsigned.id);
  assert.equal(first.sha, second.sha);
});

test("a frozen stamp before closes_at cannot be signed after it", () => {
  const frozen = "2026-12-05T22:39:59Z";
  assert.equal(signingTimeProblem(question, "commit", frozen, frozen), null);
  // The clock crossed closes_at while the preview stayed open on screen.
  const crossed = signingTimeProblem(question, "commit", "2026-12-05T22:40:00Z", frozen);
  assert.ok(crossed !== null);
  assert.match(crossed ?? "", /commit window is not open/);
  // And the record stamp itself cannot be outside the window either.
  const late = signingTimeProblem(question, "commit", "2026-12-05T22:39:00Z", "2026-12-05T22:40:00Z");
  assert.match(late ?? "", /stamped .*outside the commit window/);
});

test("the reveal window is gated the same way", () => {
  const opened = "2026-12-05T22:40:00Z";
  assert.equal(signingTimeProblem(question, "reveal", opened, opened), null);
  const closed = signingTimeProblem(question, "reveal", "2026-12-05T22:44:00Z", opened);
  assert.match(closed ?? "", /reveal window is not open/);
});

test("the freeze key changes with an input and not with the clock", () => {
  const base = signingKey(commitInput);
  assert.equal(signingKey({ ...commitInput }), base);
  assert.notEqual(signingKey({ ...commitInput, probabilityBp: 7300 }), base);
  assert.notEqual(signingKey({ ...commitInput, reason: "another reason" }), base);
  assert.notEqual(signingKey({ ...commitInput, commitNonce: "a".repeat(64) }), base);
  assert.notEqual(signingKey({ ...commitInput, mode: "reveal" }), base);
});

test("a reveal attempt needs the commit receipt's handle and nonce", () => {
  const missing = signingAttempt({
    ...commitInput,
    mode: "reveal",
    createdAt: "2026-12-05T22:41:00Z",
  });
  assert.ok("error" in missing);
  const reveal = signingAttempt({
    ...commitInput,
    mode: "reveal",
    commitNonce: "",
    createdAt: "2026-12-05T22:41:00Z",
    revealSubmissionId: SUBMISSION,
    revealNonce: NONCE,
  });
  assert.ok(!("error" in reveal));
  if ("error" in reveal) return;
  assert.equal(reveal.kind, "reveal");
  assert.equal(reveal.unsigned.created_at, "2026-12-05T22:41:00Z");
  assert.equal(payloadText(reveal.unsigned), reveal.canonical);
});
