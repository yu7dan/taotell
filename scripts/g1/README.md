# G1 scripts — NetUID birth certificate

These scripts produce the evidence in `docs/evidence/g1.md`. Each one prints a
single JSON object so its output can be pasted into the evidence log verbatim.

| Step | Script | What it proves |
|---|---|---|
| 1 | `01-connect.py` | endpoint reachable, wallet balances, subnet count, registration cost |
| 2 | `02-register-subnet.py` | our NetUID exists (netuid + block hash + extrinsic id) |
| 3 | `03-register-neurons.py` | validator and miner hotkeys have UIDs on that NetUID |
| 4 | `04-e2e-forecast.py` | commit → reveal → chain-read resolution → score → weights |
| 5 | `05-start-subnet.py` | subnet activated so epochs and weights run |

`localnet.sh` starts a local subtensor chain (three authorities, RPC on
`127.0.0.1:9944`) for development evidence. It never claims to be the public
testnet.

## Public testnet (needs funded wallet)

```bash
uv run python scripts/g1/01-connect.py --network test --wallet-name taotell
uv run python scripts/g1/02-register-subnet.py --network test --wallet-name taotell --confirm
uv run python scripts/g1/03-register-neurons.py --network test --netuid <N> \
    --wallet-name taotell --hotkeys validator,miner --confirm
uv run python scripts/g1/05-start-subnet.py --network test --netuid <N> --confirm
uv run python scripts/g1/04-e2e-forecast.py --network test --netuid <N> \
    --wallet-name taotell --miner-wallet-name taotell --miner-hotkey miner \
    --probability-bp 8000 --set-weights --out docs/evidence/g1-e2e-testnet.json
```

## Local chain (development evidence)

```bash
# once: build the node with the localnet features (Rust 1.89, protoc required)
cargo build --release -p node-subtensor \
  --features "pow-faucet metadata-hash fast-runtime" \
  --target-dir /tmp/subtensor/target/fast-runtime

scripts/g1/localnet.sh start
uv run python scripts/g1/01-connect.py --network ws://127.0.0.1:9944 --key-uri //Alice
uv run python scripts/g1/02-register-subnet.py --network ws://127.0.0.1:9944 \
    --key-uri //Alice --confirm
uv run python scripts/g1/03-register-neurons.py --network ws://127.0.0.1:9944 \
    --netuid <N> --key-uri //Alice --hotkeys --confirm
uv run python scripts/g1/05-start-subnet.py --network ws://127.0.0.1:9944 \
    --netuid <N> --key-uri //Alice --confirm
uv run python scripts/g1/04-e2e-forecast.py --network ws://127.0.0.1:9944 \
    --chain-id local --netuid <N> --key-uri //Alice --miner-key-uri //Bob \
    --probability-bp 8000 --set-weights
scripts/g1/localnet.sh stop
```

Notes:

- `04-e2e-forecast.py` waits `3 × --window-seconds` (default 30s = 90s total)
  so commit, close, reveal and resolution happen in the right order.
- `--weight-rule bootstrap` uses the clearly labelled `g1-dev` rule because the
  frozen v1 rule (contract §6) only ranks miners with five finalized questions.
  With `--weight-rule contract` a single-question run produces no weights.
- Records land in `--data-dir` (default `data/local/g1`, gitignored) as
  append-only JSON plus a hash-chained `journal.jsonl`; `store.verify()` runs at
  the end of every E2E report.
