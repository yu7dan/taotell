# 003 — Live price-anchor smoke (`--network test`, mainnet anchor)

Status: real settlement rehearsal, not evidence · 2026-12-07 · branch
`data-integrity`

Run after the price anchor moved to the question's declared chain:

```sh
scripts/price-live.sh --data data/local/price-live-mainnet --chain-id mainnet \
  --reset --wait 180
```

That script builds a mechanism-valid Gate.io question, runs one validator with
`--network test --netuid 674` and a 5s dispute window, and settles it from the
real live candle. With `--chain-id mainnet` the question declares its record
domain, so the validator reads the anchor block from mainnet RPC while still
scoring on testnet 674.

Real values from the run (the data dir is under the gitignored `data/local/`):

| Field | Value |
|---|---|
| question | `tao-usdt-close-14-20261206` (TAO_USDT close ≥ 140.00 on the 2026-12-04 daily candle) |
| Gate.io candle close | 143.40 (`observed: 14340000000` price_e8, outcome 1) |
| resolution id | `sha256:435d2a19eeef4b02dc571642609c9b6f82fad0b5d2bba3afc7fe1acc1eab382f` |
| resolution status | `finalized` |
| **anchor** | `chain_id=mainnet`, block `9671427`, hash `0xe5bef15f9014c1cd0edec9f38af72e9248efb329b68bb8f2ad5fda195a0bc9fa`, timestamp `2026-12-07T16:35:36Z` |
| snapshot | `snapshots/mainnet/price/tao-usdt-close-14-20261206.json`, sha256 `sha256:d355571429a4b18dc2bc268b9a0b22d056d0cd77b34e7b5f5c97f1d588517fe6`, state_hash `sha256:96f9a10a0e04b23d50b3f7f6fb0f7c165504c3efc47fca780fdff2c6b9d49f44` |
| store | `{"ok": true, "problems": [], "journal_lines": 2, "journal_head": "sha256:18dfe1c6…"}` |
| runtime errors | `[]` |
| evidence errors | `RecordError: … has no scores; run score first` (no submissions; see below) |

`taotell.mechanism.verify.verify_question` on the same store passes every
record/resolution/snapshot check (`record_store_and_journal`,
`question_document`, `resolution_signature`, `resolution_attestation`,
`resolution_only_after_resolves_at`, `snapshot_integrity`,
`snapshot_state_hash`, `resolution_recomputes`,
`resolution_has_finalized_at`). It reports `ok: false` only for
`no scores` / `no evidence record`, which is by design: this rehearsal has no
submissions (its own comment says the scoring-with-submission path is covered by
a synthetic closed-candle test), so no score is fabricated here. The scored,
evidence-joined, `verify_question == ok` path on the mainnet anchor is the
deterministic test
`tests/.../test_runtime.py::test_price_question_anchors_on_its_declared_mainnet`.

The anchor is a real mainnet head read at settlement time (`mainnet` ->
`finney`), not the delivery chain: the delivery chain was not captured
(`captures == []` in the deterministic test) and the question's declared
`chain_id` is what the resolution and snapshot carry.
