/** Routes and the milestone that makes them live (design/site-v2.md §3).
 *
 * Nav and CTAs render from this list, so M1 cannot ship a link to a page built
 * in M2/M3. Raise `MILESTONE` as routes land; never link past it by hand.
 */

export const MILESTONE = 1;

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
  { href: "/docs/quickstart", label: "Docs", milestone: 1, hint: "zero to a submission" },
];

export const FOOTER_ITEMS: RouteItem[] = [
  { href: "/board", label: "Question board", milestone: 1 },
  { href: "/track-record", label: "Track record", milestone: 1 },
  { href: "/how-it-works", label: "How it works", milestone: 1 },
  { href: "/docs/quickstart", label: "Miner quickstart", milestone: 1 },
  { href: "/mine", label: "Miner console", milestone: 1 },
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
    hint: "twenty questions, two waves, nothing settled yet",
    primary: true,
    milestone: 1,
  },
  {
    href: "/mine",
    label: "Run a miner",
    hint: "CLI today; browser signing is the M3 surface",
    milestone: 1,
  },
  {
    href: "/docs/quickstart",
    label: "Read the docs",
    hint: "install, fund, register, commit, reveal",
    milestone: 1,
  },
];

export const REPO_URL = "https://github.com/yu7dan/taotell";
