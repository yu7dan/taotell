#!/usr/bin/env node
/**
 * Publish the Lumen landing page as the site root.
 *
 * The home page is a hand-authored static document (`home/index.html`) with its
 * own CSS, JS and self-hosted vendor/font files. Next renders every other Route
 * in the app; this script runs after `next build` and `export:api` and:
 *
 *  1. copies everything under `home/` except `index.html` to `out/lumen/`, so
 *     the page's absolute `/lumen/...` asset paths resolve in the export;
 *  2. reads `build/status.json`, `build/scores.json` and `build/api/health.json`
 *     and injects the same counts, mean Brier, snapshot date and chart series
 *     the board renders, plus the shared build stamp;
 *  3. writes the result to `out/index.html`, then asserts the four files the
 *     deploy script requires are all present.
 *
 * `TAOTELL_BUILD_DIR` overrides the build directory, matching check-build.mjs.
 */
import fs from "node:fs";
import path from "node:path";

const root = path.resolve(import.meta.dirname, "..");
const homeDir = path.join(root, "home");
const outDir = path.join(root, "out");
const lumenDir = path.join(outDir, "lumen");
const buildDir = process.env.TAOTELL_BUILD_DIR ?? path.resolve(root, "..", "build");

function fail(message) {
  console.error(`build-home: ${message}`);
  process.exit(1);
}

if (!fs.existsSync(homeDir)) fail(`no home directory at ${homeDir}`);

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

const statusFile = path.join(buildDir, "status.json");
if (!fs.existsSync(statusFile)) {
  fail(`no ${statusFile}; run \`npm run export:data\` first`);
}
const scoresFile = path.join(buildDir, "scores.json");
if (!fs.existsSync(scoresFile)) fail(`no ${scoresFile}; run \`npm run export:data\` first`);
const healthFile = path.join(buildDir, "api", "health.json");
if (!fs.existsSync(healthFile)) fail(`no ${healthFile}; run \`npm run export:data\` first`);
const status = JSON.parse(fs.readFileSync(statusFile, "utf8"));
const scores = JSON.parse(fs.readFileSync(scoresFile, "utf8"));
const health = JSON.parse(fs.readFileSync(healthFile, "utf8"));
const generatedAt = status.generated_at;
if (!generatedAt) fail(`${statusFile} has no generated_at`);
if (Number.isNaN(Date.parse(generatedAt))) {
  fail(`${statusFile} generated_at is not a date: ${generatedAt}`);
}
const healthData = health.data ?? {};
const questions = healthData.questions ?? status.counts?.questions;
const miners = healthData.miners ?? status.counts?.miners;
const records = healthData.records;
const settled = status.counts?.settled ?? healthData.settled;
const scoredQuestions = status.counts?.scored_questions ?? scores.scored_questions;
const scoredForecasts = scores.scores;
if ([questions, miners, records, settled, scoredQuestions, scoredForecasts].some((value) => typeof value !== "number")) {
  fail("home build data is missing one of the required counts");
}
const cumulative = Array.isArray(scores.cumulative) ? scores.cumulative : [];
const meanBrier = cumulative.length
  ? Number(cumulative[cumulative.length - 1].mean_brier)
  : null;
const snapshotSource = status.updated_at || generatedAt;
const snapshotDate = humanDate(snapshotSource);
const calibrationBins = Array.isArray(scores.calibration) ? scores.calibration.length : 0;

/** `2026-12-17T00:00:15Z` -> `17 Dec 2026` (snapshot date, display only). */
function humanDate(value) {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(value || "");
  if (!match) return value || "";
  const [, year, month, day] = match;
  return `${Number(day)} ${MONTHS[Number(month) - 1]} ${year}`;
}

/** `2026-12-12T22:01:59Z` -> `12 Dec 2026, 22:01 UTC` (display only). */
function humanStamp(value) {
  const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(value);
  if (!match) return value;
  const [, year, month, day, hour, minute] = match;
  return `${Number(day)} ${MONTHS[Number(month) - 1]} ${year}, ${hour}:${minute} UTC`;
}

/** Copy a directory tree; `skip` names entries left out at the top level. */
function copyTree(source, destination, skip = new Set()) {
  fs.mkdirSync(destination, { recursive: true });
  for (const entry of fs.readdirSync(source, { withFileTypes: true })) {
    if (skip.has(entry.name)) continue;
    const from = path.join(source, entry.name);
    const to = path.join(destination, entry.name);
    if (entry.isDirectory()) copyTree(from, to);
    else if (entry.isSymbolicLink()) fs.copyFileSync(from, to);
    else fs.copyFileSync(from, to);
  }
}

// 1. assets -> out/lumen/
fs.rmSync(lumenDir, { recursive: true, force: true });
copyTree(homeDir, lumenDir, new Set(["index.html"]));

// 2. the page, stamped and fed the same build data as the board
const source = fs.readFileSync(path.join(homeDir, "index.html"), "utf8");

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function sparkSeries(values) {
  const width = 400;
  const height = 120;
  const points = values.length ? values : [0];
  const max = 0.85;
  const coords = points.map((value, index) => {
    const x = points.length === 1 ? width : (index / (points.length - 1)) * width;
    const y = 12 + (1 - Math.min(1, Math.max(0, Number(value) / max))) * 96;
    return [Number(x.toFixed(1)), Number(y.toFixed(1))];
  });
  const line = coords.map(([x, y], index) => `${index === 0 ? "M" : "L"}${x},${y}`).join(" ");
  const area = `${line} L${coords[coords.length - 1][0]},${height} L${coords[0][0]},${height} Z`;
  return { line, area };
}

const cumulativeValues = cumulative.map((point) => Number(point.mean_brier));
const spark = sparkSeries(cumulativeValues);
const perQuestion = Array.isArray(scores.per_question) ? scores.per_question : [];
const regions = perQuestion.slice(0, 4).map((row) => {
  const shortId = String(row.id).replace(/-2026\d{4}$/, "");
  const value = Number(row.mean_brier);
  const width = Math.max(2, Math.min(100, Math.round((value / 0.85) * 100)));
  return `<li>${escapeHtml(shortId)} <span>${value.toFixed(2)}</span><em style="--w:${width}%"></em></li>`;
}).join("\n            ");

const snapshot = {
  counts: {
    questions,
    miners,
    records,
    settled,
    scored_questions: scoredQuestions,
    scored_forecasts: scoredForecasts,
  },
  mean_brier: meanBrier === null ? null : Number(meanBrier.toFixed(4)),
  brier: perQuestion.map((row) => Number(row.mean_brier)),
  cumulative: cumulativeValues,
  snapshot_date: snapshotDate,
  generated_at: generatedAt,
};
const values = {
  __BUILD_STAMP__: generatedAt,
  __BUILD_STAMP_HUMAN__: humanStamp(generatedAt),
  __SNAPSHOT_DATE__: snapshotDate,
  __QUESTIONS__: String(questions),
  __MINERS__: String(miners),
  __RECORDS__: String(records),
  __SETTLED__: String(settled),
  __SCORED_QUESTIONS__: String(scoredQuestions),
  __SCORED_FORECASTS__: String(scoredForecasts),
  __MEAN_BRIER__: meanBrier === null ? "--" : Number(meanBrier).toFixed(4),
  __CALIBRATION_BINS__: String(calibrationBins),
  __PENDING__: String(Math.max(0, Number(questions) - Number(settled))),
  __REGIONS_LIST__: regions,
  __BRIER_AREA_D__: spark.area,
  __BRIER_LINE_D__: spark.line,
  __HOME_SNAPSHOT__: JSON.stringify(snapshot),
};
let stamped = source;
for (const [key, value] of Object.entries(values)) {
  stamped = stamped.replaceAll(key, value);
}
const leftover = stamped.match(/\b__[A-Z][A-Z0-9_]*__\b/);
if (leftover) fail(`index.html still carries the ${leftover[0]} placeholder`);
if (!stamped.includes(`datetime="${generatedAt}"`)) {
  fail(`index.html does not carry datetime="${generatedAt}"`);
}

fs.writeFileSync(path.join(outDir, "index.html"), stamped);

// 3. the deploy contract: these four files must exist after a build.
const required = ["index.html", "api/health.json", "assets/logo.png", "sitemap.xml"];
const missing = required.filter((file) => !fs.existsSync(path.join(outDir, file)));
if (missing.length > 0) {
  fail(`missing from ${outDir} after the build: ${missing.join(", ")}`);
}

const assetCount = fs
  .readdirSync(lumenDir, { recursive: true })
  .filter((entry) => fs.statSync(path.join(lumenDir, entry)).isFile()).length;
console.log(
  `home page: out/index.html (build stamp ${generatedAt}) + ${assetCount} assets in out/lumen/`,
);
