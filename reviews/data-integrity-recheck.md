# Re-check — data-integrity P1 fixes

Branch `data-integrity` @ `8f9c137`, rebased on `main` @ `1e7db18` · 2026-12-08 · read-only, tests run.

**Verdict: MERGE YES.** All five checked items PASS. Four low-severity findings (F1–F4), none blocking.

| # | Item | Result |
|---|---|---|
| 1 | P1-1 Score rows carry `chain_id`; §6 documents it | PASS |
| 2 | P1-2 exchange question must declare `chain_id`; shim never invents a venue domain; miner fails | PASS |
| 3 | P1-3 all verifiers compare record domains; legacy tolerance limited | PASS |
| 4 | Rebase integrity (`ff`, `select_resolution`, helper dropped) | PASS |
| 5 | price-live evidence backfill is `chain_id: test` only; verify unchanged | PASS (legitimate, audit gap F3) |
| 6 | `pytest` / `ruff`, five new tests fail pre-fix | PASS |

## 1. P1-1 — Score record domain

`src/taotell/mechanism/scoring.py` `compute_question_scores` now emits `"chain_id": resolution["chain_id"]` on every row.

Score-row writers audited — no writer omits it:

- `mechanism/scoring.py::compute_question_scores` — fixed here.
- `subnet/validator.py::ValidatorService._write_scores` — already had `"chain_id": resolution["chain_id"]` before the branch.
- `subnet/validator.py::_sync_score_weights` — reissues a score by copying `record.items()` minus `id/signature/supersedes`; `chain_id` survives.
- `mechanism/records.py::score_question` — seals rows produced by `compute_question_scores`; inherits the field.
- `mechanism/verify.py:255` builds a dict for comparison only, not a record.

`docs/interfaces.md` §6 example shows `"chain_id": "mainnet"`; §11 invariant 2 states every record carries the question's frozen domain, price resolutions included. Nit: §6 prose itself does not repeat the rule; the example plus §11.2 carry it.

## 2. P1-2 — exchange questions must declare a domain

Empirically (registry `taousdt-close-150-20261225`):

- top-level `chain_id` removed → `['question.chain_id: exchange questions must declare their record domain']`; `validate_question` raises `QuestionSchemaError`.
- unchanged → `[]`.
- chain question `sn42-uids-450-20261224` with `chain_id: "test"` → `['question.chain_id: must equal resolution_source.chain_id']`.

`runtime_question()` behaviour verified by direct call: a domainless exchange question stays domainless (`'chain_id' in effective == False`); chain-sourced questions fall back to source chain then `--network`.

Miner commit for such a question: `build_commit` reads `question["chain_id"]`, so it raises `KeyError: 'chain_id'` before signing; `RuntimeMiner.tick` catches it into `errors` (`{"error": "KeyError: 'chain_id'"}`). Nothing is signed with `--network`. The validator rejects the same question earlier via `check_question` with a clear schema error.

F1 (P3): the miner's operator-facing failure is a raw `KeyError`, not `SubmissionError`/`ProtocolError`; and `test_miner_never_invents_a_domain_for_an_exchange_question` calls `question_chain_id` directly instead of pinning the commit path, so the actual message is untested. Behaviour is correct; ergonomics only.

## 3. P1-3 — record domains are verified

- `protocol.py::verify_reveal` raises `commit signed for another chain` when the commit domain differs. All in-repo callers pass `protocol_question(question)` or `ValidatorService.question`, both guaranteed to carry `chain_id`.
- `submission.py::check_commit_consistency` compares via `question_chain_id`; runs for unrevealed commits too.
- `submission.py::pair_problem` refuses a wrong-domain pair, so `revealed_submissions` never scores it.
- `verify.py::_verify_question` compares the resolution, the snapshot (`chain_id`, falling back to legacy `network`) and every Score record against the frozen domain; the new `record_domain` check fails on any mismatch and feeds `errors`.
- Legacy tolerance: `data/demo` (sealed question, domain `mainnet`) reports `record_domain ok`, detail `legacy sealed evidence: score records predate chain_id`; every other store passes without the note. A wrong value fails even for sealed evidence (the `elif` branch is not gated on `sealed_evidence`).
- The `question_domain is None` skip is not reachable for valid sealed evidence: an exchange question without a domain now fails `validate_question_document` (early return, `ok=false`), and a chain source always carries `resolution_source.chain_id`. So the tolerance is effectively limited to a missing Score field, as claimed.

F2 (P3): `verify_reveal` compares against `question.get("chain_id")` verbatim, while the other three use `question_chain_id`. 16 of the 20 registry questions have no top-level `chain_id` (they declare `resolution_source.chain_id`), so a direct call with a raw registry question would falsely report "commit signed for another chain". In-repo callers are safe; worth aligning if `verify_reveal` is ever exposed to registry questions directly (subnet cannot import mechanism, so this needs a judgement on layering, not a blind fix).

## 4. Rebase integrity

```
$ git merge-base main data-integrity
1e7db182778c65af134c819c5180a759ce5cfbd5      # == main tip → ff-able
$ git log --oneline main..data-integrity
8f9c137 data: close the three contract-review P1 gaps
aebfa36 docs: record the live mainnet price-anchor settlement smoke
d364ea7 runtime: anchor price settlement on the question's declared chain
fe3361a data: declare the record domain for the four price questions
9021d24 data: keep receipt fields on merged submissions, rank finalized resolutions
$ git diff --stat main..data-integrity
33 files changed, 1460 insertions(+), 119 deletions(-)
```

`dataset.py` holds only main's `_resolution_rank` + supersedes-aware `select_resolution`; `git diff main..data-integrity -- src/taotell/api/dataset.py` does not touch that region. Checked every one of the five commits: no other resolution-ranking helper exists anywhere in the rebased history, so the earlier branch-local helper is dropped cleanly (only its prose mention in `reviews/004` remains).

## 5. price-live evidence backfill

Branch diff under `docs/evidence`: only

- `price-live/questions/tao-usdt-close-14-20261206.json` — one added line `"chain_id": "test"`;
- `price-live.md` — two lines recording the domain.

No record, snapshot, journal or score file changed. `verify --all --data docs/evidence/price-live`:

- `question_document` ok, detail `chain_id=test`;
- `record_domain` ok;
- failures exactly `scores_present: "no scores"` and `evidence_record_present: "runtime store has no evidence join"` — the same two expected failures;
- signature, snapshot sha256/state hash and recompute checks all pass.

Legitimacy: **legitimate as an annotation backfill, with an audit gap.** The signed finalized resolution already carries `chain_id: "test"` (`sha256:37a7…`), nothing binds the question-document bytes (plain question file, no `sha256`, no evidence join exists to hash it), and no signed preimage changes. But (a) it is a post-hoc edit of a question at `status: open`, which the frozen-field prose forbids in principle, and (b) because nothing binds that file, this class of edit is invisible to `verify`.

F3 (P3): the domain in the evidence store originated from the operator's `--network` shim at smoke time, not from the question; the backfill makes the document match the only record of truth, so it is the consistent choice. Recommend root treat it as an approved exception and, if evidence question docs are ever edited again, record the pre-edit file digest in `price-live.md`.

## 6. Checks

```
$ uv run pytest -q
480 passed, 7 skipped in 119.46s
$ uv run ruff check .
All checks passed!
```

Five new tests fail on pre-fix behaviour (by assertion):

1. `test_mechanism_score_rows_carry_the_question_domain` — pre-fix rows had no `chain_id` key → `KeyError` on `row["chain_id"]`.
2. `test_schema_rejects_an_exchange_question_without_a_chain_id` — pre-fix `check_question` accepted the question → the error-list and `pytest.raises` assertions both fail.
3. `test_verify_rejects_a_resolution_signed_for_another_domain` — no `record_domain` check pre-fix → `checks["record_domain"]` `KeyError`; the wrong domain was accepted.
4. `test_verify_rejects_a_score_signed_for_another_domain` — same: `KeyError` on the absent check, no domain comparison.
5. `test_verify_rejects_a_commit_signed_for_another_domain` — fails pre-fix on the `"another chain"` message assertion. Note F4: pre-fix the report was *already* `ok=false` for the mutated record (new id breaks the reveal `commit_id`/journal links), so `reviews/004`'s "verification passed (on the previous code)" is inaccurate for this test. The test still discriminates on the message; the review text should be corrected.

## Findings

| ID | Severity | Where | What |
|---|---|---|---|
| F1 | P3 | `subnet/runtime.py` miner commit path | domainless venue question fails as raw `KeyError: 'chain_id'`; correct refusal, poor message; new test does not pin the commit path |
| F2 | P3 | `subnet/protocol.py::verify_reveal` | uses `question.get("chain_id")` instead of the source fallback; safe for in-repo callers, misleading for raw registry questions |
| F3 | P3 | `docs/evidence/price-live.md` | post-hoc question-document edit is legitimate but unaudited; file digest is unbound |
| F4 | P3 (doc) | `reviews/004` | overstates that the commit-domain regression test passed verification pre-fix |

**MERGE YES.** No P1 gap remains; P2-3 (runbook venue failures) was not re-verified — out of scope.
