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
with the real key over the wrong domain, so the failure is the domain check,
not a broken signature. They fail on the previous code (verification passed).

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

## Verification

- `uv run pytest -q`: **480 passed, 7 skipped** (five new tests in this change;
  `uv run ruff check .` clean). Rebased onto `main` `1e7db18` (M2 site + the
  pending-resolution verify work) after the review; the dataset's resolution
  selection now uses main's `select_resolution` (which follows `supersedes`), so
  the earlier `resolution_rank` helper was dropped and the dataset tests were
  re-run against main's implementation.
- `verify_all` on the committed stores after the change:
  `docs/evidence/g1/data` ok, `docs/evidence/g2/data` ok (6 questions),
  `data/demo` ok (legacy sealed scores tolerated),
  `docs/evidence/price-live` unchanged (`ok=false` only for its expected
  `no scores` / `no evidence record`).
