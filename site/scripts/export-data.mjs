#!/usr/bin/env node
/**
 * Run the Python exporter before `next build`.
 *
 * The Python record store owns the numbers; this script only asks it for
 * build/*.json. `uv run` is preferred, `python3` is the fallback, and an
 * existing export is used with a warning when neither is available (so a
 * checkout with a committed export can still build offline).
 */
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const siteDir = path.resolve(import.meta.dirname, "..");
const root = path.resolve(siteDir, "..");
const buildDir = process.env.TAOTELL_BUILD_DIR ?? path.join(root, "build");

/** Where the live record store is.
 *
 * An explicit TAOTELL_DATA_DIR always wins. Otherwise prefer the migrated
 * macOS non-TCC live-root (pointer written by scripts/migrate-live.sh, then
 * the default Application Support path) so a rebuild never silently renders
 * the stale repo copy of data/ after the runtime moved out of Desktop. Falls
 * back to the repo data/ on an unmigrated checkout (and in fresh checkouts).
 */
function resolveDataDir() {
  if (process.env.TAOTELL_DATA_DIR) return process.env.TAOTELL_DATA_DIR;
  const candidates = [];
  const pointer = process.env.TAOTELL_LIVE_ROOT_FILE ?? path.join(os.homedir(), ".config", "taotell", "live-root");
  try {
    const liveRoot = fs.readFileSync(pointer, "utf8").trim();
    if (liveRoot) candidates.push(path.join(liveRoot, "data"));
  } catch {
    // no pointer yet
  }
  candidates.push(path.join(os.homedir(), "Library", "Application Support", "TaoTell", "live", "data"));
  for (const candidate of candidates) {
    if (fs.existsSync(path.join(candidate, "questions"))) return candidate;
  }
  return path.join(root, "data");
}

const dataDir = resolveDataDir();

const scriptArgs = [
  "scripts/build_site.py",
  "--data",
  dataDir,
  "--out",
  buildDir,
  "--format",
  "json",
];
if (process.env.TAOTELL_NOW) scriptArgs.push("--now", process.env.TAOTELL_NOW);
if (process.env.TAOTELL_LABEL) scriptArgs.push("--label", process.env.TAOTELL_LABEL);

const candidates = [
  ["uv", ["run", "python", ...scriptArgs]],
  ["python3", scriptArgs],
  ["python", scriptArgs],
];

for (const [command, args] of candidates) {
  const result = spawnSync(command, args, { cwd: root, stdio: "inherit" });
  if (result.error && result.error.code === "ENOENT") continue;
  if (result.status === 0) process.exit(0);
  console.error(`export-data: ${command} exited with ${result.status}`);
  process.exit(result.status ?? 1);
}

if (fs.existsSync(path.join(buildDir, "questions.json"))) {
  console.warn(
    `export-data: no python runner found; using the existing export in ${buildDir}. ` +
      "It may be stale — rerun with uv installed.",
  );
  process.exit(0);
}
console.error("export-data: no python runner (uv, python3) and no existing build/*.json.");
process.exit(1);
