# 004 — Fixes for the data-integrity contract review (P1-1, P1-2, P1-3, P2-3)

Status: implemented, awaiting omp re-review · 2026-12-07 · branch `data-integrity`

Responds to `reviews/data-integrity-contract-review.md` (verdict MERGE NO). The
three P1 gaps are fixed and pinned by tests; P2-3 (venue failure handling) is in
the runbook. P2-1/2/4/5/6 are not in this change (P2-4's note nit was corrected
in `reviews/003`).

## P1-1 — mechanism Score records carry the record domain

`src/taotell/mechanism/scoring.py`: every row from `compute_question_scores`
now has `"chain_id": resolution["chain_id"]`, so `taotell score` (the manual
12/25 repair path) seals scores with the same domain as the runtime path
(`subnet/validator.py` already did). `docs/interfaces.md` §6 shows the field.

Test: `test_mechanism_score_rows_carry_the_question_domain`
(`tests/mechanism/test_mechanism_scoring.py`) — a mainnet question yields
`chain_id == "mainnet"` on every row.

## P1-2 — an exchange question must declare its domain

`src/taotell/mechanism/questions_v2.py` `check_question` now errors with
`question.chain_id: exchange questions must declare their record domain` when
`resolution_source.kind == "exchange"` and no top-level `chain_id` is present.
The runtime shim was moved into one `runtime_question()` helper: it fills the
domain only for a **chain-sourced runtime-built question** (source chain, then
`--network`), and never invents one for a venue source. Both the validator and
miner reload paths use it, and the validator already refuses the question in
`check_question`; a domainless venue question in the miner now fails at
`question_chain_id`/commit instead of being signed for `--network`.

Fixtures and data:

- `price_question()` in `src/taotell/subnet/tests/test_runtime.py` declares
  `"chain_id": "test"`; the miner test that pinned the old `--network`
  injection now pins the refusal
  (`test_miner_never_invents_a_domain_for_an_exchange_question`).
- `scripts/price-live.sh` defaults `--chain-id` to `test` (the delivery network)
  so a re-run declares the domain; `--chain-id mainnet` still exercises the
  registry's mainnet anchor path.
- `docs/evidence/price-live/questions/tao-usdt-close-14-20261206.json` gains
  `"chain_id": "test"`: the committed rehearsal question predates the required
  field while its signed resolution already carries `chain_id: "test"`. Only
  that question document changed; no record, snapshot, journal line or hash was
  touched, and the documented `verify --all --data docs/evidence/price-live`
  still reports the same `question_document` pass and the same two expected
  failures (`no scores`, `no evidence record`). Without this backfill the
  committed evidence store would fail the new schema.

### Audit: the price-live question backfill (F3)

The edit is exactly one added line, `"chain_id": "test",`, in
`docs/evidence/price-live/questions/tao-usdt-close-14-20261206.json`
(commit `8f9c137`). Before and after, SHA-256 of that file:

| | SHA-256 |
|---|---|
| before (`8f9c137^`, the pre-backfill file) | `a038b303f3bf415f42dc8916668ab21757fc3317286f2ab85f1d0954bb672a8a` |
| after (`8f9c137`) | `02f704dd722d80598b4231d363f37e8465c9ad9c4ad1177873c6e977165d022c` |

`git diff 8f9c137^ 8f9c137 -- docs/evidence/price-live` shows one insertion in
that question document (plus the two prose lines in `price-live.md`); no file
under `records/`, `snapshots/`, `journal.jsonl` or `evidence/` changed.

Why this is compliant and auditable:

- the signed, finalized resolution `sha256:37a7…` and its snapshot already carry
  `chain_id: "test"`; the document now matches the only record of truth, instead
  of claiming no domain at all;
- nothing content-addresses this question document: it is a plain runtime
  question (no `sha256` seal), the store has no `evidence/<id>.json` join to
  hash it, and the journal chains record ids only — so no signature, preimage or
  published hash changes;
- `verify --all --data docs/evidence/price-live` still reports
  `question_document` ok with `chain_id=test`, `record_domain` ok, and exactly
  the two expected failures (`scores_present: "no scores"`,
  `evidence_record_present: "runtime store has no evidence join"`);
- it is a *rehearsal* evidence question, not one of the twenty registry files,
  and it was `status: open` when edited. The registry's frozen-field rule would
  forbid that for an official question; for this store the alternative is a
  document that fails the current schema. Treat it as an approved exception,
  and record the digest here so the edit is visible to `verify` (which cannot
  see it by construction).

Test: `test_schema_rejects_an_exchange_question_without_a_chain_id`
(`tests/mechanism/test_questions_v2.py`).

## P1-3 — verification checks the record domain

- `src/taotell/subnet/protocol.py` `verify_reveal` raises
  `commit signed for another chain` when `commit_record["chain_id"]` differs
  from the question's domain.
- `src/taotell/mechanism/submission.py`: `check_commit_consistency` reports the
  same mismatch for revealed **and unrevealed** commits; `pair_problem` refuses a
  wrong-domain pair, so `revealed_submissions` never scores it.
- `src/taotell/mechanism/verify.py`: the `question_document` detail uses
  `question_chain_id(question)` (so the mainnet price questions no longer print
  `chain_id=None`), and a `record_domain` check compares the resolution, the
  source snapshot (`chain_id`, falling back to the legacy `network` field) and
  every Score record against the frozen domain. A mismatch always fails.
  Sealed legacy evidence (the `data/demo` store) predates the Score field; its
  missing `chain_id` is tolerated (with a note in the check detail) because the
  signed record is immutable, but a wrong value still fails. Plain runtime
  stores must carry the field.

Regression tests (the three requested):

- `test_verify_rejects_a_commit_signed_for_another_domain`
- `test_verify_rejects_a_resolution_signed_for_another_domain`
- `test_verify_rejects_a_score_signed_for_another_domain`

All three live in `tests/mechanism/test_end_to_end.py`; each re-signs the record
with the real key over the wrong domain, so the signature is valid and the
failure can only be the domain comparison.

Correction (review F4): the resolution and score tests fail on the pre-fix code
because no `record_domain` check existed and the wrong domain was accepted. The
commit test is different — the mutated record already made the pre-fix report
`ok=false` (its new id breaks the reveal `commit_id`/journal links), so it pins
the `"another chain"` message and the signature check, not the overall `ok`.
Pre-fix it still fails, on that message assertion.

## P2-3 — Gate.io failures in the runbook

`docs/runbook.md` pre-flight now probes `daily_close("TAO_USDT", …)` and
`BTC_USDT`, and says to re-probe Gate.io **and** mainnet on 12/24 (the 12/16
probe does not prove the settlement-day candle). Incidents distinguish:

- half candle (`window_closed=false`) → `price_waiting: candle_not_closed`,
  re-checked each poll, finalization slips past 02:05Z; not a VOID;
- empty candle (`has no daily candle`) → terminal VOID proposed at the first
  tick after 00:05Z and finalized at ~02:05Z, no scores/weights, no retry can
  recover it;
- venue unreachable (HTTP/network) → generic error, retried, not a VOID.

## P3 polish (`data-polish`, 2026-12-08)

Follow-up to the re-check (F1/F2/F3/F4), branched from `main` `8f9c137`:

- **F1 — clear refusal instead of a bare `KeyError`.** The domain rule now lives
  in `subnet.protocol.question_domain()` and `build_commit` uses it, so a
  domainless venue question raises
  `ProtocolError("invalid_question", "question has no chain_id; refusing to sign
  (exchange source)")` before anything is signed. The runtime miner reports that
  code/message in its tick errors (no `KeyError: 'chain_id'`), and
  `taotell miner commit` exits **2** with
  `SubmissionError: question has no chain_id; refusing to sign (exchange
  source)` via the shared rule. Tests:
  `test_cli_commit_refuses_a_domainless_exchange_question`
  (`tests/mechanism/test_cli.py`) and
  `test_miner_refuses_to_sign_a_domainless_exchange_question`
  (`src/taotell/subnet/tests/test_runtime.py`).
- **F2 — one domain rule, no drift.** `mechanism.submission.question_chain_id`
  now delegates to `subnet.protocol.question_domain`, and `verify_reveal` calls
  the same helper, so a raw registry question that declares the domain only as
  `resolution_source.chain_id` verifies cleanly instead of falsely failing.
  Tests: `test_verify_reveal_reads_the_source_chain_fallback` and
  `test_question_domain_is_one_rule_for_chain_and_exchange_questions`
  (`src/taotell/subnet/tests/test_protocol.py`), plus
  `test_question_chain_id_is_the_shared_protocol_rule`
  (`tests/mechanism/test_submission.py`) which checks all 20 registry questions
  resolve to the same value on both paths.
- **F3.** The price-live backfill audit is above (digests + rationale).
- **F4.** The pre-fix wording in P1-3 is corrected above.

## Verification

- `uv run pytest -q`: **485 passed, 7 skipped** (five new tests in the P3
  polish, on top of the five P1 tests; `uv run ruff check .` clean). Rebased onto
  `main` `1e7db18` earlier (M2 site + the pending-resolution verify work); the
  dataset's resolution selection now uses main's `select_resolution` (which
  follows `supersedes`), so the earlier `resolution_rank` helper was dropped and
  the dataset tests were re-run against main's implementation.
- `verify_all` on the committed stores after the change:
  `docs/evidence/g1/data` ok, `docs/evidence/g2/data` ok (6 questions),
  `data/demo` ok (legacy sealed scores tolerated),
  `docs/evidence/price-live` unchanged (`ok=false` only for its expected
  `no scores` / `no evidence record`).
