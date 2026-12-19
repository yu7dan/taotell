import { useEffect, useRef, useState } from "react";

/** The read model published by `taotell oracle export` (see src/taotell/oracle/export.py). */

export type Source = "live" | "replay";

export interface Anchor {
  chain: string;
  block: number;
  hash: string;
  timestamp_ms: number;
}

export interface Rung {
  id: string;
  rung: "m25" | "m08" | "z00" | "p08" | "p25";
  title: string;
  threshold: string;
  reference_bp: number;
  oracle_bp: number | null;
  answers: number;
  outcome: 0 | 1 | null;
  resolved: boolean;
}

export interface Ladder {
  netuid: number;
  metric: Metric;
  horizon: number;
  base_value: string;
  scale_ppm: number;
  resolves_at: string;
  rungs: Rung[];
}

export type Metric = "moving_price" | "tao_in_emission" | "tao_reserve" | "pool_price";

export interface RoundView {
  index: number;
  phase: Phase;
  opens_at: string;
  closes_at: string;
  reveals_at: string;
  reveal_round: number;
  open_anchor: Anchor;
  close_anchor: Anchor | null;
  resolve_anchors: Record<string, Anchor>;
  questions: number;
  sealed: string[] | null;
  admitted: string[] | null;
  rejected: Record<string, string> | null;
  drand_signature: string | null;
  ladders: Ladder[];
}

export type Phase = "scheduled" | "open" | "sealed" | "revealed" | "resolved";

export interface RoundRow {
  index: number;
  phase: Phase;
  opens_at: string;
  closes_at: string;
  reveals_at: string;
  questions: number;
  sealed: number | null;
  admitted: number | null;
  rejected: Record<string, string> | null;
  resolved_horizons: number[];
}

export interface MinerRow {
  hotkey: string;
  uid: number | null;
  registered_at: number | null;
  role: string | null;
  sealed: number;
  admitted: number;
  rejected: number;
  last_rejection: { round: number; reason: string } | null;
  scored_answers: number;
  brier: number | null;
  reference_brier: number | null;
  skill: number | null;
  gate: string | null;
  eligible: boolean;
  coefficient: number;
  weight_bp: number;
}

export interface FamilyRow {
  family: string;
  metric: Metric;
  horizon: number;
  questions: number;
  reference_brier: number | null;
  oracle_brier: number | null;
}

export interface EpochPoint {
  batch: string;
  questions: number;
  batches: number;
  skill_bp: number;
  burn_bp: number;
  weights_bp: Record<string, number>;
  eligible: string[];
}

export interface Summary {
  updated_at: string;
  replay: boolean;
  netuid: number;
  scoring_network: string;
  data_network: string;
  schedule: {
    genesis: string;
    period_hours: number;
    commit_window_minutes: number;
    horizons_hours: number[];
  };
  scoring: Record<string, number>;
  status: {
    open_round: number | null;
    open_round_closes_at: string | null;
    next_round: number;
    next_round_opens_at: string;
    rounds: number;
    questions: number;
    resolved: number;
    sheets_admitted: number;
    sheets_rejected: number;
  };
  epoch: {
    batch: string;
    window_from: string;
    questions: number;
    batches: number;
    skill_bp: number;
    miners_total_bp: number;
    burn_bp: number;
    burn_hotkey: string | null;
    weights_bp: Record<string, number>;
    weights_u16: Record<string, number>;
    inputs_digest: string;
  } | null;
  weights_on_chain: { block: number; extrinsic: string | null; epoch: number; uids: Record<string, number> } | null;
  miners: MinerRow[];
  families: FamilyRow[];
  calibration: { from_bp: number; to_bp: number; n: number; mean_forecast_bp: number | null; observed_bp: number | null }[];
  history: EpochPoint[];
  rounds: RoundRow[];
}

const POLL_MS = 30_000;

export function dataUrl(source: Source, path: string): string {
  return `/data/${source}/${path}`;
}

export interface Loaded<T> {
  data: T | null;
  error: string | null;
  /** True while a refresh is in flight and older data is still shown. */
  stale: boolean;
}

/** Fetch JSON and keep it fresh. The previous value stays on screen during a
 * refresh (no skeleton flash) and after a failed one. */
export function useJson<T>(url: string | null, poll = true): Loaded<T> {
  const [state, setState] = useState<Loaded<T>>({ data: null, error: null, stale: false });
  const current = useRef<string | null>(null);

  useEffect(() => {
    if (!url) {
      setState({ data: null, error: null, stale: false });
      return;
    }
    let cancelled = false;
    const changed = current.current !== url;
    current.current = url;
    if (changed) setState((previous) => ({ data: null, error: null, stale: previous.data !== null }));

    const load = async () => {
      try {
        const response = await fetch(url, { cache: "no-store" });
        if (!response.ok) throw new Error(response.status === 404 ? "not published yet" : `HTTP ${response.status}`);
        const data = (await response.json()) as T;
        if (!cancelled) setState({ data, error: null, stale: false });
      } catch (error) {
        if (!cancelled)
          setState((previous) => ({
            data: changed ? null : previous.data,
            error: error instanceof Error ? error.message : String(error),
            stale: false,
          }));
      }
    };
    void load();
    if (!poll) return () => void (cancelled = true);
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") void load();
    }, POLL_MS);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [url, poll]);

  return state;
}

export function useSummary(source: Source): Loaded<Summary> {
  return useJson<Summary>(dataUrl(source, "summary.json"), source === "live");
}

export function useRound(source: Source, index: number | null): Loaded<RoundView> {
  const url = index === null ? null : dataUrl(source, `rounds/${String(index).padStart(5, "0")}.json`);
  return useJson<RoundView>(url, source === "live");
}

/** A clock that ticks once a second, for countdowns. In a replay the clock is
 * frozen at the read model's own time so phases stay consistent with it. */
export function useNow(frozen?: string): number {
  const [now, setNow] = useState(() => (frozen ? Date.parse(frozen) : Date.now()));
  useEffect(() => {
    if (frozen) {
      setNow(Date.parse(frozen));
      return;
    }
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [frozen]);
  return now;
}
