# Backtest dataset

`finney-sections.json.gz` holds 110 consecutive state sections of Bittensor
mainnet (finney), 1800 blocks (6 hours) apart, from block 9,562,005 to block
9,758,205 (2026-11-22 to 2026-12-19 UTC).

Each section carries, for every registered subnet except root, the raw storage
values the question factory reads at a pinned block:

| field | storage item | unit |
| --- | --- | --- |
| `tao` | `SubtensorModule.SubnetTAO` | rao |
| `alpha` | `SubtensorModule.SubnetAlphaIn` | rao |
| `moving_price_bits` | `SubtensorModule.SubnetMovingPrice` | I96F32 bits |
| `tao_in_emission` | `SubtensorModule.SubnetTaoInEmission` | rao per block |
| `registered_at` | `SubtensorModule.NetworkRegisteredAt` | block |

Every section also records its block hash and `Timestamp.Now`, so any value can
be checked against an archive node with one `state_queryStorageAt` call.

Source: `wss://archive.chain.opentensor.ai:443`, read on 2026-12-20.
sha256 of the uncompressed JSON:
`77d2bc6630aeacfae6cf2253c8db45bbe19ffce5707c4a40968c0b7bc68b97da`.

Run the backtest:

```bash
uv run --extra miner python -m taotell.oracle.backtest
```

## Extended 60-day set

`finney-sections-60d.json.gz` holds 240 consecutive sections in the same format,
1,800 blocks (6 hours) apart, from block 9,328,121 to block 9,758,205
(2026-10-20 to 2026-12-19 UTC). It extends the 110-section set with 130 earlier
sections; the 110 sections above are its last 110 entries, byte for byte.

Collected on 2026-12-24 with `taotell oracle history --sections 129`, stepping
back 6 hours at a time from block 9,562,005. sha256 of the uncompressed JSON:
`6be6969cdaebe4b03a4226b9a96ff77147ebf13207e36e49dae7aeaea6f69951`.

```bash
uv run --extra miner python -m taotell.oracle.backtest --data data/oracle/backtest/finney-sections-60d.json.gz
```
