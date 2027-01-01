import { useCallback, useEffect, useState } from "react";

export interface OnChainCommission {
  id: number;
  sponsor: string;
  netuid: number;
  metric: string;
  horizon_hours: number;
  threshold_rao: string;
  threshold_tao: number;
  start_round: number;
  duration_rounds: number;
  end_round: number;
  total_paid_wei: string;
  total_paid_tao: number;
  active: boolean;
  active_at_current_round: boolean;
}

export interface CommissionsSnapshot {
  ok: boolean;
  live_rpc: boolean;
  fallback_reason?: string;
  checked_at: string;
  network: {
    name: string;
    chain_id: number;
    rpc_url: string;
    subnet_netuid: number;
  };
  contract: {
    address: string;
    deploy_tx: string;
    verification_tx: string;
  };
  block_number: number;
  fee_per_round_tao: number;
  fee_split_bp: { burn: number; miner: number; treasury: number };
  vaults: { burn: string; miner_pool: string; treasury: string };
  routed_tao: { burn: number; miner: number; treasury: number; total: number };
  commissions_total: number;
  commissions_active: number;
  commissions: OnChainCommission[];
}

export const CHAIN945_ADDRESS = "0xfd4841fd5CF17335Fd939bC829158999b22C6ae8";
export const CHAIN945_RPC = "https://test.chain.opentensor.ai";

const STATIC_SEED: CommissionsSnapshot = {
  ok: true,
  live_rpc: false,
  checked_at: "2026-12-25T00:32:12Z",
  network: {
    name: "Bittensor Subtensor EVM Testnet",
    chain_id: 945,
    rpc_url: CHAIN945_RPC,
    subnet_netuid: 674,
  },
  contract: {
    address: CHAIN945_ADDRESS,
    deploy_tx: "0xd9f89deabbb351c547b880706ecdcfee41dfc30de9562eab47a065125ce0a0a7",
    verification_tx: "0xaddfd69a7e4bc2e8ef701fd9293d7da60a5f39d1719d6d7df196eecd01d4d1a7",
  },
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
  commissions_active: 1,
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
      active_at_current_round: true,
    },
  ],
};

/** Fetch live Chain 945 TaoTellCommissionHub state from /api/commissions (with graceful local fallback). */
export function useCommissions(currentRound: number | null) {
  const [data, setData] = useState<CommissionsSnapshot>(STATIC_SEED);
  const [loading, setLoading] = useState(false);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const qs = currentRound !== null ? `?round=${currentRound}` : "";
      const response = await fetch(`/api/commissions${qs}`, { headers: { accept: "application/json" } });
      if (!response.ok) return;
      const json = (await response.json()) as CommissionsSnapshot;
      if (json && json.ok && Array.isArray(json.commissions)) {
        setData(json);
      }
    } catch {
      // Keep the last known snapshot (or static seed in dev preview without /api).
    } finally {
      setLoading(false);
    }
  }, [currentRound]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return { data, loading, refresh };
}
