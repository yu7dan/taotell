"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";

import { LUMEN_NAV, REPO_URL, lumenNavFor } from "@/lib/routes";
import { LumenBrand } from "./lumen-brand";

/** The Lumen shell's nav: one compact floating bar — brand, four flat links,
 * GitHub and the primary "Open the board" CTA.
 *
 * No dropdowns and no `#` anchors: every entry is a whole route, and the only
 * state is the phone drawer. It is a client component for the pathname (the
 * active link) and for that drawer; the markup is identical on the board and
 * in the docs, so the shell does not shift between the two. */
export function LumenHeader() {
  const pathname = usePathname() ?? "/";
  const activeHref = lumenNavFor(pathname);
  const [drawerOpen, setDrawerOpen] = useState(false);

  // A route change closes the drawer: it must not survive navigation.
  useEffect(() => {
    setDrawerOpen(false);
  }, [pathname]);

  // Escape closes the drawer, and the page behind it does not scroll.
  useEffect(() => {
    if (!drawerOpen) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setDrawerOpen(false);
    };
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    document.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = previous;
      document.removeEventListener("keydown", onKey);
    };
  }, [drawerOpen]);

  const isCurrent = (href: string) => activeHref === href;

  return (
    <header className="lumen-nav" data-open={drawerOpen ? "true" : undefined}>
      <div className="lumen-nav__bar">
        <LumenBrand markId="lumen-mark-nav" />

        <nav className="lumen-nav__links" aria-label="Primary">
          {LUMEN_NAV.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              data-active={isCurrent(item.href) ? "true" : undefined}
              aria-current={isCurrent(item.href) ? "page" : undefined}
            >
              {item.label}
            </Link>
          ))}
        </nav>

        <div className="lumen-nav__cta">
          <a className="lumen-nav__gh" href={REPO_URL} rel="noreferrer" target="_blank">
            GitHub
          </a>
          <Link className="lumen-btn lumen-btn--primary lumen-btn--sm" href="/board">
            Open the board
          </Link>
        </div>

        <button
          type="button"
          className="lumen-nav__burger"
          aria-expanded={drawerOpen}
          aria-controls="lumen-drawer"
          aria-label={drawerOpen ? "Close menu" : "Open menu"}
          onClick={() => setDrawerOpen((open) => !open)}
        >
          <span aria-hidden="true" className="lumen-nav__burgerBox">
            <i />
            <i />
          </span>
          <span className="lumen-nav__burgerLabel">{drawerOpen ? "Close" : "Menu"}</span>
        </button>
      </div>

      <div className="lumen-drawer" id="lumen-drawer" data-open={drawerOpen ? "true" : undefined}>
        <nav className="lumen-drawer__nav" aria-label="Site">
          {LUMEN_NAV.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              data-active={isCurrent(item.href) ? "true" : undefined}
              aria-current={isCurrent(item.href) ? "page" : undefined}
              onClick={() => setDrawerOpen(false)}
            >
              {item.label}
            </Link>
          ))}
          <a href={REPO_URL} rel="noreferrer" target="_blank">
            GitHub
          </a>
          <Link
            className="lumen-btn lumen-btn--primary lumen-btn--sm lumen-drawer__cta"
            href="/board"
            onClick={() => setDrawerOpen(false)}
          >
            Open the board
          </Link>
        </nav>
      </div>
    </header>
  );
}
