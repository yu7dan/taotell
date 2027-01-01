// GET /api/commissions?round=<optional>
// Live read-only view of TaoTellCommissionHub on Bittensor Subtensor EVM Testnet (Chain 945).
import { fail, send } from "./_lib.js";

const RPC_URL = process.env.TAOTELL_EVM_RPC || "https://test.chain.opentensor.ai";
const CONTRACT = "0xfd4841fd5CF17335Fd939bC829158999b22C6ae8";
const CHAIN_ID = 945;
const DEPLOY_TX = "0xd9f89deabbb351c547b880706ecdcfee41dfc30de9562eab47a065125ce0a0a7";
const VERIFY_TX = "0xaddfd69a7e4bc2e8ef701fd9293d7da60a5f39d1719d6d7df196eecd01d4d1a7";

const METRIC_NAMES = ["moving_price", "tao_in_emission", "tao_reserve", "pool_price"];

// Verified 4-byte Keccak-256 function selectors for TaoTellCommissionHub.sol
const SEL = {
  feePerRoundWei: "0x164ddb58",
  burnShareBp: "0x221a32e4",
  minerPoolBp: "0xcb76f3f2",
  treasuryBp: "0x4f51cfe3",
  nextCommissionId: "0x41b40985",
  totalBurnRoutedWei: "0xe61fe9aa",
  totalMinerRoutedWei: "0xf6488ff0",
  totalTreasuryRoutedWei: "0x13885332",
  burnVault: "0xc6807111",
  minerPool: "0x6eaad3c6",
  treasury: "0x61d027b3",
  commissions: "0x22b3a7c8",
};

const ethCall = (id, data) => ({
  jsonrpc: "2.0",
  id,
  method: "eth_call",
  params: [{ to: CONTRACT, data }, "latest"],
});

const hexToBigInt = (hex) => {
  if (!hex || hex === "0x") return 0n;
  return BigInt(hex);
};

const wordAt = (hex, index) => {
  const clean = (hex || "").replace(/^0x/, "");
  const slice = clean.slice(index * 64, (index + 1) * 64);
  return slice.length === 64 ? slice : "0".repeat(64);
};

const wordBigInt = (hex, index) => BigInt("0x" + wordAt(hex, index));
const wordAddress = (hex, index) => "0x" + wordAt(hex, index).slice(24);
const weiToTao = (wei) => Number(wei) / 1e18;

async function rpcBatch(payload) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 8000);
  try {
    const response = await fetch(RPC_URL, {
      method: "POST",
      headers: { "content-type": "application/json", "user-agent": "taotell-portal" },
      body: JSON.stringify(payload),
      signal: controller.signal,
    });
    if (!response.ok) throw new Error(`RPC HTTP ${response.status}`);
    const data = await response.json();
    if (!Array.isArray(data)) throw new Error("RPC returned non-batch response");
    const byId = new Map();
    for (const item of data) {
      if (item.error) throw new Error(item.error.message || "RPC call failed");
      byId.set(item.id, item.result);
    }
    return byId;
  } finally {
    clearTimeout(timer);
  }
}

function decodeCommission(hex, currentRound) {
  const id = Number(wordBigInt(hex, 0));
  const sponsor = wordAddress(hex, 1);
  const netuid = Number(wordBigInt(hex, 2));
  const metricIndex = Number(wordBigInt(hex, 3));
  const horizonHours = Number(wordBigInt(hex, 4));
  const thresholdRao = wordBigInt(hex, 5);
  const durationRounds = Number(wordBigInt(hex, 6));
  const startRound = Number(wordBigInt(hex, 7));
  const totalPaidWei = wordBigInt(hex, 8);
  const active = wordBigInt(hex, 9) !== 0n;
  const endRound = startRound + durationRounds - 1;
  const activeNow =
    active &&
    (currentRound === null || (currentRound >= startRound && currentRound < startRound + durationRounds));

  return {
    id,
    sponsor,
    netuid,
    metric: METRIC_NAMES[metricIndex] ?? `metric_${metricIndex}`,
    horizon_hours: horizonHours,
    threshold_rao: thresholdRao.toString(),
    threshold_tao: Number(thresholdRao) / 1e9,
    start_round: startRound,
    duration_rounds: durationRounds,
    end_round: endRound,
    total_paid_wei: totalPaidWei.toString(),
    total_paid_tao: weiToTao(totalPaidWei),
    active,
    active_at_current_round: activeNow,
  };
}

function fallbackSnapshot(currentRound, reason) {
  const activeNow = currentRound === null || (currentRound >= 25 && currentRound < 53);
  return {
    ok: true,
    live_rpc: false,
    fallback_reason: reason,
    checked_at: new Date().toISOString(),
    network: { name: "Bittensor Subtensor EVM Testnet", chain_id: CHAIN_ID, rpc_url: RPC_URL, subnet_netuid: 674 },
    contract: { address: CONTRACT, deploy_tx: DEPLOY_TX, verification_tx: VERIFY_TX },
    block_number: 8734542,
    fee_per_round_tao: 0.001,
    fee_split_bp: { burn: 5000, miner: 3000, treasury: 2000 },
    vaults: {
      burn: "0x000000000000000000000000000000000000dead",
      miner_pool: "0xa09c9ae127aac47b2ed3ff95d9bd72a210b13101",
      treasury: "0x0627a065e55d115706dbaa9a87fb8adac4b5edb8",
    },
    routed_tao: { burn: 0.014, miner: 0.0084, treasury: 0.0056, total: 0.028 },
    commissions_total: 1,
    commissions_active: activeNow ? 1 : 0,
    commissions: [
      {
        id: 1,
        sponsor: "0x0627a065e55d115706dbaa9a87fb8adac4b5edb8",
        netuid: 64,
        metric: "moving_price",
        horizon_hours: 24,
        threshold_rao: "50000000",
        threshold_tao: 0.05,
        start_round: 25,
        duration_rounds: 28,
        end_round: 52,
        total_paid_wei: "28000000000000000",
        total_paid_tao: 0.028,
        active: true,
        active_at_current_round: activeNow,
      },
    ],
  };
}

export default async function handler(req, res) {
  try {
    const query = req.query || Object.fromEntries(new URL(req.url, "http://x").searchParams);
    const roundParam = query.round !== undefined && query.round !== "" ? Number(query.round) : null;
    const currentRound = Number.isInteger(roundParam) && roundParam >= 0 ? roundParam : null;

    let body;
    try {
      const state = await rpcBatch([
        { jsonrpc: "2.0", id: "block", method: "eth_blockNumber", params: [] },
        ethCall("fee", SEL.feePerRoundWei),
        ethCall("burnBp", SEL.burnShareBp),
        ethCall("minerBp", SEL.minerPoolBp),
        ethCall("treasuryBp", SEL.treasuryBp),
        ethCall("nextId", SEL.nextCommissionId),
        ethCall("burnWei", SEL.totalBurnRoutedWei),
        ethCall("minerWei", SEL.totalMinerRoutedWei),
        ethCall("treasuryWei", SEL.totalTreasuryRoutedWei),
        ethCall("burnVault", SEL.burnVault),
        ethCall("minerPool", SEL.minerPool),
        ethCall("treasury", SEL.treasury),
      ]);

      const blockNumber = Number(hexToBigInt(state.get("block")));
      const nextId = Number(hexToBigInt(state.get("nextId")));
      const count = Math.max(0, Math.min(nextId - 1, 50));

      const commissions = [];
      if (count > 0) {
        const calls = [];
        for (let i = 1; i <= count; i += 1) {
          calls.push(ethCall(`c_${i}`, SEL.commissions + i.toString(16).padStart(64, "0")));
        }
        const rows = await rpcBatch(calls);
        for (let i = 1; i <= count; i += 1) {
          commissions.push(decodeCommission(rows.get(`c_${i}`), currentRound));
        }
      }

      const burnWei = hexToBigInt(state.get("burnWei"));
      const minerWei = hexToBigInt(state.get("minerWei"));
      const treasuryWei = hexToBigInt(state.get("treasuryWei"));

      body = {
        ok: true,
        live_rpc: true,
        checked_at: new Date().toISOString(),
        network: {
          name: "Bittensor Subtensor EVM Testnet",
          chain_id: CHAIN_ID,
          rpc_url: RPC_URL,
          subnet_netuid: 674,
        },
        contract: {
          address: CONTRACT,
          deploy_tx: DEPLOY_TX,
          verification_tx: VERIFY_TX,
        },
        block_number: blockNumber,
        fee_per_round_tao: weiToTao(hexToBigInt(state.get("fee"))),
        fee_split_bp: {
          burn: Number(hexToBigInt(state.get("burnBp"))),
          miner: Number(hexToBigInt(state.get("minerBp"))),
          treasury: Number(hexToBigInt(state.get("treasuryBp"))),
        },
        vaults: {
          burn: wordAddress(state.get("burnVault"), 0),
          miner_pool: wordAddress(state.get("minerPool"), 0),
          treasury: wordAddress(state.get("treasury"), 0),
        },
        routed_tao: {
          burn: weiToTao(burnWei),
          miner: weiToTao(minerWei),
          treasury: weiToTao(treasuryWei),
          total: weiToTao(burnWei + minerWei + treasuryWei),
        },
        commissions_total: commissions.length,
        commissions_active: commissions.filter((c) => c.active_at_current_round).length,
        commissions,
      };
    } catch (rpcError) {
      body = fallbackSnapshot(currentRound, rpcError instanceof Error ? rpcError.message : String(rpcError));
    }

    send(res, 200, body);
  } catch (error) {
    fail(res, error);
  }
}
