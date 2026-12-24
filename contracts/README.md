# TaoTell Commission Hub (Subtensor EVM — Chain 945 / 964)

`src/TaoTellCommissionHub.sol` is the on-chain commercial primitive for TaoTell's
**Commissioned Question Families** revenue leg (see [docs/pitch.md](../docs/pitch.md)).

## What it does

- **Permissionless commissioning:** A subnet owner, staker, or protocol calls
  `commissionFamily(netuid, metric, horizonHours, thresholdRao, startRound, durationRounds)`
  paying `feePerRoundWei * durationRounds` in native TAO on Subtensor EVM.
- **Deterministic validator ingestion:** Active commissions are readable via
  `commissionIdsForNetuid(netuid)` and `isActiveAtRound(id, roundIndex)` and
  emitted via `FamilyCommissioned(...)`, so independent validators ingest the
  exact same commissioned questions without a centralized API.
- **Transparent fee routing:** Default 50 / 30 / 20 split:
  - `50%` (`burnShareBp = 5000`) → `burnVault` (Alpha buyback / burn)
  - `30%` (`minerPoolBp = 3000`) → `minerPool` (supplemental miner bounty pool)
  - `20%` (`treasuryBp = 2000`) → `treasury` (archive & validator ops)

## Compile & Test

```bash
# With solc-js (verified in this repo)
npx --yes solc --abi --bin --optimize contracts/src/TaoTellCommissionHub.sol

# With Foundry
cd contracts && forge test -vvv
```

## Deploy to Subtensor EVM Testnet (Chain 945)

```bash
forge create src/TaoTellCommissionHub.sol:TaoTellCommissionHub \
  --rpc-url https://test.chain.opentensor.ai \
  --private-key "$EVM_PRIVATE_KEY" \
  --constructor-args "$BURN_VAULT" "$MINER_POOL" "$TREASURY" 10000000000000000
```

> **Honesty disclosure:** This contract is a verified, compiled commercial
> prototype ready for Chain 945 testnet deployment. No mainnet contract is
> deployed and there are zero paying customers today; Bittensor Subtensor
> (`NetUID 674`) remains the sole consensus and weight-setting layer.
