#!/usr/bin/env node
/**
 * Put the frozen `/api/health.json` into the static export.
 *
 * `npm run export:data` asks the Python exporter for `build/*.json`; that export
 * now also writes `build/api/health.json`, the envelope the live router returns
 * for `GET /health` (`src/taotell/api/export.py`). Next's static export only
 * copies `public/` and rendered pages, so this post-build step copies that one
 * file to `out/api/health.json` byte for byte. There is no second projection of
 * the dataset here: if the Python file is missing, the build fails instead of
 * inventing a counts payload.
 */
import fs from "node:fs";
import path from "node:path";

const siteDir = path.resolve(import.meta.dirname, "..");
const buildDir = process.env.TAOTELL_BUILD_DIR
  ? path.resolve(process.env.TAOTELL_BUILD_DIR)
  : path.resolve(siteDir, "..", "build");
const outDir = process.env.TAOTELL_OUT_DIR
  ? path.resolve(process.env.TAOTELL_OUT_DIR)
  : path.resolve(siteDir, "out");

const source = path.join(buildDir, "api", "health.json");

function die(message) {
  console.error(`export-api: ${message}`);
  process.exit(1);
}

if (!fs.existsSync(source)) {
  die(
    `${source} is missing. Run \`npm run export:data\` with a Python runner: the ` +
      "exporter writes api/health.json from the same router as `taotell serve`.",
  );
}
if (!fs.existsSync(outDir)) {
  die(`${outDir} is missing; run \`next build\` before this step.`);
}

const text = fs.readFileSync(source, "utf8");
let payload;
try {
  payload = JSON.parse(text);
} catch (error) {
  die(`${source} is not JSON: ${error.message}`);
}

// The frozen contract, unchanged from the live /health route and the old
// web/api/health.json: {"ok", "data", "updated_at", "next_cursor"} with
// status/questions/records/settled/miners inside `data`.
const envelopeKeys = ["ok", "data", "updated_at", "next_cursor"];
for (const key of envelopeKeys) {
  if (!(key in payload)) die(`${source} has no "${key}" field`);
}
if (payload.ok !== true) die(`${source} does not report ok=true`);
for (const key of ["status", "questions", "records", "settled", "miners"]) {
  if (!(key in (payload.data ?? {}))) die(`${source} data has no "${key}" field`);
}

const targetDir = path.join(outDir, "api");
fs.mkdirSync(targetDir, { recursive: true });
const target = path.join(targetDir, "health.json");
fs.writeFileSync(target, text);
console.log(
  `frozen api: ${path.relative(siteDir, target)} ` +
    `(questions=${payload.data.questions} records=${payload.data.records} ` +
    `settled=${payload.data.settled} miners=${payload.data.miners})`,
);
