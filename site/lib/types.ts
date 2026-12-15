/** Types for the build-time JSON exported by `taotell build-site --format json`.
 *
 * Shapes are the ones `src/taotell/api/export.py` writes; the Python module is
 * the source of truth and this file only names it for the renderer. Optional
 * fields are optional because the exporter omits a value when the store has no
 * record for it — a page must show an empty state, not a guessed number.
 */

export type ChainRef = {
  chain_id: string;
  label: string;
  genesis_hash: string;
  rpc: string | null;
  explorer: string | null;
  checked_at: string;
  role?: string;
};

/** The public series a question belongs to. A file without the field is a
 * tournament question, so every pre-existing question keeps its series. */
export type Series = "tournament" | "daily";

export type QuestionNetwork = {
  kind: "chain" | "exchange" | "unknown";
  chain_id: string | null;
  label: string;
  genesis_hash: string | null;
  explorer: string | null;
  rpc: string | null;
  source: string;
  signable: boolean;
  signable_note?: string;
};

export type QuestionRow = {
  id: string;
  title: string;
  category: string;
  category_label: string;
  category_slug: string;
  series: Series;
  closes_at: string | null;
  closes_at_short: string | null;
  opens_at: string | null;
  status: string;
  status_label: string;
  raw_status: string;
  consensus: number | null;
  consensus_pct: string;
  participants: number;
  forecasts_total: number;
  has_resolution: boolean;
  network: QuestionNetwork;
};

export type Wave = {
  /** `tournament` groups are waves; `daily` groups are one opening date. */
  kind: Series;
  label: string;
  opens_at: string | null;
  questions: number;
  settles: string | null;
  later: { date: string; questions: number }[];
};

export type NextEvent = {
  kind: "upcoming" | "open" | "settled";
  kind_label: Series | null;
  label: string | null;
  opens_at: string | null;
  settles: string | null;
  questions: number;
  text: string;
};

export type Counts = {
  questions: number;
  scheduled: number;
  open: number;
  locked: number;
  resolving: number;
  resolved: number;
  void: number;
  awaiting: number;
  settled: number;
  scored_questions: number;
  forecasts: number;
  miners: number;
};

/** The frozen `GET /health` envelope (`build/api/health.json`, also shipped as
 * `out/api/health.json`). It is the one place the export states the size of the
 * whole record store — questions, miners, signed records and settlements — so
 * a headline stat card reads it instead of counting a projection and hoping. */
export type HealthPayload = {
  ok: boolean;
  updated_at: string | null;
  next_cursor: string | null;
  data: {
    status: string;
    questions: number;
    records: number;
    settled: number;
    scored_questions: number;
    miners: number;
    skipped_files: number;
    updated_at: string | null;
  };
};

export type EvidenceItem = {
  kind: string;
  label: string;
  detail: string;
  href: string | null;
};

export type Settlement = {
  question_id: string;
  title: string;
  outcome: number | null;
  outcome_label: string;
  status: string | null;
  finalized_at: string | null;
  proposed_at: string | null;
  dispute_window_ends_at: string | null;
  anchor_block: number | null;
  anchor_hash: string | null;
  snapshot_sha256: string | null;
  observed: string | null;
  n_scores: number;
  mean_brier: number | null;
  mean_score: number | null;
};

export type AttackCheck = {
  name: string;
  status: string;
  status_label: string;
  simulated: boolean;
  summary: string;
  evidence: string;
};

export type StatusPayload = {
  schema: number;
  generated_at: string;
  label: string | null;
  updated_at: string | null;
  now: string | null;
  counts: Counts;
  waves: Wave[];
  next_event: NextEvent | null;
  first_scores: { start: string; end: string } | null;
  last_settlement: Settlement | null;
  settlements: number;
  sample_settlement: SampleSettlement | null;
  network: {
    network?: string;
    netuid?: number;
    registered_block?: number;
    registration_extrinsic?: string;
    subnet_started_extrinsic?: string;
    miner_uid?: number;
    miner_extrinsic?: string;
    weights_state?: string;
    weights_extrinsic?: string;
    weights_reveal_block?: number;
    weights_reveal_block_hash?: string;
    weights_revealed_at?: string;
    weights_revealed_row?: string;
  };
  chains: {
    scoring: ChainRef;
    data: ChainRef;
    checked_at: string;
  };
  weights: { state: string; label: string; detail: string; source: string };
  evidence: EvidenceItem[];
  scoreboard: {
    settled_questions: number;
    scored_questions: number;
    scores: number;
    first_settlement: string | null;
  };
  verify: { record_store: string; g1_sample: string };
  limits: string[];
  sources: { name: string; detail: string }[];
  attacks: {
    checks: AttackCheck[];
    source: string | null;
    generated_at: string | null;
  };
  warnings: string[];
};

export type QuestionsPayload = {
  schema: number;
  generated_at: string;
  label: string | null;
  updated_at: string | null;
  now: string | null;
  counts: Counts;
  waves: Wave[];
  next_event: NextEvent | null;
  questions: QuestionRow[];
};

export type ScoreRow = {
  id: string;
  title: string;
  outcome: number;
  at: string;
  n: number;
  mean_brier: number;
  category: string;
  category_label: string;
};

export type CalibrationBin = {
  index: number;
  label: string;
  n: number;
  predicted: number;
  observed: number;
};

export type CategoryRow = {
  category: string;
  category_label: string;
  n: number;
  hit_rate: number | null;
  mean_brier: number | null;
};

export type LeaderRow = {
  miner_hotkey: string;
  n: number;
  mean_score: number | null;
  mean_brier: number | null;
  ranked: boolean;
};

export type ScoresPayload = {
  schema: number;
  generated_at: string;
  label: string | null;
  updated_at: string | null;
  now: string | null;
  /** Finalized resolutions (including zero-forecast rounds). */
  settled_questions: number;
  /** Settled questions with at least one scored forecast; matches per_question/cumulative. */
  scored_questions: number;
  scores: number;
  min_ranked_questions: number;
  first_settlement: string | null;
  calibration: CalibrationBin[];
  per_question: ScoreRow[];
  categories: CategoryRow[];
  leaderboard: LeaderRow[];
  cumulative: {
    index: number;
    question_id: string;
    at: string;
    mean_brier: number;
  }[];
};

export type Rule = { label: string; value: string };

export type TimelineItem = {
  label: string;
  at: string | null;
  state: "done" | "active" | "pending";
};

export type HistogramBin = {
  index: number;
  label: string;
  from: number;
  to: number;
  count: number;
};

export type QuestionDetail = {
  schema: number;
  generated_at: string;
  id: string;
  network: QuestionNetwork;
  scoring_chain: ChainRef;
  question: {
    id: string;
    title: string;
    category: string;
    opens_at: string;
    closes_at: string;
    reveal_ends_at: string;
    resolves_at: string;
    /** A file without `series` is a tournament question. */
    series: Series;
    chain_id?: string;
    resolution_source: Record<string, unknown>;
    resolution_anchor: Record<string, unknown>;
    resolution_rule: Record<string, unknown>;
    void_conditions: Record<string, unknown>[];
    status: string;
  };
  status: string;
  status_label: string;
  series: Series;
  raw_status: string;
  category_label: string;
  category_slug: string;
  closes_at_short: string | null;
  reveal_ends_at_short: string | null;
  resolves_at_short: string | null;
  settlement_date: string;
  consensus: {
    median: number | null;
    mean: number | null;
    p25: number | null;
    p75: number | null;
    iqr: number | null;
    n: number;
    total_stake_tao: number | null;
    stake_mode: string;
  };
  forecasts_total: number;
  revealed_total: number;
  unrevealed_total: number;
  histogram: HistogramBin[];
  rules: Rule[];
  void_conditions: string[];
  timeline: TimelineItem[];
  settlement: {
    outcome: number | null;
    outcome_label: string;
    void: boolean;
    observed: { raw?: string; value?: number };
    anchor: { block_number?: number; block_hash?: string; block_time?: string };
    snapshot: { path?: string; sha256?: string; state_hash?: string };
    status: string | null;
    proposed_at: string | null;
    finalized_at: string | null;
    attestations: number;
    n_scores: number;
  } | null;
  scores: { miner_hotkey: string; probability: number | null; brier: number | null; score: number | null }[];
  miner_entry: {
    note: string;
    commit: string;
    reveal: string;
    status: string;
  };
};

export type SampleSettlement = {
  source: string;
  verify: string;
  settlement: Settlement;
  question: QuestionDetail["question"];
  rules: Rule[];
  timeline: TimelineItem[];
  histogram: HistogramBin[];
  consensus: QuestionDetail["consensus"];
  revealed_total: number;
  commits: {
    miner_hotkey: string;
    submission_id: string | null;
    commit: string | null;
    committed_at: string | null;
    version: number | null;
  }[];
  reveals: {
    miner_hotkey: string;
    probability: number | null;
    probability_bp: number | null;
    submission_id: string | null;
    nonce: string | null;
    reason: string | null;
    revealed_at: string | null;
  }[];
  score_records: {
    miner_hotkey: string;
    probability: number | null;
    brier: number | null;
    score: number | null;
    stake_tao: number | null;
    weight: number | null;
    computed_at: string | null;
  }[];
};
