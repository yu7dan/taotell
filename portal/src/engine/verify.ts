/**
 * Recompute a published epoch in the browser.
 *
 * Mirrors `engine.epoch_document` in the Python validator: take the files the
 * epoch says it was computed from, check each one's sha256 against the digest
 * the epoch recorded, rebuild the scoring inputs from them, run the scoring
 * function, and compare every weight with the published one.
 */
import { computeEpoch, toU16, type EpochResult, type Params, type Resolved } from "./contribution";

const STEP_BP = 50;

export interface EpochFile {
  batch_time: number;
  window: { from: number; to: number };
  registry_block: number;
  questions: number;
  batches: number;
  skill_bp: number;
  burn_bp: number;
  burn_hotkey: string | null;
  weights_bp: Record<string, number>;
  miners: Record<string, { eligible: boolean; reason: string; rank: number; coefficient: number | string; weight_bp: number }>;
  inputs: [string, string][];
  inputs_digest: string;
}

export interface Progress {
  step: "epoch" | "files" | "inputs" | "score" | "compare";
  done: number;
  total: number;
  note: string;
}

export interface Outcome {
  ok: boolean;
  epoch: EpochFile;
  files: number;
  bytes: number;
  digestMismatches: string[];
  inputsDigestOk: boolean;
  questions: number;
  sheets: number;
  result: EpochResult;
  weightMismatches: string[];
  reportMismatches: string[];
  u16: Record<string, number>;
  milliseconds: number;
}

async function sha256(bytes: ArrayBuffer): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  return [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, "0")).join("");
}

/** Canonical JSON as the Python side writes it: sorted keys, no whitespace. */
function canonical(value: unknown): string {
  if (Array.isArray(value)) return `[${value.map(canonical).join(",")}]`;
  if (value && typeof value === "object") {
    const record = value as Record<string, unknown>;
    return `{${Object.keys(record)
      .sort()
      .map((key) => `${JSON.stringify(key)}:${canonical(record[key])}`)
      .join(",")}}`;
  }
  return JSON.stringify(value);
}

async function fetchBytes(url: string): Promise<ArrayBuffer> {
  const response = await fetch(url, { cache: "no-store" });
  if (!response.ok) throw new Error(`${url} → HTTP ${response.status}`);
  return response.arrayBuffer();
}

interface RoundDoc {
  index: number;
  questions: { id: string; reference_bp: number }[];
}
interface SheetsDoc {
  sheets: Record<string, number[]>;
}
interface ResolutionDoc {
  batch: string;
  outcomes: Record<string, 0 | 1 | null>;
}
interface SealedDoc {
  close_anchor: { block: number };
  registry: Record<string, { uid: number; registered_at: number }>;
}

export async function verifyEpoch(
  bundleUrl: string,
  batchTime: number,
  params: Params,
  registryRounds: number[],
  onProgress: (progress: Progress) => void,
): Promise<Outcome> {
  const started = performance.now();
  const decoder = new TextDecoder();
  onProgress({ step: "epoch", done: 0, total: 1, note: "reading the published epoch" });
  const epoch = JSON.parse(decoder.decode(await fetchBytes(`${bundleUrl}/epochs/${batchTime}.json`))) as EpochFile;

  // 1. every input file, digest checked against what the epoch recorded
  const documents = new Map<string, unknown>();
  const digestMismatches: string[] = [];
  let bytes = 0;
  let done = 0;
  const queue = [...epoch.inputs];
  const worker = async () => {
    for (;;) {
      const item = queue.shift();
      if (!item) return;
      const [path, recorded] = item;
      const buffer = await fetchBytes(`${bundleUrl}/${path}`);
      bytes += buffer.byteLength;
      if ((await sha256(buffer)) !== recorded) digestMismatches.push(path);
      documents.set(path, JSON.parse(decoder.decode(buffer)));
      done += 1;
      onProgress({ step: "files", done, total: epoch.inputs.length, note: path });
    }
  };
  await Promise.all(Array.from({ length: 6 }, worker));
  const inputsDigestOk = (await sha256(new TextEncoder().encode(canonical([...epoch.inputs].sort())).buffer as ArrayBuffer)) === epoch.inputs_digest;

  // 2. rebuild the scoring inputs exactly as the validator does
  onProgress({ step: "inputs", done: 0, total: 1, note: "rebuilding questions and sheets" });
  const resolved: Resolved[] = [];
  const sheets: Record<string, Record<string, number>> = {};
  const rounds = new Set<string>();
  for (const [path] of epoch.inputs) {
    const match = path.match(/^rounds\/(\d+)\/resolution-/);
    if (match) rounds.add(match[1]);
  }
  for (const round of [...rounds].sort()) {
    const roundDoc = documents.get(`rounds/${round}/round.json`) as RoundDoc;
    const sheetsDoc = documents.get(`rounds/${round}/sheets.json`) as SheetsDoc | undefined;
    const reference = new Map(roundDoc.questions.map((question) => [question.id, question.reference_bp]));
    for (const [path] of epoch.inputs) {
      if (!path.startsWith(`rounds/${round}/resolution-`)) continue;
      const resolution = documents.get(path) as ResolutionDoc;
      for (const [questionId, outcome] of Object.entries(resolution.outcomes)) {
        if (outcome === null) continue;
        resolved.push({ question_id: questionId, batch: resolution.batch, reference_bp: reference.get(questionId)!, outcome });
      }
    }
    if (sheetsDoc) {
      for (const [hotkey, values] of Object.entries(sheetsDoc.sheets)) {
        const answers = (sheets[hotkey] ??= {});
        roundDoc.questions.forEach((question, index) => {
          if (values[index] !== 0) answers[question.id] = values[index] * STEP_BP;
        });
      }
    }
  }
  // the registry in force: the close anchor the epoch names
  let registry: SealedDoc["registry"] = {};
  for (const index of registryRounds) {
    const path = `rounds/${String(index).padStart(5, "0")}/sealed.json`;
    let sealed = documents.get(path) as SealedDoc | undefined;
    if (!sealed) {
      try {
        sealed = JSON.parse(decoder.decode(await fetchBytes(`${bundleUrl}/${path}`))) as SealedDoc;
      } catch {
        continue;
      }
    }
    if (sealed.close_anchor.block === epoch.registry_block) {
      registry = sealed.registry;
      break;
    }
  }
  const wanted = new Set(resolved.map((item) => item.question_id));
  const scoped: Record<string, Record<string, number>> = {};
  for (const [hotkey, answers] of Object.entries(sheets)) {
    if (!(hotkey in registry)) continue;
    scoped[hotkey] = Object.fromEntries(Object.entries(answers).filter(([questionId]) => wanted.has(questionId)));
  }
  const seniority = Object.fromEntries(
    Object.entries(registry).map(([hotkey, row]) => [hotkey, Math.max(0, epoch.registry_block - row.registered_at)]),
  );

  // 3. score, 4. compare
  onProgress({ step: "score", done: 0, total: 1, note: `scoring ${resolved.length.toLocaleString()} questions` });
  await new Promise((resolve) => setTimeout(resolve, 30));
  const result = computeEpoch(resolved, scoped, seniority, params);
  onProgress({ step: "compare", done: 0, total: 1, note: "comparing with the published weights" });
  const weightMismatches: string[] = [];
  for (const hotkey of new Set([...Object.keys(result.weights_bp), ...Object.keys(epoch.weights_bp)]))
    if ((result.weights_bp[hotkey] ?? 0) !== (epoch.weights_bp[hotkey] ?? 0)) weightMismatches.push(hotkey);
  const reportMismatches: string[] = [];
  for (const [hotkey, published] of Object.entries(epoch.miners)) {
    const mine = result.miners[hotkey];
    if (!mine || mine.eligible !== published.eligible || mine.reason !== published.reason || mine.rank !== published.rank || mine.coefficient.toString() !== String(published.coefficient))
      reportMismatches.push(hotkey);
  }
  if (result.skill_bp !== epoch.skill_bp || result.burn_bp !== epoch.burn_bp || result.questions !== epoch.questions) weightMismatches.push("(totals)");
  return {
    ok: !digestMismatches.length && inputsDigestOk && !weightMismatches.length && !reportMismatches.length,
    epoch,
    files: epoch.inputs.length,
    bytes,
    digestMismatches,
    inputsDigestOk,
    questions: resolved.length,
    sheets: Object.keys(scoped).length,
    result,
    weightMismatches,
    reportMismatches,
    u16: toU16(result.weights_bp, epoch.burn_hotkey, result.burn_bp),
    milliseconds: Math.round(performance.now() - started),
  };
}
