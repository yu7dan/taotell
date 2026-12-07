/**
 * The browser encoder must produce the mechanism's exact bytes.
 *
 * `tests/fixtures/canonical/*.json` is written by Python
 * (`uv run python tests/mechanism/canonical_fixtures.py`) and checked there by
 * `tests/mechanism/test_canonical_fixtures.py`. This test reads the same files
 * and reproduces them byte for byte, then rebuilds the pinned record bodies
 * with the code /mine signs. If either side drifts, one of the two tests fails
 * before a miner can export an unverifiable receipt.
 *
 * Run: npm test  (or: node --test tests/canonical.test.ts)
 */

import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { test } from "node:test";

import {
  CanonicalError,
  canonicalBytes,
  canonicalJson,
  digest,
  sha256Hex,
  sha256Tag,
} from "../lib/canonical.ts";
import {
  attachSignature,
  buildCommitBody,
  buildReceipt,
  buildRevealBody,
  commitHash,
  commitPreimage,
  payloadOf,
  payloadText,
  receiptFileName,
  receiptText,
  RECEIPT_KIND,
  unsignedRecord,
  type CommitInput,
  type RevealInput,
} from "../lib/receipt.ts";

const FIXTURE_DIR = path.resolve(import.meta.dirname, "..", "..", "tests", "fixtures", "canonical");

type Fixture = {
  name: string;
  note: string;
  value: unknown;
  canonical_json: string;
  sha256: string;
  builder?: Record<string, unknown>;
};

function fixtures(): Fixture[] {
  const files = fs
    .readdirSync(FIXTURE_DIR)
    .filter((name) => name.endsWith(".json"))
    .sort();
  assert.ok(files.length >= 7, `expected the canonical fixture set in ${FIXTURE_DIR}`);
  return files.map((name) => JSON.parse(fs.readFileSync(path.join(FIXTURE_DIR, name), "utf8")) as Fixture);
}

function fixture(name: string): Fixture {
  const found = fixtures().find((item) => item.name === name);
  assert.ok(found, `missing fixture ${name}`);
  return found;
}

test("every fixture is reproduced byte for byte", () => {
  for (const item of fixtures()) {
    assert.equal(canonicalJson(item.value), item.canonical_json, `${item.name}: canonical text`);
    assert.equal(sha256Tag(canonicalBytes(item.value)), item.sha256, `${item.name}: sha256`);
    assert.equal(digest(item.value), item.sha256, `${item.name}: digest`);
    assert.deepEqual(
      JSON.parse(item.canonical_json),
      JSON.parse(JSON.stringify(item.value).normalize("NFC")),
      `${item.name}: canonical JSON re-parses`,
    );
  }
});

test("sha256 matches the published test vectors", () => {
  const encode = (text: string) => new TextEncoder().encode(text);
  assert.equal(sha256Hex(new Uint8Array()), "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
  assert.equal(sha256Hex(encode("abc")), "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
  assert.equal(
    sha256Hex(encode("abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq")),
    "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1",
  );
});

test("the commit preimage hashes to the commit the record carries", () => {
  const preimage = fixture("commit-preimage");
  const record = fixture("commit-record-body");
  assert.equal(digest(preimage.value), preimage.sha256);
  const value = record.value as { commit: string; chain_id: string; question_id: string; miner_hotkey: string };
  assert.equal(value.commit, preimage.sha256);
  const built = commitHash({
    chainId: value.chain_id,
    questionId: value.question_id,
    minerHotkey: value.miner_hotkey,
    probabilityBp: (preimage.value as { probability_bp: number }).probability_bp,
    reason: (preimage.value as { reason: string }).reason,
    nonce: (preimage.value as { nonce: string }).nonce,
  });
  assert.equal(built, value.commit);
});

test("the console builds the pinned commit record body", () => {
  const item = fixture("commit-record-body");
  const input = item.builder as unknown as CommitInput;
  const body = buildCommitBody(input);
  const signed = item.value as Record<string, unknown> & { id: string };
  const expectedBody = { ...signed } as Record<string, unknown>;
  delete expectedBody.id;
  assert.deepEqual(body, expectedBody);
  const unsigned = unsignedRecord(body);
  assert.equal(unsigned.id, signed.id);
  assert.equal(payloadText(unsigned), item.canonical_json);
  assert.equal(sha256Tag(payloadOf(unsigned)), item.sha256);
});

test("the console builds the pinned reveal record body", () => {
  const item = fixture("reveal-record-body");
  const input = item.builder as unknown as RevealInput;
  const body = buildRevealBody(input);
  const signed = item.value as Record<string, unknown> & { id: string };
  const expectedBody = { ...signed } as Record<string, unknown>;
  delete expectedBody.id;
  assert.deepEqual(body, expectedBody);
  const unsigned = unsignedRecord(body);
  assert.equal(unsigned.id, signed.id);
  assert.equal(payloadText(unsigned), item.canonical_json);
});

test("a receipt seals the pinned bytes, and the signature block names them", () => {
  const item = fixture("commit-record-body");
  const input = item.builder as unknown as CommitInput;
  const unsigned = unsignedRecord(buildCommitBody(input));
  const record = attachSignature(unsigned, {
    signerHotkey: input.minerHotkey,
    signatureHex: `0x${"ab".repeat(64)}`,
  });
  assert.equal(record.signature.scheme, "sr25519");
  assert.equal(record.signature.payload_sha256, item.sha256);
  const receipt = buildReceipt({
    record,
    network: {
      question_chain_id: input.chainId,
      question_genesis_hash: "0x2f0555cc76fc2840a25a6ea3b9637146806f1f44b090c175ffde2a7e5ab36c03",
      question_label: "Bittensor mainnet (finney)",
      scoring_chain_id: "test",
      scoring_netuid: 674,
      scoring_genesis_hash: "0x8f9cf856bf558a14440e75569c9e58594757048d7b3a84b5d25f6bd978263105",
    },
    preimage: commitPreimage(input),
  });
  assert.equal(receipt.kind, RECEIPT_KIND);
  assert.equal(receipt.receipt_id, digest(record));
  assert.deepEqual(receipt.preimage, fixture("commit-preimage").value);
  assert.match(receiptFileName(record), /^taotell-commit-[a-z0-9-]+-[0-9a-f]{12}\.json$/);
  const reparsed = JSON.parse(receiptText(receipt));
  assert.equal(reparsed.receipt_id, receipt.receipt_id);
  assert.equal(reparsed.record.signature.payload_sha256, item.sha256);
});

test("floats, undefined and unsafe integers are refused, not rounded", () => {
  assert.throws(() => canonicalJson({ probability: 0.72 }), CanonicalError);
  assert.throws(() => canonicalJson({ missing: undefined }), CanonicalError);
  assert.throws(() => canonicalJson({ big: Number.MAX_SAFE_INTEGER + 1 }), CanonicalError);
  assert.throws(() => canonicalJson({ date: new Date() }), CanonicalError);
  assert.equal(canonicalJson({ probability_bp: 7200 }), '{"probability_bp":7200}');
});
