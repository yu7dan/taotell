#!/usr/bin/env node
/**
 * Static checks: do the built pages match the exported JSON?
 *
 * Run after `npm run build`. It reads ../build/*.json (the exporter's output)
 * and site/out/ (the rendered site) and fails on:
 *
 *  - a question in the JSON with no page, or a page with no question;
 *  - counts that disagree between status.json, questions.json and the pages;
 *  - an internal link that does not resolve to a built file (no dead routes);
 *  - a page without exactly one <h1> (the first-screen rule);
 *  - a third-party script tag on a static page.
 *
 * Exit code 0 means the site is a faithful render of the data it was built from.
 */
import fs from "node:fs";
import path from "node:path";

const root = path.resolve(import.meta.dirname, "..");
const buildDir = process.env.TAOTELL_BUILD_DIR ?? path.resolve(root, "..", "build");
const outDir = path.resolve(root, "out");

const failures = [];
const notes = [];

function fail(message) {
  failures.push(message);
}

function readJson(relative) {
  const file = path.join(buildDir, relative);
  if (!fs.existsSync(file)) {
    fail(`missing build file: ${file}`);
    return null;
  }
  return JSON.parse(fs.readFileSync(file, "utf8"));
}

function walk(dir, suffix, found = []) {
  if (!fs.existsSync(dir)) return found;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) walk(full, suffix, found);
    else if (entry.name.endsWith(suffix)) found.push(full);
  }
  return found;
}

function pagePath(route) {
  const clean = route.split("#")[0].split("?")[0];
  if (clean === "/" || clean === "") return path.join(outDir, "index.html");
  const trimmed = clean.replace(/^\/+|\/+$/g, "");
  const candidates = [
    path.join(outDir, `${trimmed}.html`),
    path.join(outDir, trimmed, "index.html"),
  ];
  return candidates.find((candidate) => fs.existsSync(candidate)) ?? null;
}

/** The ten documentation routes. One definition, checked against the built HTML. */
const DOCS_ROUTES = [
  "/docs",
  "/docs/quickstart",
  "/docs/miner",
  "/docs/validator",
  "/docs/cli",
  "/docs/api",
  "/docs/questions",
  "/docs/settlement",
  "/docs/verify",
  "/docs/changelog",
];

/** Visible text only: scripts, styles, tags and entities are not page copy. */
function visibleText(html) {
  return html
    .replace(/<script[\s\S]*?<\/script>/gi, " ")
    .replace(/<style[\s\S]*?<\/style>/gi, " ")
    .replace(/<[^>]+>/g, " ")
    .replace(/&[a-z#0-9]+;/gi, " ");
}

/** Internal hrefs with the export's trailing slash normalized away. */
function linkHrefs(html) {
  return new Set(
    [...html.matchAll(/href="([^"]+)"/g)].map((match) =>
      match[1] === "/" ? "/" : match[1].replace(/\/+$/, ""),
    ),
  );
}

/** Milestone jargon is not allowed in page copy. The plan's labels stay in the repo. */
const JARGON = /\b(milestones?|M[1-4]|MVP)\b/;

if (!fs.existsSync(outDir)) {
  fail(`no site build at ${outDir}; run \`npm run build\` first`);
}

const status = readJson("status.json");
const questions = readJson("questions.json");
const scores = readJson("scores.json");
const buildHealth = readJson(path.join("api", "health.json"));
const questionIds = fs.existsSync(path.join(buildDir, "questions"))
  ? fs
      .readdirSync(path.join(buildDir, "questions"))
      .filter((name) => name.endsWith(".json"))
      .map((name) => name.slice(0, -".json".length))
      .sort()
  : [];

if (failures.length === 0) {
  // --- data-level counts ---------------------------------------------------
  const rows = questions.questions;
  if (rows.length !== questions.counts.questions) {
    fail(`questions.json: ${rows.length} rows but counts.questions=${questions.counts.questions}`);
  }
  if (questionIds.length !== rows.length) {
    fail(`build/questions: ${questionIds.length} files for ${rows.length} questions`);
  }
  if (status.counts.questions !== rows.length) {
    fail(`status.json counts.questions=${status.counts.questions} but questions.json has ${rows.length}`);
  }
  const statusSettled = status.counts.settled;
  const scoreRows = scores.per_question.length;
  if (scores.settled_questions !== statusSettled) {
    fail(`scores settled_questions=${scores.settled_questions} but status counts.settled=${statusSettled}`);
  }
  if (scores.scored_questions !== scoreRows) {
    fail(`scores.json scored_questions=${scores.scored_questions} but ${scoreRows} per_question rows`);
  }
  if (scores.cumulative.length !== scores.scored_questions) {
    fail(`scores.json cumulative has ${scores.cumulative.length} points for ${scores.scored_questions} scored questions`);
  }
  if (status.counts.scored_questions !== scores.scored_questions) {
    fail(
      `status counts.scored_questions=${status.counts.scored_questions} but scores scored_questions=${scores.scored_questions}`,
    );
  }
  const ids = new Set(rows.map((row) => row.id));
  for (const id of questionIds) {
    if (!ids.has(id)) fail(`question file ${id}.json has no row in questions.json`);
  }
  notes.push(
    `${rows.length} questions, ${questionIds.length} question JSON files, ` +
      `${statusSettled} settled, ${scores.scored_questions} scored questions, ` +
      `${scores.scores} scored forecasts`,
  );

  // --- pages exist, one per question -------------------------------------
  const questionPages = walk(path.join(outDir, "questions"), ".html");
  if (questionPages.length !== questionIds.length) {
    fail(`site has ${questionPages.length} question pages for ${questionIds.length} questions`);
  }
  for (const id of questionIds) {
    const page = pagePath(`/questions/${id}`);
    if (!page) {
      fail(`no page for question ${id}`);
      continue;
    }
    const html = fs.readFileSync(page, "utf8");
    if (!html.includes(`data-question-id="${id}"`)) {
      fail(`page for ${id} does not carry data-question-id="${id}"`);
    }
    const detail = readJson(path.join("questions", `${id}.json`));
    if (!detail) continue;
    if (detail.id !== id) fail(`question file ${id}.json reports id ${detail.id}`);
    if (detail.network === undefined) fail(`question ${id} has no network block (P0-4)`);
  }

  // --- rendered counts agree with the JSON -------------------------------
  const boardPage = pagePath("/board");
  if (!boardPage) fail("no /board page");
  else {
    const html = fs.readFileSync(boardPage, "utf8");
    const match = html.match(/data-board[^>]*data-questions="(\d+)"/);
    if (!match) fail("/board has no data-questions attribute");
    else if (Number(match[1]) !== rows.length) {
      fail(`/board renders ${match[1]} questions, JSON has ${rows.length}`);
    }
    for (const id of questionIds) {
      if (!html.includes(`/questions/${id}`)) fail(`/board does not link question ${id}`);
    }
  }

  const trackPage = pagePath("/track-record");
  if (!trackPage) fail("no /track-record page");
  else {
    const html = fs.readFileSync(trackPage, "utf8");
    const settled = html.match(/data-settled="(\d+)"/);
    if (!settled) fail("/track-record has no data-settled attribute");
    else if (Number(settled[1]) !== scores.settled_questions) {
      fail(`/track-record renders ${settled[1]} settled, JSON has ${scores.settled_questions}`);
    }
    const scoredQuestions = html.match(/data-scored="(\d+)"/);
    if (!scoredQuestions) fail("/track-record has no data-scored attribute");
    else if (Number(scoredQuestions[1]) !== scores.scored_questions) {
      fail(
        `/track-record renders ${scoredQuestions[1]} scored questions, JSON has ${scores.scored_questions}`,
      );
    }
    const scored = html.match(/data-scores="(\d+)"/);
    if (!scored) fail("/track-record has no data-scores attribute");
    else if (Number(scored[1]) !== scores.scores) {
      fail(`/track-record renders ${scored[1]} scores, JSON has ${scores.scores}`);
    }
  }

  // --- the home page carries the same build numbers as /board ------------
  const homePage = pagePath("/");
  if (!homePage) fail("no home page");
  else {
    const html = fs.readFileSync(homePage, "utf8");
    const expected = {
      questions: rows.length,
      miners: buildHealth.data?.miners ?? status.counts.miners,
      records: buildHealth.data?.records,
      settled: status.counts.settled,
      scored_questions: scores.scored_questions,
      scored_forecasts: scores.scores,
    };
    for (const [key, value] of Object.entries(expected)) {
      const match = html.match(new RegExp(`data-home-${key.replaceAll("_", "-")}="([^"]+)"`));
      if (!match) fail(`/ has no data-home-${key.replaceAll("_", "-")} attribute`);
      else if (Number(match[1]) !== Number(value)) {
        fail(`/ renders ${key}=${match[1]}, build data has ${value}`);
      }
    }
    const meanMatch = html.match(/data-home-mean-brier="([^"]+)"/);
    const expectedMean = scores.cumulative.length
      ? Number(scores.cumulative[scores.cumulative.length - 1].mean_brier).toFixed(4)
      : "--";
    if (!meanMatch) fail("/ has no data-home-mean-brier attribute");
    else if (meanMatch[1] !== expectedMean) {
      fail(`/ renders mean_brier=${meanMatch[1]}, build data has ${expectedMean}`);
    }
  }

  // --- the signing console tells the truth about itself ------------------
  const minePage = pagePath("/mine");
  if (!minePage) fail("no /mine page");
  else {
    const html = fs.readFileSync(minePage, "utf8");
    if (!html.includes('data-surface="signing"')) {
      fail("/mine does not declare data-surface=\"signing\"");
    }
    const signable = rows.filter((row) => row.network.signable && row.network.chain_id).length;
    const attr = html.match(/data-signable="(\d+)"/);
    if (!attr) fail("/mine has no data-signable attribute");
    else if (Number(attr[1]) !== signable) {
      fail(`/mine says ${attr[1]} signable questions, JSON has ${signable}`);
    }
    if (!html.includes("taotell miner submit --file")) {
      fail("/mine does not print the `taotell miner submit --file` command");
    }
    if (!html.includes("submission_id") || !html.includes("nonce")) {
      fail("/mine does not warn about the submission id and nonce it exports");
    }
    const mineText = visibleText(html);
    if (/coming next|not live in this build/i.test(mineText)) {
      fail("/mine still describes the console as not live");
    }
    if (!/Polkadot\.js/.test(mineText) || !/[Hh]otkey/.test(mineText)) {
      fail("/mine does not name the extension and the hotkey");
    }
  }

  // --- per-page rules: one <h1>, no third-party scripts, no dead links ---
  const pages = walk(outDir, ".html");
  const internalTargets = new Set();
  for (const page of pages) {
    const html = fs.readFileSync(page, "utf8");
    const relative = path.relative(outDir, page);
    const h1s = html.match(/<h1[\s>]/g) ?? [];
    if (h1s.length !== 1) fail(`${relative} has ${h1s.length} <h1> elements`);
    if (!html.includes(status.generated_at)) {
      fail(`${relative} does not show the build stamp ${status.generated_at}`);
    }
    if (/<script[^>]+src="https?:\/\//i.test(html)) {
      fail(`${relative} loads a third-party script`);
    }
    for (const match of html.matchAll(/href="([^"]+)"/g)) {
      const href = match[1];
      if (/^(https?:|mailto:|tel:|#)/.test(href)) continue;
      if (href.startsWith("/_next/")) continue;
      if (!href.startsWith("/")) {
        fail(`${relative} has a relative link "${href}"`);
        continue;
      }
      internalTargets.add(href);
      if (pagePath(href)) continue;
      // A static asset (logo, robots.txt, the frozen API) is not a page but is
      // still a real target: the deploy serves any file under the export root.
      const asset = path.join(outDir, href.split("#")[0].split("?")[0].replace(/^\/+/, ""));
      if (fs.existsSync(asset) && fs.statSync(asset).isFile()) continue;
      fail(`${relative} links ${href} but no page was built`);
    }
  }

  // --- the frozen API and the build stamp --------------------------------
  const healthFile = path.join(outDir, "api", "health.json");
  if (!fs.existsSync(healthFile)) {
    fail("no out/api/health.json; run `npm run build` (export:api) before testing");
  } else {
    let health = null;
    try {
      health = JSON.parse(fs.readFileSync(healthFile, "utf8"));
    } catch (error) {
      fail(`out/api/health.json is not JSON: ${error.message}`);
    }
    if (health) {
      // Same envelope as the live `GET /health` route and the old web/api copy.
      if (health.ok !== true) fail("out/api/health.json does not report ok=true");
      for (const key of ["status", "questions", "records", "settled", "miners"]) {
        if (!(key in (health.data ?? {}))) {
          fail(`out/api/health.json data has no "${key}" field`);
        }
      }
      if (health.data?.questions !== rows.length) {
        fail(`health.json questions=${health.data?.questions} but questions.json has ${rows.length}`);
      }
      if (health.data?.settled !== scores.settled_questions) {
        fail(`health.json settled=${health.data?.settled} but scores.json has ${scores.settled_questions}`);
      }
      if (health.data?.scored_questions !== scores.scored_questions) {
        fail(
          `health.json scored_questions=${health.data?.scored_questions} but scores.json has ${scores.scored_questions}`,
        );
      }
      if ((health.updated_at ?? null) !== (status.updated_at ?? null)) {
        fail("health.json updated_at disagrees with status.json");
      }
    }
  }

  // The old deploy was pinned at 2026-12-06T00:00:00Z; a production build must
  // carry the instant it actually ran, and every page footer must print it.
  if (status.generated_at === "2026-12-06T00:00:00Z") {
    fail("status.json carries the pinned 2026-12-06 build time; rebuild without --now");
  }

  // --- required routes ---------------------------------------------------
  const required = [
    "/",
    "/board",
    "/track-record",
    "/how-it-works",
    "/mine",
    "/evidence",
    "/security",
    "/faq",
    "/glossary",
    "/legal",
    "/about",
  ];
  for (const route of required) {
    if (!pagePath(route)) fail(`required route ${route} was not built`);
  }

  // --- the docs set: ten routes, all built, all linked from every docs page ---
  if (DOCS_ROUTES.length !== 10) {
    fail(`DOCS_ROUTES has ${DOCS_ROUTES.length} entries, expected 10`);
  }
  const docsIndex = pagePath("/docs");
  if (!docsIndex) {
    fail("no /docs overview page");
  } else {
    const links = linkHrefs(fs.readFileSync(docsIndex, "utf8"));
    for (const route of DOCS_ROUTES) {
      if (!links.has(route)) fail(`/docs does not link the docs route ${route}`);
    }
  }
  for (const route of DOCS_ROUTES) {
    const page = pagePath(route);
    if (!page) {
      fail(`docs route ${route} was not built`);
      continue;
    }
    const links = linkHrefs(fs.readFileSync(page, "utf8"));
    for (const other of DOCS_ROUTES) {
      if (!links.has(other)) fail(`${route} does not link the docs route ${other}`);
    }
  }

  // --- sitemap and robots ------------------------------------------------
  const sitemapFile = path.join(outDir, "sitemap.xml");
  if (!fs.existsSync(sitemapFile)) {
    fail("no sitemap.xml in the static export");
  } else {
    const sitemap = fs.readFileSync(sitemapFile, "utf8");
    for (const route of [...DOCS_ROUTES, "/evidence", "/security", "/about", "/legal"]) {
      if (!sitemap.includes(route === "/" ? "<loc" : route)) {
        fail(`sitemap.xml does not list ${route}`);
      }
    }
    // cleanUrls means the canonical URL has no trailing slash (except "/").
    for (const match of sitemap.matchAll(/<loc>([^<]+)<\/loc>/g)) {
      const loc = match[1];
      if (new URL(loc).pathname !== "/" && loc.endsWith("/")) {
        fail(`sitemap.xml lists a trailing-slash URL: ${loc}`);
      }
    }
  }
  if (!fs.existsSync(path.join(outDir, "robots.txt"))) {
    fail("no robots.txt in the static export");
  }

  // --- per-page copy rules: metadata, one h1, no jargon ------------------
  for (const page of walk(outDir, ".html")) {
    const html = fs.readFileSync(page, "utf8");
    const relative = path.relative(outDir, page);
    if (!/<title>[^<]+<\/title>/.test(html)) fail(`${relative} has no non-empty <title>`);
    if (!/<meta name="description" content="[^"]+"/.test(html)) {
      fail(`${relative} has no meta description`);
    }
    if (!/<meta property="og:title" content="[^"]+"/.test(html)) {
      fail(`${relative} has no og:title`);
    }
    const text = visibleText(html);
    const jargon = text.match(JARGON);
    if (jargon) fail(`${relative} contains milestone jargon "${jargon[0]}"`);
  }

  notes.push(
    `${pages.length} HTML pages, ${internalTargets.size} distinct internal links, all resolvable; ` +
      `${DOCS_ROUTES.length} docs routes linked from every docs page`,
  );
} else {
  notes.push("data checks skipped: build inputs missing");
}

for (const note of notes) console.log(`ok  ${note}`);
if (failures.length > 0) {
  for (const failure of failures) console.error(`FAIL ${failure}`);
  console.error(`\n${failures.length} check(s) failed`);
  process.exit(1);
}
console.log("all static checks passed");
