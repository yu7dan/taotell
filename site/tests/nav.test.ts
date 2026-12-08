/**
 * The navigation model is the site's link contract.
 *
 * Every header and footer link renders from `lib/routes.ts`, so the shape
 * checked here is the shape the built pages get: four balanced footer columns,
 * Docs immediately before GitHub in the header, Evidence and Security inside
 * About (not as a fourth top-level group), no separate Miners item, and one
 * leaderboard tab as the only home for miners. A regression here is a broken nav on 43 pages, so
 * it is asserted rather than described.
 *
 * Run: npm test  (or: node --test tests/nav.test.ts)
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import { FOOTER_GROUPS, HEADER_GROUPS, sectionFor } from "../lib/routes.ts";

const labels = (group: { items?: { label: string }[] } | undefined) =>
  (group?.items ?? []).map((item) => item.label);

test("the header has three groups, Docs last before GitHub", () => {
  assert.deepEqual(
    HEADER_GROUPS.map((group) => group.title),
    ["Product", "About", "Docs"],
  );
  const docs = HEADER_GROUPS[HEADER_GROUPS.length - 1];
  assert.equal(docs.title, "Docs");
  assert.equal(docs.href, "/docs");
  // Docs is a single link: no menu of its own.
  assert.equal(docs.items, undefined);
});

test("Product is Board, Track record and Run a miner — Miners is not an item", () => {
  const product = HEADER_GROUPS.find((group) => group.title === "Product");
  assert.deepEqual(labels(product), ["Board", "Track record", "Run a miner"]);
  assert.ok(!labels(product).includes("Miners"));
  const hrefs = (product?.items ?? []).map((item) => item.href);
  assert.deepEqual(hrefs, ["/board", "/track-record", "/mine"]);
});

test("About is the merged group: About, Evidence, Security and FAQ", () => {
  const about = HEADER_GROUPS.find((group) => group.title === "About");
  assert.deepEqual(labels(about), ["About", "Evidence", "Security and limits", "FAQ"]);
  assert.deepEqual(
    (about?.items ?? []).map((item) => item.href),
    ["/about", "/evidence", "/security", "/faq"],
  );
});

test("Evidence and Security are not a top-level group and mark About active", () => {
  assert.ok(!HEADER_GROUPS.some((group) => group.title === "Evidence"));
  for (const route of ["/about", "/evidence", "/security", "/faq"]) {
    assert.equal(sectionFor(route), "About", route);
  }
  assert.equal(sectionFor("/board"), "Product");
  assert.equal(sectionFor("/track-record"), "Product");
  assert.equal(sectionFor("/docs/cli"), "Docs");
});

test("the footer is four balanced columns, not a copy of the header", () => {
  assert.deepEqual(
    FOOTER_GROUPS.map((group) => group.title),
    ["Product", "Docs", "Trust", "About"],
  );
  assert.deepEqual(
    FOOTER_GROUPS.map((group) => group.items.length),
    [3, 5, 3, 3],
  );
  const hrefs = FOOTER_GROUPS.flatMap((group) => group.items.map((item) => item.href));
  for (const route of ["/board", "/track-record", "/mine", "/about", "/evidence", "/security", "/faq", "/glossary", "/legal", "/docs", "/docs/quickstart", "/docs/cli", "/docs/api", "/docs/verify"]) {
    assert.ok(hrefs.includes(route), `footer is missing ${route}`);
  }
  // Every link belongs to exactly one column, so no page is linked twice.
  assert.equal(new Set(hrefs).size, hrefs.length);
  // Miners is a tab, so no link may carry the old anchor.
  assert.ok(!hrefs.some((href) => href.includes("#miners")));
});
