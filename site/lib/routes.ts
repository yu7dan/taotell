/** Routes and the milestone that makes them live (design/site-v2.md §3).
 *
 * Nav and CTAs render from this list, so the site cannot ship a link to a page
 * that does not exist yet. Raise `MILESTONE` as routes land; never link past it
 * by hand. `npm test` fails on an internal link with no built page.
 *
 * The milestone numbers are build configuration, not page copy: no page says
 * "M1" or "milestone". `scripts/check-build.mjs` enforces that on the output.
 */

export const MILESTONE = 2;

export type RouteItem = {
  href: string;
  label: string;
  /** the milestone that makes the route real */
  milestone: number;
  hint?: string;
};

export const NAV_ITEMS: RouteItem[] = [
  { href: "/board", label: "Board", milestone: 1, hint: "every question, by wave" },
  { href: "/track-record", label: "Track record", milestone: 1, hint: "scores and Brier" },
  { href: "/how-it-works", label: "How it works", milestone: 1, hint: "commit to weights" },
  { href: "/mine", label: "Run a miner", milestone: 1, hint: "signing surface, no custody" },
  { href: "/docs", label: "Docs", milestone: 2, hint: "map, CLI, API, verification" },
];

/** The ten documentation routes. The docs index and the check script both use
 * this list, so "the docs set" has one definition. */
export const DOCS_ROUTES: RouteItem[] = [
  {
    href: "/docs",
    label: "Overview and map",
    milestone: 2,
    hint: "what is here and which page to read first",
  },
  {
    href: "/docs/quickstart",
    label: "Quickstart",
    milestone: 1,
    hint: "install to a revealed forecast",
  },
  {
    href: "/docs/miner",
    label: "Miner guide",
    milestone: 2,
    hint: "the loop, windows, scoring, rewards",
  },
  {
    href: "/docs/validator",
    label: "Validator guide",
    milestone: 2,
    hint: "run, resolve, score, set weights",
  },
  {
    href: "/docs/cli",
    label: "CLI reference",
    milestone: 2,
    hint: "commands, flags, exit codes",
  },
  {
    href: "/docs/api",
    label: "JSON API",
    milestone: 2,
    hint: "read-only endpoints and envelopes",
  },
  {
    href: "/docs/questions",
    label: "Question schema",
    milestone: 2,
    hint: "sources, anchors, rules, VOID",
  },
  {
    href: "/docs/settlement",
    label: "Settlement and scoring",
    milestone: 2,
    hint: "finality, Brier, weights, edge cases",
  },
  {
    href: "/docs/verify",
    label: "Verify a score",
    milestone: 2,
    hint: "re-derive one number from the repo",
  },
  {
    href: "/docs/changelog",
    label: "Changelog",
    milestone: 2,
    hint: "versioned changes and revisions",
  },
];

export const TRUST_ROUTES: RouteItem[] = [
  { href: "/evidence", label: "Evidence", milestone: 2, hint: "G1, G2, attacks, price-live" },
  { href: "/security", label: "Security and limits", milestone: 2 },
  { href: "/about", label: "About", milestone: 2 },
  { href: "/faq", label: "FAQ", milestone: 2 },
  { href: "/glossary", label: "Glossary", milestone: 2 },
  { href: "/legal", label: "Legal", milestone: 2 },
];

export type FooterGroup = { title: string; items: RouteItem[] };

export const FOOTER_GROUPS: FooterGroup[] = [
  {
    title: "Product",
    items: [
      { href: "/board", label: "Question board", milestone: 1 },
      { href: "/track-record", label: "Track record", milestone: 1 },
      { href: "/how-it-works", label: "How it works", milestone: 1 },
      { href: "/mine", label: "Miner console", milestone: 1 },
    ],
  },
  {
    title: "Documentation",
    items: [
      { href: "/docs", label: "Docs map", milestone: 2 },
      { href: "/docs/quickstart", label: "Miner quickstart", milestone: 1 },
      { href: "/docs/cli", label: "CLI reference", milestone: 2 },
      { href: "/docs/api", label: "JSON API", milestone: 2 },
      { href: "/docs/verify", label: "Verify a score", milestone: 2 },
    ],
  },
  {
    title: "Evidence and trust",
    items: [
      { href: "/evidence", label: "Evidence", milestone: 2 },
      { href: "/security", label: "Security and limits", milestone: 2 },
      { href: "/legal", label: "Legal and licence", milestone: 2 },
    ],
  },
  {
    title: "About",
    items: [
      { href: "/about", label: "Why TaoTell", milestone: 2 },
      { href: "/faq", label: "FAQ", milestone: 2 },
      { href: "/glossary", label: "Glossary", milestone: 2 },
      { href: "/docs/changelog", label: "Changelog", milestone: 2 },
    ],
  },
];

export function live<T extends { milestone: number }>(items: T[], milestone = MILESTONE): T[] {
  return items.filter((item) => item.milestone <= milestone);
}

export type Cta = {
  href: string;
  label: string;
  hint: string;
  primary?: boolean;
  milestone: number;
};

export const HOME_CTAS: Cta[] = [
  {
    href: "/board",
    label: "Open the board",
    hint: "every question, by wave",
    primary: true,
    milestone: 1,
  },
  {
    href: "/mine",
    label: "Run a miner",
    hint: "CLI today; browser signing coming next",
    milestone: 1,
  },
  {
    href: "/docs",
    label: "Read the docs",
    hint: "quickstart, CLI, API, verification",
    milestone: 2,
  },
];

/** Every top-level page, for the sitemap and the route-coverage check. */
export const PAGE_ROUTES: string[] = [
  "/",
  "/board",
  "/track-record",
  "/how-it-works",
  "/mine",
  ...DOCS_ROUTES.map((route) => route.href),
  ...TRUST_ROUTES.map((route) => route.href),
];

export const REPO_URL = "https://github.com/yu7dan/taotell";
