# TaoTell Commission Hub (Subtensor EVM — Chain 945 / 964)

`src/TaoTellCommissionHub.sol` is the on-chain commercial primitive for TaoTell's
**Commissioned Question Families** revenue leg (see [docs/pitch.md](../docs/pitch.md)).

## Live Testnet Deployment (Subtensor EVM — Chain 945)

| Field | Verified Value |
| --- | --- |
| **Network** | Bittensor Subtensor EVM Testnet (`chainId: 945`, RPC `https://test.chain.opentensor.ai`) |
| **Contract Address** | `0xfd4841fd5CF17335Fd939bC829158999b22C6ae8` |
| **Deploy Transaction** | `0xd9f89deabbb351c547b880706ecdcfee41dfc30de9562eab47a065125ce0a0a7` (Block `8734541`, 4,038 runtime bytes) |
| **Live Smoke-Test Tx** | `0xaddfd69a7e4bc2e8ef701fd9293d7da60a5f39d1719d6d7df196eecd01d4d1a7` (Block `8734542`, `commissionFamily(SN64, moving_price, 24h, 28 rounds)`) |
| **On-Chain Fee Routing Proof** | `0.028 test TAO` split atomically: `0.014 TAO` (`50%`) → `burnVault`, `0.0084 TAO` (`30%`) → `minerPool`, `0.0056 TAO` (`20%`) → `treasury` (with `0.022 TAO` excess auto-refunded) |
| **Full Receipt** | [`deployment-chain945.json`](deployment-chain945.json) |

### Verify On-Chain Yourself (Zero Tooling Needed)

```bash
# Confirm deployed bytecode on Subtensor EVM Testnet (Chain 945)
curl -s https://test.chain.opentensor.ai -H "content-type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"eth_getCode","params":["0xfd4841fd5CF17335Fd939bC829158999b22C6ae8","latest"]}'

# Read live commission #1 (SN64, moving_price, 24h, active rounds 25..52) with Foundry cast
cast call 0xfd4841fd5CF17335Fd939bC829158999b22C6ae8 "isActiveAtRound(uint256,uint32)(bool)" 1 25 \
  --rpc-url https://test.chain.opentensor.ai

cast call 0xfd4841fd5CF17335Fd939bC829158999b22C6ae8 "totalBurnRoutedWei()(uint256)" \
  --rpc-url https://test.chain.opentensor.ai
```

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
# With solc-js
npx --yes solc@0.8.28 --abi --bin --optimize contracts/src/TaoTellCommissionHub.sol

# With Foundry
cd contracts && forge test -vvv
```

## Mainnet vs Testnet Wallet Separation

> **Honesty disclosure:** The Chain 945 deployment uses a dedicated **testnet-only**
> deployer key (`0x0627...EDb8`) and holds zero real-value mainnet funds. When
> deploying to Bittensor Mainnet (Subtensor EVM Chain 964), `burnVault`,
> `minerPool`, and `treasury` are passed as constructor arguments pointing to
> production multisig / hardware / protocol addresses. No mainnet contract is
> deployed today and there are zero paying customers; Bittensor Subtensor
> (`NetUID 674`) remains the sole consensus and weight-setting layer.
