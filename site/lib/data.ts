/** Build-time data access. Every page is a server component rendered once.
 *
 * `site/` never fetches at page load. `npm run build` runs the Python exporter
 * first (`scripts/export-data.mjs`), then Next reads `../build/*.json` here. If
 * the export is missing the build fails loudly instead of shipping an empty
 * site, because an empty board and a broken board must not look the same.
 */

import fs from "node:fs";
import path from "node:path";

import type {
  HealthPayload,
  QuestionDetail,
  QuestionsPayload,
  ScoresPayload,
  StatusPayload,
} from "./types";

export const BUILD_DIR = process.env.TAOTELL_BUILD_DIR
  ? path.resolve(process.env.TAOTELL_BUILD_DIR)
  : path.resolve(process.cwd(), "..", "build");

function readJson<T>(relative: string): T {
  const file = path.join(BUILD_DIR, relative);
  let text: string;
  try {
    text = fs.readFileSync(file, "utf8");
  } catch {
    throw new Error(
      `Missing build data: ${file}. Run \`npm run export:data\` (or ` +
        `\`uv run taotell build-site --format json --out build\`) before building the site.`,
    );
  }
  return JSON.parse(text) as T;
}

let statusCache: StatusPayload | null = null;
let questionsCache: QuestionsPayload | null = null;
let scoresCache: ScoresPayload | null = null;
let healthCache: HealthPayload | null = null;

export function getStatus(): StatusPayload {
  statusCache ??= readJson<StatusPayload>("status.json");
  return statusCache;
}

export function getQuestions(): QuestionsPayload {
  questionsCache ??= readJson<QuestionsPayload>("questions.json");
  return questionsCache;
}

export function getScores(): ScoresPayload {
  scoresCache ??= readJson<ScoresPayload>("scores.json");
  return scoresCache;
}

/** The frozen `/health` envelope the exporter writes next to the other JSON.
 * It states the whole store's size (questions, miners, signed records,
 * settlements) in one place, which is what the board's four stat cards show. */
export function getHealth(): HealthPayload {
  healthCache ??= readJson<HealthPayload>(path.join("api", "health.json"));
  return healthCache;
}

export function getQuestionIds(): string[] {
  return getQuestions().questions.map((row) => row.id);
}

export function getQuestion(id: string): QuestionDetail {
  return readJson<QuestionDetail>(path.join("questions", `${id}.json`));
}
