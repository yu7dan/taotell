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
 *  2. reads `build/status.json` and replaces the page's `__BUILD_STAMP__`
 *     placeholders with the instant the data was exported, so the footer
 *     carries the same build stamp every Next page does;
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

const statusFile = path.join(buildDir, "status.json");
if (!fs.existsSync(statusFile)) {
  fail(`no ${statusFile}; run \`npm run export:data\` first`);
}
const status = JSON.parse(fs.readFileSync(statusFile, "utf8"));
const generatedAt = status.generated_at;
if (!generatedAt) fail(`${statusFile} has no generated_at`);
if (Number.isNaN(Date.parse(generatedAt))) {
  fail(`${statusFile} generated_at is not a date: ${generatedAt}`);
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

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

// 2. the page, stamped
const source = fs.readFileSync(path.join(homeDir, "index.html"), "utf8");
const stamped = source
  .replaceAll("__BUILD_STAMP__", generatedAt)
  .replaceAll("__BUILD_STAMP_HUMAN__", humanStamp(generatedAt));
const leftover = stamped.match(/__BUILD_STAMP[A-Z_]*__/);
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
