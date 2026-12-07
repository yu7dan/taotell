# 001 — Price questions have no signature domain (`chain_id`)

Status: **approved (option c) and implemented** · 2026-12-07 · branch `data-integrity`

## What is wrong

Four of the twenty registry questions are settled from a Gate.io daily candle:

```
data/questions/btcusdt-close-45000-20261225.json   resolution_source.kind = exchange
data/questions/btcusdt-close-48000-20270101.json   resolution_source.kind = exchange
data/questions/taousdt-close-150-20261225.json     resolution_source.kind = exchange
data/questions/taousdt-close-160-20270101.json     resolution_source.kind = exchange
```

None of them carries a `chain_id` at the top level or in `resolution_source`,
while contract v2 §2 puts `chain_id` in the commit preimage

```
commit = sha256(canonical_json({
  domain, chain_id, question_id, miner_hotkey, probability_bp, reason, nonce
}))
```

and §7 says `chain_id` is inside every signed payload "to prevent cross-network
replay". `mechanism.submission.question_chain_id()` therefore raises for these
four, and the M1 site reports `signable: false` with the contract reason.

Two existing behaviours make this worse if it is patched with a guess:

- `subnet/runtime.py` already injects `chain_id = --network` for any question
  without a source chain, and `subnet/validator.py` rejects a record "signed for
  another chain". So a testnet rehearsal and a mainnet run already sign the same
  frozen question with different domains, and the mechanism path signs with
  none.
- `mechanism/resolution.py` writes `"chain_id": source.get("chain_id", "mainnet")`,
  so an exchange resolution is silently labelled `mainnet` even though the
  observation came from a venue. That is a fabricated domain claim, not a
  resolved one.

`chain_id` has to mean one thing in every signed record. The options below are
the contract-consistent ways to make it mean something for venue questions.

## Options

### (a) Venue anchor inside the signature domain

For venue-sourced questions, sign `venue_id` + `symbol` + `close_at` instead of
`chain_id`, e.g.

```
domain, venue_id: "gateio", symbol: "TAO_USDT", close_at: "2026-12-24T00:00:00Z", ...
```

- Pros: the signed payload names the actual observation source; no chain is
  implied anywhere.
- Cons: the commit preimage stops being one shape, so `build_commit`,
  `commit_hash`, `pair_problem`, `verify` and every external verifier must
  branch on the question's source kind; the domain no longer names the network,
  so §7's cross-network replay protection is lost for these questions (a
  testnet commit and a mainnet commit for the same question hash identically).
  It also contradicts the live runtime, which anchors a price resolution on a
  real block of the delivery chain and requires `anchor.chain_id ==
  question.chain_id`.
- Migration: a new preimage shape is a schema change. No published price
  commit, reveal, resolution or score exists today (verified: `data/` and
  `docs/evidence/` contain only chain-question records), so no evidence would
  need re-signing, but every reader would need the second shape forever.

### (b) Reserved chain-id namespace for off-chain sources

Derive `chain_id = "venue:gateio"` from `resolution_source.exchange` and reserve
the `venue:` prefix in the contract as "no chain, this venue is the source".

- Pros: one preimage shape; deterministic from the frozen file, so every
  operator derives the same value; honest that there is no chain; no question
  file edit.
- Cons: same replay-protection loss as (a) — the value says nothing about the
  network; the value cannot collide with `mainnet`/`testnet`/`test`, so
  `CHAIN_IDS` needs an explicit carve-out; and the runtime's block-anchored
  price resolution (`anchor.chain_id == question.chain_id`) would have to claim
  a venue domain while pinning a delivery-chain block. Fixing that is a
  behaviour change in the delivery path, not a data-reader change.
- Migration: no published price evidence to re-sign, but it changes what the
  live runtime must write for price questions and needs a contract note.

### (c) Explicit, frozen, question-level `chain_id` — recommended

Make the top-level `chain_id` part of the frozen question document (§1) for
every question, not only for chain sources:

- the 16 chain questions already satisfy it (`chain_id = "mainnet"`, equal to
  `resolution_source.chain_id`);
- the 4 price questions declare the network whose record set they belong to
  (here `mainnet`, the registry's network, which is also what
  `resolution.py` already writes);
- `question_chain_id()` reads only that frozen field and refuses anything else;
  `resolution.py`'s `mainnet` fallback is deleted; the runtime's `--network`
  injection becomes a temporary shim for runtime-built questions and can go
  once every file declares the field.

`chain_id` here means "the network this signed record belongs to" (the replay
domain), not "where the observation came from". The observation source is
already pinned separately and unambiguously by `resolution_source` (exchange,
pair, candle open, must-be-closed) plus the source snapshot in the resolution.

Why it beats (a) and (b):

- the value is part of the immutable question, so a miner, an operator and a
  third-party verifier all sign or check the same domain without guessing;
- the commit preimage is unchanged — no new shape, no schema bump;
- replay protection stays network-scoped (§7) instead of being reduced to a
  venue tag;
- it is the only option that closes the actual finding: after it, the site can
  show a real `chain_id` for all twenty questions instead of `signable: false`.

## Migration impact of (c)

Already-published evidence: **none changes.**

- No price question has a commit, reveal, resolution or score in `data/`,
  `docs/evidence/` or the frozen `web/api/` payloads (only questions and empty
  record lists). Nothing is re-signed and no record id changes.
- The G1 evidence store carries its own chain-question copy; it is untouched.
- The baseline seal (`data/baselines/mainnet/9659014.json`) content-addresses the
  pinned chain/candle state, not the question files.

The 20 frozen questions:

- the 16 chain questions are byte-identical;
- the 4 price questions gain one line, `"chain_id": "mainnet"`. Their frozen
  payload hash changes, but they are `status: draft`, so the contract invariant
  "after `open`, no field except `status` changes" is not violated;
- `questions_v2.check_question` must accept the optional top-level key (it
  already accepts it for runtime questions by popping it);
- the frozen `web/api/` JSON for these four is stale until that legacy API is
  regenerated (frozen by policy, M4).

Code that follows: delete the `"mainnet"` default in `resolution.py`, read the
field in `question_chain_id`, drop the runtime fallback for these files, flip
site v2's `signable`, and add a price-question commit test vector.

## Implementation (approved 2026-12-07)

Option (c) is implemented on `data-integrity`:

- `data/questions/{btcusdt,taousdt}-close-*.json` (four files) gain exactly one
  line, `"chain_id": "mainnet"`. They were `draft` before `open`, so the
  immutable-after-open rule is not bent. The other sixteen files are
  byte-identical.
- `questions_v2.check_question` accepts `chain_id` as an optional frozen field;
  it must be one of `mainnet`/`testnet`/`test`, and on a chain question it must
  equal `resolution_source.chain_id`.
- `submission.question_chain_id` reads only the frozen document: the top-level
  field, else `resolution_source.chain_id` for a chain question that omits it;
  a mismatch is an error and a question with neither is refused. Nothing is
  derived from the venue.
- `resolution.resolve` no longer hard-codes a `"mainnet"` default; it uses the
  same `question_chain_id`.
- `subnet/runtime.py` still injects `--network` for runtime-built questions and
  now says so in a comment; a declared registry value wins (`setdefault`).
- `api.export.question_network` reports a price question as `kind: "exchange"`
  (venue is the value source) with the declared domain and its genesis hash, and
  `signable: true`; only a question with no declared domain stays unsignable.
- `docs/interfaces.md` §1/§7/§11 records the semantics: `chain_id` is the record
  domain, `resolution_source` remains the observation source, and the
  cross-network replay rule is unchanged.

Tests: `uv run pytest -q` gives 468 passed, 7 skipped (eight new tests in this
change); `uv run ruff check .` is clean. The price question's commit and reveal
are verified against `commit_hash(chain_id="mainnet", ...)`, so the vector pins
both the preimage and the domain.

Migration: no published evidence needs re-signing. No signed record in `data/`,
`docs/evidence/` or the G1 store refers to a price question; the baseline seal
covers the pinned block/candle state, not the question files. The frozen
`web/api/` price payloads are stale until that legacy API is regenerated (they
carry no signatures or hashes, so nothing is re-signed).

Price settlement follows the same rule: the validator registers, scores and
pushes weights on its delivery network (`--network test`, NetUID 674), but the
price question's anchor block is read from the question's declared `chain_id`
(`mainnet` -> `finney`) and the snapshot is written under
`snapshots/<chain>/price/`. If that RPC is unreachable, or answers with another
chain id, the settlement aborts with `price anchor unavailable on <chain>` and
is reported; it never falls back to the delivery chain and never relabels the
record. `scripts/price-live.sh --chain-id mainnet` is the live rehearsal for
that path, and `tests/.../test_runtime.py::test_price_question_anchors_on_its_declared_mainnet`
is the deterministic end-to-end test (resolution -> score -> verify).
