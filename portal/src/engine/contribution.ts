/**
 * Contribution scoring, in TypeScript.
 *
 * A line-for-line port of `src/taotell/oracle/contribution.py`. Every value
 * that can exceed 2^53 is a BigInt, every signed division goes through
 * `floorDiv`, and iteration orders are the sorted orders the Python uses, so
 * the two implementations agree bit for bit. `portal/tests/parity.test.ts`
 * checks that on vectors written by the Python code.
 *
 * The browser uses this for two things: the mechanism simulator, and
 * recomputing a published epoch from the bundle on the Verify page.
 */

export const BP = 10000;
export const COEF_ONE = 1_000_000_000n;
const U16_MAX = 65535;

export interface Params {
  z2_num: number;
  z2_den: number;
  rank_z2_num: number;
  rank_z2_den: number;
  rank_min_gain_bp: number;
  min_batches: number;
  min_answered: number;
  full_payout_skill_bp: number;
}

export const DEFAULT_PARAMS: Params = {
  z2_num: 25,
  z2_den: 2,
  rank_z2_num: 4,
  rank_z2_den: 1,
  rank_min_gain_bp: 500,
  min_batches: 20,
  min_answered: 40,
  full_payout_skill_bp: 1000,
};

export interface Resolved {
  question_id: string;
  batch: string;
  reference_bp: number;
  outcome: number;
}

export interface MinerReport {
  hotkey: string;
  answered: number;
  batches: number;
  skill_sum: bigint;
  brier_sum: bigint;
  reference_brier_sum: bigint;
  gate_stat_num: bigint;
  gate_stat_den: bigint;
  eligible: boolean;
  reason: string;
  rank: number;
  coefficient: bigint;
  pay: bigint;
  weight_bp: number;
}

export interface EpochResult {
  questions: number;
  batches: number;
  reference_loss: bigint;
  oracle_loss: bigint;
  skill_bp: number;
  miners_total_bp: number;
  burn_bp: number;
  weights_bp: Record<string, number>;
  miners: Record<string, MinerReport>;
  ranking: string[];
}

/** Python's string ordering is by code point; so is this. */
export function compareText(a: string, b: string): number {
  return a < b ? -1 : a > b ? 1 : 0;
}

/** Floored signed division with a positive denominator. */
export function floorDiv(numerator: bigint, denominator: bigint): bigint {
  if (denominator <= 0n) throw new Error("denominator must be positive");
  const magnitude = numerator < 0n ? -numerator : numerator;
  const quotient = magnitude / denominator;
  if (numerator >= 0n) return quotient;
  return magnitude % denominator === 0n ? -quotient : -quotient - 1n;
}

export function brierUnits(probabilityBp: number, outcome: number): bigint {
  const delta = BigInt(probabilityBp - outcome * BP);
  return delta * delta;
}

/** One-sided batch-clustered t-test that a mean is positive, in integers. */
export function significant(
  batchSums: Map<string, bigint>,
  batchSizes: [string, number][],
  z2Num: number,
  z2Den: number,
): [boolean, bigint, bigint] {
  const count = BigInt(batchSizes.length);
  const means = batchSizes.map(([batch, size]) => floorDiv(batchSums.get(batch) ?? 0n, BigInt(size)));
  let total = 0n;
  for (const mean of means) total += mean;
  if (total <= 0n || count < 2n) return [false, 0n, 0n];
  const left = total * total * count * (count - 1n);
  let right = 0n;
  for (const mean of means) {
    const deviation = count * mean - total;
    right += deviation * deviation;
  }
  return [left * BigInt(z2Den) > BigInt(z2Num) * right, left, right];
}

function seniorityOrder(hotkeys: string[], seniority: Record<string, number>): string[] {
  return [...hotkeys].sort((a, b) => (seniority[b] ?? 0) - (seniority[a] ?? 0) || compareText(a, b));
}

export const SLOT_SECONDS = 12;

/** Unix seconds of a resolution batch id (`rounds.iso` format). */
export function batchTime(batch: string): number {
  const parsed = Date.parse(batch);
  if (Number.isNaN(parsed)) throw new Error(`not a batch id: ${batch}`);
  return Math.floor(parsed / 1000);
}

/**
 * Order eligible miners: seniority, overridden only by a 5% margin plus
 * significance. A miner's rate is its skill per question over the batches
 * resolved since it registered (unanswered counts zero); the paired test runs
 * over the mover's own span.
 */
export function rank(
  hotkeys: string[],
  batchSkill: Map<string, Map<string, bigint>>,
  batchSizes: [string, number][],
  seniority: Record<string, number>,
  params: Params,
): string[] {
  const timeOf = new Map<string, number>();
  let latest = -Infinity;
  for (const [batch] of batchSizes) {
    const t = batchTime(batch);
    timeOf.set(batch, t);
    if (t > latest) latest = t;
  }
  const sortedBatches = batchSizes.map(([batch]) => batch).sort(compareText);
  const sizeOf = new Map<string, number>(batchSizes);
  const spans = new Map<string, string[]>();
  const rates = new Map<string, [bigint, bigint]>();
  for (const hotkey of hotkeys) {
    const start = latest - Math.trunc(seniority[hotkey] ?? 0) * SLOT_SECONDS;
    const span = sortedBatches.filter((batch) => timeOf.get(batch)! > start);
    spans.set(hotkey, span);
    const own = batchSkill.get(hotkey)!;
    let skill = 0n;
    let questions = 0n;
    for (const batch of span) {
      skill += own.get(batch) ?? 0n;
      questions += BigInt(sizeOf.get(batch)!);
    }
    rates.set(hotkey, [skill, questions]);
  }
  const order: string[] = [];
  for (const hotkey of seniorityOrder(hotkeys, seniority)) {
    let position = order.length;
    const own = batchSkill.get(hotkey)!;
    const span = spans.get(hotkey)!;
    const [ownSkill, ownQuestions] = rates.get(hotkey)!;
    while (position > 0 && span.length >= 2) {
      const rival = order[position - 1];
      const [rivalSkill, rivalQuestions] = rates.get(rival)!;
      if (ownQuestions === 0n || rivalQuestions === 0n) break;
      if (ownSkill * rivalQuestions * BigInt(BP) < rivalSkill * ownQuestions * BigInt(BP + params.rank_min_gain_bp))
        break;
      const above = batchSkill.get(rival)!;
      const difference = new Map<string, bigint>();
      const sizes: [string, number][] = [];
      for (const batch of span) {
        difference.set(batch, (own.get(batch) ?? 0n) - (above.get(batch) ?? 0n));
        sizes.push([batch, sizeOf.get(batch)!]);
      }
      if (!significant(difference, sizes, params.rank_z2_num, params.rank_z2_den)[0]) break;
      position -= 1;
    }
    order.splice(position, 0, hotkey);
  }
  return order;
}

/** Scale non-negative integers to sum exactly to `total` (largest remainder). */
export function normalize(raw: Map<string, bigint>, total: number): Map<string, number> {
  let grand = 0n;
  for (const value of raw.values()) grand += value;
  const out = new Map<string, number>();
  if (grand <= 0n || total <= 0) {
    for (const key of raw.keys()) out.set(key, 0);
    return out;
  }
  const big = BigInt(total);
  let assigned = 0;
  for (const [key, value] of raw) {
    const floor = Number((value * big) / grand);
    out.set(key, floor);
    assigned += floor;
  }
  const byRemainder = [...raw.keys()].sort((a, b) => {
    const ra = (raw.get(a)! * big) % grand;
    const rb = (raw.get(b)! * big) % grand;
    return ra === rb ? compareText(a, b) : ra > rb ? -1 : 1;
  });
  for (const key of byRemainder.slice(0, total - assigned)) out.set(key, out.get(key)! + 1);
  return out;
}

export function computeEpoch(
  resolved: Resolved[],
  sheets: Record<string, Record<string, number>>,
  seniorityBlocks: Record<string, number> = {},
  params: Params = DEFAULT_PARAMS,
): EpochResult {
  const questions = [...resolved].sort((a, b) => compareText(a.question_id, b.question_id));
  for (let index = 1; index < questions.length; index += 1)
    if (questions[index].question_id === questions[index - 1].question_id)
      throw new Error("duplicate question_id in the scoring window");
  for (const item of questions)
    if ((item.outcome !== 0 && item.outcome !== 1) || item.reference_bp < 0 || item.reference_bp > BP)
      throw new Error(`malformed resolved question ${item.question_id}`);

  const sizes = new Map<string, number>();
  for (const item of questions) sizes.set(item.batch, (sizes.get(item.batch) ?? 0) + 1);
  const batchSizes = [...sizes.entries()].sort((a, b) => compareText(a[0], b[0]));
  const residual = questions.map((item) => BigInt(item.outcome * BP - item.reference_bp));
  let referenceLoss = 0n;
  for (const value of residual) referenceLoss += value * value;

  const result: EpochResult = {
    questions: questions.length,
    batches: batchSizes.length,
    reference_loss: referenceLoss,
    oracle_loss: referenceLoss,
    skill_bp: 0,
    miners_total_bp: 0,
    burn_bp: BP,
    weights_bp: {},
    miners: {},
    ranking: [],
  };

  const deviations = new Map<string, number[]>();
  const skills = new Map<string, Map<string, bigint>>();
  const signatures = new Map<string, string>();
  for (const hotkey of Object.keys(sheets).sort(compareText)) {
    const sheet = sheets[hotkey];
    const report: MinerReport = {
      hotkey,
      answered: 0,
      batches: 0,
      skill_sum: 0n,
      brier_sum: 0n,
      reference_brier_sum: 0n,
      gate_stat_num: 0n,
      gate_stat_den: 0n,
      eligible: false,
      reason: "",
      rank: 0,
      coefficient: 0n,
      pay: 0n,
      weight_bp: 0,
    };
    const deviation = new Array<number>(questions.length).fill(0);
    const batchSkill = new Map<string, bigint>();
    const answeredBatches = new Set<string>();
    const signature: string[] = [];
    questions.forEach((item, index) => {
      const probability = sheet[item.question_id];
      if (probability === undefined) return;
      if (!Number.isInteger(probability) || probability < 0 || probability > BP)
        throw new Error(`${hotkey}: probability out of range on ${item.question_id}`);
      const own = brierUnits(probability, item.outcome);
      const reference = brierUnits(item.reference_bp, item.outcome);
      report.answered += 1;
      report.brier_sum += own;
      report.reference_brier_sum += reference;
      report.skill_sum += reference - own;
      batchSkill.set(item.batch, (batchSkill.get(item.batch) ?? 0n) + reference - own);
      answeredBatches.add(item.batch);
      deviation[index] = probability - item.reference_bp;
      signature.push(`${item.question_id}=${probability}`);
    });
    report.batches = answeredBatches.size;

    if (batchSizes.length < params.min_batches) {
      report.reason = `window has ${batchSizes.length} batches, needs ${params.min_batches}`;
    } else if (report.answered < params.min_answered) {
      report.reason = `answered ${report.answered}, needs ${params.min_answered}`;
    } else {
      const [passed, left, right] = significant(batchSkill, batchSizes, params.z2_num, params.z2_den);
      report.gate_stat_num = left;
      report.gate_stat_den = right;
      if (left === 0n) report.reason = "no skill over the reference";
      else if (passed) {
        report.eligible = true;
        report.reason = "eligible";
      } else report.reason = "skill not significant";
    }
    result.miners[hotkey] = report;
    if (report.eligible) {
      deviations.set(hotkey, deviation);
      skills.set(hotkey, batchSkill);
      signatures.set(hotkey, signature.join("|"));
    }
  }

  // Identical sheets are one sheet; the most senior identity keeps it.
  const owner = new Map<string, string>();
  for (const hotkey of seniorityOrder([...deviations.keys()], seniorityBlocks)) {
    const signature = signatures.get(hotkey)!;
    const first = owner.get(signature);
    if (first === undefined) owner.set(signature, hotkey);
    else {
      const report = result.miners[hotkey];
      report.eligible = false;
      report.reason = `duplicate of ${first}`;
      deviations.delete(hotkey);
    }
  }

  if (deviations.size > 0 && referenceLoss > 0n) {
    result.ranking = rank([...deviations.keys()].sort(compareText), skills, batchSizes, seniorityBlocks, params);
    let scaled = residual.map((value) => value * COEF_ONE);
    const pays = new Map<string, bigint>();
    result.ranking.forEach((hotkey, index) => {
      const column = deviations.get(hotkey)!.map((value) => BigInt(value));
      const report = result.miners[hotkey];
      report.rank = index + 1;
      let energy = 0n;
      let projection = 0n;
      for (let q = 0; q < column.length; q += 1) {
        energy += column[q] * column[q];
        projection += column[q] * scaled[q];
      }
      if (energy > 0n && projection > 0n) {
        const quotient = projection / energy;
        const coefficient = quotient < COEF_ONE ? quotient : COEF_ONE;
        report.coefficient = coefficient;
        const pay = 2n * coefficient * projection - coefficient * coefficient * energy;
        report.pay = pay > 0n ? pay : 0n;
        if (coefficient > 0n) scaled = scaled.map((value, q) => value - coefficient * column[q]);
      }
      pays.set(hotkey, report.pay);
    });
    let scaledLoss = 0n;
    for (const value of scaled) scaledLoss += value * value;
    result.oracle_loss = scaledLoss / (COEF_ONE * COEF_ONE);
    const removed = referenceLoss > result.oracle_loss ? referenceLoss - result.oracle_loss : 0n;
    result.skill_bp = Number((removed * BigInt(BP)) / referenceLoss);
    let paid = 0n;
    for (const value of pays.values()) paid += value;
    if (paid > 0n && removed > 0n) {
      const share = (removed * BigInt(BP) * BigInt(BP)) / (referenceLoss * BigInt(params.full_payout_skill_bp));
      const total = share < BigInt(BP) ? Number(share) : BP;
      for (const [hotkey, value] of normalize(pays, total)) {
        if (value > 0) {
          result.weights_bp[hotkey] = value;
          result.miners[hotkey].weight_bp = value;
        }
      }
    }
  }
  result.miners_total_bp = Object.values(result.weights_bp).reduce((sum, value) => sum + value, 0);
  result.burn_bp = BP - result.miners_total_bp;
  return result;
}

/** The published oracle probability for one open question. */
export function oracleForecastBp(
  referenceBp: number,
  sheetValues: Record<string, number>,
  coefficients: Record<string, bigint>,
): number {
  let combined = 0n;
  for (const hotkey of Object.keys(coefficients).sort(compareText)) {
    const value = sheetValues[hotkey];
    if (value !== undefined) combined += coefficients[hotkey] * BigInt(value - referenceBp);
  }
  const moved = referenceBp + Number(floorDiv(2n * combined + COEF_ONE, 2n * COEF_ONE));
  return Math.min(9900, Math.max(100, moved));
}

export function toU16(weightsBp: Record<string, number>, burnHotkey: string | null, burnBp: number): Record<string, number> {
  const merged: Record<string, number> = { ...weightsBp };
  if (burnHotkey && burnBp > 0) merged[burnHotkey] = (merged[burnHotkey] ?? 0) + burnBp;
  const out: Record<string, number> = {};
  for (const [hotkey, value] of Object.entries(merged))
    if (value > 0) out[hotkey] = Math.floor((value * U16_MAX + BP / 2) / BP);
  return out;
}
