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
  /** words a reader would search for: the page's h1 and section titles */
  keywords?: string;
};

export const NAV_ITEMS: RouteItem[] = [
  { href: "/board", label: "Board", milestone: 1, hint: "every question, by wave" },
  { href: "/track-record", label: "Track record", milestone: 1, hint: "scores and Brier" },
  { href: "/how-it-works", label: "How it works", milestone: 1, hint: "commit to weights" },
  { href: "/mine", label: "Run a miner", milestone: 1, hint: "signing surface, no custody" },
  { href: "/docs", label: "Docs", milestone: 2, hint: "map, CLI, API, verification" },
];

/** The ten documentation routes. The docs index, the docs search and the check
 * script all use this list, so "the docs set" has one definition. */
export const DOCS_ROUTES: RouteItem[] = [
  {
    href: "/docs",
    label: "Overview and map",
    milestone: 2,
    hint: "what is here and which page to read first",
    keywords:
      "documentation map reading order live in this build miners validators readers start reference trust",
  },
  {
    href: "/docs/quickstart",
    label: "Quickstart",
    milestone: 1,
    hint: "install to a revealed forecast",
    keywords:
      "zero to a submitted forecast install uv sync doctor wallet register commit reveal testnet tao",
  },
  {
    href: "/docs/miner",
    label: "Miner guide",
    milestone: 2,
    hint: "the loop, windows, scoring, rewards",
    keywords:
      "miner loop window steps utc missed reveal cooldown forecast score brier sign receipt rewards",
  },
  {
    href: "/docs/validator",
    label: "Validator guide",
    milestone: 2,
    hint: "run, resolve, score, set weights",
    keywords:
      "validator loop start signed steps resolve score weights consensus zero vector netuid 674",
  },
  {
    href: "/docs/cli",
    label: "CLI reference",
    milestone: 2,
    hint: "commands, flags, exit codes",
    keywords:
      "command reference taotell commands mechanism exit codes output flags doctor miner validator",
  },
  {
    href: "/docs/api",
    label: "JSON API",
    milestone: 2,
    hint: "read-only endpoints and envelopes",
    keywords:
      "read-only json api endpoints envelopes pagination limits forecast submitted static build json http",
  },
  {
    href: "/docs/questions",
    label: "Question schema",
    milestone: 2,
    hint: "sources, anchors, rules, VOID",
    keywords:
      "question written file fields rules units rounding value source anchors unobservable void official questions schema candle exchange gateio price pair interval must_be_closed",
  },
  {
    href: "/docs/settlement",
    label: "Settlement and scoring",
    milestone: 2,
    hint: "finality, Brier, weights, edge cases",
    keywords:
      "settlement scoring weights finality brier basis points weight vector consensus edge cases void dispute candle exchange price",
  },
  {
    href: "/docs/verify",
    label: "Verify a score",
    milestone: 2,
    hint: "re-derive one number from the repo",
    keywords:
      "verify score re-derive resolution end to end commands verifier checks reproduce repository",
  },
  {
    href: "/docs/changelog",
    label: "Changelog",
    milestone: 2,
    hint: "versioned changes and revisions",
    keywords: "changelog revisions how a change ships versions history",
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

/** One nav section: a group with a landing route and, when it has more than
 * one destination, the links its menu (and the mobile drawer) lists. */
export type NavGroup = { title: string; href: string; items?: RouteItem[] };

/** The site header. Three groups and one GitHub link. `Docs` is a single link,
 * so it renders without a menu; Product and About open on hover, click or
 * keyboard. The order is Product → About → Docs → GitHub: Docs sits last in
 * the reading order, immediately before the GitHub icon. */
export const HEADER_GROUPS: NavGroup[] = [
  {
    title: "Product",
    href: "/board",
    items: [
      { href: "/board", label: "Board", milestone: 1 },
      { href: "/track-record", label: "Track record", milestone: 1 },
      { href: "/mine", label: "Run a miner", milestone: 1 },
    ],
  },
  {
    title: "About",
    href: "/about",
    items: [
      { href: "/about", label: "About", milestone: 2 },
      { href: "/evidence", label: "Evidence", milestone: 2 },
      { href: "/security", label: "Security and limits", milestone: 2 },
      { href: "/faq", label: "FAQ", milestone: 2 },
    ],
  },
  { title: "Docs", href: "/docs" },
];

/** Which header section a route belongs to, so the active group is marked.
 * `/evidence` and `/security` are items inside About since the merge, so the
 * lookup only reads each group's own href and listed items. */
export function sectionFor(pathname: string): string | null {
  const here = pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname;
  for (const group of HEADER_GROUPS) {
    const routes = [group.href, ...(group.items ?? []).map((item) => item.href)];
    if (
      routes.some(
        (href) => here === href.split("#")[0] || here.startsWith(`${href.split("#")[0]}/`),
      )
    ) {
      return group.title;
    }
  }
  return null;
}

export type FooterGroup = { title: string; items: RouteItem[] };

/** The footer's four columns. It is its own list — not derived from the header
 * groups — so each column is self-consistent and roughly balanced (3 / 5 / 3 / 3
 * items): Product is the read-and-run surface, Docs the four reference pages,
 * Trust the guarantees, About the explanatory pages. Every page keeps exactly
 * one home here, and `live()` gates on the same milestones as the header. */
export const FOOTER_GROUPS: FooterGroup[] = [
  {
    title: "Product",
    items: [
      { href: "/board", label: "Question board", milestone: 1 },
      { href: "/track-record", label: "Track record", milestone: 1 },
      { href: "/mine", label: "Run a miner", milestone: 1 },
    ],
  },
  {
    title: "Docs",
    items: [
      { href: "/docs", label: "Docs map", milestone: 2 },
      { href: "/docs/quickstart", label: "Miner quickstart", milestone: 1 },
      { href: "/docs/cli", label: "CLI reference", milestone: 2 },
      { href: "/docs/api", label: "JSON API", milestone: 2 },
      { href: "/docs/verify", label: "Verify a score", milestone: 2 },
    ],
  },
  {
    title: "Trust",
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
    ],
  },
];

/** The docs sidebar: the ten documentation routes in three reading groups. */
export type DocsGroup = { title: string; items: RouteItem[] };

const docRoute = (href: string): RouteItem => {
  const found = DOCS_ROUTES.find((route) => route.href === href);
  if (!found) throw new Error(`docs route not in DOCS_ROUTES: ${href}`);
  return found;
};

export const DOCS_GROUPS: DocsGroup[] = [
  { title: "Start", items: [docRoute("/docs"), docRoute("/docs/quickstart")] },
  {
    title: "Reference",
    items: [
      docRoute("/docs/miner"),
      docRoute("/docs/validator"),
      docRoute("/docs/cli"),
      docRoute("/docs/api"),
      docRoute("/docs/questions"),
      docRoute("/docs/settlement"),
    ],
  },
  { title: "Trust", items: [docRoute("/docs/verify"), docRoute("/docs/changelog")] },
];

/** The docs reading order (flattened), for breadcrumbs and previous/next. */
export const DOCS_ORDER: RouteItem[] = DOCS_GROUPS.flatMap((group) => group.items);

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
    hint: "browser signing, no custody",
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

/** The Lumen shell's top nav: four flat page links, then GitHub and one
 * primary CTA. No dropdown, no group and no in-page anchor — every entry is a
 * whole route, so the nav reads the same on the board and in the docs. The
 * legacy `HEADER_GROUPS` above still drives the pages that keep the old shell. */
export const LUMEN_NAV: { href: string; label: string }[] = [
  { href: "/board", label: "Board" },
  { href: "/track-record", label: "Track record" },
  { href: "/mine", label: "Miners" },
  { href: "/docs", label: "Docs" },
];

/** One flat row of links for the compact Lumen footer. License and GitHub are
 * external, so they open in a new tab; the rest are built routes. */
export const LUMEN_FOOTER_LINKS: { href: string; label: string; external?: boolean }[] = [
  { href: "/board", label: "Board" },
  { href: "/track-record", label: "Track record" },
  { href: "/mine", label: "Miners" },
  { href: "/docs", label: "Docs" },
  { href: "/about", label: "About" },
  { href: "/evidence", label: "Evidence" },
  { href: "/security", label: "Security" },
  { href: "/faq", label: "FAQ" },
  { href: REPO_URL, label: "GitHub", external: true },
  { href: `${REPO_URL}/blob/main/LICENSE`, label: "License", external: true },
];

/** Which Lumen nav entry is the current page; `null` when none is. */
export function lumenNavFor(pathname: string): string | null {
  const here = pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname;
  const found = LUMEN_NAV.find(
    (item) => here === item.href || here.startsWith(`${item.href}/`),
  );
  return found?.href ?? null;
}
