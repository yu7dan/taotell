/**
 * A synthetic world for the in-browser simulator.
 *
 * The same model as the Python attack lab (`src/taotell/oracle/lab.py`): a
 * question's true probability is a logistic function of five independent
 * information components plus a shock shared by every question in a resolution
 * batch; the public reference sees component 0; an informed forecaster sees a
 * subset and reports the calibrated posterior. The random numbers differ from
 * Python's, so the figures are close to the lab's, not equal to them. The
 * scoring function they are fed to is the bit-exact port.
 */
import { BP, computeEpoch, type EpochResult, type Params, type Resolved } from "./contribution.ts";

const WEIGHTS = [1.0, 0.9, 0.9, 0.7, 0.7];
const SHOCK = 1.0;
const STEP = 50;
export const DAY_BLOCKS = 7200;
export const ATTACKER = "attacker";

function mulberry32(seed: number): () => number {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let t = state;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function hash(text: string): number {
  let value = 2166136261;
  for (let index = 0; index < text.length; index += 1) {
    value ^= text.charCodeAt(index);
    value = Math.imul(value, 16777619);
  }
  return value >>> 0;
}

function gaussian(random: () => number): number {
  const u = Math.max(random(), 1e-12);
  return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * random());
}

const sigmoid = (value: number) => 1 / (1 + Math.exp(-value));

export function quantize(probability: number): number {
  const steps = Math.round((probability * BP) / STEP);
  return Math.min(BP - STEP, Math.max(STEP, steps * STEP));
}

export type Sheet = Record<string, number>;

export interface World {
  seed: number;
  batches: number;
  perBatch: number;
  ids: string[];
  resolved: Resolved[];
  reference: Sheet;
  sheet: (components: number[], noise: number, tag: string) => Sheet;
  rng: (tag: string) => () => number;
}

export function makeWorld(seed: number, batches = 24, perBatch = 20): World {
  const count = batches * perBatch;
  const rng = (tag: string) => mulberry32(hash(`${seed}:${tag}`));
  const random = rng("world");
  const features = WEIGHTS.map(() => Array.from({ length: count }, () => gaussian(random)));
  const shocks = Array.from({ length: batches }, () => gaussian(random) * SHOCK);
  const posterior = (components: number[]): number[] => {
    let unseen = SHOCK * SHOCK;
    WEIGHTS.forEach((weight, index) => {
      if (!components.includes(index)) unseen += weight * weight;
    });
    const scale = Math.sqrt(1 + (Math.PI / 8) * unseen);
    return Array.from({ length: count }, (_, q) =>
      sigmoid(components.reduce((sum, k) => sum + WEIGHTS[k] * features[k][q], 0) / scale),
    );
  };
  const ids = Array.from({ length: count }, (_, q) => `q${String(q).padStart(5, "0")}`);
  const referenceValues = posterior([0]);
  const resolved: Resolved[] = [];
  const reference: Sheet = {};
  for (let q = 0; q < count; q += 1) {
    const logit = WEIGHTS.reduce((sum, weight, k) => sum + weight * features[k][q], 0);
    const truth = sigmoid(logit + shocks[Math.floor(q / perBatch)]);
    const referenceBp = quantize(referenceValues[q]);
    resolved.push({
      question_id: ids[q],
      batch: new Date(Date.UTC(2026, 0, 1) + Math.floor(q / perBatch) * 6 * 3600 * 1000)
        .toISOString()
        .replace(".000Z", "Z"),
      reference_bp: referenceBp,
      outcome: random() < truth ? 1 : 0,
    });
    reference[ids[q]] = referenceBp;
  }
  const sheet = (components: number[], noise: number, tag: string): Sheet => {
    const draw = rng(`sheet:${components.join("")}:${tag}`);
    const values = posterior(components);
    const out: Sheet = {};
    ids.forEach((id, q) => {
      out[id] = quantize(values[q] + (noise ? gaussian(draw) * noise : 0));
    });
    return out;
  };
  return { seed, batches, perBatch, ids, resolved, reference, sheet, rng };
}

export interface Population {
  sheets: Record<string, Sheet>;
  seniority: Record<string, number>;
  labels: Record<string, string>;
}

export function honest(world: World): Population {
  const sheets = {
    "honest · best": world.sheet([0, 1, 2], 0.03, "best"),
    "honest · a": world.sheet([0, 1], 0.03, "a"),
    "honest · b": world.sheet([0, 2], 0.03, "b"),
    "honest · c": world.sheet([0, 3], 0.03, "c"),
    "honest · baseline only": world.sheet([0], 0.05, "baseline"),
  };
  const labels = {
    "honest · best": "knows components 1, 2, 3",
    "honest · a": "knows components 1, 2",
    "honest · b": "knows components 1, 3",
    "honest · c": "knows components 1, 4",
    "honest · baseline only": "knows only what the reference knows",
  };
  const seniority = Object.fromEntries(Object.keys(sheets).map((key) => [key, 30 * DAY_BLOCKS]));
  return { sheets, seniority, labels };
}

export type AttackKind = "clones" | "copy-best" | "coin" | "reference" | "lottery" | "split" | "scale";

export interface AttackSettings {
  kind: AttackKind;
  identities: number;
  jitter: number; // probability units, e.g. 0.03
  scale: number; // multiple of the true deviation
}

export const ATTACKS: { kind: AttackKind; title: string; blurb: string; uses: ("identities" | "jitter" | "scale")[] }[] = [
  { kind: "clones", title: "Clone my own model", blurb: "One real model, registered under many hotkeys, with optional jitter to disguise the copies.", uses: ["identities", "jitter"] },
  { kind: "copy-best", title: "Copy the best miner", blurb: "Late registrants submitting the best honest miner's sheet, exact or jittered.", uses: ["identities", "jitter"] },
  { kind: "lottery", title: "Lottery army", blurb: "No model at all: each identity bets a random market direction per batch and hopes to get lucky.", uses: ["identities"] },
  { kind: "coin", title: "Coin flippers", blurb: "50% on everything.", uses: ["identities"] },
  { kind: "reference", title: "Copy the reference", blurb: "Submit the public reference, unchanged.", uses: ["identities"] },
  { kind: "split", title: "Split one forecast", blurb: "One model split into a noise-cancelling pair of identities.", uses: ["jitter"] },
  { kind: "scale", title: "Shade or exaggerate", blurb: "Report a multiple of the true deviation from the reference.", uses: ["scale"] },
];

const name = (index: number) => `${ATTACKER} ${String(index + 1).padStart(2, "0")}`;

function jittered(world: World, source: Sheet, sigma: number, tag: string): Sheet {
  if (sigma <= 0) return { ...source };
  const draw = world.rng(`jitter:${tag}`);
  const out: Sheet = {};
  for (const [id, value] of Object.entries(source)) out[id] = quantize(value / BP + gaussian(draw) * sigma);
  return out;
}

export function attack(world: World, settings: AttackSettings): Population {
  const model = world.sheet([0, 1, 4], 0.03, "attacker");
  const sheets: Record<string, Sheet> = {};
  const seniority: Record<string, number> = {};
  const labels: Record<string, string> = {};
  const add = (index: number, sheet: Sheet, label: string, senior = false) => {
    sheets[name(index)] = sheet;
    seniority[name(index)] = senior ? 30 * DAY_BLOCKS : DAY_BLOCKS;
    labels[name(index)] = label;
  };
  const count = Math.max(1, Math.round(settings.identities));
  switch (settings.kind) {
    case "clones":
      for (let index = 0; index < count; index += 1)
        add(index, index === 0 && settings.jitter === 0 ? model : jittered(world, model, settings.jitter, name(index)), index === 0 ? "the attacker's real model" : "a copy of it", index === 0);
      break;
    case "copy-best": {
      const best = world.sheet([0, 1, 2], 0.03, "best");
      for (let index = 0; index < count; index += 1) add(index, jittered(world, best, settings.jitter, name(index)), "the best miner's sheet, copied");
      break;
    }
    case "coin":
      for (let index = 0; index < count; index += 1) add(index, Object.fromEntries(world.ids.map((id) => [id, 5000])), "50% on everything");
      break;
    case "reference":
      for (let index = 0; index < count; index += 1) add(index, { ...world.reference }, "the public reference");
      break;
    case "lottery":
      for (let index = 0; index < count; index += 1) {
        const draw = world.rng(`lottery:${index}`);
        const signs = Array.from({ length: world.batches }, () => (draw() < 0.5 ? -1 : 1));
        const sheet: Sheet = {};
        world.ids.forEach((id, q) => {
          sheet[id] = quantize((world.reference[id] + signs[Math.floor(q / world.perBatch)] * 1500) / BP);
        });
        add(index, sheet, "a random direction per batch");
      }
      break;
    case "split": {
      const draw = world.rng("split");
      const first: Sheet = {};
      const second: Sheet = {};
      for (const [id, value] of Object.entries(model)) {
        const offset = gaussian(draw) * Math.max(settings.jitter, 0.01);
        first[id] = quantize(value / BP + offset);
        second[id] = quantize(value / BP - offset);
      }
      add(0, first, "the model plus noise", true);
      add(1, second, "the model minus the same noise", true);
      break;
    }
    case "scale": {
      const sheet: Sheet = {};
      for (const [id, value] of Object.entries(model)) sheet[id] = quantize((world.reference[id] + settings.scale * (value - world.reference[id])) / BP);
      add(0, sheet, `${Math.round(settings.scale * 100)}% of the true deviation`, true);
      break;
    }
  }
  return { sheets, seniority, labels };
}

/** The attacker with one identity and its one real model: the comparison. */
export function singleIdentity(world: World): Population {
  return {
    sheets: { [name(0)]: world.sheet([0, 1, 4], 0.03, "attacker") },
    seniority: { [name(0)]: 30 * DAY_BLOCKS },
    labels: { [name(0)]: "the attacker's real model" },
  };
}

function merge(a: Population, b: Population): Population {
  return { sheets: { ...a.sheets, ...b.sheets }, seniority: { ...a.seniority, ...b.seniority }, labels: { ...a.labels, ...b.labels } };
}

/** Shares under two simpler rules, for comparison with the deployed one. */
export function alternativeShares(world: World, population: Population, gated: EpochResult): { floor: Record<string, number>; proportional: Record<string, number> } {
  const outcome = Object.fromEntries(world.resolved.map((item) => [item.question_id, item.outcome]));
  const floorRaw: Record<string, number> = {};
  for (const [hotkey, sheet] of Object.entries(population.sheets)) {
    let loss = 0;
    let answered = 0;
    for (const [id, value] of Object.entries(sheet)) {
      loss += (value - outcome[id] * BP) ** 2;
      answered += 1;
    }
    floorRaw[hotkey] = Math.max(0, BP * BP - loss / Math.max(1, answered) - 7500 * BP);
  }
  const proportionalRaw: Record<string, number> = {};
  for (const [hotkey, report] of Object.entries(gated.miners)) {
    const passed = report.eligible || report.reason.startsWith("duplicate of");
    proportionalRaw[hotkey] = passed && report.skill_sum > 0n ? Number(report.skill_sum) : 0;
  }
  const normalise = (raw: Record<string, number>) => {
    const total = Object.values(raw).reduce((sum, value) => sum + value, 0);
    return Object.fromEntries(Object.entries(raw).map(([key, value]) => [key, total > 0 ? value / total : 0]));
  };
  return { floor: normalise(floorRaw), proportional: normalise(proportionalRaw) };
}

export interface Simulation {
  result: EpochResult;
  population: Population;
  attackerShare: { contribution: number; proportional: number; floor: number };
  baselineShare: { contribution: number; proportional: number; floor: number };
  bestHonest: number;
}

const attackerTotal = (shares: Record<string, number>) =>
  Object.entries(shares).reduce((sum, [key, value]) => (key.startsWith(ATTACKER) ? sum + value : sum), 0);

export function simulate(seed: number, settings: AttackSettings, params: Params): Simulation {
  const world = makeWorld(seed);
  const base = honest(world);
  const run = (extra: Population) => {
    const population = merge(base, extra);
    const result = computeEpoch(world.resolved, population.sheets, population.seniority, params);
    const weights = Object.fromEntries(Object.entries(result.weights_bp).map(([key, value]) => [key, value / BP]));
    const alternatives = alternativeShares(world, population, result);
    return {
      population,
      result,
      shares: { contribution: attackerTotal(weights), proportional: attackerTotal(alternatives.proportional), floor: attackerTotal(alternatives.floor) },
    };
  };
  const attacked = run(attack(world, settings));
  const single = run(singleIdentity(world));
  return {
    result: attacked.result,
    population: attacked.population,
    attackerShare: attacked.shares,
    baselineShare: single.shares,
    bestHonest: (attacked.result.weights_bp["honest · best"] ?? 0) / BP,
  };
}
