# Price (exchange) settlement — live rehearsal

Status: **settlement path live-verified; the scoring step is covered by a
deterministic test**, because the mechanism's own schema makes a live
commit/reveal window and an already-closed candle mutually exclusive (see
"Constraint" below). Date: 2026-12-06, testnet validator + Gate.io public API.

The record store for this run is committed in `docs/evidence/price-live/`, so the
hashes below can be re-derived from the repository (nothing points at a scratch
directory):

```bash
uv run python -m taotell.cli verify --all --data docs/evidence/price-live
```

Run command (from the repository root):

```bash
scripts/price-live.sh --data docs/evidence/price-live --wait 150
```

Re-running against the committed evidence directory requires
`--reset-evidence`; the script never clears a non-empty `docs/evidence/` path
without that flag (and refuses `data/`, `docs/` and empty paths outright).

The question is a mechanism-valid single price question on Gate.io
`TAO_USDT`, the daily candle that opened `2026-12-04T00:00:00Z`, rule
`close_e8 >= 14000000000`:

```
question_id  tao-usdt-close-14-20261206
domain       chain_id=test (declared in the question file; the signed records
             already carried this domain)
source       exchange=gateio pair=TAO_USDT interval=1d field=close must_be_closed=true
windows      opens 2026-11-20T00:00:00Z, closes 2026-11-28T00:00:00Z,
             reveal_ends 2026-11-30T00:00:00Z, resolves 2026-12-06T00:00:00Z
```

## Real candle

The runtime fetches the candle itself through `taotell.mechanism.gate`
(function-local import; no fixture, no fixture file in the repository):

```
$ uv run python -c "from taotell.mechanism.gate import daily_close, price_e8; \
  c = daily_close('TAO_USDT','2026-12-04'); print(c.close, price_e8(c.close), c.window_closed)"
143.4 14340000000 True
```

Snapshot written by the runtime
(`docs/evidence/price-live/snapshots/test/price/tao-usdt-close-14-20261206.json`):

```
CandleOpen          ["TAO_USDT", "2026-12-04T00:00:00Z"]
CandleClose         ["TAO_USDT", 14340000000]
CandleWindowClosed  ["TAO_USDT", true]
prices.TAO_USDT     {candle_open: 2026-12-04T00:00:00Z, close_e8: 14340000000,
                     window_closed: true, exchange: gateio, pair: TAO_USDT}
sha256       sha256:bb0cff6e5c933ef16f6d85815e901fa5b7de0b038f59c06508543e5f00b3ebae
state_hash   sha256:b7fc8d64f18986f81ed1f4097775c072e202c52d53e4e456552ddd9263d9010c
```

## Live resolution

```
proposed_at   2026-12-06T10:28:24.001Z
finalized_at  2026-12-06T10:28:43.348212Z   (5s demo dispute window)
resolution    sha256:37a7befe7e12338991145a19653d23aa26387a2845fca4d2b93f259f67347295
anchor        block 8600884, hash 0x7f9b257a…, timestamp 2026-12-06T10:28:24.001Z (test)
observed      {"raw": "14340000000", "value": 14340000000}   (matches the Gate.io close)
outcome       1   (14.34 >= 14.00 TAO)
void          false
store.verify  {"ok": true, "problems": [], "journal_lines": 2,
               "journal_head": "sha256:b96a0d1a6eb2d4338a7a38cf67e1fc2453daf70b4663014b6dcd12c05de400ab"}
```

Independent verifier on the committed store:

```
$ uv run python -m taotell.cli verify --all --data docs/evidence/price-live
n_questions=1, ok=false
passing: record_store_and_journal, question_document,
         commit_and_reveal_signatures, unrevealed_commits, resolution_present,
         resolution_signature, resolution_attestation,
         resolution_only_after_resolves_at, snapshot_integrity,
         snapshot_state_hash, resolution_recomputes,
         resolution_has_finalized_at
failing: scores_present ("no scores"), evidence_record_present
         ("runtime store has no evidence join")
```

`resolution_recomputes` **passes**: mechanism re-settles the question from the
committed snapshot (`prices.TAO_USDT.close_e8 = 14340000000`) and gets the same
observed value and outcome. The two failing checks are an artefact of this
rehearsal having no submissions, explained next.

## Constraint (why this rehearsal has no score)

`taotell.mechanism.questions_v2.check_question` requires
`resolution_anchor.candle_open >= reveal_ends_at` — the candle may not even
start before reveals close, otherwise its partial shape is observable early.
Consequently, if the candle is already closed (which is the only way to settle
against a real exchange candle today), the reveal window is necessarily in the
past, so no miner can commit and reveal during a live run. Live settlement with
fresh submissions and a real closed candle cannot both be true; the runtime does
not backdate records to fake it.

The scoring + evidence-join steps of the price path are therefore proven
deterministically instead, with the same code path and a closed-candle fixture:

```
src/taotell/subnet/tests/test_runtime.py::test_price_question_resolves_from_closed_candle
    closed candle 3.25 -> resolution observed 325000000, outcome 1,
    Score brier_bp 676 (p=7400), weight_bp written by the §6 aggregator
src/taotell/subnet/tests/test_runtime.py::test_price_question_with_submissions_scores_and_joins_evidence
    same candle with a signed commit+reveal -> finalized resolution, Score
    brier_bp 676, and the mechanism evidence join
    (evidence/<question_id>.json, n_scores=1, resolution_status=finalized)
src/taotell/subnet/tests/test_runtime.py::test_price_candle_still_open_waits
    an open candle keeps the question in price_waiting (reason candle_not_closed)
    and never resolves
src/taotell/subnet/tests/test_runtime.py::test_chain_voids_when_a_share_denominator_is_zero
    the void path for a missing/zero-denominator source produces a VOID
    resolution with no scores
```

## Risk disclosure for the 12/25 and 01/01 price questions

The wave questions (BTC/USDT candles opening 12/24 and 12/31) have their reveal
window *before* the candle opens and resolve after the candle closes, so in the
live wave they do receive submissions and will produce scores. What has been
exercised live here is the part that can be: the real Gate.io candle fetch,
snapshot commit, proposal, dispute window, finalization and verifier
recomputation. The scoring/evidence-join half of the price path has only been
exercised against a closed-candle fixture, not against a live wave submission.

If Gate.io is unreachable at a wave settlement, `daily_close` raises
`PriceUnavailable`, the runtime keeps the question in `price_waiting` with reason
`candle_not_closed`/`candle_missing`, and — when the question declares the
`exchange_candle_missing` void condition — proposes a VOID resolution instead of
crashing. No price settlement has hit that path live yet.
