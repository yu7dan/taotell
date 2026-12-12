import type { Metadata } from "next";
import Link from "next/link";

import { LumenFooter } from "@/components/lumen-footer";
import { LumenHeader } from "@/components/lumen-header";
import { lumenFontClass } from "@/lib/lumen-fonts";
import { pageMetadata } from "@/lib/seo";

export const metadata: Metadata = pageMetadata({
  title: "Page not found",
  description:
    "This TaoTell page does not exist in this build. Start from the board, the documentation map or the evidence index.",
  path: "/404",
});

export default function NotFound() {
  return (
    <div className={`lumen-theme ${lumenFontClass}`}>
      <LumenHeader />
      <main className="main" id="main">
        <div className="wrap">
          <div className="stack-lg" data-page="not-found">
      <section className="stack">
        <span className="eyebrow">404</span>
        <h1>That page is not here</h1>
        <p className="lede">
          The link may be from an older build, or the page may not exist yet. Everything this site
          publishes is reachable from four places, and none of them is a dead end.
        </p>
        <div className="ctas">
          <Link className="button button--primary" href="/board">
            <span>
              Open the board
              <span className="button__hint">every question, by wave</span>
            </span>
          </Link>
          <Link className="button" href="/docs">
            <span>
              Documentation
              <span className="button__hint">map of the ten pages</span>
            </span>
          </Link>
          <Link className="button" href="/evidence">
            <span>
              Evidence
              <span className="button__hint">G1, G2, attacks, price</span>
            </span>
          </Link>
        </div>
      </section>

      <section className="section" aria-labelledby="where">
        <div className="section__head">
          <h2 id="where">Where to go instead</h2>
          <span className="section__note">
            If you followed a link from this site, the link is a bug; the repository is the place to
            report it.
          </span>
        </div>
        <div className="grid grid-2">
          <div className="card">
            <h3>Understand it</h3>
            <ul className="link-list">
              <li>
                <a href="/">The front page</a>
              </li>
              <li>
                <Link href="/how-it-works">How it works</Link>
              </li>
              <li>
                <Link href="/glossary">Glossary</Link>
              </li>
              <li>
                <Link href="/faq">FAQ</Link>
              </li>
            </ul>
          </div>
          <div className="card">
            <h3>Check it</h3>
            <ul className="link-list">
              <li>
                <Link href="/track-record">Track record</Link>
              </li>
              <li>
                <Link href="/docs/verify">Verify a score</Link>
              </li>
              <li>
                <Link href="/security">Security and limits</Link>
              </li>
              <li>
                <Link href="/legal">Legal and licence</Link>
              </li>
            </ul>
          </div>
        </div>
          </section>
          </div>
        </div>
      </main>
      <LumenFooter />
    </div>
  );
}
