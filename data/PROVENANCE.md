# Frozen live-store snapshot (provenance)

This directory contains the **real** live record store exported on
2026-12-19 from the operator's running TaoTell testnet validator store
(`~/Library/Application Support/TaoTell/live/data`) so that a clean checkout
reproduces every number the published board shows:

```sh
uv run taotell verify --all --data data
```

Included, byte-for-byte from that store:

- `records/` - 239 signed Commit/Reveal/Resolution/Score records for the 30
  official questions (20 tournament questions plus the 10 settled daily rounds
  of 9, 10, 14, 15 and 16 Dec 2026; four of those rounds settled honestly with
  zero forecasts)
- `evidence/` - the 10 signed evidence joins
- `journal.jsonl` - the append-only record journal
- `events.jsonl` - the non-evidence operator event log
- `snapshots/test/` - the pinned testnet anchor snapshots referenced by the 10
  daily resolutions
- `questions/` - the same 30 official schema-2 questions already tracked in git

No record, snapshot, signature, hash or number was edited or fabricated. Local
runtime state (`runtime/`, wallet material, logs) is intentionally not
committed. `data/demo/`, `data/archive/v1/`, `docs/evidence/g1/data` and
`docs/evidence/g2/data` remain separate labelled evidence/demo stores and are
not mixed into this live snapshot.

Snapshot fact sheet: 30 questions, 6 miners, 239 signed records, 10 settled
questions, 6 scored questions (the other 4 settled with zero forecasts), 36
scored forecasts, cumulative mean Brier 0.3979, newest record
`2026-12-17T00:00:15Z`.
