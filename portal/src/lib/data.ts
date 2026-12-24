import { createContext, useContext, useEffect, useRef, useState } from "react";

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
  oracle_active?: boolean;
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
  /** A short name the operator gave its own hotkey; null for everyone else. */
  label: string | null;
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
  /** The same miner inside the latest epoch's scoring window. */
  rank: number;
  epoch_answered: number;
  epoch_skill: number | null;
  /** Share of everything the walk paid, in basis points. */
  pay_bp: number;
}

export interface FamilyRow {
  family: string;
  metric: Metric;
  horizon: number;
  questions: number;
  scored_questions?: number;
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
    inputs: number;
  } | null;
  weights_on_chain: { block: number; extrinsic: string | null; epoch: number | null; uids: Record<string, number> } | null;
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

    let ready = false;
    const load = async () => {
      try {
        const response = await fetch(url, { cache: "no-store" });
        if (!response.ok) throw new Error(response.status === 404 ? "not published yet" : `HTTP ${response.status}`);
        const data = (await response.json()) as T;
        ready = true;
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
    // A first load that fails (a dropped connection, a deployment switching over)
    // is retried a few times on its own; waiting for the next poll would leave a
    // page empty for half a minute, or for good in a background tab.
    let retry = 0;
    let tries = 0;
    const first = async () => {
      await load();
      if (cancelled || ready) return;
      tries += 1;
      if (tries < 5) retry = window.setTimeout(() => void first(), 1500 * tries);
    };
    void first();
    if (!poll)
      return () => {
        cancelled = true;
        window.clearTimeout(retry);
      };
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") void load();
    }, POLL_MS);
    return () => {
      cancelled = true;
      window.clearTimeout(retry);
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

/* --- the rest of the read model ------------------------------------------- */

export interface SubnetRow {
  netuid: number;
  round: number;
  rounds: number;
  resolved: number;
  scored_resolved?: number;
  oracle_brier: number | null;
  reference_brier: number | null;
  families: Record<string, { base_value: string; oracle_bp: number | null; reference_bp: number; scale_ppm: number }>;
}

export function useSubnets(source: Source): Loaded<{ subnets: SubnetRow[]; updated_at: string }> {
  return useJson(dataUrl(source, "subnets.json"), source === "live");
}

/** Attack-lab results and the three-rule comparison, regenerated by CI (scripts/portal-evidence.py). */
export interface Evidence {
  comparison: {
    single: Record<RuleKey, number>;
    rows: Record<string, Record<RuleKey, number>>;
    titles: Record<string, string>;
  };
  lab: {
    seeds: number[];
    questions: number;
    batches: number;
    passed: boolean;
    single_identity_share: number;
    honest_only: { burn: number; oracle_skill_bp: number; shares: Record<string, number> };
    rows: { key?: string; title: string; defense: string; attacker_share: number; single_share: number; best_honest_share: number; bound: number; passed: boolean }[];
  };
  backtest: Record<string, unknown>;
  params: Record<string, number>;
}

export type RuleKey = "brier-floor" | "proportional" | "contribution";

export function useEvidence(): Loaded<Evidence> {
  return useJson<Evidence>("/data/evidence.json", false);
}

/** Display names from chain identity (scripts/portal-names.py). Never part of a question or a score. */
export function useNames(): Record<string, string> {
  return useJson<Record<string, string>>("/data/names.json", false).data ?? {};
}

/** What to call a miner on screen: its declared label, a short replay name, or a shortened hotkey. */
export const minerName = (miner: { hotkey: string; label?: string | null }): string =>
  miner.label || (miner.hotkey.length > 20 ? `${miner.hotkey.slice(0, 6)}…${miner.hotkey.slice(-4)}` : miner.hotkey);

export const nameOf = (names: Record<string, string>, netuid: number): string => names[String(netuid)] || `Subnet ${netuid}`;

export const familyKey = (metric: string, horizon: number): string => `${metric}:${horizon}`;

/** Latest round whose sheets have been opened (its ladders carry the oracle's numbers), or the latest of all. */
export function latestReadable(summary: Summary): number | null {
  const opened = summary.rounds.filter((row) => row.phase === "revealed" || row.phase === "resolved");
  const pick = opened.length ? opened[opened.length - 1] : summary.rounds[summary.rounds.length - 1];
  return pick ? pick.index : null;
}

/* --- what every page reads ------------------------------------------------- */

export interface Data {
  /** The source the app shows: the live season once it has a scored epoch, the replay until then, or the visitor's choice. */
  source: Source;
  setSource: (source: Source) => void;
  summary: Summary;
  live: Summary | null;
  replay: Summary | null;
  names: Record<string, string>;
  /** Milliseconds; ticks once a second. */
  now: number;
}

export const DataContext = createContext<Data | null>(null);

export function useData(): Data {
  const value = useContext(DataContext);
  if (!value) throw new Error("useData outside DataContext");
  return value;
}
